#include "backend.h"
#include "models.h"
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QDateTime>
#include <QDebug>
#include <QGuiApplication>
#include <QDesktopServices>
#include <QClipboard>
#include <QJsonArray>
#include <QPointer>
#include <QUrl>
#include <QUrlQuery>

static constexpr const char *kRefreshPollInFlightProp = "_ag_refresh_poll_in_flight";
static constexpr const char *kUpdatePollInFlightProp = "_ag_update_poll_in_flight";
static constexpr const char *kRestartPollInFlightProp = "_ag_restart_poll_in_flight";
static constexpr const char *kReorderSeqProp = "_ag_reorder_seq";

static QString normalizeRotationMode(const QString &raw)
{
    const QString m = raw.trimmed().toLower();
    if (m.isEmpty() || m == QStringLiteral("off")) {
        return QStringLiteral("off");
    }
    if (m == QStringLiteral("gemini") || m == QStringLiteral("ultra_only") ||
        m == QStringLiteral("pro_only") || m == QStringLiteral("opus_55") ||
        m == QStringLiteral("free_only")) {
        return m;
    }
    if (m == QStringLiteral("paid_pro") || m == QStringLiteral("paid_pro_only") ||
        m == QStringLiteral("all_pro") || m == QStringLiteral("all_pro_only") ||
        m == QStringLiteral("pro")) {
        return QStringLiteral("pro_only");
    }
    if (m == QStringLiteral("claude") || m == QStringLiteral("claude_only") ||
        m == QStringLiteral("opus_55_only")) {
        return QStringLiteral("opus_55");
    }
    if (m == QStringLiteral("ultra") || m == QStringLiteral("20x_ultra")) {
        return QStringLiteral("ultra_only");
    }
    if (m == QStringLiteral("free")) {
        return QStringLiteral("free_only");
    }
    return QStringLiteral("off");
}

BackendController::BackendController(QObject *parent)
    : QObject(parent)
    , m_nam(new QNetworkAccessManager(this))
    , m_lockWatcher(new QFileSystemWatcher(this))
    , m_countdownTimer(new QTimer(this))
    , m_livenessTimer(new QTimer(this))
    , m_busyCount(0)
    , m_isMasked(false)
    , m_activeEmail(QString())
    , m_rotationMode(QStringLiteral("off"))
    , m_isDaemonActive(true)
    , m_isManualLocked(false)
    , m_manualLockRemaining(0)
    , m_lockUntilTs(0)
{
    // 确定数据存储根目录 (优先尊重 ANTIGRAVITY_HUB_DIR)
    QString envHub = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    if (envHub.isEmpty()) {
        m_hubDir = QDir::homePath() + QStringLiteral("/.antigravity_hub");
    } else {
        m_hubDir = envHub;
    }
    m_lockFilePath = m_hubDir + QStringLiteral("/manual_override_lock.json");

    QString envBaseUrl = qEnvironmentVariable("ANTIGRAVITY_HUB_BASE_URL");
    if (!envBaseUrl.isEmpty()) {
        m_baseUrl = envBaseUrl;
    } else {
        m_baseUrl = QStringLiteral("http://127.0.0.1:18088");
    }

    // 配置锁定倒计时定时器 (每秒触发一次)
    connect(m_countdownTimer, &QTimer::timeout, this, &BackendController::onCountdownTimerTick);

    // 配置文件系统监听器 (监听目录以防原子删除/创建导致 Inode 丢失)
    if (QDir(m_hubDir).exists()) {
        m_lockWatcher->addPath(m_hubDir);
    }
    if (QFile::exists(m_lockFilePath)) {
        m_lockWatcher->addPath(m_lockFilePath);
    }
    connect(m_lockWatcher, &QFileSystemWatcher::directoryChanged, this, &BackendController::onLockDirectoryChanged);
    connect(m_lockWatcher, &QFileSystemWatcher::fileChanged, this, &BackendController::onLockFileChanged);

    // 配置服务存活性心跳检查 (每 15 秒检查一次 systemd user 状态)
    connect(m_livenessTimer, &QTimer::timeout, this, &BackendController::onLivenessTimerTick);
    m_livenessTimer->start(15000);

    // 配置异步刷新进度轮询与 90s 兜底看门狗
    m_refreshPollTimer = new QTimer(this);
    m_refreshPollTimer->setInterval(400);
    connect(m_refreshPollTimer, &QTimer::timeout, this, &BackendController::onRefreshPollTick);

    m_refreshWatchdogTimer = new QTimer(this);
    m_refreshWatchdogTimer->setSingleShot(true);
    m_refreshWatchdogTimer->setInterval(90000);
    connect(m_refreshWatchdogTimer, &QTimer::timeout, this, &BackendController::onRefreshWatchdogTimeout);

    m_updatePollTimer = new QTimer(this);
    m_updatePollTimer->setInterval(900);
    connect(m_updatePollTimer, &QTimer::timeout, this, &BackendController::onUpdatePollTick);

    m_restartPollTimer = new QTimer(this);
    m_restartPollTimer->setInterval(1200);
    connect(m_restartPollTimer, &QTimer::timeout, this, &BackendController::onRestartPollTick);

    m_updatePeriodicTimer = new QTimer(this);
    m_updatePeriodicTimer->setInterval(1800000);
    connect(m_updatePeriodicTimer, &QTimer::timeout, this, [this]() {
        checkForUpdates(false);
    });
    m_updatePeriodicTimer->start();

    // 初始化状态与数据
    loadInitialState();
    checkManualLockState();
    checkDaemonLiveness();
    fetchSettings();
    fetchRotationStatus();
    QTimer::singleShot(1500, this, [this]() {
        checkForUpdates(false);
    });
}

BackendController::~BackendController()
{
    if (m_livenessProc && m_livenessProc->state() != QProcess::NotRunning) {
        m_livenessProc->kill();
        m_livenessProc->waitForFinished(500);
    }
}

void BackendController::setBusy(bool busy)
{
    int prev = m_busyCount;
    if (busy) {
        m_busyCount++;
    } else {
        m_busyCount = qMax(0, m_busyCount - 1);
    }

    if ((prev == 0 && m_busyCount > 0) || (prev > 0 && m_busyCount == 0)) {
        emit busyChanged();
    }
}

void BackendController::setMasked(bool masked)
{
    if (m_isMasked != masked) {
        m_isMasked = masked;
        if (m_accountModel) {
            m_accountModel->setIsMasked(masked);
        }
        emit maskedChanged();
    }
}

void BackendController::setThemeMode(const QString &mode)
{
    if (m_themeMode != mode) {
        m_themeMode = mode;
        emit themeModeChanged();
    }
}

void BackendController::setActiveEmail(const QString &email)
{
    const QString trimmed = email.trimmed();
    if (m_activeEmail != trimmed) {
        m_activeEmail = trimmed;
        emit activeEmailChanged();
    }
}

QNetworkRequest BackendController::createRequest(const QString &path) const
{
    QUrl url(m_baseUrl + path);
    QNetworkRequest request(url);
    // Qt 6 原生支持设置传输超时：全量刷新/预热受限于低并发错峰给予 90 秒，切号/解封给予 25 秒，轻量请求 10 秒
    const bool isSlowBatchOp = path.startsWith(QStringLiteral("/api/refresh")) ||
                               path.startsWith(QStringLiteral("/api/warmup"));
    const bool isLongOp = path.startsWith(QStringLiteral("/api/switch")) ||
                          path.startsWith(QStringLiteral("/api/unblock"));
    request.setTransferTimeout(isSlowBatchOp ? 90000 : (isLongOp ? 25000 : 10000));
    return request;
}

void BackendController::executePost(const QString &path,
                                    const QByteArray &data,
                                    const QString &contentType,
                                    const QString &opName,
                                    std::function<void(const QByteArray &body, int statusCode)> onSuccess,
                                    std::function<void(const QString &errStr, int statusCode)> onError)
{
    setBusy(true);
    QNetworkRequest request = createRequest(path);
    if (!contentType.isEmpty()) {
        request.setHeader(QNetworkRequest::ContentTypeHeader, contentType);
    }

    QNetworkReply *reply = m_nam->post(request, data);
    connect(reply, &QNetworkReply::finished, this, [this, reply, opName, onSuccess, onError]() {
        setBusy(false);
        int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        QByteArray respBody = reply->readAll();
        m_lastRespHeaders.clear();
        const auto &rawPairs = reply->rawHeaderPairs();
        for (const auto &pair : rawPairs) {
            m_lastRespHeaders.insert(QString::fromLatin1(pair.first).toLower(),
                                     QString::fromUtf8(pair.second));
        }

        if (reply->error() == QNetworkReply::NoError && statusCode >= 200 && statusCode < 300) {
            if (onSuccess) {
                onSuccess(respBody, statusCode);
            }
            emit operationCompleted(opName, true, QStringLiteral("Success"));
        } else {
            QString errStr = reply->errorString();
            if (reply->error() == QNetworkReply::ConnectionRefusedError) {
                if (m_isDaemonActive) {
                    m_isDaemonActive = false;
                    emit daemonActiveChanged();
                }
                errStr = tr("Cannot connect to hub daemon (127.0.0.1:18088). Is antigravity-hub.service running?");
            } else if (!respBody.isEmpty()) {
                QJsonParseError errParse;
                const QJsonDocument errDoc = QJsonDocument::fromJson(respBody, &errParse);
                if (errParse.error == QJsonParseError::NoError && errDoc.isObject()) {
                    const QJsonObject errObj = errDoc.object();
                    const QString serverMsg = errObj.value(QStringLiteral("error")).toString().trimmed();
                    const QString fallbackMsg = errObj.value(QStringLiteral("message")).toString().trimmed();
                    if (!serverMsg.isEmpty()) {
                        errStr = serverMsg;
                    } else if (!fallbackMsg.isEmpty()) {
                        errStr = fallbackMsg;
                    }
                }
            }
            if (onError) {
                onError(errStr, statusCode);
            }
            emit notificationRequested(tr("%1 Failed").arg(opName), errStr, true);
            emit operationCompleted(opName, false, errStr);
        }
        reply->deleteLater();
    });
}

