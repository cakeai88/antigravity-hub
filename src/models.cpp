#include "models.h"

#include <QFile>
#include <QFileInfo>
#include <QDir>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QJsonValue>
#include <QStandardPaths>
#include <QDebug>
#include <QSet>
#include <QHash>
#include <QRegularExpression>
#include <QUrl>
#include <algorithm>
#include <tuple>

// ============================================================================
// 辅助函数: 敏感账号打码与时间格式化
// ============================================================================

QString AccountModel::maskPrefix(const QString &raw, int leadChars) {
    Q_UNUSED(leadChars);
    if (raw.isEmpty()) return QString();

    QString target = raw;
    const int atIdx = target.indexOf('@');
    if (atIdx != -1) {
        target = target.left(atIdx);
    }
    if (target.isEmpty()) {
        return QString();
    }
    return QStringLiteral("******");
}

QString AccountModel::computeMaskedName(const QString &rawName) {
    return maskPrefix(rawName, 1);
}

QString AccountModel::computeMaskedUsername(const QString &rawUname) {
    return maskPrefix(rawUname, 1);
}

qint64 AccountModel::parseIsoTimestamp(const QString &isoStr) {
    if (isoStr.isEmpty() || isoStr == QStringLiteral("--")) {
        return 0;
    }
    QString normalized = isoStr.trimmed();
    const int tPos = normalized.indexOf('T');
    const bool hasTz = normalized.endsWith('Z', Qt::CaseInsensitive) ||
                       (tPos != -1 && (normalized.indexOf('+', tPos) != -1 || normalized.indexOf('-', tPos) != -1));
    if (!hasTz && tPos != -1) {
        normalized.append('Z');
    }
    QDateTime dt = QDateTime::fromString(normalized, Qt::ISODate);
    if (!dt.isValid()) {
        dt = QDateTime::fromString(normalized, Qt::ISODateWithMs);
    }
    return dt.isValid() ? dt.toSecsSinceEpoch() : 0;
}

QString AccountModel::formatCountdown(qint64 targetEpoch, qint64 nowEpoch) {
    if (targetEpoch <= 0) return QStringLiteral("--");
    const qint64 diff = targetEpoch - nowEpoch;
    if (diff <= 0) {
        return QStringLiteral("0h 00m");
    }
    const qint64 days = diff / 86400;
    const qint64 hours = (diff % 86400) / 3600;
    const qint64 mins = (diff % 3600) / 60;

    if (days > 0) {
        return QStringLiteral("%1d %2h").arg(days).arg(hours, 2, 10, QLatin1Char('0'));
    }
    return QStringLiteral("%1h %2m").arg(hours).arg(mins, 2, 10, QLatin1Char('0'));
}

QString AccountModel::formatWallClock(qint64 epochSec) {
    if (epochSec <= 0) return QString();
    const QDateTime dt = QDateTime::fromSecsSinceEpoch(epochSec).toLocalTime();
    if (!dt.isValid()) return QString();
    if (dt.date() == QDate::currentDate()) {
        return dt.toString(QStringLiteral("HH:mm"));
    }
    return dt.toString(QStringLiteral("MM-dd HH:mm"));
}

QString AccountModel::formatSyncAge(qint64 refreshedTs, qint64 nowEpoch) {
    if (refreshedTs <= 0) return QObject::tr("Never synced");
    const qint64 diff = qMax<qint64>(0, nowEpoch - refreshedTs);
    if (diff < 60) return QObject::tr("Synced just now");
    if (diff < 3600) return QObject::tr("Synced %1m ago").arg(diff / 60);
    if (diff < 86400) return QObject::tr("Synced %1h ago").arg(diff / 3600);
    return QObject::tr("Synced %1d ago").arg(diff / 86400);
}

static constexpr qint64 kWeeklyOffsetFrom5hSec = 586800; // 7d - 5h = 163h = 6d 19h 0m 0s

static QString formatWeeklyCountdown(qint64 targetEpoch, qint64 nowEpoch, double quotaW) {
    if (targetEpoch > 0) {
        return AccountModel::formatCountdown(targetEpoch, nowEpoch);
    }
    if (quotaW >= 0.01) {
        return QStringLiteral("6d 23h");
    }
    return QStringLiteral("--");
}

static QString format5hCountdown(qint64 targetEpoch, qint64 nowEpoch, double quota5h) {
    if (targetEpoch > nowEpoch && targetEpoch <= nowEpoch + 18060) {
        return AccountModel::formatCountdown(targetEpoch, nowEpoch);
    }
    if (targetEpoch > 0 && targetEpoch > nowEpoch - 60 && targetEpoch <= nowEpoch) {
        return QStringLiteral("0h 00m");
    }
    if (targetEpoch <= 0 && quota5h >= 0.999) {
        return QStringLiteral("4h 59m");
    }
    return QStringLiteral("--");
}

// ============================================================================
// AccountModel 实现
// ============================================================================

AccountModel::AccountModel(QObject *parent)
    : QAbstractListModel(parent)
{
    QString baseDir = QString::fromLocal8Bit(qgetenv("ANTIGRAVITY_HUB_DIR"));
    if (baseDir.isEmpty()) {
        baseDir = QDir::homePath() + QStringLiteral("/.antigravity_hub");
    }

    m_baseDir = baseDir;
    m_hubDataDirPath = baseDir + QStringLiteral("/data");
    m_hubAccountsPath = m_hubDataDirPath + QStringLiteral("/accounts_hub.json");
    m_manualLockPath = baseDir + QStringLiteral("/manual_override_lock.json");
    m_fleetStatePath = m_hubDataDirPath + QStringLiteral("/fleet_sync_state.json");

    // 容灾检查: 若 data/accounts_hub.json 不存在但根目录下存在，优先兜底
    if (!QFile::exists(m_hubAccountsPath) && QFile::exists(baseDir + QStringLiteral("/accounts_hub.json"))) {
        m_hubAccountsPath = baseDir + QStringLiteral("/accounts_hub.json");
    }

    m_debounceTimer = new QTimer(this);
    m_debounceTimer->setSingleShot(true);
    connect(m_debounceTimer, &QTimer::timeout, this, &AccountModel::onDebounceTimeout);

    m_secondTimer = new QTimer(this);
    connect(m_secondTimer, &QTimer::timeout, this, &AccountModel::onSecondTick);
    m_secondTimer->start(1000);

    loadFleetState();
    loadFromDisk();
    loadManualLockState();
    initWatcher();
}

void AccountModel::initWatcher() {
    if (!m_watcher) {
        m_watcher = new QFileSystemWatcher(this);
        connect(m_watcher, &QFileSystemWatcher::fileChanged, this, &AccountModel::onFileSystemChanged);
        connect(m_watcher, &QFileSystemWatcher::directoryChanged, this, &AccountModel::onFileSystemChanged);
    }

    if (QFileInfo::exists(m_baseDir)) {
        m_watcher->addPath(m_baseDir);
    }
    if (QFileInfo::exists(m_hubDataDirPath)) {
        m_watcher->addPath(m_hubDataDirPath);
    }
    if (QFile::exists(m_hubAccountsPath)) {
        m_watcher->addPath(m_hubAccountsPath);
    }
    if (QFile::exists(m_manualLockPath)) {
        m_watcher->addPath(m_manualLockPath);
    }
    if (QFile::exists(m_fleetStatePath)) {
        m_watcher->addPath(m_fleetStatePath);
    }
}

void AccountModel::onFileSystemChanged(const QString &path) {
    Q_UNUSED(path);
    if (m_watcher) {
        if (QFile::exists(m_hubAccountsPath) && !m_watcher->files().contains(m_hubAccountsPath)) {
            m_watcher->addPath(m_hubAccountsPath);
        }
        if (QFile::exists(m_manualLockPath) && !m_watcher->files().contains(m_manualLockPath)) {
            m_watcher->addPath(m_manualLockPath);
        }
        if (QFile::exists(m_fleetStatePath) && !m_watcher->files().contains(m_fleetStatePath)) {
            m_watcher->addPath(m_fleetStatePath);
        }
        if (QFileInfo::exists(m_hubDataDirPath) && !m_watcher->directories().contains(m_hubDataDirPath)) {
            m_watcher->addPath(m_hubDataDirPath);
        }
        if (QFileInfo::exists(m_baseDir) && !m_watcher->directories().contains(m_baseDir)) {
            m_watcher->addPath(m_baseDir);
        }
    }
    m_debounceTimer->start(50);
}

void AccountModel::onDebounceTimeout() {
    loadFleetState();
    loadFromDisk();
    loadManualLockState();
    emit dataRefreshed();
}

void AccountModel::reload() {
    loadFleetState();
    loadFromDisk();
    loadManualLockState();
    emit dataRefreshed();
}

