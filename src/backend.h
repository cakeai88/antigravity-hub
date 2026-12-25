#ifndef BACKEND_H
#define BACKEND_H

#include <QObject>
#include <QString>
#include <QJsonObject>
#include <QJsonDocument>
#include <QJsonArray>
#include <QNetworkAccessManager>
#include <QNetworkRequest>
#include <QNetworkReply>
#include <QProcess>
#include <QTimer>
#include <QFileSystemWatcher>
#include <QUrl>
#include <QUrlQuery>
#include <functional>
#include "models.h"

/**
 * @brief Antigravity Hub 原生后端控制器
 * 
 * 核心职责:
 * 1. 负责向常驻守护服务 (127.0.0.1:18088) 发送异步非阻塞 HTTP REST 信令；
 * 2. 监听本地 manual_override_lock.json 状态与倒计时秒数；
 * 3. 实时检测 systemd user 服务单元存活状态并支持一键自愈；
 * 4. 管理全局脱敏 (Masked) 状态及向 QML 派发通知反馈。
 */
class BackendController : public QObject
{
    Q_OBJECT

    // 暴露给 QML 绑定的状态属性
    Q_PROPERTY(bool busy READ isBusy NOTIFY busyChanged)
    Q_PROPERTY(bool masked READ isMasked WRITE setMasked NOTIFY maskedChanged)
    Q_PROPERTY(QString themeMode READ themeMode WRITE setThemeMode NOTIFY themeModeChanged)
    Q_PROPERTY(QString language READ language NOTIFY languageChanged)
    Q_PROPERTY(QString activeEmail READ activeEmail NOTIFY activeEmailChanged)
    Q_PROPERTY(QString switchingEmail READ switchingEmail NOTIFY switchingEmailChanged)
    Q_PROPERTY(QString rotationMode READ rotationMode NOTIFY rotationModeChanged)
    Q_PROPERTY(QString rotationUpdatedBy READ rotationUpdatedBy NOTIFY rotationMetaChanged)
    Q_PROPERTY(QString rotationUpdatedAt READ rotationUpdatedAt NOTIFY rotationMetaChanged)
    Q_PROPERTY(bool isDaemonActive READ isDaemonActive NOTIFY daemonActiveChanged)
    Q_PROPERTY(bool isManualLocked READ isManualLocked NOTIFY manualLockedChanged)
    Q_PROPERTY(int manualLockRemaining READ manualLockRemaining NOTIFY manualLockRemainingChanged)
    Q_PROPERTY(QJsonObject settings READ settings NOTIFY settingsChanged)
    Q_PROPERTY(AccountModel* accountModel READ accountModel WRITE setAccountModel NOTIFY accountModelChanged)
    Q_PROPERTY(bool isRefreshing READ isRefreshing NOTIFY refreshStateChanged)
    Q_PROPERTY(int refreshDone READ refreshDone NOTIFY refreshStateChanged)
    Q_PROPERTY(int refreshTotal READ refreshTotal NOTIFY refreshStateChanged)
    Q_PROPERTY(QString refreshingEmail READ refreshingEmail NOTIFY refreshStateChanged)
    Q_PROPERTY(qint64 lastPoolSyncTs READ lastPoolSyncTs NOTIFY refreshStateChanged)
    Q_PROPERTY(QJsonObject updateInfo READ updateInfo NOTIFY updateInfoChanged)
    Q_PROPERTY(bool updateBannerVisible READ updateBannerVisible NOTIFY updateInfoChanged)
    Q_PROPERTY(bool updateChecking READ updateChecking NOTIFY updateInfoChanged)
    Q_PROPERTY(bool updateApplying READ updateApplying NOTIFY updateInfoChanged)

public:
    explicit BackendController(QObject *parent = nullptr);
    ~BackendController() override;