void BackendController::executeGet(const QString &path,
                                   const QString &opName,
                                   std::function<void(const QByteArray &body, int statusCode)> onSuccess)
{
    Q_UNUSED(opName);
    QNetworkRequest request = createRequest(path);
    QNetworkReply *reply = m_nam->get(request);

    connect(reply, &QNetworkReply::finished, this, [this, reply, onSuccess]() {
        int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        QByteArray respBody = reply->readAll();

        if (reply->error() == QNetworkReply::NoError && statusCode >= 200 && statusCode < 300) {
            if (onSuccess) {
                onSuccess(respBody, statusCode);
            }
        } else {
            if (reply->error() == QNetworkReply::ConnectionRefusedError && m_isDaemonActive) {
                m_isDaemonActive = false;
                emit daemonActiveChanged();
            }
        }
        reply->deleteLater();
    });
}

void BackendController::switchAccount(const QString &email)
{
    QString trimmed = email.trimmed();
    if (trimmed.isEmpty()) return;

    const QString prevEmail = m_activeEmail;
    const quint64 seq = ++m_switchSeq;

    // 0ms 瞬时乐观更新 UI：点击立即切换当前行高亮与「在用」状态，不等待后端与 Antigravity 重载
    if (m_activeEmail.compare(trimmed, Qt::CaseInsensitive) != 0) {
        m_activeEmail = trimmed;
        emit activeEmailChanged();
    }
    if (m_switchingEmail != trimmed) {
        m_switchingEmail = trimmed;
        emit switchingEmailChanged();
    }
    if (m_accountModel) {
        m_accountModel->applyOptimisticActiveEmail(trimmed);
    }

    // 契约格式: application/x-www-form-urlencoded + Accept: application/json（免除服务端冗余 SSR 渲染）
    QByteArray body = "email=" + QUrl::toPercentEncoding(trimmed);
    QNetworkRequest request = createRequest(QStringLiteral("/api/switch"));
    request.setHeader(QNetworkRequest::ContentTypeHeader, QStringLiteral("application/x-www-form-urlencoded"));
    request.setRawHeader("Accept", "application/json");

    QNetworkReply *reply = m_nam->post(request, body);
    connect(reply, &QNetworkReply::finished, this, [this, reply, trimmed, prevEmail, seq]() {
        const int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QByteArray respBody = reply->readAll();
        Q_UNUSED(respBody);

        const bool isLatest = (seq == m_switchSeq);
        if (isLatest && !m_switchingEmail.isEmpty()) {
            m_switchingEmail.clear();
            emit switchingEmailChanged();
        }

        if (reply->error() == QNetworkReply::NoError && statusCode >= 200 && statusCode < 300) {
            if (isLatest) {
                const QString disp = m_isMasked ? AccountModel::computeMaskedUsername(trimmed) : trimmed;
                emit notificationRequested(tr("Account Switched"),
                                          tr("Switched to %1").arg(disp), false);
                emit operationCompleted(tr("Switch Account"), true, QStringLiteral("Success"));
                checkManualLockState();
            }
        } else if (isLatest) {
            // 仅当为最新一次切号且服务端明确失败时回滚 UI
            if (m_activeEmail != prevEmail) {
                m_activeEmail = prevEmail;
                emit activeEmailChanged();
            }
            if (m_accountModel) {
                m_accountModel->rollbackOptimisticActiveEmail(prevEmail);
            }
            QString errStr = reply->errorString();
            if (reply->error() == QNetworkReply::ConnectionRefusedError) {
                if (m_isDaemonActive) {
                    m_isDaemonActive = false;
                    emit daemonActiveChanged();
                }
                errStr = tr("Cannot connect to hub daemon (127.0.0.1:18088). Is antigravity-hub.service running?");
            }
            emit notificationRequested(tr("%1 Failed").arg(tr("Switch Account")), errStr, true);
            emit operationCompleted(tr("Switch Account"), false, errStr);
        }
        reply->deleteLater();
    });
}

void BackendController::toggleRotation()
{
    setRotationMode(QString());
}

void BackendController::updateRotationMetaFromJson(const QJsonObject &obj)
{
    QString updatedBy = obj.value(QStringLiteral("updated_by")).toString().trimmed();
    if (updatedBy.isEmpty()) {
        updatedBy = obj.value(QStringLiteral("source")).toString().trimmed();
    }
    QString updatedAt;
    const QJsonValue atVal = obj.value(QStringLiteral("updated_at"));
    if (atVal.isString()) {
        updatedAt = atVal.toString().trimmed();
    } else if (atVal.isDouble()) {
        const qint64 ts = atVal.toVariant().toLongLong();
        if (ts > 0) {
            updatedAt = QDateTime::fromSecsSinceEpoch(ts).toLocalTime().toString(QStringLiteral("yyyy-MM-dd HH:mm"));
        }
    }
    bool changed = false;
    if (obj.contains(QStringLiteral("updated_by")) || obj.contains(QStringLiteral("source"))) {
        if (m_rotationUpdatedBy != updatedBy) {
            m_rotationUpdatedBy = updatedBy;
            changed = true;
        }
    }
    if (obj.contains(QStringLiteral("updated_at"))) {
        if (m_rotationUpdatedAt != updatedAt) {
            m_rotationUpdatedAt = updatedAt;
            changed = true;
        }
    }
    if (changed) {
        emit rotationMetaChanged();
    }
}

void BackendController::setRotationMode(const QString &mode, bool tosAck, const QString &source)
{
    if (m_rotationInFlight) {
        return;
    }
    m_rotationInFlight = true;

    const QString prevMode = m_rotationMode;
    const QString trimmed = mode.trimmed();
    const QString cleanSource = source.trimmed().isEmpty() ? QStringLiteral("qt_header") : source.trimmed();

    QJsonObject reqObj;
    if (!trimmed.isEmpty()) {
        const QString normalizedTarget = normalizeRotationMode(trimmed);
        reqObj.insert(QStringLiteral("mode"), normalizedTarget);
        if (m_rotationMode != normalizedTarget) {
            m_rotationMode = normalizedTarget;
            emit rotationModeChanged();
        }
    }
    reqObj.insert(QStringLiteral("source"), cleanSource);
    if (tosAck) {
        reqObj.insert(QStringLiteral("tos_risk_acknowledged"), true);
    }

    const QByteArray payload = QJsonDocument(reqObj).toJson(QJsonDocument::Compact);
    const QString contentType = QStringLiteral("application/json; charset=utf-8");

    // 契约: POST /api/toggle-rotation
    executePost(QStringLiteral("/api/toggle-rotation"), payload, contentType,
                tr("Toggle Rotation"),
                [this, prevMode, tosAck](const QByteArray &body, int) {
        m_rotationInFlight = false;
        QJsonParseError parseErr;
        QJsonDocument doc = QJsonDocument::fromJson(body, &parseErr);
        if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
            QJsonObject obj = doc.object();
            m_rotationMode = normalizeRotationMode(obj.value(QStringLiteral("mode")).toString(QStringLiteral("off")));
            emit rotationModeChanged();
            updateRotationMetaFromJson(obj);
            bool settingsTouched = false;
            if (m_settings.value(QStringLiteral("rotation_mode")).toString() != m_rotationMode) {
                m_settings.insert(QStringLiteral("rotation_mode"), m_rotationMode);
                settingsTouched = true;
            }
            if (tosAck && !m_settings.value(QStringLiteral("tos_risk_acknowledged")).toBool(false)) {
                m_settings.insert(QStringLiteral("tos_risk_acknowledged"), true);
                settingsTouched = true;
            }
            if (settingsTouched) {
                emit settingsChanged();
            }
            QString modeLabel = tr("Off");
            if (m_rotationMode == QStringLiteral("gemini")) {
                modeLabel = tr("Global Gemini");
            } else if (m_rotationMode == QStringLiteral("ultra_only")) {
                modeLabel = tr("Ultra Only");
            } else if (m_rotationMode == QStringLiteral("pro_only")) {
                modeLabel = tr("PRO Only");
            } else if (m_rotationMode == QStringLiteral("opus_55")) {
                modeLabel = tr("Claude Only");
            } else if (m_rotationMode == QStringLiteral("free_only")) {
                modeLabel = tr("FREE Only");
            }
            emit notificationRequested(tr("Rotation Mode"),
                                      tr("Mode changed to: %1").arg(modeLabel), false);
        } else if (m_rotationMode != prevMode) {
            m_rotationMode = prevMode;
            emit rotationModeChanged();
        }
    }, [this, prevMode](const QString &, int) {
        m_rotationInFlight = false;
        if (m_rotationMode != prevMode) {
            m_rotationMode = prevMode;
            emit rotationModeChanged();
        }
    });
}