void AccountModel::loadFleetState() {
    QString newSelf;
    QHash<QString, QStringList> newMap;
    QFile f(m_fleetStatePath);
    if (f.open(QIODevice::ReadOnly | QIODevice::Text)) {
        QJsonParseError err;
        const QJsonDocument doc = QJsonDocument::fromJson(f.readAll(), &err);
        f.close();
        if (err.error == QJsonParseError::NoError && doc.isObject()) {
            const QJsonObject obj = doc.object();
            const bool enabled = obj.contains(QStringLiteral("enabled"))
                                     ? obj.value(QStringLiteral("enabled")).toBool(true)
                                     : true;
            if (enabled) {
                newSelf = obj.value(QStringLiteral("self_node")).toString().trimmed();
                const QJsonObject emObj = obj.value(QStringLiteral("email_nodes")).toObject();
                for (auto it = emObj.constBegin(); it != emObj.constEnd(); ++it) {
                    QStringList nodes;
                    const QJsonArray arr = it.value().toArray();
                    for (const auto &v : arr) {
                        const QString b = v.toString().trimmed();
                        if (!b.isEmpty() && !nodes.contains(b)) {
                            nodes.append(b);
                        }
                    }
                    if (!nodes.isEmpty()) {
                        newMap.insert(it.key().trimmed().toLower(), nodes);
                    }
                }
            }
        }
    }

    const bool selfChanged = (m_selfFleetNode != newSelf);
    const bool mapChanged = (m_fleetEmailNodes != newMap);
    m_selfFleetNode = newSelf;
    m_fleetEmailNodes = newMap;

    if (mapChanged && !m_accounts.isEmpty()) {
        for (int i = 0; i < m_accounts.size(); ++i) {
            const QString emKey = m_accounts[i].email.trimmed().toLower();
            const QStringList nextNodes = m_fleetEmailNodes.value(emKey);
            if (m_accounts[i].fleetNodes != nextNodes) {
                m_accounts[i].fleetNodes = nextNodes;
                const QModelIndex idx = index(i);
                emit dataChanged(idx, idx, {FleetNodesRole});
            }
        }
    }
    if (selfChanged || mapChanged) {
        emit fleetStateChanged();
    }
}