    // 属性读取器
    bool isBusy() const { return m_busyCount > 0; }
    bool isMasked() const { return m_isMasked; }
    QString themeMode() const { return m_themeMode; }
    QString language() const { return m_language; }
    QString activeEmail() const { return m_activeEmail; }
    QString switchingEmail() const { return m_switchingEmail; }
    QString rotationMode() const { return m_rotationMode; }
    QString rotationUpdatedBy() const { return m_rotationUpdatedBy; }
    QString rotationUpdatedAt() const { return m_rotationUpdatedAt; }
    bool isDaemonActive() const { return m_isDaemonActive; }
    bool isManualLocked() const { return m_isManualLocked; }
    int manualLockRemaining() const { return m_manualLockRemaining; }
    QJsonObject settings() const { return m_settings; }
    AccountModel* accountModel() const { return m_accountModel; }
    bool isRefreshing() const { return m_isRefreshing; }
    int refreshDone() const { return m_refreshDone; }
    int refreshTotal() const { return m_refreshTotal; }
    QString refreshingEmail() const { return m_refreshingEmail; }
    qint64 lastPoolSyncTs() const { return m_lastPoolSyncTs; }
    QJsonObject updateInfo() const { return m_updateInfo; }
    bool updateBannerVisible() const;
    bool updateChecking() const { return m_updateChecking; }
    bool updateApplying() const;

    // 属性写入器
    Q_INVOKABLE void setMasked(bool masked);
    Q_INVOKABLE void setThemeMode(const QString &mode);
    Q_INVOKABLE void setActiveEmail(const QString &email);
    Q_INVOKABLE void setAccountModel(AccountModel *model);

    // QML 调用的核心业务控制方法 (Q_INVOKABLE)
    Q_INVOKABLE void switchAccount(const QString &email);
    Q_INVOKABLE void toggleRotation();
    Q_INVOKABLE void setRotationMode(const QString &mode,
                                     bool tosAck = false,
                                     const QString &source = QStringLiteral("qt_header"));
    Q_INVOKABLE void refreshQuota(bool force = false);
    Q_INVOKABLE void refreshAccount(const QString &email);
    Q_INVOKABLE void triggerPrewarm();
    Q_INVOKABLE void unblockAccount(const QString &email);
    Q_INVOKABLE void checkUnblockStatus(const QString &email);
    Q_INVOKABLE void copyUnblockUrl(const QString &email);
    Q_INVOKABLE void openRegionChange(const QString &email, const QString &customUrl = QString());
    Q_INVOKABLE void setAccountTier(const QString &email, const QString &tierOverride);
    Q_INVOKABLE void saveSettings(const QJsonObject &settings);
    Q_INVOKABLE void persistPreferencePatch(const QJsonObject &patch);
    Q_INVOKABLE void unlockManualOverride();
    Q_INVOKABLE void copyToClipboard(const QString &text);
    Q_INVOKABLE void reorderAccounts(const QStringList &orderedEmails);

    // 批量操作与账号纳管扩展 (Milestone 2)
    Q_INVOKABLE void deleteAccounts(const QStringList &emails);
    Q_INVOKABLE void ingestActiveAccount();
    Q_INVOKABLE void startOAuthLogin();
    Q_INVOKABLE void importAccounts(const QString &json);
    Q_INVOKABLE void exportSelectedAccounts(const QStringList &emails);
    Q_INVOKABLE void exportSelected(const QStringList &emails);
    Q_INVOKABLE void batchWarmup(const QStringList &emails);

    // 服务运维与守护自愈
    Q_INVOKABLE void checkDaemonLiveness();
    Q_INVOKABLE void restartDaemon();

    // 自动检查与无缝升级 (Release Updater)
    Q_INVOKABLE void checkForUpdates(bool force = false);
    Q_INVOKABLE void applyUpdate();
    Q_INVOKABLE void dismissUpdateBanner(const QString &version);
    Q_INVOKABLE void openReleaseUrl(const QString &url);

    // 请求构造辅助方法
    QNetworkRequest createRequest(const QString &path) const;

signals:
    void busyChanged();
    void maskedChanged();
    void themeModeChanged();
    void languageChanged(const QString &lang);
    void activeEmailChanged();
    void switchingEmailChanged();
    void rotationModeChanged();
    void rotationMetaChanged();
    void daemonActiveChanged();
    void manualLockedChanged();
    void manualLockRemainingChanged();
    void settingsChanged();