void BackendController::refreshQuota(bool force)
{
    Q_UNUSED(force);
    if (m_isRefreshing) {
        return;
    }

    m_isRefreshing = true;
    setBusy(true);
    m_refreshDone = 0;
    m_refreshTotal = m_accountModel ? m_accountModel->rowCount() : 0;
    m_refreshingEmail.clear();
    m_lastRefreshVersion = -1;
    emit refreshStateChanged();

    QNetworkRequest request = createRequest(QStringLiteral("/api/refresh/start"));
    request.setHeader(QNetworkRequest::ContentTypeHeader, QStringLiteral("application/json; charset=utf-8"));
    QNetworkReply *reply = m_nam->post(request, QByteArrayLiteral("{}"));

    connect(reply, &QNetworkReply::finished, this, [this, reply]() {
        const int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QByteArray respBody = reply->readAll();
        const auto netErr = reply->error();
        const QString errStr = reply->errorString();
        reply->deleteLater();

        if (statusCode == 404) {
            runLegacyRefreshPost();
            return;
        }
        if (netErr != QNetworkReply::NoError || statusCode < 200 || statusCode >= 300) {
            if (netErr == QNetworkReply::ConnectionRefusedError && m_isDaemonActive) {
                m_isDaemonActive = false;
                emit daemonActiveChanged();
            }
            finishRefreshCycle(tr("Refresh Quotas Failed"), errStr, true);
            return;
        }

        QJsonParseError parseErr;
        const QJsonDocument doc = QJsonDocument::fromJson(respBody, &parseErr);
        if (parseErr.error != QJsonParseError::NoError || !doc.isObject()) {
            runLegacyRefreshPost();
            return;
        }

        const QJsonObject obj = doc.object();
        m_refreshDone = obj.value(QStringLiteral("done")).toInt(0);
        m_refreshTotal = obj.value(QStringLiteral("total")).toInt(m_refreshTotal);
        m_lastRefreshVersion = obj.value(QStringLiteral("version")).toInt(-1);
        const qint64 poolTs = obj.value(QStringLiteral("last_pool_sync_ts")).toVariant().toLongLong();
        if (poolTs > 0) {
            m_lastPoolSyncTs = poolTs;
        }
        emit refreshStateChanged();

        if (obj.value(QStringLiteral("running")).toBool(true)) {
            m_refreshPollTimer->start();
            m_refreshWatchdogTimer->start();
        } else {
            if (m_accountModel) m_accountModel->reload();
            emit accountsReloadRequested();
            finishRefreshCycle(tr("Refresh Quotas"), tr("All accounts quota refreshed from Google"), false);
        }
    });
}

void BackendController::refreshAccount(const QString &email)
{
    const QString trimmed = email.trimmed();
    if (trimmed.isEmpty() || m_isRefreshing) {
        return;
    }

    m_isRefreshing = true;
    setBusy(true);
    m_refreshDone = 0;
    m_refreshTotal = 1;
    m_refreshingEmail = trimmed;
    m_lastRefreshVersion = -1;
    emit refreshStateChanged();

    runLegacyRefreshPost(trimmed);
}

void BackendController::runLegacyRefreshPost(const QString &singleEmail)
{
    QByteArray payload;
    QString contentType;
    if (!singleEmail.isEmpty()) {
        QJsonObject reqObj;
        reqObj.insert(QStringLiteral("email"), singleEmail);
        payload = QJsonDocument(reqObj).toJson(QJsonDocument::Compact);
        contentType = QStringLiteral("application/json; charset=utf-8");
    }

    executePost(QStringLiteral("/api/refresh"), payload, contentType,
                tr("Refresh Quotas"), [this, singleEmail](const QByteArray &, int) {
        if (m_accountModel) m_accountModel->reload();
        emit accountsReloadRequested();

        const QString okCnt = m_lastRespHeaders.value(QStringLiteral("x-refresh-ok"));
        const QString totCnt = m_lastRespHeaders.value(QStringLiteral("x-refresh-total"));
        const QString blockedRaw = QUrl::fromPercentEncoding(
            m_lastRespHeaders.value(QStringLiteral("x-refresh-blocked")).toUtf8());
        const QString recoveredRaw = QUrl::fromPercentEncoding(
            m_lastRespHeaders.value(QStringLiteral("x-refresh-recovered")).toUtf8());

        if (!singleEmail.isEmpty()) {
            const QString disp = m_isMasked ? AccountModel::computeMaskedUsername(singleEmail) : singleEmail;
            if (!blockedRaw.isEmpty()) {
                finishRefreshCycle(tr("Refresh Account"),
                                   tr("Account %1 requires verification").arg(disp), true);
            } else {
                finishRefreshCycle(tr("Refresh Account"),
                                   tr("Refreshed quota for %1").arg(disp), false);
            }
            return;
        }

        if (!recoveredRaw.isEmpty() && blockedRaw.isEmpty()) {
            finishRefreshCycle(tr("Refresh Quotas"),
                               tr("Refreshed (%1/%2), unblocked: %3").arg(okCnt, totCnt, recoveredRaw), false);
        } else if (!blockedRaw.isEmpty() && !okCnt.isEmpty() && !totCnt.isEmpty()) {
            const int bCount = blockedRaw.split(QLatin1Char(','), Qt::SkipEmptyParts).size();
            finishRefreshCycle(tr("Refresh Quotas"),
                               tr("Refreshed (%1/%2); %3 still require Google verification: %4")
                                   .arg(okCnt, totCnt, QString::number(bCount), blockedRaw),
                               true);
        } else {
            finishRefreshCycle(tr("Refresh Quotas"),
                               tr("All accounts quota refreshed from Google"), false);
        }
    });
}

void BackendController::onRefreshPollTick()
{
    if (!m_isRefreshing) {
        m_refreshPollTimer->stop();
        return;
    }
    if (property(kRefreshPollInFlightProp).toBool()) {
        return;
    }
    setProperty(kRefreshPollInFlightProp, true);

    QPointer<BackendController> self(this);
    QNetworkRequest request = createRequest(QStringLiteral("/api/refresh/status"));
    QNetworkReply *reply = m_nam->get(request);
    connect(reply, &QNetworkReply::finished, this, [self, reply]() {
        const int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QByteArray body = reply->readAll();
        const auto netErr = reply->error();
        reply->deleteLater();
        if (!self) {
            return;
        }
        self->setProperty(kRefreshPollInFlightProp, false);
        if (netErr != QNetworkReply::NoError || statusCode < 200 || statusCode >= 300) {
            if (netErr == QNetworkReply::ConnectionRefusedError && self->m_isDaemonActive) {
                self->m_isDaemonActive = false;
                emit self->daemonActiveChanged();
            }
            return;
        }

        QJsonParseError parseErr;
        const QJsonDocument doc = QJsonDocument::fromJson(body, &parseErr);
        if (parseErr.error != QJsonParseError::NoError || !doc.isObject()) {
            return;
        }
        const QJsonObject obj = doc.object();
        const int done = obj.value(QStringLiteral("done")).toInt(self->m_refreshDone);
        const int total = obj.value(QStringLiteral("total")).toInt(self->m_refreshTotal);
        const int version = obj.value(QStringLiteral("version")).toInt(self->m_lastRefreshVersion);
        const qint64 poolTs = obj.value(QStringLiteral("last_pool_sync_ts")).toVariant().toLongLong();
        const bool running = obj.value(QStringLiteral("running")).toBool(false);

        const bool verChanged = (version != self->m_lastRefreshVersion);
        self->m_refreshDone = done;
        self->m_refreshTotal = total;
        self->m_lastRefreshVersion = version;
        if (poolTs > 0) {
            self->m_lastPoolSyncTs = poolTs;
        }
        emit self->refreshStateChanged();

        if (verChanged && self->m_accountModel) {
            self->m_accountModel->reload();
            emit self->accountsReloadRequested();
        }

        if (!running) {
            if (self->m_accountModel) self->m_accountModel->reload();
            emit self->accountsReloadRequested();

            const int okCnt = obj.value(QStringLiteral("success")).toInt(done);
            const bool globalReset = obj.value(QStringLiteral("global_reset_detected")).toBool(false);
            const QJsonArray blockedArr = obj.value(QStringLiteral("blocked")).toArray();
            const QJsonArray recArr = obj.value(QStringLiteral("recovered")).toArray();

            if (!blockedArr.isEmpty()) {
                QStringList blockedNames;
                for (const auto &v : blockedArr) blockedNames << v.toString();
                self->finishRefreshCycle(self->tr("Refresh Quotas"),
                                         self->tr("Refreshed (%1/%2); %3 still require Google verification: %4")
                                             .arg(QString::number(okCnt), QString::number(total),
                                                  QString::number(blockedArr.size()), blockedNames.join(QStringLiteral(", "))),
                                         true);
            } else if (globalReset) {
                self->finishRefreshCycle(self->tr("Refresh Quotas"),
                                         self->tr("Global reset detected! Refreshed %1/%2 accounts").arg(okCnt).arg(total), false);
            } else if (!recArr.isEmpty()) {
                QStringList recNames;
                for (const auto &v : recArr) recNames << v.toString();
                self->finishRefreshCycle(self->tr("Refresh Quotas"),
                                         self->tr("Refreshed (%1/%2), unblocked: %3")
                                             .arg(QString::number(okCnt), QString::number(total), recNames.join(QStringLiteral(", "))),
                                         false);
            } else {
                self->finishRefreshCycle(self->tr("Refresh Quotas"),
                                         self->tr("Refreshed %1/%2 accounts from Google").arg(okCnt).arg(total), false);
            }
        }
    });
}

void BackendController::onRefreshWatchdogTimeout()
{
    if (!m_isRefreshing) return;
    finishRefreshCycle(tr("Refresh Quotas"), tr("Refresh timed out after 90s"), true);
}