void AccountModel::loadFromDisk() {
    if (!QFile::exists(m_hubAccountsPath)) {
        if (QFile::exists(m_hubDataDirPath + QStringLiteral("/accounts_hub.json"))) {
            m_hubAccountsPath = m_hubDataDirPath + QStringLiteral("/accounts_hub.json");
        } else if (QFile::exists(m_baseDir + QStringLiteral("/accounts_hub.json"))) {
            m_hubAccountsPath = m_baseDir + QStringLiteral("/accounts_hub.json");
        }
    }

    QFile file(m_hubAccountsPath);
    if (!file.open(QIODevice::ReadOnly | QIODevice::Text)) {
        return;
    }

    const QByteArray rawBytes = file.readAll();
    file.close();

    QJsonParseError parseErr;
    const QJsonDocument doc = QJsonDocument::fromJson(rawBytes, &parseErr);
    if (parseErr.error != QJsonParseError::NoError || !doc.isObject()) {
        return;
    }

    const QJsonObject root = doc.object();
    QString activeEmail = root.value(QStringLiteral("active_email")).toString();
    const qint64 nowMs = QDateTime::currentMSecsSinceEpoch();
    if (!m_optimisticActiveEmail.isEmpty()) {
        if (activeEmail.compare(m_optimisticActiveEmail, Qt::CaseInsensitive) == 0 || nowMs >= m_optimisticUntilMs) {
            m_optimisticActiveEmail.clear();
            m_optimisticUntilMs = 0;
        } else {
            // 磁盘写入尚未到达前防止旧的 watcher 事件触发 UI 回弹闪回
            activeEmail = m_optimisticActiveEmail;
        }
    }
    const QJsonObject accountsObj = root.value(QStringLiteral("accounts")).toObject();

    const qint64 nowEpoch = QDateTime::currentSecsSinceEpoch();
    qint64 maxPoolTs = root.value(QStringLiteral("last_pool_sync_ts")).toVariant().toLongLong();
    QList<AccountItem> newItems;
    newItems.reserve(accountsObj.size());

    for (auto it = accountsObj.constBegin(); it != accountsObj.constEnd(); ++it) {
        const QJsonObject a = it.value().toObject();
        AccountItem item;

        item.email = a.value(QStringLiteral("email")).toString(it.key());
        item.id = a.value(QStringLiteral("id")).toString();
        item.lastRefreshedTs = a.value(QStringLiteral("last_refreshed_ts")).toVariant().toLongLong();
        if (item.lastRefreshedTs > maxPoolTs) {
            maxPoolTs = item.lastRefreshedTs;
        }
        item.lastQuotaSource = a.value(QStringLiteral("last_quota_source")).toString();
        item.quotaOptimistic = a.value(QStringLiteral("quota_optimistic")).toBool(false);
        item.weeklyEstimated = a.value(QStringLiteral("weekly_estimated")).toBool(false);
        item.aicodeScopeMissing = a.value(QStringLiteral("aicode_scope_missing")).toBool(false);
        item.isBlocked = a.value(QStringLiteral("validation_blocked")).toBool(false);
        item.validationUrl = a.value(QStringLiteral("validation_url")).toString();
        item.regionRestricted = a.value(QStringLiteral("region_restricted")).toBool(false);
        item.regionCode = a.value(QStringLiteral("region_code")).toString().trimmed().toUpper();
        if (item.regionRestricted && item.regionCode.isEmpty()) {
            item.regionCode = QStringLiteral("CN");
        }
        item.regionChangeUrl = a.value(QStringLiteral("region_change_url")).toString().trimmed();
        if (item.regionRestricted && item.regionChangeUrl.isEmpty()) {
            item.regionChangeUrl = QStringLiteral("https://accounts.google.com/AccountChooser?Email=%1&continue=https%3A%2F%2Fpolicies.google.com%2Fcountry-association-form")
                                       .arg(QString::fromUtf8(QUrl::toPercentEncoding(item.email)));
        }

        const QString overrideTier = a.value(QStringLiteral("tier_override")).toString().trimmed().toUpper();
        const QString tierRaw = a.value(QStringLiteral("tier")).toString().trimmed().toUpper();
        const QString explicitVer = a.value(QStringLiteral("claude_version")).toString().trimmed();
        const QJsonObject geminiObj = a.value(QStringLiteral("gemini")).toObject();
        const QJsonObject claudeObj = a.value(QStringLiteral("claude")).toObject();

        bool hasReal55 = false;
        bool sawDisabledClaude = false;
        const QJsonArray cModels = a.value(QStringLiteral("claude_models")).toArray();
        int enabledClaudeCount = 0;
        if (!cModels.isEmpty()) {
            for (const auto &mv : cModels) {
                const QString ms = mv.toString();
                if (ms.contains(QStringLiteral("disabled"), Qt::CaseInsensitive)) {
                    sawDisabledClaude = true;
                    continue;
                }
                enabledClaudeCount++;
                if (ms.contains(QStringLiteral("5-5")) || ms.contains(QStringLiteral("5.5")) ||
                    ms.contains(QStringLiteral("neon"), Qt::CaseInsensitive)) {
                    hasReal55 = true;
                    break;
                }
            }
        } else if (explicitVer == QStringLiteral("5.5")) {
            hasReal55 = true;
        }
        const bool isClaudeDisabled = a.value(QStringLiteral("claude_disabled")).toBool(false) ||
                                      (sawDisabledClaude && enabledClaudeCount == 0) ||
                                      (explicitVer == QStringLiteral("hdy"));
        if (isClaudeDisabled) {
            hasReal55 = false;
        }

        // 权威物理判定 has5h：以官方接口是否返回 5h 桶为唯一真源
        bool has5h = false;
        if (a.contains(QStringLiteral("has_5h")) && a.value(QStringLiteral("has_5h")).isBool()) {
            has5h = a.value(QStringLiteral("has_5h")).toBool();
        } else if (tierRaw == QStringLiteral("PRO") || tierRaw == QStringLiteral("PAID_PRO") ||
                   tierRaw == QStringLiteral("STUDENT_PRO") || tierRaw == QStringLiteral("FREE_PRO")) {
            has5h = true;
        } else if (tierRaw == QStringLiteral("FREE")) {
            has5h = false;
        } else {
            const QJsonValue g5Val = geminiObj.value(QStringLiteral("quota_5h"));
            const QJsonValue c5Val = claudeObj.value(QStringLiteral("quota_5h"));
            has5h = (!g5Val.isUndefined() && !g5Val.isNull()) || (!c5Val.isUndefined() && !c5Val.isNull());
        }

        const bool hasValidG4Field = (a.contains(QStringLiteral("gemini4")) && a.value(QStringLiteral("gemini4")).isObject()) ||
                                     (a.contains(QStringLiteral("gemini_4")) && a.value(QStringLiteral("gemini_4")).isObject());
        const bool explicitNo55 = isClaudeDisabled || (!hasReal55 && (explicitVer == QStringLiteral("4.6") || enabledClaudeCount > 0));
        bool hasNeon = false;
        if (explicitNo55) {
            hasNeon = false;
        } else if (a.contains(QStringLiteral("has_neon")) && a.value(QStringLiteral("has_neon")).isBool()) {
            hasNeon = a.value(QStringLiteral("has_neon")).toBool();
        } else if (has5h) {
            hasNeon = hasReal55 || (explicitVer != QStringLiteral("4.6") && hasValidG4Field);
        }

        const QString paidTierId = a.value(QStringLiteral("paid_tier_id")).toString().trimmed().toLower();
        const QString paidTierName = a.value(QStringLiteral("paid_tier_name")).toString().trimmed().toLower();
        const bool isUltra = a.value(QStringLiteral("is_ultra")).toBool(false) ||
                             paidTierId == QStringLiteral("g1-ultra-tier") ||
                             paidTierId.contains(QStringLiteral("ultra")) ||
                             paidTierName.contains(QStringLiteral("ultra"));

        if (isUltra && !isClaudeDisabled) {
            has5h = true;
            if (!explicitNo55) {
                hasNeon = true;
            }
        }

        // v5.0.0 极简权威分层（PRO / FREE + isUltra）:
        // 1. PRO  (含 20x ULTRA): 具备有效 Claude 能力且未被标记为 FREE
        // 2. FREE: 无 Claude 能力 (claude_disabled / hdy_only / 无 Claude 模型) 或显式标记为 FREE
        QString normOverride = overrideTier;
        if (normOverride == QStringLiteral("PAID_PRO") || normOverride == QStringLiteral("STUDENT_PRO")) {
            normOverride = QStringLiteral("PRO");
        } else if (normOverride == QStringLiteral("FREE_PRO")) {
            normOverride.clear();
        }

        QString normTierRaw = tierRaw;
        if (normTierRaw == QStringLiteral("PAID_PRO") || normTierRaw == QStringLiteral("STUDENT_PRO")) {
            normTierRaw = QStringLiteral("PRO");
        } else if (normTierRaw == QStringLiteral("FREE_PRO")) {
            normTierRaw = isClaudeDisabled ? QStringLiteral("FREE") : QStringLiteral("PRO");
        }

        bool isPro = false;
        if (isClaudeDisabled) {
            isPro = false;
            hasNeon = false;
        } else if (normOverride == QStringLiteral("PRO")) {
            isPro = true;
            has5h = true;
            hasNeon = !explicitNo55 && (hasNeon || hasReal55 || (explicitVer != QStringLiteral("4.6")));
        } else if (normOverride == QStringLiteral("FREE")) {
            isPro = false;
            hasNeon = false;
        } else if (isUltra) {
            isPro = true;
            has5h = true;
        } else if (normTierRaw == QStringLiteral("PRO")) {
            isPro = true;
            if (!a.contains(QStringLiteral("has_5h"))) {
                has5h = true;
            }
            hasNeon = hasNeon || (explicitVer != QStringLiteral("4.6"));
        } else if (normTierRaw == QStringLiteral("FREE")) {
            isPro = false;
            hasNeon = false;
        } else if (has5h && (hasNeon || enabledClaudeCount > 0 || !claudeObj.isEmpty())) {
            isPro = true;
        }

        item.isUltra = isPro && isUltra;
        if (isPro) {
            item.tier = QStringLiteral("PRO");
            item.tierDisplay = item.isUltra ? QStringLiteral("20x ULTRA") : QStringLiteral("PRO");
            item.tierRank = item.isUltra ? 0 : 1;
            item.pro = true;
            item.has5h = has5h;
            item.hasNeon = hasNeon;
            item.hasClaude55 = hasNeon;
        } else {
            item.tier = QStringLiteral("FREE");
            item.tierDisplay = QStringLiteral("FREE");
            item.tierRank = 2;
            item.pro = false;
            item.has5h = has5h;
            item.hasNeon = false;
            item.hasClaude55 = false;
        }
        item.claudeDisabled = isClaudeDisabled || !isPro;

        // 账号名与脱敏名 (剥离 @ 后缀保留纯净用户名作为账号列标识)
        item.username = item.email.contains('@') ? item.email.section('@', 0, 0) : item.email;
        item.maskedUsername = computeMaskedUsername(item.username);
        item.maskedDisplayName = item.maskedUsername;

        QString rawName = a.value(QStringLiteral("name")).toString();
        if (rawName.isEmpty()) {
            rawName = item.username;
        }
        item.name = rawName;
        item.shortName = item.username;
        item.maskedName = computeMaskedName(item.shortName);

        // Gemini 4 专享解析 (凡具备满血 hasNeon 权限的付费/学生/满血免费 PRO 均支持 Gemini 4；普通免费与 FREE 无权限)
        if (item.hasNeon) {
            QJsonObject g4Obj = a.value(QStringLiteral("gemini4")).toObject();
            if (g4Obj.isEmpty()) {
                g4Obj = a.value(QStringLiteral("gemini_4")).toObject();
            }
            if (!g4Obj.isEmpty() && g4Obj.contains(QStringLiteral("quota_weekly"))) {
                item.gemini4Quota = g4Obj.value(QStringLiteral("quota_weekly")).toDouble();
                const QString g4ResetIso = g4Obj.value(QStringLiteral("reset_time_weekly")).toString();
                item.gemini4ResetTs = parseIsoTimestamp(g4ResetIso);
                item.gemini4Reset = formatCountdown(item.gemini4ResetTs, nowEpoch);
                item.gemini4Valid = true;
            } else {
                const QJsonObject gObj = a.value(QStringLiteral("gemini")).toObject();
                item.gemini4Quota = gObj.value(QStringLiteral("quota_weekly")).toDouble(1.0);
                const QString gResetIso = gObj.value(QStringLiteral("reset_time_weekly")).toString();
                item.gemini4ResetTs = parseIsoTimestamp(gResetIso);
                item.gemini4Reset = formatCountdown(item.gemini4ResetTs, nowEpoch);
                item.gemini4Valid = true;
            }
        } else {
            item.gemini4Quota = 0.0;
            item.gemini4Reset = QStringLiteral("--");
            item.gemini4Valid = false;
        }

        // Gemini 配额解析 (带过期自动归满与周耗尽短路；FREE 账号无 5H)
        item.gemini38QuotaW = geminiObj.value(QStringLiteral("quota_weekly")).toDouble(1.0);
        const QString gResetWIso = geminiObj.value(QStringLiteral("reset_time_weekly")).toString();
        item.gemini38ResetWTs = parseIsoTimestamp(gResetWIso);
        if (item.gemini38QuotaW < 0.01 && item.gemini38ResetWTs > 0 && item.gemini38ResetWTs <= nowEpoch - 60) {
            item.gemini38QuotaW = 1.0;
            item.gemini38ResetWTs = 0;
            item.quotaOptimistic = true;
        }
        item.gemini38ResetW = formatCountdown(item.gemini38ResetWTs, nowEpoch);

        if (!item.has5h) {
            // 免费账号只有周限制，无 5H 限制
            item.gemini38Quota5h = 0.0;
            item.gemini38Reset5hTs = 0;
            item.gemini38Reset5h = QStringLiteral("--");
        } else {
            if (item.gemini38QuotaW < 0.01) {
                item.gemini38Quota5h = 0.0; // 周耗尽短路 (< 1% 即 0% 用尽)
                item.gemini38Reset5hTs = 0;
                item.gemini38Reset5h = QStringLiteral("Capped");
            } else {
                item.gemini38Quota5h = geminiObj.value(QStringLiteral("quota_5h")).toDouble(1.0);
                const QString gReset5hIso = geminiObj.value(QStringLiteral("reset_time_5h")).toString();
                item.gemini38Reset5hTs = parseIsoTimestamp(gReset5hIso);
                if (item.gemini38Quota5h < 0.01 && item.gemini38Reset5hTs > 0 && item.gemini38Reset5hTs <= nowEpoch - 60) {
                    item.gemini38Quota5h = 1.0;
                    item.gemini38Reset5hTs = 0;
                    item.quotaOptimistic = true;
                }
                item.gemini38Reset5h = format5hCountdown(item.gemini38Reset5hTs, nowEpoch, item.gemini38Quota5h);
                // 物理铁律：一旦 5H 已被激活开始倒数且无存储周锚点，周窗口必同步自同秒起算 (r5 + 6d 19h)
                if (item.gemini38ResetWTs <= 0 && item.gemini38Reset5hTs > nowEpoch && item.gemini38Reset5hTs <= nowEpoch + 18060) {
                    item.gemini38ResetWTs = item.gemini38Reset5hTs + kWeeklyOffsetFrom5hSec;
                }
            }
        }
        item.gemini38ResetW = formatWeeklyCountdown(item.gemini38ResetWTs, nowEpoch, item.gemini38QuotaW);
        if (item.gemini4Valid && item.gemini4ResetTs <= 0 && item.gemini38ResetWTs > nowEpoch) {
            item.gemini4ResetTs = item.gemini38ResetWTs;
            item.gemini4Reset = formatCountdown(item.gemini4ResetTs, nowEpoch);
        }

        // Claude 配额解析 (带过期自动归满与周耗尽短路；FREE/无 Claude 权限账号归零)
        if (item.claudeDisabled) {
            item.claudeQuotaW = 0.0;
            item.claudeResetWTs = 0;
            item.claudeResetW = QStringLiteral("--");
            item.claudeQuota5h = 0.0;
            item.claudeReset5hTs = 0;
            item.claudeReset5h = QStringLiteral("--");
        } else {
            item.claudeQuotaW = claudeObj.value(QStringLiteral("quota_weekly")).toDouble(1.0);
            const QString cResetWIso = claudeObj.value(QStringLiteral("reset_time_weekly")).toString();
            item.claudeResetWTs = parseIsoTimestamp(cResetWIso);
            if (item.claudeQuotaW < 0.01 && item.claudeResetWTs > 0 && item.claudeResetWTs <= nowEpoch - 60) {
                item.claudeQuotaW = 1.0;
                item.claudeResetWTs = 0;
                item.quotaOptimistic = true;
            }
            item.claudeResetW = formatCountdown(item.claudeResetWTs, nowEpoch);

            if (!item.has5h) {
                item.claudeQuota5h = 0.0;
                item.claudeReset5hTs = 0;
                item.claudeReset5h = QStringLiteral("--");
            } else {
                if (item.claudeQuotaW < 0.01) {
                    item.claudeQuota5h = 0.0; // 周耗尽短路 (< 1% 即 0% 用尽)
                    item.claudeReset5hTs = 0;
                    item.claudeReset5h = QStringLiteral("Capped");
                } else {
                    item.claudeQuota5h = claudeObj.value(QStringLiteral("quota_5h")).toDouble(1.0);
                    const QString cReset5hIso = claudeObj.value(QStringLiteral("reset_time_5h")).toString();
                    item.claudeReset5hTs = parseIsoTimestamp(cReset5hIso);
                    if (item.claudeQuota5h < 0.01 && item.claudeReset5hTs > 0 && item.claudeReset5hTs <= nowEpoch - 60) {
                        item.claudeQuota5h = 1.0;
                        item.claudeReset5hTs = 0;
                        item.quotaOptimistic = true;
                    }
                    item.claudeReset5h = format5hCountdown(item.claudeReset5hTs, nowEpoch, item.claudeQuota5h);
                    if (item.claudeResetWTs <= 0 && item.claudeReset5hTs > nowEpoch && item.claudeReset5hTs <= nowEpoch + 18060) {
                        item.claudeResetWTs = item.claudeReset5hTs + kWeeklyOffsetFrom5hSec;
                    }
                }
            }
            item.claudeResetW = formatWeeklyCountdown(item.claudeResetWTs, nowEpoch, item.claudeQuotaW);
        }

        // 活跃状态与状态胶囊
        item.isActive = (!activeEmail.isEmpty() && item.email.compare(activeEmail, Qt::CaseInsensitive) == 0);
        if (item.isActive) {
            item.status = QStringLiteral("ACTIVE");
        } else if (item.gemini38QuotaW < 0.01) {
            item.status = QStringLiteral("EXHAUSTED");
        } else if (item.isBlocked) {
            item.status = QStringLiteral("BLOCKED");
        } else {
            item.status = QStringLiteral("STANDBY");
        }

        newItems.append(item);
    }

    // ========================================================================
    // ★ v2.50.0: 解决 Qt QJsonObject 字典序强制排序问题，恢复权威自定义/物理排序
    // ========================================================================
    QStringList preferredOrder;

    // 策略 1: 优先读取 JSON 根对象中的 accounts_order / account_order 数组
    QJsonArray orderArr = root.value(QStringLiteral("accounts_order")).toArray();
    if (orderArr.isEmpty()) {
        orderArr = root.value(QStringLiteral("account_order")).toArray();
    }
    for (const auto &v : orderArr) {
        const QString em = v.toString().trimmed();
        if (!em.isEmpty()) {
            preferredOrder.append(em.toLower());
        }
    }

    // 策略 2: 兜底策略 — 若 accounts_order 不存在，从 rawBytes 扫描 accounts 下键的物理书写顺序
    if (preferredOrder.isEmpty()) {
        const int accountsPos = rawBytes.indexOf("\"accounts\"");
        if (accountsPos != -1) {
            const QString text = QString::fromUtf8(rawBytes.mid(accountsPos));
            static const QRegularExpression rxKey(QStringLiteral("\"([^\"]+)\"\\s*:\\s*\\{"));
            auto itMatch = rxKey.globalMatch(text);
            while (itMatch.hasNext()) {
                const QString candidate = itMatch.next().captured(1).trimmed();
                if (accountsObj.contains(candidate)) {
                    const QString lower = candidate.toLower();
                    if (!preferredOrder.contains(lower)) {
                        preferredOrder.append(lower);
                        if (preferredOrder.size() == accountsObj.size()) {
                            break;
                        }
                    }
                }
            }
        }
    }

    // 按 preferredOrder 对 newItems 进行保序重建
    if (!preferredOrder.isEmpty()) {
        QHash<QString, AccountItem> itemMap;
        for (const auto &item : newItems) {
            itemMap.insert(item.email.trimmed().toLower(), item);
        }

        QList<AccountItem> orderedItems;
        orderedItems.reserve(newItems.size());
        QSet<QString> placed;

        for (const QString &em : preferredOrder) {
            if (itemMap.contains(em) && !placed.contains(em)) {
                orderedItems.append(itemMap.value(em));
                placed.insert(em);
            }
        }

        // 兜底追加未出现在 preferredOrder 中的账号（确保绝对零丢号）
        for (const auto &item : newItems) {
            const QString em = item.email.trimmed().toLower();
            if (!placed.contains(em)) {
                orderedItems.append(item);
                placed.insert(em);
            }
        }

        newItems = std::move(orderedItems);
    }

    // 严格全脱敏打码: 统一显示为 6 位星号 ******，绝不泄露任何前缀/后缀/域名字符
    // 同时注入局域网多机防撞号宿主机角标 (仅多机在线时非空)
    for (auto &itItem : newItems) {
        itItem.maskedDisplayName = itItem.username.isEmpty() ? QString() : QStringLiteral("******");
        QStringList nodes = m_fleetEmailNodes.value(itItem.email.trimmed().toLower());
        if (!m_optimisticActiveEmail.isEmpty() && !m_selfFleetNode.isEmpty()) {
            const bool isOptTarget = (itItem.email.compare(m_optimisticActiveEmail, Qt::CaseInsensitive) == 0);
            if (isOptTarget && !nodes.contains(m_selfFleetNode)) {
                nodes.append(m_selfFleetNode);
            } else if (!isOptTarget) {
                nodes.removeAll(m_selfFleetNode);
            }
        }
        itItem.fleetNodes = nodes;
    }

    const bool activeChanged = (m_activeEmail.compare(activeEmail, Qt::CaseInsensitive) != 0);
    const bool syncTsChanged = (m_lastPoolSyncTs != maxPoolTs);
    bool sameShape = (newItems.size() == m_accounts.size() && !m_accounts.isEmpty());
    if (sameShape) {
        for (int i = 0; i < newItems.size(); ++i) {
            if (newItems[i].email.compare(m_accounts[i].email, Qt::CaseInsensitive) != 0) {
                sameShape = false;
                break;
            }
        }
    }

    if (sameShape) {
        // 就地增量更新：彻底避免 beginResetModel 销毁重建 QML delegate 引发的滚动跳动与视觉闪烁
        m_accounts = std::move(newItems);
        m_activeEmail = activeEmail;
        m_lastPoolSyncTs = maxPoolTs;
        emit dataChanged(index(0), index(m_accounts.size() - 1));
    } else {
        beginResetModel();
        m_accounts = std::move(newItems);
        m_activeEmail = activeEmail;
        m_lastPoolSyncTs = maxPoolTs;
        endResetModel();
    }

    if (activeChanged || !sameShape) {
        emit activeEmailChanged(m_activeEmail);
    }
    if (syncTsChanged) {
        emit lastPoolSyncTsChanged();
    }
    if (!sameShape) {
        emit countChanged();
    }
}