    // 统一 UI 反馈通知信号 (供 QML Toast 或 Banner 监听)
    void notificationRequested(const QString &title, const QString &message, bool isError);
    void operationCompleted(const QString &operation, bool success, const QString &message);

    // 跨组件通信与数据同步信号
    void accountsReloadRequested();
    void accountsExported(const QString &json);
    void accountsReordered(const QStringList &orderedEmails);
    void accountModelChanged();
    void refreshStateChanged();
    void updateInfoChanged();

private slots:
    void onLockDirectoryChanged(const QString &path);
    void onLockFileChanged(const QString &path);
    void onCountdownTimerTick();
    void onLivenessTimerTick();
    void onRefreshPollTick();
    void onRefreshWatchdogTimeout();
    void onUpdatePollTick();
    void onRestartPollTick();

private:
    void setBusy(bool busy);
    void finishRefreshCycle(const QString &summaryTitle, const QString &summaryMsg, bool isError);
    void runLegacyRefreshPost(const QString &singleEmail = QString());
    void checkManualLockState();
    void loadInitialState();
    void applySettingsObject(const QJsonObject &obj, bool emitSignals = true);
    void fetchSettings();
    void fetchRotationStatus();
    void updateRotationMetaFromJson(const QJsonObject &obj);

    void executePost(const QString &path,
                     const QByteArray &data,
                     const QString &contentType,
                     const QString &opName,
                     std::function<void(const QByteArray &body, int statusCode)> onSuccess,
                     std::function<void(const QString &errStr, int statusCode)> onError = nullptr);
    void executeGet(const QString &path,
                    const QString &opName,
                    std::function<void(const QByteArray &body, int statusCode)> onSuccess);
    void startUpdateProgressPoll(const QString &targetVersion);
    void startRestartHealthPoll(const QString &targetVersion);
    void setUpdateInfoInternal(const QJsonObject &obj);

    // 网络与系统通信组件
    QNetworkAccessManager *m_nam = nullptr;
    QFileSystemWatcher *m_lockWatcher = nullptr;
    QTimer *m_countdownTimer = nullptr;
    QTimer *m_livenessTimer = nullptr;
    QTimer *m_refreshPollTimer = nullptr;
    QTimer *m_refreshWatchdogTimer = nullptr;
    QTimer *m_updatePeriodicTimer = nullptr;
    QTimer *m_updatePollTimer = nullptr;
    QTimer *m_restartPollTimer = nullptr;
    QProcess *m_livenessProc = nullptr;

    // 内部状态字
    int m_busyCount = 0;
    bool m_isMasked = false;
    QString m_themeMode = QStringLiteral("system");
    QString m_language = QStringLiteral("system");
    QString m_activeEmail;
    QString m_switchingEmail;
    quint64 m_switchSeq = 0;
    QString m_rotationMode = QStringLiteral("off");
    QString m_rotationUpdatedBy;
    QString m_rotationUpdatedAt;
    bool m_rotationInFlight = false;
    bool m_isDaemonActive = true;
    bool m_isManualLocked = false;
    int m_manualLockRemaining = 0;
    qint64 m_lockUntilTs = 0;
    QJsonObject m_settings;

    // 路径与端点常量
    QString m_baseUrl;
    QString m_hubDir;
    QString m_lockFilePath;

    // 模型引用
    AccountModel *m_accountModel = nullptr;
    QMap<QString, QString> m_lastRespHeaders;

    // 异步单飞刷新状态
    bool m_isRefreshing = false;
    int m_refreshDone = 0;
    int m_refreshTotal = 0;
    int m_lastRefreshVersion = -1;
    QString m_refreshingEmail;
    qint64 m_lastPoolSyncTs = 0;

    // 版本检查与自动更新状态
    QJsonObject m_updateInfo;
    bool m_updateChecking = false;
    bool m_updateStartupRetryDone = false;
    QString m_updateTargetVersion;
    qint64 m_restartPollStartMs = 0;
};

#endif // BACKEND_H