void BackendController::finishRefreshCycle(const QString &summaryTitle, const QString &summaryMsg, bool isError)
{
    if (m_refreshPollTimer) m_refreshPollTimer->stop();
    if (m_refreshWatchdogTimer) m_refreshWatchdogTimer->stop();
    const bool wasRefreshing = m_isRefreshing;
    m_isRefreshing = false;
    m_refreshingEmail.clear();
    if (wasRefreshing) {
        setBusy(false);
    }
    emit refreshStateChanged();
    emit notificationRequested(summaryTitle, summaryMsg, isError);
    emit operationCompleted(QStringLiteral("Refresh Quotas"), !isError, summaryMsg);
}

void BackendController::triggerPrewarm()
{
    // 关键映射: 实机服务端端点为 /api/warmup-all
    executePost(QStringLiteral("/api/warmup-all"), QByteArray(), QString(),
                tr("Fleet Prewarm"), [this](const QByteArray &, int) {
        emit notificationRequested(tr("Fleet Prewarm"),
                                  tr("Hourly staggered fleet prewarm pipeline triggered"), false);
    });
}

void BackendController::unblockAccount(const QString &email)
{
    QString trimmed = email.trimmed();
    if (trimmed.isEmpty()) return;

    // 契约: POST /api/unblock, 表单参数 email
    QByteArray body = "email=" + QUrl::toPercentEncoding(trimmed);
    executePost(QStringLiteral("/api/unblock"), body, QStringLiteral("application/x-www-form-urlencoded"),
                tr("Unblock Account"), [this, trimmed](const QByteArray &, int) {
        if (m_accountModel) m_accountModel->reload();
        emit accountsReloadRequested();
        const QString disp = m_isMasked ? AccountModel::computeMaskedUsername(trimmed) : trimmed;
        const QString st = m_lastRespHeaders.value(QStringLiteral("x-unblock-status"));
        if (st == QStringLiteral("unblocked")) {
            emit notificationRequested(tr("Unblock Wizard"),
                                      tr("%1 is already healthy and has been unlocked!").arg(disp), false);
        } else if (st == QStringLiteral("region_restricted")) {
            emit notificationRequested(tr("Unblock Wizard"),
                                      tr("%1 is region-restricted; please update country association.").arg(disp), true);
        } else if (st == QStringLiteral("tos_banned")) {
            emit notificationRequested(tr("Unblock Wizard"),
                                      tr("%1 returned TOS ban from Google and cannot be unlocked via verification.").arg(disp), true);
        } else {
            emit notificationRequested(tr("Unblock Wizard"),
                                      tr("Unblock opened for %1 (auto-watching for 10 min).").arg(disp), false);
        }
    });
}

void BackendController::checkUnblockStatus(const QString &email)
{
    const QString trimmed = email.trimmed();
    if (trimmed.isEmpty()) return;

    QJsonObject payload;
    payload.insert(QStringLiteral("email"), trimmed);
    payload.insert(QStringLiteral("force_token"), true);
    executePost(QStringLiteral("/api/unblock/check"),
                QJsonDocument(payload).toJson(QJsonDocument::Compact),
                QStringLiteral("application/json; charset=utf-8"),
                tr("Recheck Unblock"), [this, trimmed](const QByteArray &respBody, int) {
        const QString disp = m_isMasked ? AccountModel::computeMaskedUsername(trimmed) : trimmed;
        const QJsonObject obj = QJsonDocument::fromJson(respBody).object();
        const bool unblocked = obj.value(QStringLiteral("unblocked")).toBool();
        const QString st = obj.value(QStringLiteral("status")).toString();
        if (m_accountModel) m_accountModel->reload();
        emit accountsReloadRequested();

        if (unblocked || st == QStringLiteral("unblocked")) {
            emit notificationRequested(tr("Recheck Unblock"),
                                      tr("%1 verified and unlocked with live quotas!").arg(disp), false);
        } else if (st == QStringLiteral("region_restricted")) {
            emit notificationRequested(tr("Recheck Unblock"),
                                      tr("%1 is region-restricted; please update country association.").arg(disp), true);
        } else if (st == QStringLiteral("tos_banned")) {
            emit notificationRequested(tr("Recheck Unblock"),
                                      tr("%1 returned TOS ban from Google and cannot be unlocked via verification.").arg(disp), true);
        } else if (st == QStringLiteral("probe_error")) {
            emit notificationRequested(tr("Recheck Unblock"),
                                      tr("Probe failed for %1 (network/SSL error). Try copying the unblock URL.").arg(disp), true);
        } else {
            emit notificationRequested(tr("Recheck Unblock"),
                                      tr("Google still requires verification for %1 (complete auth_success_gemini).").arg(disp), true);
        }
    });
}

void BackendController::copyUnblockUrl(const QString &email)
{
    const QString trimmed = email.trimmed();
    if (trimmed.isEmpty()) return;

    QJsonObject payload;
    payload.insert(QStringLiteral("email"), trimmed);
    payload.insert(QStringLiteral("force_token"), false);
    executePost(QStringLiteral("/api/unblock/check"),
                QJsonDocument(payload).toJson(QJsonDocument::Compact),
                QStringLiteral("application/json; charset=utf-8"),
                tr("Copy Unblock URL"), [this, trimmed](const QByteArray &respBody, int) {
        const QString disp = m_isMasked ? AccountModel::computeMaskedUsername(trimmed) : trimmed;
        const QJsonObject obj = QJsonDocument::fromJson(respBody).object();
        if (obj.value(QStringLiteral("unblocked")).toBool()) {
            if (m_accountModel) m_accountModel->reload();
            emit accountsReloadRequested();
            emit notificationRequested(tr("Copy Unblock URL"),
                                      tr("%1 is already healthy and has been unlocked!").arg(disp), false);
            return;
        }
        const QString url = obj.value(QStringLiteral("smart_url")).toString().trimmed();
        if (!url.isEmpty()) {
            copyToClipboard(url);
            emit notificationRequested(tr("Copy Unblock URL"),
                                      tr("Fresh unblock link copied for %1").arg(disp), false);
        } else {
            emit notificationRequested(tr("Copy Unblock URL"),
                                      tr("No unblock URL available for %1").arg(disp), true);
        }
    });
}

void BackendController::openRegionChange(const QString &email, const QString &customUrl)
{
    const QString trimmed = email.trimmed();
    QString targetUrl = customUrl.trimmed();
    if (!targetUrl.startsWith(QStringLiteral("https://"))) {
        if (!trimmed.isEmpty()) {
            targetUrl = QStringLiteral("https://accounts.google.com/AccountChooser?Email=%1&continue=https%3A%2F%2Fpolicies.google.com%2Fcountry-association-form")
                            .arg(QString::fromUtf8(QUrl::toPercentEncoding(trimmed)));
        } else {
            targetUrl = QStringLiteral("https://policies.google.com/country-association-form");
        }
    }

    if (qEnvironmentVariable("QT_QPA_PLATFORM") != QStringLiteral("offscreen")) {
        // 方案 A 强隔离：优先通过后端在账号专属独立浏览器容器中拉起地区申请页，杜绝 Cookie 串号
        QJsonObject payload;
        payload.insert(QStringLiteral("email"), trimmed);
        payload.insert(QStringLiteral("url"), targetUrl);
        executePost(QStringLiteral("/api/region_unlock"),
                    QJsonDocument(payload).toJson(QJsonDocument::Compact),
                    QStringLiteral("application/json; charset=utf-8"),
                    tr("Region Unlock"),
                    [](const QByteArray &, int) {});
    }
    const QString disp = trimmed.isEmpty() ? QStringLiteral("account")
                                           : (m_isMasked ? AccountModel::computeMaskedUsername(trimmed) : trimmed);
    emit notificationRequested(
        tr("Region Unlock"),
        tr("Opened Google country association change form for %1").arg(disp),
        false);
}

void BackendController::setAccountTier(const QString &email, const QString &tierOverride)
{
    const QString trimmed = email.trimmed();
    if (trimmed.isEmpty()) return;

    QJsonObject payload;
    payload.insert(QStringLiteral("email"), trimmed);
    payload.insert(QStringLiteral("tier_override"), tierOverride.trimmed().toUpper());
    executePost(QStringLiteral("/api/set_tier"),
                QJsonDocument(payload).toJson(QJsonDocument::Compact),
                QStringLiteral("application/json; charset=utf-8"),
                tr("Update Tier"),
                [this](const QByteArray &, int) {
        if (m_accountModel) m_accountModel->reload();
        emit accountsReloadRequested();
    });
}

static QString normalizeThemeModePref(const QString &raw)
{
    const QString t = raw.trimmed().toLower();
    if (t == QStringLiteral("dark")) return QStringLiteral("dark");
    if (t == QStringLiteral("light")) return QStringLiteral("light");
    return QStringLiteral("system");
}

static QString normalizeLanguagePref(const QString &raw)
{
    const QString s = raw.trimmed();
    if (s == QStringLiteral("zh-CN") || s == QStringLiteral("en") || s == QStringLiteral("system")) {
        return s;
    }
    const QString low = s.toLower();
    if (low.startsWith(QStringLiteral("zh"))) return QStringLiteral("zh-CN");
    if (low.startsWith(QStringLiteral("en"))) return QStringLiteral("en");
    return QStringLiteral("system");
}

