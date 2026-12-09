#ifndef MODELS_H
#define MODELS_H

#include <QAbstractListModel>
#include <QSortFilterProxyModel>
#include <QFileSystemWatcher>
#include <QTimer>
#include <QDateTime>
#include <QList>
#include <QString>
#include <QHash>
#include <QByteArray>
#include <QVariant>
#include <QJsonObject>
#include <QModelIndex>

struct AccountItem {
    QString id;
    QString email;
    QString username;           // 剥离 @gmail.com 等后缀的纯净用户名 (如 demo_pro_a)
    QString maskedUsername;     // 脱敏用户名 (如 c***88)
    QString maskedDisplayName;  // 防碰撞脱敏显示名 (冲突时自动扩位或附域首字母)
    QString name;
    QString shortName;
    QString maskedName;
    QString tier;               // "PRO" or "FREE"
    QString tierDisplay;        // "20x ULTRA", "PRO", or "FREE"
    int tierRank = 2;           // 0 = 20x ULTRA, 1 = PRO, 2 = FREE
    bool pro = false;
    bool has5h = false;
    bool hasNeon = false;       // 底层是否具备 Gemini 4 Neon / Claude 5.5 满血能力（黄金背景真源）
    bool isUltra = false;       // Google AI Ultra 订阅标识（paid_tier_id == g1-ultra-tier）
    bool isActive = false;
    bool isBlocked = false;
    QString validationUrl;
    bool regionRestricted = false;
    QString regionCode;         // e.g. "CN" when UNSUPPORTED_LOCATION
    QString regionChangeUrl;

    // Gemini 4
    double gemini4Quota = 0.0;          // 0.0 ~ 1.0
    QString gemini4Reset;               // "5d 15h"
    bool gemini4Valid = false;

    // Gemini 3.8
    double gemini38Quota5h = 0.0;       // 5h quota (weekly 0 -> 0.0)
    QString gemini38Reset5h;
    double gemini38QuotaW = 0.0;        // weekly quota
    QString gemini38ResetW;

    // Claude
    double claudeQuota5h = 0.0;         // 5h quota (weekly 0 -> 0.0)
    QString claudeReset5h;
    double claudeQuotaW = 0.0;          // weekly quota
    QString claudeResetW;

    bool hasClaude55 = false;
    bool claudeDisabled = false;
    QString status = QStringLiteral("STANDBY"); // "ACTIVE", "STANDBY", "BLOCKED", "EXHAUSTED"
    int manualLockRemaining = 0;        // seconds

    // Absolute timestamps
    qint64 gemini4ResetTs = 0;
    qint64 gemini38Reset5hTs = 0;
    qint64 gemini38ResetWTs = 0;
    qint64 claudeReset5hTs = 0;
    qint64 claudeResetWTs = 0;
    qint64 manualLockUntilTs = 0;
    qint64 lastRefreshedTs = 0;
    QString lastQuotaSource;
    bool quotaOptimistic = false;
    bool weeklyEstimated = false;
    bool aicodeScopeMissing = false;
    QStringList fleetNodes;     // Multi-Device Sync (LAN/VLAN): online node badges (e.g. ["1"], ["2"])
};