void AccountModel::applyOptimisticActiveEmail(const QString &email) {
    const QString trimmed = email.trimmed();
    if (trimmed.isEmpty()) return;

    m_optimisticActiveEmail = trimmed;
    m_optimisticUntilMs = QDateTime::currentMSecsSinceEpoch() + 5000;

    const bool activeChanged = (m_activeEmail.compare(trimmed, Qt::CaseInsensitive) != 0);
    m_activeEmail = trimmed;

    for (int i = 0; i < m_accounts.size(); ++i) {
        auto &acc = m_accounts[i];
        const bool nextActive = (acc.email.compare(trimmed, Qt::CaseInsensitive) == 0);
        const QString nextStatus = nextActive
            ? QStringLiteral("ACTIVE")
            : (acc.gemini38QuotaW < 0.01
                ? QStringLiteral("EXHAUSTED")
                : (acc.isBlocked ? QStringLiteral("BLOCKED") : QStringLiteral("STANDBY")));

        QStringList nextNodes = acc.fleetNodes;
        if (!m_selfFleetNode.isEmpty()) {
            if (nextActive && !nextNodes.contains(m_selfFleetNode)) {
                nextNodes.append(m_selfFleetNode);
            } else if (!nextActive) {
                nextNodes.removeAll(m_selfFleetNode);
            }
        }

        const bool rowDirty = (acc.isActive != nextActive) || (acc.status != nextStatus) || (acc.fleetNodes != nextNodes);
        if (rowDirty) {
            acc.isActive = nextActive;
            acc.status = nextStatus;
            acc.fleetNodes = nextNodes;
            const QModelIndex idx = index(i);
            emit dataChanged(idx, idx, {IsActiveRole, StatusRole, FleetNodesRole});
        }
    }

    if (activeChanged) {
        emit activeEmailChanged(m_activeEmail);
    }
}

void AccountModel::rollbackOptimisticActiveEmail(const QString &prevEmail) {
    m_optimisticActiveEmail.clear();
    m_optimisticUntilMs = 0;

    const QString trimmed = prevEmail.trimmed();
    m_activeEmail = trimmed;
    for (int i = 0; i < m_accounts.size(); ++i) {
        auto &acc = m_accounts[i];
        const bool nextActive = (!trimmed.isEmpty() && acc.email.compare(trimmed, Qt::CaseInsensitive) == 0);
        const QString nextStatus = nextActive
            ? QStringLiteral("ACTIVE")
            : (acc.gemini38QuotaW < 0.01
                ? QStringLiteral("EXHAUSTED")
                : (acc.isBlocked ? QStringLiteral("BLOCKED") : QStringLiteral("STANDBY")));
        if (acc.isActive != nextActive || acc.status != nextStatus) {
            acc.isActive = nextActive;
            acc.status = nextStatus;
            const QModelIndex idx = index(i);
            emit dataChanged(idx, idx, {IsActiveRole, StatusRole});
        }
    }
    emit activeEmailChanged(m_activeEmail);
    reload();
}