void BackendController::applySettingsObject(const QJsonObject &obj, bool emitSignals)
{
    m_settings = obj;
    if (m_settings.contains(QStringLiteral("account_mask"))) {
        const bool maskedVal = m_settings.value(QStringLiteral("account_mask")).toBool();
        if (emitSignals) {
            setMasked(maskedVal);
        } else {
            m_isMasked = maskedVal;
        }
    }
    if (m_settings.contains(QStringLiteral("theme_mode"))) {
        const QString th = normalizeThemeModePref(m_settings.value(QStringLiteral("theme_mode")).toString());
        if (emitSignals) {
            setThemeMode(th);
        } else {
            m_themeMode = th;
        }
    }
    if (m_settings.contains(QStringLiteral("language"))) {
        const QString lang = normalizeLanguagePref(m_settings.value(QStringLiteral("language")).toString());
        const bool langChanged = (m_language != lang);
        m_language = lang;
        if (emitSignals && langChanged) {
            emit languageChanged(m_language);
        }
    }
    if (m_settings.contains(QStringLiteral("rotation_mode")) || m_settings.contains(QStringLiteral("mode"))) {
        const QString rawRot = m_settings.contains(QStringLiteral("rotation_mode"))
            ? m_settings.value(QStringLiteral("rotation_mode")).toString()
            : m_settings.value(QStringLiteral("mode")).toString();
        const QString normRot = normalizeRotationMode(rawRot);
        if (m_rotationMode != normRot) {
            m_rotationMode = normRot;
            if (emitSignals) {
                emit rotationModeChanged();
            }
        }
    }
    if (emitSignals) {
        emit settingsChanged();
    }
    if (!m_updateInfo.isEmpty()) {
        QJsonObject patched = m_updateInfo;
        bool touched = false;
        if (m_settings.contains(QStringLiteral("update_notify_enabled"))) {
            const bool nv = m_settings.value(QStringLiteral("update_notify_enabled")).toBool(true);
            if (patched.value(QStringLiteral("update_notify_enabled")).toBool(true) != nv) {
                patched.insert(QStringLiteral("update_notify_enabled"), nv);
                touched = true;
            }
        }
        if (m_settings.contains(QStringLiteral("auto_update_enabled"))) {
            const bool av = m_settings.value(QStringLiteral("auto_update_enabled")).toBool(false);
            if (patched.value(QStringLiteral("auto_update_enabled")).toBool(false) != av) {
                patched.insert(QStringLiteral("auto_update_enabled"), av);
                touched = true;
            }
        }
        if (m_settings.contains(QStringLiteral("dismissed_update_version"))) {
            const QString dv = m_settings.value(QStringLiteral("dismissed_update_version")).toString();
            if (patched.value(QStringLiteral("dismissed_update_version")).toString() != dv) {
                patched.insert(QStringLiteral("dismissed_update_version"), dv);
                touched = true;
            }
        }
        if (touched) {
            setUpdateInfoInternal(patched);
        }
    }
}

void BackendController::saveSettings(const QJsonObject &settings)
{
    const QJsonObject prevSettings = m_settings;
    const QString prevRotMode = m_rotationMode;

    // Optimistically reflect rotation_mode / language / theme / mask locally before HTTP round-trip
    QJsonObject merged = m_settings;
    for (auto it = settings.begin(); it != settings.end(); ++it) {
        merged.insert(it.key(), it.value());
    }
    if (settings.contains(QStringLiteral("mode"))) {
        merged.insert(QStringLiteral("rotation_mode"),
                      normalizeRotationMode(settings.value(QStringLiteral("mode")).toString()));
    }
    applySettingsObject(merged, true);

    // 契约: POST /api/settings, JSON 载荷
    QByteArray body = QJsonDocument(settings).toJson(QJsonDocument::Compact);
    executePost(QStringLiteral("/api/settings"), body, QStringLiteral("application/json; charset=utf-8"),
                tr("Save Settings"), [this, merged](const QByteArray &respBody, int) {
        QJsonParseError parseErr;
        QJsonDocument doc = QJsonDocument::fromJson(respBody, &parseErr);
        if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
            QJsonObject respObj = doc.object();
            if (!respObj.contains(QStringLiteral("rotation_mode")) && merged.contains(QStringLiteral("rotation_mode"))) {
                respObj.insert(QStringLiteral("rotation_mode"), merged.value(QStringLiteral("rotation_mode")));
            }
            applySettingsObject(respObj, true);
            updateRotationMetaFromJson(respObj);
        } else {
            applySettingsObject(merged, true);
        }
        emit notificationRequested(tr("Settings Saved"),
                                  tr("Hub preferences updated successfully"), false);
    }, [this, prevSettings, prevRotMode](const QString &, int) {
        applySettingsObject(prevSettings, true);
        if (m_rotationMode != prevRotMode) {
            m_rotationMode = prevRotMode;
            emit rotationModeChanged();
        }
    });
}

void BackendController::persistPreferencePatch(const QJsonObject &patch)
{
    if (patch.isEmpty()) return;

    const QJsonObject prevSettings = m_settings;
    const QString prevRotMode = m_rotationMode;

    QJsonObject merged = m_settings;
    for (auto it = patch.begin(); it != patch.end(); ++it) {
        merged.insert(it.key(), it.value());
    }
    applySettingsObject(merged, true);

    QNetworkRequest request = createRequest(QStringLiteral("/api/settings"));
    request.setHeader(QNetworkRequest::ContentTypeHeader, QStringLiteral("application/json; charset=utf-8"));
    QNetworkReply *reply = m_nam->post(request, QJsonDocument(patch).toJson(QJsonDocument::Compact));
    connect(reply, &QNetworkReply::finished, this, [this, reply, prevSettings, prevRotMode]() {
        const int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QByteArray respBody = reply->readAll();
        if (reply->error() == QNetworkReply::NoError && statusCode >= 200 && statusCode < 300) {
            QJsonParseError parseErr;
            const QJsonDocument doc = QJsonDocument::fromJson(respBody, &parseErr);
            if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
                QJsonObject respObj = doc.object();
                if (!respObj.contains(QStringLiteral("rotation_mode")) && m_settings.contains(QStringLiteral("rotation_mode"))) {
                    respObj.insert(QStringLiteral("rotation_mode"), m_settings.value(QStringLiteral("rotation_mode")));
                }
                applySettingsObject(respObj, true);
                updateRotationMetaFromJson(respObj);
            }
        } else {
            applySettingsObject(prevSettings, true);
            if (m_rotationMode != prevRotMode) {
                m_rotationMode = prevRotMode;
                emit rotationModeChanged();
            }
            QString errStr = reply->errorString();
            if (reply->error() == QNetworkReply::ConnectionRefusedError) {
                if (m_isDaemonActive) {
                    m_isDaemonActive = false;
                    emit daemonActiveChanged();
                }
                errStr = tr("Cannot connect to hub daemon (127.0.0.1:18088). Is antigravity-hub.service running?");
            }
            emit notificationRequested(tr("%1 Failed").arg(tr("Save Settings")), errStr, true);
            emit operationCompleted(tr("Save Settings"), false, errStr);
        }
        reply->deleteLater();
    });
}

void BackendController::unlockManualOverride()
{
    // 契约: POST /api/unlock
    executePost(QStringLiteral("/api/unlock"), QByteArray(), QString(),
                tr("Unlock Override"), [this](const QByteArray &, int) {
        m_isManualLocked = false;
        m_manualLockRemaining = 0;
        m_countdownTimer->stop();
        emit manualLockedChanged();
        emit manualLockRemainingChanged();
        emit notificationRequested(tr("Manual Lock Cleared"),
                                  tr("Automatic watchdog rotation resumed"), false);
    });
}

void BackendController::copyToClipboard(const QString &text)
{
    if (QClipboard *clipboard = QGuiApplication::clipboard()) {
        clipboard->setText(text);
        emit notificationRequested(tr("Antigravity Hub"), tr("Copied to clipboard"), false);
    }
}

void BackendController::deleteAccounts(const QStringList &emails)
{
    if (emails.isEmpty()) return;

    QJsonObject reqObj;
    QJsonArray arr;
    for (const QString &email : emails) {
        const QString trimmed = email.trimmed();
        if (!trimmed.isEmpty()) {
            arr.append(trimmed);
        }
    }
    if (arr.isEmpty()) return;
    reqObj[QStringLiteral("emails")] = arr;

    const QByteArray body = QJsonDocument(reqObj).toJson(QJsonDocument::Compact);
    const int count = arr.size();

    executePost(QStringLiteral("/api/delete_accounts"), body,
                QStringLiteral("application/json; charset=utf-8"),
                tr("Delete Accounts"),
                [this, count](const QByteArray &, int) {
        emit accountsReloadRequested();
        emit notificationRequested(tr("Accounts Deleted"),
                                  tr("Successfully deleted %n account(s).", "", count),
                                  false);
        refreshQuota(true);
    });
}

void BackendController::ingestActiveAccount()
{
    executePost(QStringLiteral("/api/ingest_active"), QByteArray(),
                QStringLiteral("application/json; charset=utf-8"),
                tr("Ingest Active Account"),
                [this](const QByteArray &respBody, int) {
        QJsonParseError parseErr;
        const QJsonDocument doc = QJsonDocument::fromJson(respBody, &parseErr);
        if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
            const QJsonObject obj = doc.object();
            const bool ok = obj.value(QStringLiteral("status")).toString() == QLatin1String("ok");
            const QString email = obj.value(QStringLiteral("email")).toString();
            const QString msg = obj.value(QStringLiteral("message")).toString();

            if (ok) {
                emit accountsReloadRequested();
                emit notificationRequested(tr("Account Ingested"),
                                          email.isEmpty() ? tr("Active system credential ingested successfully.")
                                                          : tr("Ingested: %1").arg(email),
                                          false);
                refreshQuota(true);
            } else {
                emit notificationRequested(tr("Ingest Failed"),
                                          msg.isEmpty() ? tr("Could not ingest active system account.") : msg,
                                          true);
            }
        } else {
            emit accountsReloadRequested();
            emit notificationRequested(tr("Account Ingested"),
                                      tr("Active system credential ingested successfully."),
                                      false);
            refreshQuota(true);
        }
    });
}