class AccountModel : public QAbstractListModel {
    Q_OBJECT
    Q_PROPERTY(QString activeEmail READ activeEmail NOTIFY activeEmailChanged)
    Q_PROPERTY(QString activeTier READ activeTier NOTIFY activeEmailChanged)
    Q_PROPERTY(QString activeTierDisplay READ activeTierDisplay NOTIFY activeEmailChanged)
    Q_PROPERTY(bool activeHasNeon READ activeHasNeon NOTIFY activeEmailChanged)
    Q_PROPERTY(bool activeIsUltra READ activeIsUltra NOTIFY activeEmailChanged)
    Q_PROPERTY(int totalAccounts READ totalAccounts NOTIFY countChanged)
    Q_PROPERTY(int count READ count NOTIFY countChanged)
    Q_PROPERTY(int proCount READ proCount NOTIFY countChanged)
    Q_PROPERTY(int ultraCount READ ultraCount NOTIFY countChanged)
    Q_PROPERTY(int freeCount READ freeCount NOTIFY countChanged)
    Q_PROPERTY(int geminiReadyCount READ geminiReadyCount NOTIFY countChanged)
    Q_PROPERTY(int claudeReadyCount READ claudeReadyCount NOTIFY countChanged)
    Q_PROPERTY(qint64 lastPoolSyncTs READ lastPoolSyncTs NOTIFY lastPoolSyncTsChanged)
    Q_PROPERTY(bool isMasked READ isMasked WRITE setIsMasked NOTIFY isMaskedChanged)
    Q_PROPERTY(QString selfFleetNode READ selfFleetNode NOTIFY fleetStateChanged)

public:
    enum AccountRoles {
        IndexRole = Qt::UserRole + 1,
        EmailRole,
        UsernameRole,
        DisplayUsernameRole,
        MaskedDisplayNameRole,
        DisplayNameRole,
        NameRole,
        ShortNameRole,
        MaskedNameRole,
        IsActiveRole,
        StatusRole,
        ManualLockRemainingRole,
        ManualLockRemainingStrRole,
        Gemini4QuotaRole,
        Gemini4ResetRole,
        Gemini4ValidRole,
        Gemini38Quota5hRole,
        Gemini38Reset5hRole,
        Gemini38Reset5hTsRole,
        Gemini38Reset5hSoonRole,
        Gemini38Reset5hWallClockRole,
        Gemini38QuotaWRole,
        Gemini38ResetWRole,
        Gemini38ResetWTsRole,
        Gemini38ResetWSoonRole,
        Gemini38ResetWWallClockRole,
        ClaudeQuota5hRole,
        ClaudeReset5hRole,
        ClaudeReset5hTsRole,
        ClaudeReset5hSoonRole,
        ClaudeReset5hWallClockRole,
        ClaudeQuotaWRole,
        ClaudeResetWRole,
        ClaudeResetWTsRole,
        ClaudeResetWSoonRole,
        ClaudeResetWWallClockRole,
        HasClaude55Role,
        IsBlockedRole,
        ValidationUrlRole,
        RegionRestrictedRole,
        RegionCodeRole,
        RegionChangeUrlRole,
        TierRole,
        TierDisplayRole,
        TierRankRole,
        Has5hRole,
        HasNeonRole,
        IsUltraRole,
        ClaudeDisabledRole,
        LastRefreshedTsRole,
        LastQuotaSourceRole,
        QuotaStaleRole,
        QuotaOptimisticRole,
        WeeklyEstimatedRole,
        AicodeScopeMissingRole,
        LastSyncAgeStrRole,
        FleetNodesRole,
        IdRole
    };
    Q_ENUM(AccountRoles)

    explicit AccountModel(QObject *parent = nullptr);
    ~AccountModel() override = default;

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    int totalAccounts() const { return rowCount(); }
    Q_INVOKABLE int count() const { return rowCount(); }
    int proCount() const;
    int ultraCount() const;
    int freeCount() const;
    int geminiReadyCount() const;
    int claudeReadyCount() const;
    qint64 lastPoolSyncTs() const { return m_lastPoolSyncTs; }
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;

    QString activeEmail() const { return m_activeEmail; }
    QString activeTier() const;
    QString activeTierDisplay() const;
    bool activeHasNeon() const;
    bool activeIsUltra() const;
    bool isMasked() const { return m_isMasked; }
    Q_INVOKABLE void setIsMasked(bool masked);
    QString selfFleetNode() const { return m_selfFleetNode; }

    // QML / Test methods
    Q_INVOKABLE void reload();
    Q_INVOKABLE QVariantMap getAccount(int row) const;
    Q_INVOKABLE QString maskName(const QString &raw) const;
    Q_INVOKABLE int findIndexByEmail(const QString &email) const;

    // ★ v2.50.0 新增: 账号就地重排与顺序读取接口
    Q_INVOKABLE void reorderAccounts(const QStringList &orderedEmails);
    Q_INVOKABLE QStringList accountsOrder() const;

    // ★ 瞬时乐观切号接口: 点击 0ms 就地刷新活跃行与本机角标，无 modelReset 抖动，失败自动回滚
    Q_INVOKABLE void applyOptimisticActiveEmail(const QString &email);
    Q_INVOKABLE void rollbackOptimisticActiveEmail(const QString &prevEmail);