void AccountModel::loadManualLockState() {
    QFile file(m_manualLockPath);
    if (!file.exists() || !file.open(QIODevice::ReadOnly | QIODevice::Text)) {
        for (auto &acc : m_accounts) {
            acc.manualLockRemaining = 0;
            acc.manualLockUntilTs = 0;
        }
        return;
    }

    const QByteArray data = file.readAll();
    file.close();

    const QJsonDocument doc = QJsonDocument::fromJson(data);
    if (!doc.isObject()) return;

    const QJsonObject obj = doc.object();
    QString lockedAccount = obj.value(QStringLiteral("manual_account")).toString();
    if (lockedAccount.isEmpty()) {
        lockedAccount = obj.value(QStringLiteral("account")).toString();
    }
    const qint64 lockedUntil = obj.value(QStringLiteral("locked_until")).toVariant().toLongLong();
    const qint64 nowEpoch = QDateTime::currentSecsSinceEpoch();

    for (int i = 0; i < m_accounts.size(); ++i) {
        if (!lockedAccount.isEmpty() &&
            m_accounts[i].email.compare(lockedAccount, Qt::CaseInsensitive) == 0 &&
            lockedUntil > nowEpoch) {
            m_accounts[i].manualLockUntilTs = lockedUntil;
            m_accounts[i].manualLockRemaining = static_cast<int>(lockedUntil - nowEpoch);
        } else {
            m_accounts[i].manualLockUntilTs = 0;
            m_accounts[i].manualLockRemaining = 0;
        }
    }
    if (!m_accounts.isEmpty()) {
        emit dataChanged(index(0), index(m_accounts.size() - 1), {
            ManualLockRemainingRole, ManualLockRemainingStrRole
        });
    }
}

void AccountModel::onSecondTick() {
    const qint64 nowEpoch = QDateTime::currentSecsSinceEpoch();
    bool anyChanged = false;

    for (int i = 0; i < m_accounts.size(); ++i) {
        auto &acc = m_accounts[i];

        if (acc.manualLockUntilTs > 0) {
            const int rem = static_cast<int>(std::max<qint64>(0, acc.manualLockUntilTs - nowEpoch));
            if (rem != acc.manualLockRemaining) {
                acc.manualLockRemaining = rem;
                anyChanged = true;
            }
        }

        const QString g4R = acc.gemini4Valid ? formatCountdown(acc.gemini4ResetTs, nowEpoch) : QStringLiteral("--");
        if (g4R != acc.gemini4Reset) { acc.gemini4Reset = g4R; anyChanged = true; }

        if (acc.has5h) {
            if (acc.gemini38QuotaW >= 0.01 && acc.gemini38Quota5h < 0.01 &&
                acc.gemini38Reset5hTs > 0 && acc.gemini38Reset5hTs <= nowEpoch - 60) {
                acc.gemini38Quota5h = 1.0;
                acc.gemini38Reset5hTs = 0;
                acc.quotaOptimistic = true;
                anyChanged = true;
            }
            const QString g38R5 = (acc.gemini38QuotaW < 0.01)
                ? QStringLiteral("Capped")
                : format5hCountdown(acc.gemini38Reset5hTs, nowEpoch, acc.gemini38Quota5h);
            if (g38R5 != acc.gemini38Reset5h) { acc.gemini38Reset5h = g38R5; anyChanged = true; }
        }

        if (acc.gemini38QuotaW < 0.01 && acc.gemini38ResetWTs > 0 && acc.gemini38ResetWTs <= nowEpoch - 60) {
            acc.gemini38QuotaW = 1.0;
            acc.gemini38ResetWTs = 0;
            acc.quotaOptimistic = true;
            anyChanged = true;
        }
        const QString g38RW = formatWeeklyCountdown(acc.gemini38ResetWTs, nowEpoch, acc.gemini38QuotaW);
        if (g38RW != acc.gemini38ResetW) { acc.gemini38ResetW = g38RW; anyChanged = true; }

        if (!acc.claudeDisabled && acc.has5h) {
            if (acc.claudeQuotaW >= 0.01 && acc.claudeQuota5h < 0.01 &&
                acc.claudeReset5hTs > 0 && acc.claudeReset5hTs <= nowEpoch - 60) {
                acc.claudeQuota5h = 1.0;
                acc.claudeReset5hTs = 0;
                acc.quotaOptimistic = true;
                anyChanged = true;
            }
            const QString cR5 = (acc.claudeQuotaW < 0.01)
                ? QStringLiteral("Capped")
                : format5hCountdown(acc.claudeReset5hTs, nowEpoch, acc.claudeQuota5h);
            if (cR5 != acc.claudeReset5h) { acc.claudeReset5h = cR5; anyChanged = true; }
        }

        if (!acc.claudeDisabled) {
            if (acc.claudeQuotaW < 0.01 && acc.claudeResetWTs > 0 && acc.claudeResetWTs <= nowEpoch - 60) {
                acc.claudeQuotaW = 1.0;
                acc.claudeResetWTs = 0;
                acc.quotaOptimistic = true;
                anyChanged = true;
            }
            const QString cRW = formatWeeklyCountdown(acc.claudeResetWTs, nowEpoch, acc.claudeQuotaW);
            if (cRW != acc.claudeResetW) { acc.claudeResetW = cRW; anyChanged = true; }
        }
    }

    const bool syncAgeTick = (nowEpoch % 15 == 0);
    if ((anyChanged || syncAgeTick) && !m_accounts.isEmpty()) {
        emit dataChanged(index(0), index(m_accounts.size() - 1), {
            ManualLockRemainingRole, ManualLockRemainingStrRole,
            Gemini4ResetRole, Gemini38Quota5hRole, Gemini38Reset5hRole, Gemini38Reset5hSoonRole,
            Gemini38QuotaWRole, Gemini38ResetWRole, Gemini38ResetWSoonRole,
            ClaudeQuota5hRole, ClaudeReset5hRole, ClaudeReset5hSoonRole,
            ClaudeQuotaWRole, ClaudeResetWRole, ClaudeResetWSoonRole,
            QuotaOptimisticRole, QuotaStaleRole, LastSyncAgeStrRole
        });
    }
}

void AccountModel::setIsMasked(bool masked) {
    if (m_isMasked != masked) {
        m_isMasked = masked;
        emit isMaskedChanged(m_isMasked);
        if (!m_accounts.isEmpty()) {
            emit dataChanged(index(0), index(m_accounts.size() - 1), {
                MaskedNameRole, NameRole, UsernameRole, DisplayUsernameRole, MaskedDisplayNameRole, DisplayNameRole
            });
        }
    }
}

int AccountModel::rowCount(const QModelIndex &parent) const {
    if (parent.isValid()) return 0;
    return m_accounts.size();
}

int AccountModel::proCount() const {
    int n = 0;
    for (const auto &a : m_accounts) {
        if (a.tier == QStringLiteral("PRO")) ++n;
    }
    return n;
}

int AccountModel::ultraCount() const {
    int n = 0;
    for (const auto &a : m_accounts) {
        if (a.tier == QStringLiteral("PRO") && a.isUltra) ++n;
    }
    return n;
}

int AccountModel::freeCount() const {
    int n = 0;
    for (const auto &a : m_accounts) {
        if (a.tier == QStringLiteral("FREE")) ++n;
    }
    return n;
}

int AccountModel::geminiReadyCount() const {
    int n = 0;
    for (const auto &a : m_accounts) {
        if (!a.isBlocked && !a.regionRestricted && a.gemini38QuotaW >= 0.01 &&
            (!a.has5h || a.gemini38Quota5h > 0.0001)) {
            ++n;
        }
    }
    return n;
}

int AccountModel::claudeReadyCount() const {
    int n = 0;
    for (const auto &a : m_accounts) {
        if (!a.isBlocked && !a.regionRestricted && !a.claudeDisabled &&
            a.tier == QStringLiteral("PRO") && a.claudeQuotaW >= 0.01 &&
            (!a.has5h || a.claudeQuota5h > 0.0001)) {
            ++n;
        }
    }
    return n;
}

QString AccountModel::activeTier() const {
    for (const auto &a : m_accounts) {
        if (a.isActive) return a.tier;
    }
    return QString();
}

QString AccountModel::activeTierDisplay() const {
    for (const auto &a : m_accounts) {
        if (a.isActive) return a.tierDisplay;
    }
    return QString();
}

bool AccountModel::activeHasNeon() const {
    for (const auto &a : m_accounts) {
        if (a.isActive) return a.hasNeon;
    }
    return false;
}

bool AccountModel::activeIsUltra() const {
    for (const auto &a : m_accounts) {
        if (a.isActive) return a.isUltra;
    }
    return false;
}