void BackendController::startOAuthLogin()
{
    QJsonObject reqObj;
    reqObj[QStringLiteral("open_browser")] = true;
    reqObj[QStringLiteral("isolated")] = false;
    const QByteArray body = QJsonDocument(reqObj).toJson(QJsonDocument::Compact);

    executePost(QStringLiteral("/api/oauth/start"), body,
                QStringLiteral("application/json; charset=utf-8"),
                tr("OAuth Login"),
                [this](const QByteArray &respBody, int) {
        QJsonParseError parseErr;
        const QJsonDocument doc = QJsonDocument::fromJson(respBody, &parseErr);
        if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
            emit notificationRequested(tr("OAuth Login Started"),
                                      tr("Browser opened for Google account authorization."),
                                      false);
        } else {
            emit notificationRequested(tr("OAuth Login"),
                                      tr("Browser authorization flow initiated."),
                                      false);
        }
    });
}

void BackendController::importAccounts(const QString &json)
{
    const QString trimmed = json.trimmed();
    if (trimmed.isEmpty()) return;

    QJsonObject reqObj;
    reqObj[QStringLiteral("json_data")] = trimmed;
    const QByteArray body = QJsonDocument(reqObj).toJson(QJsonDocument::Compact);

    executePost(QStringLiteral("/api/import"), body,
                QStringLiteral("application/json; charset=utf-8"),
                tr("Import Accounts"),
                [this](const QByteArray &respBody, int) {
        QJsonParseError parseErr;
        const QJsonDocument doc = QJsonDocument::fromJson(respBody, &parseErr);
        if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
            const QJsonObject obj = doc.object();
            const bool ok = obj.value(QStringLiteral("status")).toString() == QLatin1String("ok");
            const int added = obj.value(QStringLiteral("added")).toInt();
            const int updated = obj.value(QStringLiteral("updated")).toInt();
            const QString msg = obj.value(QStringLiteral("message")).toString();

            if (ok) {
                emit accountsReloadRequested();
                emit notificationRequested(tr("Import Complete"),
                                          tr("Successfully added %1 and updated %2 account(s).").arg(added).arg(updated),
                                          false);
                refreshQuota(true);
            } else {
                emit notificationRequested(tr("Import Failed"),
                                          msg.isEmpty() ? tr("Failed to parse or import account credentials.") : msg,
                                          true);
            }
        } else {
            emit accountsReloadRequested();
            emit notificationRequested(tr("Import Complete"),
                                      tr("Accounts imported successfully."),
                                      false);
            refreshQuota(true);
        }
    });
}

void BackendController::exportSelectedAccounts(const QStringList &emails)
{
    if (emails.isEmpty()) return;

    QJsonObject reqObj;
    QJsonArray arr;
    for (const QString &email : emails) {
        const QString trimmed = email.trimmed();
        if (!trimmed.isEmpty()) {
            arr.append(trimmed);
        }
    }
    if (arr.isEmpty()) return;
    reqObj[QStringLiteral("emails")] = arr;

    const QByteArray body = QJsonDocument(reqObj).toJson(QJsonDocument::Compact);
    const int count = arr.size();

    executePost(QStringLiteral("/api/export_selected"), body,
                QStringLiteral("application/json; charset=utf-8"),
                tr("Export Accounts"),
                [this, count](const QByteArray &respBody, int) {
        const QString jsonStr = QString::fromUtf8(respBody);
        emit accountsExported(jsonStr);
        copyToClipboard(jsonStr);
        emit notificationRequested(tr("Export Complete"),
                                  tr("Exported %n account credential(s) to clipboard.", "", count),
                                  false);
    });
}

void BackendController::exportSelected(const QStringList &emails)
{
    exportSelectedAccounts(emails);
}

void BackendController::batchWarmup(const QStringList &emails)
{
    Q_UNUSED(emails);
    triggerPrewarm();
}

void BackendController::checkDaemonLiveness()
{
    if (!m_livenessProc) {
        m_livenessProc = new QProcess(this);
        connect(m_livenessProc, QOverload<int, QProcess::ExitStatus>::of(&QProcess::finished),
                this, [this](int exitCode, QProcess::ExitStatus) {
            QString stdoutStr = QString::fromUtf8(m_livenessProc->readAllStandardOutput()).trimmed();
            bool active = (exitCode == 0 && stdoutStr == QStringLiteral("active"));

            if (m_isDaemonActive != active) {
                m_isDaemonActive = active;
                emit daemonActiveChanged();
                if (!active) {
                    emit notificationRequested(tr("Daemon Inactive"),
                                              tr("Antigravity Hub service is not running."), true);
                }
            }
        });
    }

    if (m_livenessProc->state() == QProcess::NotRunning) {
        m_livenessProc->start(QStringLiteral("systemctl"),
                              QStringList() << QStringLiteral("--user")
                                            << QStringLiteral("is-active")
                                            << QStringLiteral("antigravity-hub.service"));
    }
}

void BackendController::restartDaemon()
{
    setBusy(true);
    QProcess *proc = new QProcess(this);
    QPointer<BackendController> self(this);
    connect(proc, &QProcess::errorOccurred,
            this, [self, proc](QProcess::ProcessError error) {
        if (error != QProcess::FailedToStart) {
            return;
        }
        if (self) {
            self->setBusy(false);
            const QString errStr = proc->errorString().trimmed();
            emit self->notificationRequested(self->tr("Revival Failed"),
                                             errStr.isEmpty() ? self->tr("Failed to start systemctl to restart service.") : errStr,
                                             true);
        }
        proc->deleteLater();
    });
    connect(proc, QOverload<int, QProcess::ExitStatus>::of(&QProcess::finished),
            this, [self, proc](int exitCode, QProcess::ExitStatus exitStatus) {
        if (self) {
            self->setBusy(false);
            if (exitStatus == QProcess::NormalExit && exitCode == 0) {
                self->m_isDaemonActive = true;
                emit self->daemonActiveChanged();
                emit self->notificationRequested(self->tr("Daemon Revived"),
                                                 self->tr("Antigravity Hub service successfully restarted."), false);
                self->fetchSettings();
                self->fetchRotationStatus();
            } else {
                QString stderrStr = QString::fromUtf8(proc->readAllStandardError()).trimmed();
                emit self->notificationRequested(self->tr("Revival Failed"),
                                                 stderrStr.isEmpty() ? self->tr("Failed to restart systemd service.") : stderrStr, true);
            }
        }
        proc->deleteLater();
    });

    proc->start(QStringLiteral("systemctl"),
                QStringList() << QStringLiteral("--user")
                              << QStringLiteral("restart")
                              << QStringLiteral("antigravity-hub.service"));
}

void BackendController::onLockDirectoryChanged(const QString &)
{
    if (QFile::exists(m_lockFilePath) && !m_lockWatcher->files().contains(m_lockFilePath)) {
        m_lockWatcher->addPath(m_lockFilePath);
    }
    checkManualLockState();
}

void BackendController::onLockFileChanged(const QString &)
{
    if (QFile::exists(m_lockFilePath) && !m_lockWatcher->files().contains(m_lockFilePath)) {
        m_lockWatcher->addPath(m_lockFilePath);
    }
    checkManualLockState();
}

void BackendController::onCountdownTimerTick()
{
    if (!m_isManualLocked) {
        m_countdownTimer->stop();
        return;
    }

    qint64 now = QDateTime::currentSecsSinceEpoch();
    int remaining = static_cast<int>(qMax(qint64(0), m_lockUntilTs - now));

    if (remaining != m_manualLockRemaining) {
        m_manualLockRemaining = remaining;
        emit manualLockRemainingChanged();
    }

    if (remaining <= 0) {
        m_isManualLocked = false;
        m_countdownTimer->stop();
        emit manualLockedChanged();
    }
}

void BackendController::onLivenessTimerTick()
{
    checkDaemonLiveness();
}

void BackendController::checkManualLockState()
{
    QFile file(m_lockFilePath);
    if (!file.exists()) {
        if (m_isManualLocked) {
            m_isManualLocked = false;
            m_manualLockRemaining = 0;
            m_countdownTimer->stop();
            emit manualLockedChanged();
            emit manualLockRemainingChanged();
        }
        return;
    }

    if (file.open(QIODevice::ReadOnly)) {
        QByteArray data = file.readAll();
        file.close();
        QJsonDocument doc = QJsonDocument::fromJson(data);
        if (doc.isObject()) {
            QJsonObject obj = doc.object();
            qint64 lockUntil = obj.value(QStringLiteral("locked_until")).toVariant().toLongLong();
            qint64 now = QDateTime::currentSecsSinceEpoch();

            if (lockUntil > now) {
                m_lockUntilTs = lockUntil;
                m_manualLockRemaining = static_cast<int>(lockUntil - now);

                QString lockedAccount = obj.value(QStringLiteral("manual_account")).toString();
                if (lockedAccount.isEmpty()) {
                    lockedAccount = obj.value(QStringLiteral("account")).toString();
                }

                // Only treat as manually locked if lockedAccount matches the current active account
                // (or if active account was not yet initialized). Never overwrite a known active account with a stale lock!
                if (m_activeEmail.isEmpty() && !lockedAccount.isEmpty()) {
                    m_activeEmail = lockedAccount;
                    emit activeEmailChanged();
                }

                const bool lockMatchesActive = (!m_activeEmail.isEmpty() && !lockedAccount.isEmpty() &&
                                                m_activeEmail.compare(lockedAccount, Qt::CaseInsensitive) == 0);

                if (lockMatchesActive) {
                    if (!m_isManualLocked) {
                        m_isManualLocked = true;
                        emit manualLockedChanged();
                    }
                    emit manualLockRemainingChanged();

                    if (!m_countdownTimer->isActive()) {
                        m_countdownTimer->start(1000);
                    }
                    return;
                }
            }
        }
    }

    if (m_isManualLocked) {
        m_isManualLocked = false;
        m_manualLockRemaining = 0;
        m_countdownTimer->stop();
        emit manualLockedChanged();
        emit manualLockRemainingChanged();
    }
}