    static QString maskPrefix(const QString &raw, int leadChars = 1);
    static QString computeMaskedName(const QString &rawName);
    static QString computeMaskedUsername(const QString &rawUname);
    static qint64 parseIsoTimestamp(const QString &isoStr);
    static QString formatCountdown(qint64 targetEpoch, qint64 nowEpoch);
    Q_INVOKABLE static QString formatWallClock(qint64 epochSec);
    Q_INVOKABLE static QString formatSyncAge(qint64 refreshedTs, qint64 nowEpoch);

signals:
    void activeEmailChanged(const QString &email);
    void isMaskedChanged(bool masked);
    void countChanged();
    void lastPoolSyncTsChanged();
    void fleetStateChanged();
    void dataRefreshed();

private slots:
    void onFileSystemChanged(const QString &path);
    void onDebounceTimeout();
    void onSecondTick();

private:
    void initWatcher();
    void loadFromDisk();
    void loadManualLockState();
    void loadFleetState();
    void updateCountdownStrings();

    QList<AccountItem> m_accounts;
    QString m_activeEmail;
    QString m_optimisticActiveEmail;
    qint64 m_optimisticUntilMs = 0;
    bool m_isMasked = false;
    qint64 m_lastPoolSyncTs = 0;

    QString m_baseDir;
    QString m_hubAccountsPath;
    QString m_hubDataDirPath;
    QString m_manualLockPath;
    QString m_fleetStatePath;
    QString m_selfFleetNode;
    QHash<QString, QStringList> m_fleetEmailNodes;

    QFileSystemWatcher *m_watcher = nullptr;
    QTimer *m_debounceTimer = nullptr;
    QTimer *m_secondTimer = nullptr;
};

class AccountFilterProxyModel : public QSortFilterProxyModel {
    Q_OBJECT
    Q_PROPERTY(QString filterText READ filterText WRITE setFilterText NOTIFY filterTextChanged)
    Q_PROPERTY(QString statusTab READ statusTab WRITE setStatusTab NOTIFY statusTabChanged)
    Q_PROPERTY(QString tierFilter READ tierFilter WRITE setTierFilter NOTIFY tierFilterChanged)
    Q_PROPERTY(int totalCount READ totalCount NOTIFY countsChanged)
    Q_PROPERTY(int filteredCount READ filteredCount NOTIFY countsChanged)
    Q_PROPERTY(int count READ filteredCount NOTIFY countsChanged)
    Q_PROPERTY(QString sortField READ sortField WRITE setSortField NOTIFY sortFieldChanged)
    Q_PROPERTY(Qt::SortOrder sortOrder READ sortOrder WRITE setSortOrder NOTIFY sortOrderChanged)

public:
    explicit AccountFilterProxyModel(QObject *parent = nullptr);
    ~AccountFilterProxyModel() override = default;

    QString filterText() const { return m_filterText; }
    void setFilterText(const QString &text);

    QString statusTab() const { return m_statusTab; }
    void setStatusTab(const QString &tab);

    QString tierFilter() const { return m_tierFilter; }
    void setTierFilter(const QString &tier);

    int totalCount() const;
    int filteredCount() const;
    Q_INVOKABLE int count() const { return filteredCount(); }

    QString sortField() const { return m_sortField; }
    void setSortField(const QString &field);

    Qt::SortOrder sortOrder() const { return m_sortOrder; }
    void setSortOrder(Qt::SortOrder order);

    void setSourceModel(QAbstractItemModel *sourceModel) override;

    Q_INVOKABLE void setSortRule(const QString &field, Qt::SortOrder order = Qt::DescendingOrder);
    Q_INVOKABLE QVariantMap getFilteredAccount(int row) const;

signals:
    void filterTextChanged(const QString &text);
    void statusTabChanged(const QString &tab);
    void tierFilterChanged(const QString &tier);
    void countsChanged();
    void sortFieldChanged(const QString &field);
    void sortOrderChanged(Qt::SortOrder order);

protected:
    bool filterAcceptsRow(int sourceRow, const QModelIndex &sourceParent) const override;
    bool lessThan(const QModelIndex &sourceLeft, const QModelIndex &sourceRight) const override;

private slots:
    void updateCounts();

private:
    QString m_filterText;
    QString m_statusTab = QStringLiteral("all"); // "all", "usable", "plentiful", "warning", "exhausted"
    QString m_tierFilter;                         // "", "PAID_PRO", "FREE_PRO", "FREE"
    QString m_sortField = QStringLiteral("default");
    Qt::SortOrder m_sortOrder = Qt::DescendingOrder;
};

#endif // MODELS_H