QVariant AccountModel::data(const QModelIndex &index, int role) const {
    if (!index.isValid() || index.row() < 0 || index.row() >= m_accounts.size()) {
        return QVariant();
    }

    const auto &item = m_accounts.at(index.row());

    switch (role) {
    case IndexRole:
        return index.row() + 1; // 1-based 表格序号
    case EmailRole:
        return item.email;
    case UsernameRole:
        return item.username;
    case DisplayUsernameRole:
        return m_isMasked ? item.maskedDisplayName : item.username;
    case MaskedDisplayNameRole:
        return item.maskedDisplayName;
    case DisplayNameRole:
        return m_isMasked ? item.maskedDisplayName : item.username;
    case NameRole:
        return m_isMasked ? item.maskedDisplayName : item.name;
    case ShortNameRole:
        return item.shortName;
    case MaskedNameRole:
        return item.maskedName;
    case IsActiveRole:
        return item.isActive;
    case StatusRole:
        return item.status;
    case ManualLockRemainingRole:
        return item.manualLockRemaining;
    case ManualLockRemainingStrRole: {
        if (item.manualLockRemaining <= 0) return QString();
        const int mins = item.manualLockRemaining / 60;
        const int secs = item.manualLockRemaining % 60;
        return mins > 0 ? QStringLiteral("%1m").arg(mins)
                        : QStringLiteral("%1s").arg(secs);
    }
    case Gemini4QuotaRole:
        return item.gemini4Quota;
    case Gemini4ResetRole:
        return item.gemini4Reset;
    case Gemini4ValidRole:
        return item.gemini4Valid;
    case Gemini38Quota5hRole:
        return item.gemini38Quota5h;
    case Gemini38Reset5hRole:
        return item.gemini38Reset5h;
    case Gemini38Reset5hTsRole:
        return item.gemini38Reset5hTs;
    case Gemini38Reset5hSoonRole: {
        if (!item.has5h || item.gemini38QuotaW < 0.01 || item.gemini38Reset5hTs <= 0) return false;
        const qint64 rem = item.gemini38Reset5hTs - QDateTime::currentSecsSinceEpoch();
        return rem > 0 && rem < 600;
    }
    case Gemini38Reset5hWallClockRole:
        return formatWallClock(item.gemini38Reset5hTs);
    case Gemini38QuotaWRole:
        return item.gemini38QuotaW;
    case Gemini38ResetWRole:
        return item.gemini38ResetW;
    case Gemini38ResetWTsRole:
        return item.gemini38ResetWTs;
    case Gemini38ResetWSoonRole: {
        if (item.gemini38QuotaW < 0.01 || item.gemini38ResetWTs <= 0) return false;
        const qint64 rem = item.gemini38ResetWTs - QDateTime::currentSecsSinceEpoch();
        return rem > 0 && rem < 600;
    }
    case Gemini38ResetWWallClockRole:
        return formatWallClock(item.gemini38ResetWTs);
    case ClaudeQuota5hRole:
        return item.claudeQuota5h;
    case ClaudeReset5hRole:
        return item.claudeReset5h;
    case ClaudeReset5hTsRole:
        return item.claudeReset5hTs;
    case ClaudeReset5hSoonRole: {
        if (item.claudeDisabled || !item.has5h || item.claudeQuotaW < 0.01 || item.claudeReset5hTs <= 0) return false;
        const qint64 rem = item.claudeReset5hTs - QDateTime::currentSecsSinceEpoch();
        return rem > 0 && rem < 600;
    }
    case ClaudeReset5hWallClockRole:
        return formatWallClock(item.claudeReset5hTs);
    case ClaudeQuotaWRole:
        return item.claudeQuotaW;
    case ClaudeResetWRole:
        return item.claudeResetW;
    case ClaudeResetWTsRole:
        return item.claudeResetWTs;
    case ClaudeResetWSoonRole: {
        if (item.claudeDisabled || item.claudeQuotaW < 0.01 || item.claudeResetWTs <= 0) return false;
        const qint64 rem = item.claudeResetWTs - QDateTime::currentSecsSinceEpoch();
        return rem > 0 && rem < 600;
    }
    case ClaudeResetWWallClockRole:
        return formatWallClock(item.claudeResetWTs);
    case HasClaude55Role:
        return item.hasClaude55;
    case IsBlockedRole:
        return item.isBlocked;
    case ValidationUrlRole:
        return item.validationUrl;
    case RegionRestrictedRole:
        return item.regionRestricted;
    case RegionCodeRole:
        return item.regionCode;
    case RegionChangeUrlRole:
        return item.regionChangeUrl;
    case TierRole:
        return item.tier;
    case TierDisplayRole:
        return item.tierDisplay;
    case TierRankRole:
        return item.tierRank;
    case Has5hRole:
        return item.has5h;
    case HasNeonRole:
        return item.hasNeon;
    case IsUltraRole:
        return item.isUltra;
    case ClaudeDisabledRole:
        return item.claudeDisabled;
    case LastRefreshedTsRole:
        return item.lastRefreshedTs;
    case LastQuotaSourceRole:
        return item.lastQuotaSource;
    case QuotaStaleRole: {
        const qint64 nowEp = QDateTime::currentSecsSinceEpoch();
        return item.lastRefreshedTs <= 0 || (nowEp - item.lastRefreshedTs) >= 9000;
    }
    case QuotaOptimisticRole:
        return item.quotaOptimistic;
    case WeeklyEstimatedRole:
        return item.weeklyEstimated;
    case AicodeScopeMissingRole:
        return item.aicodeScopeMissing;
    case LastSyncAgeStrRole:
        return formatSyncAge(item.lastRefreshedTs, QDateTime::currentSecsSinceEpoch());
    case FleetNodesRole:
        return item.fleetNodes;
    case IdRole:
        return item.id;
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> AccountModel::roleNames() const {
    QHash<int, QByteArray> roles;
    roles[IndexRole] = "accountIndex";
    roles[EmailRole] = "email";
    roles[UsernameRole] = "username";
    roles[DisplayUsernameRole] = "displayUsername";
    roles[MaskedDisplayNameRole] = "maskedDisplayName";
    roles[DisplayNameRole] = "displayName";
    roles[NameRole] = "name";
    roles[ShortNameRole] = "shortName";
    roles[MaskedNameRole] = "maskedName";
    roles[IsActiveRole] = "isActive";
    roles[StatusRole] = "status";
    roles[ManualLockRemainingRole] = "manualLockRemaining";
    roles[ManualLockRemainingStrRole] = "manualLockRemainingStr";
    roles[Gemini4QuotaRole] = "gemini4Quota";
    roles[Gemini4ResetRole] = "gemini4Reset";
    roles[Gemini4ValidRole] = "gemini4Valid";
    roles[Gemini38Quota5hRole] = "gemini38Quota5h";
    roles[Gemini38Reset5hRole] = "gemini38Reset5h";
    roles[Gemini38Reset5hTsRole] = "gemini38Reset5hTs";
    roles[Gemini38Reset5hSoonRole] = "gemini38Reset5hSoon";
    roles[Gemini38Reset5hWallClockRole] = "gemini38Reset5hWallClock";
    roles[Gemini38QuotaWRole] = "gemini38QuotaW";
    roles[Gemini38ResetWRole] = "gemini38ResetW";
    roles[Gemini38ResetWTsRole] = "gemini38ResetWTs";
    roles[Gemini38ResetWSoonRole] = "gemini38ResetWSoon";
    roles[Gemini38ResetWWallClockRole] = "gemini38ResetWWallClock";
    roles[ClaudeQuota5hRole] = "claudeQuota5h";
    roles[ClaudeReset5hRole] = "claudeReset5h";
    roles[ClaudeReset5hTsRole] = "claudeReset5hTs";
    roles[ClaudeReset5hSoonRole] = "claudeReset5hSoon";
    roles[ClaudeReset5hWallClockRole] = "claudeReset5hWallClock";
    roles[ClaudeQuotaWRole] = "claudeQuotaW";
    roles[ClaudeResetWRole] = "claudeResetW";
    roles[ClaudeResetWTsRole] = "claudeResetWTs";
    roles[ClaudeResetWSoonRole] = "claudeResetWSoon";
    roles[ClaudeResetWWallClockRole] = "claudeResetWWallClock";
    roles[HasClaude55Role] = "hasClaude55";
    roles[IsBlockedRole] = "isBlocked";
    roles[ValidationUrlRole] = "validationUrl";
    roles[RegionRestrictedRole] = "regionRestricted";
    roles[RegionCodeRole] = "regionCode";
    roles[RegionChangeUrlRole] = "regionChangeUrl";
    roles[TierRole] = "tier";
    roles[TierDisplayRole] = "tierDisplay";
    roles[TierRankRole] = "tierRank";
    roles[Has5hRole] = "has5h";
    roles[HasNeonRole] = "hasNeon";
    roles[IsUltraRole] = "isUltra";
    roles[ClaudeDisabledRole] = "claudeDisabled";
    roles[LastRefreshedTsRole] = "lastRefreshedTs";
    roles[LastQuotaSourceRole] = "lastQuotaSource";
    roles[QuotaStaleRole] = "quotaStale";
    roles[QuotaOptimisticRole] = "quotaOptimistic";
    roles[WeeklyEstimatedRole] = "weeklyEstimated";
    roles[AicodeScopeMissingRole] = "aicodeScopeMissing";
    roles[LastSyncAgeStrRole] = "lastSyncAgeStr";
    roles[FleetNodesRole] = "fleetNodes";
    roles[IdRole] = "id";
    return roles;
}

QVariantMap AccountModel::getAccount(int row) const {
    QVariantMap map;
    if (row < 0 || row >= m_accounts.size()) return map;

    const auto &item = m_accounts.at(row);
    map[QStringLiteral("index")] = row + 1;
    map[QStringLiteral("accountIndex")] = row + 1;
    map[QStringLiteral("email")] = item.email;
    map[QStringLiteral("username")] = item.username;
    map[QStringLiteral("displayUsername")] = m_isMasked ? item.maskedDisplayName : item.username;
    map[QStringLiteral("maskedDisplayName")] = item.maskedDisplayName;
    map[QStringLiteral("displayName")] = m_isMasked ? item.maskedDisplayName : item.username;
    map[QStringLiteral("name")] = m_isMasked ? item.maskedDisplayName : item.name;
    map[QStringLiteral("shortName")] = item.shortName;
    map[QStringLiteral("maskedName")] = item.maskedName;
    map[QStringLiteral("isActive")] = item.isActive;
    map[QStringLiteral("status")] = item.status;
    map[QStringLiteral("manualLockRemaining")] = item.manualLockRemaining;
    map[QStringLiteral("gemini4Quota")] = item.gemini4Quota;
    map[QStringLiteral("gemini4Reset")] = item.gemini4Reset;
    map[QStringLiteral("gemini4Valid")] = item.gemini4Valid;
    map[QStringLiteral("gemini38Quota5h")] = item.gemini38Quota5h;
    map[QStringLiteral("gemini38Reset5h")] = item.gemini38Reset5h;
    map[QStringLiteral("gemini38QuotaW")] = item.gemini38QuotaW;
    map[QStringLiteral("gemini38ResetW")] = item.gemini38ResetW;
    map[QStringLiteral("claudeQuota5h")] = item.claudeQuota5h;
    map[QStringLiteral("claudeReset5h")] = item.claudeReset5h;
    map[QStringLiteral("claudeQuotaW")] = item.claudeQuotaW;
    map[QStringLiteral("claudeResetW")] = item.claudeResetW;
    map[QStringLiteral("hasClaude55")] = item.hasClaude55;
    map[QStringLiteral("isBlocked")] = item.isBlocked;
    map[QStringLiteral("regionRestricted")] = item.regionRestricted;
    map[QStringLiteral("regionCode")] = item.regionCode;
    map[QStringLiteral("regionChangeUrl")] = item.regionChangeUrl;
    map[QStringLiteral("tier")] = item.tier;
    map[QStringLiteral("tierDisplay")] = item.tierDisplay;
    map[QStringLiteral("tierRank")] = item.tierRank;
    map[QStringLiteral("has5h")] = item.has5h;
    map[QStringLiteral("isUltra")] = item.isUltra;
    map[QStringLiteral("claudeDisabled")] = item.claudeDisabled;
    map[QStringLiteral("lastRefreshedTs")] = item.lastRefreshedTs;
    map[QStringLiteral("lastQuotaSource")] = item.lastQuotaSource;
    const qint64 nowEp = QDateTime::currentSecsSinceEpoch();
    map[QStringLiteral("quotaStale")] = (item.lastRefreshedTs <= 0 || (nowEp - item.lastRefreshedTs) >= 9000);
    map[QStringLiteral("quotaOptimistic")] = item.quotaOptimistic;
    map[QStringLiteral("weeklyEstimated")] = item.weeklyEstimated;
    map[QStringLiteral("aicodeScopeMissing")] = item.aicodeScopeMissing;
    map[QStringLiteral("lastSyncAgeStr")] = formatSyncAge(item.lastRefreshedTs, nowEp);
    return map;
}

QString AccountModel::maskName(const QString &raw) const {
    return computeMaskedName(raw);
}

int AccountModel::findIndexByEmail(const QString &email) const {
    for (int i = 0; i < m_accounts.size(); ++i) {
        if (m_accounts[i].email.compare(email, Qt::CaseInsensitive) == 0) {
            return i;
        }
    }
    return -1;
}

// ============================================================================
// ★ v2.50.0 新增: 内存模型账号自定义排序实现
// ============================================================================

void AccountModel::reorderAccounts(const QStringList &orderedEmails)
{
    if (orderedEmails.isEmpty() || m_accounts.size() <= 1) {
        return;
    }

    QHash<QString, AccountItem> itemMap;
    for (const auto &item : m_accounts) {
        itemMap.insert(item.email.trimmed().toLower(), item);
    }

    QList<AccountItem> reordered;
    reordered.reserve(m_accounts.size());
    QSet<QString> placed;

    for (const QString &rawEmail : orderedEmails) {
        const QString lower = rawEmail.trimmed().toLower();
        if (itemMap.contains(lower) && !placed.contains(lower)) {
            reordered.append(itemMap.value(lower));
            placed.insert(lower);
        }
    }

    // 兜底保留未在 orderedEmails 中列出的账号
    for (const auto &item : m_accounts) {
        const QString lower = item.email.trimmed().toLower();
        if (!placed.contains(lower)) {
            reordered.append(item);
            placed.insert(lower);
        }
    }

    beginResetModel();
    m_accounts = std::move(reordered);
    endResetModel();

    emit dataRefreshed();
}

QStringList AccountModel::accountsOrder() const
{
    QStringList list;
    list.reserve(m_accounts.size());
    for (const auto &item : m_accounts) {
        list.append(item.email);
    }
    return list;
}

// ============================================================================
// AccountFilterProxyModel 实现
// ============================================================================

AccountFilterProxyModel::AccountFilterProxyModel(QObject *parent)
    : QSortFilterProxyModel(parent)
{
    setDynamicSortFilter(true);
    connect(this, &QAbstractItemModel::modelReset, this, &AccountFilterProxyModel::updateCounts);
    connect(this, &QAbstractItemModel::rowsInserted, this, &AccountFilterProxyModel::updateCounts);
    connect(this, &QAbstractItemModel::rowsRemoved, this, &AccountFilterProxyModel::updateCounts);
    connect(this, &QAbstractItemModel::layoutChanged, this, &AccountFilterProxyModel::updateCounts);
}

void AccountFilterProxyModel::setSourceModel(QAbstractItemModel *sourceModel) {
    if (this->sourceModel()) {
        disconnect(this->sourceModel(), nullptr, this, nullptr);
    }
    QSortFilterProxyModel::setSourceModel(sourceModel);
    if (sourceModel) {
        connect(sourceModel, &QAbstractItemModel::modelReset, this, &AccountFilterProxyModel::updateCounts);
        connect(sourceModel, &QAbstractItemModel::rowsInserted, this, &AccountFilterProxyModel::updateCounts);
        connect(sourceModel, &QAbstractItemModel::rowsRemoved, this, &AccountFilterProxyModel::updateCounts);
        connect(sourceModel, &QAbstractItemModel::dataChanged, this, &AccountFilterProxyModel::updateCounts);
    }
    updateCounts();
}

void AccountFilterProxyModel::setFilterText(const QString &text) {
    const QString trimmed = text.trimmed();
    if (m_filterText != trimmed) {
        m_filterText = trimmed;
        emit filterTextChanged(m_filterText);
        invalidate();
        updateCounts();
    }
}

void AccountFilterProxyModel::setStatusTab(const QString &tab) {
    const QString lower = tab.toLower();
    if (m_statusTab != lower) {
        m_statusTab = lower;
        emit statusTabChanged(m_statusTab);
        invalidate();
        updateCounts();
    }
}

void AccountFilterProxyModel::setTierFilter(const QString &tier) {
    const QString norm = tier.trimmed().toUpper();
    QString canonical = norm;
    if (norm == QStringLiteral("ALL") || norm.isEmpty()) {
        canonical.clear();
    } else if (norm == QStringLiteral("ULTRA") || norm == QStringLiteral("20X_ULTRA")) {
        canonical = QStringLiteral("20X_ULTRA");
    } else if (norm == QStringLiteral("PAID_PRO") || norm == QStringLiteral("STUDENT_PRO") || norm == QStringLiteral("PRO")) {
        canonical = QStringLiteral("PRO");
    } else if (norm == QStringLiteral("FREE_PRO") || norm == QStringLiteral("FREE")) {
        canonical = QStringLiteral("FREE");
    }
    if (m_tierFilter != canonical) {
        m_tierFilter = canonical;
        emit tierFilterChanged(m_tierFilter);
        invalidate();
        updateCounts();
    }
}

int AccountFilterProxyModel::totalCount() const {
    return sourceModel() ? sourceModel()->rowCount() : 0;
}

int AccountFilterProxyModel::filteredCount() const {
    return rowCount();
}

void AccountFilterProxyModel::setSortField(const QString &field) {
    if (m_sortField != field) {
        m_sortField = field;
        emit sortFieldChanged(m_sortField);
        if (m_sortField != QStringLiteral("default") && !m_sortField.isEmpty()) {
            sort(0, m_sortOrder);
            invalidate();
        } else {
            sort(-1);
            invalidate();
        }
    }
}

void AccountFilterProxyModel::setSortOrder(Qt::SortOrder order) {
    if (m_sortOrder != order) {
        m_sortOrder = order;
        emit sortOrderChanged(m_sortOrder);
        if (m_sortField != QStringLiteral("default") && !m_sortField.isEmpty()) {
            sort(0, m_sortOrder);
            invalidate();
        }
    }
}

void AccountFilterProxyModel::setSortRule(const QString &field, Qt::SortOrder order) {
    m_sortField = field;
    m_sortOrder = order;
    emit sortFieldChanged(m_sortField);
    emit sortOrderChanged(m_sortOrder);
    if (m_sortField != QStringLiteral("default") && !m_sortField.isEmpty()) {
        sort(0, m_sortOrder);
        invalidate();
    } else {
        sort(-1);
        invalidate();
    }
}

void AccountFilterProxyModel::updateCounts() {
    emit countsChanged();
}

bool AccountFilterProxyModel::filterAcceptsRow(int sourceRow, const QModelIndex &sourceParent) const {
    if (!sourceModel()) return false;
    const QModelIndex idx = sourceModel()->index(sourceRow, 0, sourceParent);
    if (!idx.isValid()) return false;

    // 1. 状态分类 Tab 门禁
    const double gW = sourceModel()->data(idx, AccountModel::Gemini38QuotaWRole).toDouble();
    const double g5h = sourceModel()->data(idx, AccountModel::Gemini38Quota5hRole).toDouble();
    const double cW = sourceModel()->data(idx, AccountModel::ClaudeQuotaWRole).toDouble();
    const double c5h = sourceModel()->data(idx, AccountModel::ClaudeQuota5hRole).toDouble();
    const bool isBlocked = sourceModel()->data(idx, AccountModel::IsBlockedRole).toBool();
    const bool isRegionRestricted = sourceModel()->data(idx, AccountModel::RegionRestrictedRole).toBool();
    const QString regionCode = sourceModel()->data(idx, AccountModel::RegionCodeRole).toString();
    const bool hasC55 = sourceModel()->data(idx, AccountModel::HasClaude55Role).toBool();
    const bool has5h = sourceModel()->data(idx, AccountModel::Has5hRole).toBool();
    const bool claudeDisabled = sourceModel()->data(idx, AccountModel::ClaudeDisabledRole).toBool();
    const QString tier = sourceModel()->data(idx, AccountModel::TierRole).toString();
    const QString tierDisplay = sourceModel()->data(idx, AccountModel::TierDisplayRole).toString();
    const bool isUltra = sourceModel()->data(idx, AccountModel::IsUltraRole).toBool();

    // 1.5 账号类别快筛门禁 (20X_ULTRA / PRO / FREE)
    if (!m_tierFilter.isEmpty()) {
        if (m_tierFilter == QStringLiteral("20X_ULTRA")) {
            if (!isUltra) return false;
        } else if (tier != m_tierFilter) {
            return false;
        }
    }

    if (m_statusTab == QStringLiteral("usable")) {
        // 可用: 未风控、非地区受限且拥有可用周配额 (>= 1%)
        if (isBlocked || isRegionRestricted || gW < 0.01) return false;
    } else if (m_statusTab == QStringLiteral("plentiful")) {
        // 充足: 综合配额充沛 (Gemini 周度 >= 50% 且 PRO 账号 Claude 周度 >= 50%)
        if (isBlocked || isRegionRestricted) return false;
        if (gW < 0.50) return false;
        if (!claudeDisabled && tier == QStringLiteral("PRO") && cW < 0.50) return false;
    } else if (m_statusTab == QStringLiteral("warning")) {
        // 告急: 处于低水位但未彻底耗尽 (仅对 PRO 账号判定 Claude 低水位，仅对拥有 5H 桶账号判定 5H 低水位)
        if (gW < 0.01) return false;
        const bool claudeLow = (!claudeDisabled && tier == QStringLiteral("PRO") && cW < 0.15);
        const bool isLow = (gW < 0.15 || claudeLow || (has5h && (g5h < 0.10 || (!claudeDisabled && tier == QStringLiteral("PRO") && c5h < 0.10))));
        if (!isLow) return false;
    } else if (m_statusTab == QStringLiteral("exhausted")) {
        // 枯竭: 周配额耗尽 (< 1% 即 0%)
        if (gW >= 0.01) return false;
    } else if (m_statusTab == QStringLiteral("blocked")) {
        if (!isBlocked && !isRegionRestricted) return false;
    }

    // 2. 搜索框模糊过滤
    if (!m_filterText.isEmpty()) {
        const QString email = sourceModel()->data(idx, AccountModel::EmailRole).toString();
        const QString shortName = sourceModel()->data(idx, AccountModel::ShortNameRole).toString();
        const QString name = sourceModel()->data(idx, AccountModel::NameRole).toString();

        if (email.contains(m_filterText, Qt::CaseInsensitive) ||
            shortName.contains(m_filterText, Qt::CaseInsensitive) ||
            name.contains(m_filterText, Qt::CaseInsensitive) ||
            tier.contains(m_filterText, Qt::CaseInsensitive) ||
            tierDisplay.contains(m_filterText, Qt::CaseInsensitive) ||
            (!regionCode.isEmpty() && regionCode.contains(m_filterText, Qt::CaseInsensitive))) {
            return true;
        }

        // 标签穿透支持
        const QString lowerFilter = m_filterText.toLower();
        if ((lowerFilter == QStringLiteral("cn") || lowerFilter == QStringLiteral("中国") || lowerFilter == QStringLiteral("解锁")) && isRegionRestricted) return true;
        if (lowerFilter == QStringLiteral("5.5") && hasC55) return true;
        if (lowerFilter == QStringLiteral("4.6") && !hasC55) return true;
        if (lowerFilter == QStringLiteral("active") && sourceModel()->data(idx, AccountModel::IsActiveRole).toBool()) return true;
        if ((lowerFilter == QStringLiteral("paid") || lowerFilter == QStringLiteral("付费") || lowerFilter == QStringLiteral("pro")) && tier == QStringLiteral("PRO")) return true;
        if ((lowerFilter == QStringLiteral("neon") || lowerFilter == QStringLiteral("黄金")) && sourceModel()->data(idx, AccountModel::HasNeonRole).toBool()) return true;
        if (lowerFilter == QStringLiteral("ultra") && sourceModel()->data(idx, AccountModel::IsUltraRole).toBool()) return true;

        return false;
    }

    return true;
}

bool AccountFilterProxyModel::lessThan(const QModelIndex &sourceLeft, const QModelIndex &sourceRight) const {
    if (m_sortField == QStringLiteral("index")) {
        const int a = sourceModel()->data(sourceLeft, AccountModel::IndexRole).toInt();
        const int b = sourceModel()->data(sourceRight, AccountModel::IndexRole).toInt();
        if (a != b) return a < b;
    } else if (m_sortField == QStringLiteral("account") || m_sortField == QStringLiteral("username")) {
        const QString a = sourceModel()->data(sourceLeft, AccountModel::DisplayUsernameRole).toString().toLower();
        const QString b = sourceModel()->data(sourceRight, AccountModel::DisplayUsernameRole).toString().toLower();
        if (a != b) return a < b;
    } else if (m_sortField == QStringLiteral("status")) {
        // Active > Standby > Blocked > Exhausted
        const auto statusRank = [](const QModelIndex &idx) -> int {
            if (idx.data(AccountModel::IsActiveRole).toBool()) return 0;
            if (idx.data(AccountModel::IsBlockedRole).toBool()) return 2;
            const QString st = idx.data(AccountModel::StatusRole).toString();
            if (st == QStringLiteral("STANDBY")) return 1;
            if (st == QStringLiteral("EXHAUSTED")) return 3;
            return 4;
        };
        const int a = statusRank(sourceLeft);
        const int b = statusRank(sourceRight);
        if (a != b) return a < b;
    } else if (m_sortField == QStringLiteral("tier")) {
        const int a = sourceModel()->data(sourceLeft, AccountModel::TierRankRole).toInt();
        const int b = sourceModel()->data(sourceRight, AccountModel::TierRankRole).toInt();
        if (a != b) return a < b;
    } else if (m_sortField == QStringLiteral("gemini4")
               || m_sortField == QStringLiteral("gemini38_5h") || m_sortField == QStringLiteral("gemini_5h")
               || m_sortField == QStringLiteral("gemini38_w") || m_sortField == QStringLiteral("gemini_w")
               || m_sortField == QStringLiteral("claude_5h") || m_sortField == QStringLiteral("claude_w")) {
        // Option B 4-Layer Scientific Quota Sort (strict tier-first: ULTRA > PRO > FREE):
        // Note: QSortFilterProxyModel uses lessThan() in descending mode by reversing result,
        // so higher-priority items return GREATER in ascending order (i.e. a < b means a is worse than b).
        const bool isClaude = m_sortField.startsWith(QStringLiteral("claude_"));
        const bool is5h = m_sortField.endsWith(QStringLiteral("_5h"));
        const auto quotaScore = [&](const QModelIndex &idx) {
            const bool blocked = idx.data(AccountModel::IsBlockedRole).toBool()
                || idx.data(AccountModel::RegionRestrictedRole).toBool()
                || (isClaude && idx.data(AccountModel::ClaudeDisabledRole).toBool());
            const bool has5h = idx.data(AccountModel::Has5hRole).toBool();
            const double h5 = idx.data(isClaude ? AccountModel::ClaudeQuota5hRole : AccountModel::Gemini38Quota5hRole).toDouble();
            const double w = idx.data(isClaude ? AccountModel::ClaudeQuotaWRole
                : (m_sortField == QStringLiteral("gemini4") ? AccountModel::Gemini4QuotaRole : AccountModel::Gemini38QuotaWRole)).toDouble();
            int band = 0;
            if (blocked) band = 3;
            else if (w < 0.01) band = 2;
            else if (has5h && h5 >= 0.0 && h5 < 0.005) band = 1;
            const int tierRank = idx.data(AccountModel::TierRankRole).toInt();
            const double eff5h = (has5h && h5 >= 0.0) ? std::min(h5, w) : w;
            const double primary = is5h ? eff5h : w;
            const double secondary = is5h ? w : (has5h && h5 >= 0.0 ? h5 : w);
            return std::make_tuple(-tierRank, -band, primary, secondary);
        };
        const auto sa = quotaScore(sourceLeft);
        const auto sb = quotaScore(sourceRight);
        if (sa != sb) return sa < sb;
    }

    return sourceLeft.row() < sourceRight.row();
}

QVariantMap AccountFilterProxyModel::getFilteredAccount(int row) const {
    const QModelIndex proxyIdx = index(row, 0);
    if (!proxyIdx.isValid()) return QVariantMap();
    const QModelIndex srcIdx = mapToSource(proxyIdx);
    auto *srcModel = qobject_cast<AccountModel*>(sourceModel());
    return srcModel ? srcModel->getAccount(srcIdx.row()) : QVariantMap();
}