void BackendController::loadInitialState()
{
    QString dataFile = m_hubDir + QStringLiteral("/data/accounts_hub.json");
    if (!QFile::exists(dataFile)) {
        dataFile = m_hubDir + QStringLiteral("/accounts_hub.json");
    }

    QFile file(dataFile);
    if (file.open(QIODevice::ReadOnly)) {
        QJsonDocument doc = QJsonDocument::fromJson(file.readAll());
        file.close();
        if (doc.isObject()) {
            QJsonObject root = doc.object();
            QString active = root.value(QStringLiteral("active_email")).toString();
            if (!active.isEmpty()) {
                m_activeEmail = active;
                emit activeEmailChanged();
            }
        }
    }

    // Synchronously hydrate persisted settings & rotation mode from disk before QML loads
    // (eliminates cold-start language/theme/mask flash and daemon-startup race conditions).
    QString settingsFile = m_hubDir + QStringLiteral("/data/hub_settings.json");
    if (!QFile::exists(settingsFile)) {
        settingsFile = m_hubDir + QStringLiteral("/hub_settings.json");
    }
    QJsonObject diskSettings;
    QFile sf(settingsFile);
    if (sf.open(QIODevice::ReadOnly)) {
        QJsonParseError err;
        const QJsonDocument sDoc = QJsonDocument::fromJson(sf.readAll(), &err);
        sf.close();
        if (err.error == QJsonParseError::NoError && sDoc.isObject()) {
            diskSettings = sDoc.object();
        }
    }

    QString rotFile = m_hubDir + QStringLiteral("/auto_rotation_config.json");
    if (!QFile::exists(rotFile)) {
        rotFile = m_hubDir + QStringLiteral("/data/auto_rotation_config.json");
    }
    QFile rf(rotFile);
    if (rf.open(QIODevice::ReadOnly)) {
        QJsonParseError err;
        const QJsonDocument rDoc = QJsonDocument::fromJson(rf.readAll(), &err);
        rf.close();
        if (err.error == QJsonParseError::NoError && rDoc.isObject()) {
            const QJsonObject rObj = rDoc.object();
            const QString modeVal = rObj.value(QStringLiteral("mode")).toString();
            if (!modeVal.isEmpty()) {
                diskSettings.insert(QStringLiteral("rotation_mode"), normalizeRotationMode(modeVal));
            }
            updateRotationMetaFromJson(rObj);
        }
    }

    if (!diskSettings.isEmpty()) {
        applySettingsObject(diskSettings, false);
    }
}

void BackendController::fetchSettings()
{
    executeGet(QStringLiteral("/api/settings"), tr("Fetch Settings"),
               [this](const QByteArray &body, int) {
        QJsonParseError parseErr;
        QJsonDocument doc = QJsonDocument::fromJson(body, &parseErr);
        if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
            applySettingsObject(doc.object(), true);
        }
    });
}

void BackendController::fetchRotationStatus()
{
    executeGet(QStringLiteral("/api/rotation-status"), tr("Fetch Rotation"),
               [this](const QByteArray &body, int) {
        QJsonParseError parseErr;
        QJsonDocument doc = QJsonDocument::fromJson(body, &parseErr);
        if (parseErr.error == QJsonParseError::NoError && doc.isObject()) {
            QJsonObject obj = doc.object();
            m_rotationMode = normalizeRotationMode(obj.value(QStringLiteral("mode")).toString(QStringLiteral("off")));
            emit rotationModeChanged();
            updateRotationMetaFromJson(obj);
        }
    });
}

void BackendController::setAccountModel(AccountModel *model)
{
    if (m_accountModel != model) {
        if (m_accountModel) {
            disconnect(m_accountModel, &AccountModel::lastPoolSyncTsChanged, this, nullptr);
        }
        m_accountModel = model;
        if (m_accountModel) {
            m_accountModel->setIsMasked(m_isMasked);
            m_lastPoolSyncTs = m_accountModel->lastPoolSyncTs();
            connect(m_accountModel, &AccountModel::lastPoolSyncTsChanged, this, [this]() {
                if (m_accountModel && m_accountModel->lastPoolSyncTs() > m_lastPoolSyncTs) {
                    m_lastPoolSyncTs = m_accountModel->lastPoolSyncTs();
                    emit refreshStateChanged();
                }
            });
            emit refreshStateChanged();
        }
        emit accountModelChanged();
    }
}

void BackendController::reorderAccounts(const QStringList &orderedEmails)
{
    if (orderedEmails.isEmpty()) return;

    // 步骤 1: 先构建表单载荷；若清洗后为空则直接返回，不发空 POST
    // 格式契约: order[]=<url_encoded_email_1>&order[]=<url_encoded_email_2>...
    QByteArray postData;
    for (int i = 0; i < orderedEmails.size(); ++i) {
        const QString em = orderedEmails[i].trimmed();
        if (em.isEmpty()) continue;
        if (!postData.isEmpty()) {
            postData.append('&');
        }
        postData.append("order[]=");
        postData.append(QUrl::toPercentEncoding(em));
    }
    if (postData.isEmpty()) return;

    const quint64 seq = property(kReorderSeqProp).toULongLong() + 1;
    setProperty(kReorderSeqProp, static_cast<qulonglong>(seq));

    // 步骤 2: 立即更新内存模型 (乐观响应，仅当最新请求失败时回滚)
    if (m_accountModel) {
        m_accountModel->reorderAccounts(orderedEmails);
    }
    emit accountsReordered(orderedEmails);

    // 步骤 3: 仅通过 POST /api/reorder 交由 Python 守护进程原子落盘 (单写者 SSOT)
    QPointer<BackendController> self(this);
    executePost(QStringLiteral("/api/reorder"), postData,
                QStringLiteral("application/x-www-form-urlencoded"),
                tr("Reorder Accounts"),
                [self, seq](const QByteArray &, int) {
        if (!self || seq != self->property(kReorderSeqProp).toULongLong()) return;
        emit self->notificationRequested(self->tr("Reorder Accounts"),
                                         self->tr("Account order persisted successfully"), false);
    }, [self, seq](const QString &, int) {
        if (!self || seq != self->property(kReorderSeqProp).toULongLong()) return;
        if (self->m_accountModel) {
            self->m_accountModel->reload();
        }
        emit self->accountsReloadRequested();
    });
}

bool BackendController::updateApplying() const
{
    const QJsonObject applyObj = m_updateInfo.value(QStringLiteral("apply")).toObject();
    const QString st = applyObj.value(QStringLiteral("state")).toString().trimmed().toLower();
    return st == QLatin1String("checking") ||
           st == QLatin1String("downloading") ||
           st == QLatin1String("verifying") ||
           st == QLatin1String("installing") ||
           st == QLatin1String("restarting");
}

bool BackendController::updateBannerVisible() const
{
    if (updateApplying()) {
        return true;
    }
    if (!m_updateInfo.value(QStringLiteral("update_available")).toBool(false)) {
        return false;
    }
    const bool notifyEnabled = m_updateInfo.contains(QStringLiteral("update_notify_enabled"))
        ? m_updateInfo.value(QStringLiteral("update_notify_enabled")).toBool(true)
        : (m_settings.contains(QStringLiteral("update_notify_enabled"))
            ? m_settings.value(QStringLiteral("update_notify_enabled")).toBool(true)
            : true);
    if (!notifyEnabled) {
        return false;
    }
    const QString latestVer = m_updateInfo.value(QStringLiteral("latest_version")).toString().trimmed();
    QString dismissedVer = m_updateInfo.value(QStringLiteral("dismissed_update_version")).toString().trimmed();
    if (dismissedVer.isEmpty() && m_settings.contains(QStringLiteral("dismissed_update_version"))) {
        dismissedVer = m_settings.value(QStringLiteral("dismissed_update_version")).toString().trimmed();
    }
    return !latestVer.isEmpty() && dismissedVer != latestVer;
}

void BackendController::setUpdateInfoInternal(const QJsonObject &obj)
{
    if (m_updateInfo != obj) {
        m_updateInfo = obj;
        emit updateInfoChanged();
    }
}

void BackendController::checkForUpdates(bool force)
{
    if (!force) {
        executeGet(QStringLiteral("/api/update/status"), QStringLiteral("Update Status"),
                   [this](const QByteArray &respBody, int) {
            QJsonParseError err;
            const QJsonDocument doc = QJsonDocument::fromJson(respBody, &err);
            if (err.error != QJsonParseError::NoError || !doc.isObject()) {
                return;
            }
            const QJsonObject obj = doc.object();
            setUpdateInfoInternal(obj);
            if (updateApplying() && m_updatePollTimer && !m_updatePollTimer->isActive()) {
                m_updateTargetVersion = obj.value(QStringLiteral("latest_version")).toString();
                startUpdateProgressPoll(m_updateTargetVersion);
            } else if (obj.value(QStringLiteral("checked_at")).toInteger(0) == 0 && !m_updateStartupRetryDone) {
                m_updateStartupRetryDone = true;
                QTimer::singleShot(3500, this, [this]() {
                    checkForUpdates(false);
                });
            }
        });
        return;
    }

    if (m_updateChecking) {
        return;
    }
    m_updateChecking = true;
    emit updateInfoChanged();

    QJsonObject reqObj;
    reqObj.insert(QStringLiteral("force"), true);
    QNetworkRequest request = createRequest(QStringLiteral("/api/update/check"));
    request.setHeader(QNetworkRequest::ContentTypeHeader, QStringLiteral("application/json; charset=utf-8"));
    QNetworkReply *reply = m_nam->post(request, QJsonDocument(reqObj).toJson(QJsonDocument::Compact));
    connect(reply, &QNetworkReply::finished, this, [this, reply]() {
        m_updateChecking = false;
        const int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QByteArray respBody = reply->readAll();
        if (reply->error() == QNetworkReply::NoError && statusCode >= 200 && statusCode < 300) {
            QJsonParseError err;
            const QJsonDocument doc = QJsonDocument::fromJson(respBody, &err);
            if (err.error == QJsonParseError::NoError && doc.isObject()) {
                const QJsonObject obj = doc.object();
                setUpdateInfoInternal(obj);
                if (obj.value(QStringLiteral("ok")).toBool(false)) {
                    if (obj.value(QStringLiteral("update_available")).toBool(false)) {
                        const QString latest = obj.value(QStringLiteral("latest_version")).toString();
                        emit notificationRequested(tr("Software Update"),
                                                   tr("New version v%1 available").arg(latest),
                                                   false);
                    } else {
                        emit notificationRequested(tr("Software Update"),
                                                   tr("Already on the latest version"),
                                                   false);
                    }
                } else {
                    const QString eMsg = obj.value(QStringLiteral("error")).toString();
                    emit notificationRequested(tr("Update Check Failed"),
                                               eMsg.isEmpty() ? tr("Unable to reach GitHub Releases") : eMsg,
                                               true);
                }
            }
        } else {
            emit notificationRequested(tr("Update Check Failed"), reply->errorString(), true);
        }
        emit updateInfoChanged();
        reply->deleteLater();
    });
}

void BackendController::applyUpdate()
{
    if (updateApplying()) {
        return;
    }
    const bool avail = m_updateInfo.value(QStringLiteral("update_available")).toBool(false);
    const bool canSelf = m_updateInfo.value(QStringLiteral("can_self_update")).toBool(false);
    const QString relUrl = m_updateInfo.value(QStringLiteral("release_url")).toString().trimmed();
    if (avail && !canSelf && !relUrl.isEmpty()) {
        openReleaseUrl(relUrl);
        return;
    }

    const QString targetVer = m_updateInfo.value(QStringLiteral("latest_version")).toString().trimmed();
    executePost(QStringLiteral("/api/update/apply"), QByteArrayLiteral("{}"),
                QStringLiteral("application/json; charset=utf-8"),
                tr("Apply Update"),
                [this, targetVer](const QByteArray &respBody, int) {
        QJsonParseError err;
        const QJsonDocument doc = QJsonDocument::fromJson(respBody, &err);
        if (err.error == QJsonParseError::NoError && doc.isObject()) {
            const QJsonObject obj = doc.object();
            if (obj.value(QStringLiteral("status")).isObject()) {
                setUpdateInfoInternal(obj.value(QStringLiteral("status")).toObject());
            }
        }
        startUpdateProgressPoll(targetVer);
    });
}

void BackendController::dismissUpdateBanner(const QString &version)
{
    const QString ver = version.trimmed();
    if (ver.isEmpty()) {
        return;
    }
    m_settings.insert(QStringLiteral("dismissed_update_version"), ver);
    if (!m_updateInfo.isEmpty()) {
        QJsonObject updated = m_updateInfo;
        updated.insert(QStringLiteral("dismissed_update_version"), ver);
        setUpdateInfoInternal(updated);
    }
    emit settingsChanged();

    QJsonObject reqObj;
    reqObj.insert(QStringLiteral("version"), ver);
    QNetworkRequest request = createRequest(QStringLiteral("/api/update/dismiss"));
    request.setHeader(QNetworkRequest::ContentTypeHeader, QStringLiteral("application/json; charset=utf-8"));
    QNetworkReply *reply = m_nam->post(request, QJsonDocument(reqObj).toJson(QJsonDocument::Compact));
    connect(reply, &QNetworkReply::finished, this, [reply]() {
        reply->deleteLater();
    });
}

void BackendController::openReleaseUrl(const QString &url)
{
    const QUrl parsed(url.trimmed());
    const QString scheme = parsed.scheme().toLower();
    const QString host = parsed.host().toLower();
    if (scheme == QLatin1String("https") &&
        (host == QLatin1String("github.com") || host.endsWith(QLatin1String(".github.com")))) {
        QDesktopServices::openUrl(parsed);
    }
}

void BackendController::startUpdateProgressPoll(const QString &targetVersion)
{
    m_updateTargetVersion = targetVersion.trimmed();
    if (m_restartPollTimer && m_restartPollTimer->isActive()) {
        m_restartPollTimer->stop();
    }
    if (m_updatePollTimer) {
        m_updatePollTimer->start();
    }
}

void BackendController::startRestartHealthPoll(const QString &targetVersion)
{
    m_updateTargetVersion = targetVersion.trimmed();
    m_restartPollStartMs = QDateTime::currentMSecsSinceEpoch();
    if (m_updatePollTimer && m_updatePollTimer->isActive()) {
        m_updatePollTimer->stop();
    }
    if (m_restartPollTimer && !m_restartPollTimer->isActive()) {
        m_restartPollTimer->start();
    }
}

void BackendController::onUpdatePollTick()
{
    if (property(kUpdatePollInFlightProp).toBool()) {
        return;
    }
    setProperty(kUpdatePollInFlightProp, true);

    QPointer<BackendController> self(this);
    QNetworkRequest request = createRequest(QStringLiteral("/api/update/status"));
    QNetworkReply *reply = m_nam->get(request);
    connect(reply, &QNetworkReply::finished, this, [self, reply]() {
        const int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QByteArray respBody = reply->readAll();
        const auto netErr = reply->error();
        reply->deleteLater();
        if (!self) {
            return;
        }
        self->setProperty(kUpdatePollInFlightProp, false);
        if (netErr != QNetworkReply::NoError || statusCode < 200 || statusCode >= 300) {
            self->startRestartHealthPoll(self->m_updateTargetVersion);
            return;
        }
        QJsonParseError err;
        const QJsonDocument doc = QJsonDocument::fromJson(respBody, &err);
        if (err.error == QJsonParseError::NoError && doc.isObject()) {
            const QJsonObject obj = doc.object();
            self->setUpdateInfoInternal(obj);
            const QJsonObject applyObj = obj.value(QStringLiteral("apply")).toObject();
            const QString st = applyObj.value(QStringLiteral("state")).toString().trimmed().toLower();
            if (st == QLatin1String("restarting")) {
                self->startRestartHealthPoll(self->m_updateTargetVersion);
            } else if (st == QLatin1String("error") || st == QLatin1String("idle")) {
                if (self->m_updatePollTimer) {
                    self->m_updatePollTimer->stop();
                }
                if (st == QLatin1String("error")) {
                    const QString eMsg = applyObj.value(QStringLiteral("error")).toString();
                    emit self->notificationRequested(self->tr("Update Failed"),
                                                     eMsg.isEmpty() ? self->tr("Failed to install update") : eMsg,
                                                     true);
                }
            }
        }
    });
}

void BackendController::onRestartPollTick()
{
    const qint64 elapsedMs = QDateTime::currentMSecsSinceEpoch() - m_restartPollStartMs;
    if (elapsedMs > 90000) {
        if (m_restartPollTimer) {
            m_restartPollTimer->stop();
        }
        checkForUpdates(false);
        return;
    }
    if (property(kRestartPollInFlightProp).toBool()) {
        return;
    }
    setProperty(kRestartPollInFlightProp, true);

    QPointer<BackendController> self(this);
    QNetworkRequest request = createRequest(QStringLiteral("/api/health"));
    QNetworkReply *reply = m_nam->get(request);
    connect(reply, &QNetworkReply::finished, this, [self, reply]() {
        const int statusCode = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QByteArray respBody = reply->readAll();
        const auto netErr = reply->error();
        reply->deleteLater();
        if (!self) {
            return;
        }
        self->setProperty(kRestartPollInFlightProp, false);
        if (netErr == QNetworkReply::NoError && statusCode >= 200 && statusCode < 300) {
            QJsonParseError err;
            const QJsonDocument doc = QJsonDocument::fromJson(respBody, &err);
            if (err.error == QJsonParseError::NoError && doc.isObject()) {
                const QJsonObject obj = doc.object();
                const QString runningVer = obj.value(QStringLiteral("version")).toString().trimmed();
                if (obj.value(QStringLiteral("ok")).toBool(false) &&
                    (self->m_updateTargetVersion.isEmpty() || runningVer == self->m_updateTargetVersion)) {
                    if (self->m_restartPollTimer) {
                        self->m_restartPollTimer->stop();
                    }
                    self->checkDaemonLiveness();
                    self->checkForUpdates(false);
                    const QString shownVer = runningVer.isEmpty() ? self->m_updateTargetVersion : runningVer;
                    emit self->notificationRequested(self->tr("Software Update"),
                                                     self->tr("Updated to v%1").arg(shownVer),
                                                     false);
                    if (qEnvironmentVariableIsSet("APPIMAGE")) {
                        const QString launcher = QDir::homePath() + QStringLiteral("/.local/bin/antigravity-hub");
                        if (QFileInfo::exists(launcher) && QFileInfo(launcher).isExecutable()) {
                            QProcess::startDetached(launcher, QStringList());
                            QCoreApplication::quit();
                        }
                    }
                }
            }
        }
    });
}
