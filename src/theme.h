#pragma once

#include <QFileSystemWatcher>
#include <QHash>
#include <QObject>
#include <QProcess>
#include <QStringList>
#include <QTimer>

class Theme : public QObject {
    Q_OBJECT

    // Core Omarchy Color & Geometry Tokens
    Q_PROPERTY(QString accent READ accent NOTIFY changed)
    Q_PROPERTY(QString accentForeground READ accentForeground NOTIFY changed)
    Q_PROPERTY(QString background READ background NOTIFY changed)
    Q_PROPERTY(QString surface1 READ surface1 NOTIFY changed)
    Q_PROPERTY(QString surface2 READ surface2 NOTIFY changed)
    Q_PROPERTY(QString surface3 READ surface3 NOTIFY changed)
    Q_PROPERTY(QString text1 READ text1 NOTIFY changed)
    Q_PROPERTY(QString text2 READ text2 NOTIFY changed)
    Q_PROPERTY(QString text3 READ text3 NOTIFY changed)
    Q_PROPERTY(QString text4 READ text4 NOTIFY changed)
    Q_PROPERTY(QString border READ border NOTIFY changed)
    Q_PROPERTY(int radius READ radius NOTIFY changed)

    // Additional Omarchy Shell Tokens
    Q_PROPERTY(QString mode READ mode NOTIFY changed)
    Q_PROPERTY(QString detectedMode READ detectedMode NOTIFY changed)
    Q_PROPERTY(QString selection READ selection NOTIFY changed)
    Q_PROPERTY(QString muted READ muted NOTIFY changed)
    Q_PROPERTY(QString themeMode READ themeMode WRITE setThemeMode NOTIFY themeModeChanged)

    // Omarchy Standard Design System Tokens
    Q_PROPERTY(QString uiFont READ uiFont CONSTANT)
    Q_PROPERTY(QString monoFont READ monoFont CONSTANT)
    Q_PROPERTY(QString canvas READ canvas NOTIFY changed)
    Q_PROPERTY(QString surfaceTop READ surfaceTop NOTIFY changed)
    Q_PROPERTY(QString surfaceBottom READ surfaceBottom NOTIFY changed)
    Q_PROPERTY(QString hairline READ hairline NOTIFY changed)
    Q_PROPERTY(QString controlBorder READ controlBorder NOTIFY changed)
    Q_PROPERTY(int panelRadius READ panelRadius NOTIFY changed)
    Q_PROPERTY(int controlRadius READ controlRadius NOTIFY changed)
    Q_PROPERTY(bool rounded READ rounded NOTIFY changed)
    Q_PROPERTY(QString danger READ danger NOTIFY changed)
    Q_PROPERTY(QString good READ good NOTIFY changed)
    Q_PROPERTY(QString warning READ warning NOTIFY changed)
    Q_PROPERTY(QString dangerText READ dangerText NOTIFY changed)
    Q_PROPERTY(QString goodText READ goodText NOTIFY changed)
    Q_PROPERTY(QString warningText READ warningText NOTIFY changed)
    Q_PROPERTY(QString accentText READ accentText NOTIFY changed)

    // Zebra Striping & Component Slots
    Q_PROPERTY(QString rowEven READ rowEven NOTIFY changed)
    Q_PROPERTY(QString rowOdd READ rowOdd NOTIFY changed)
    Q_PROPERTY(QString trackBg READ trackBg NOTIFY changed)
    Q_PROPERTY(QString pillBg READ pillBg NOTIFY changed)

    // v5.0.0 Row State, Ultra & Badge Tokens (WCAG AA+)
    Q_PROPERTY(QString ultraRowBg READ ultraRowBg NOTIFY changed)
    Q_PROPERTY(QString ultraActiveRowBg READ ultraActiveRowBg NOTIFY changed)
    Q_PROPERTY(QString ultraText READ ultraText NOTIFY changed)
    Q_PROPERTY(QString ultraSubText READ ultraSubText NOTIFY changed)
    Q_PROPERTY(QString ultraActiveText READ ultraActiveText NOTIFY changed)
    Q_PROPERTY(QString activeRowBg READ activeRowBg NOTIFY changed)
    Q_PROPERTY(QString selectedRowBg READ selectedRowBg NOTIFY changed)
    Q_PROPERTY(QString blockedRowBg READ blockedRowBg NOTIFY changed)
    Q_PROPERTY(QString focusRing READ focusRing NOTIFY changed)
    Q_PROPERTY(QString badgeUltraBg READ badgeUltraBg NOTIFY changed)
    Q_PROPERTY(QString badgeUltraFg READ badgeUltraFg NOTIFY changed)
    Q_PROPERTY(QString badgeUltraBorder READ badgeUltraBorder NOTIFY changed)
    Q_PROPERTY(QString badgeProBg READ badgeProBg NOTIFY changed)
    Q_PROPERTY(QString badgeProFg READ badgeProFg NOTIFY changed)
    Q_PROPERTY(QString badgeProBorder READ badgeProBorder NOTIFY changed)
    Q_PROPERTY(QString badgeFreeBg READ badgeFreeBg NOTIFY changed)
    Q_PROPERTY(QString badgeFreeFg READ badgeFreeFg NOTIFY changed)
    Q_PROPERTY(QString badgeFreeBorder READ badgeFreeBorder NOTIFY changed)

public:
    explicit Theme(const QString &currentDirectory = {}, QObject *parent = nullptr, const QString &hyprctl = {});
    ~Theme() override;

    QString accent() const { return m_accent; }
    QString accentForeground() const;
    QString background() const { return m_background; }
    QString surface1() const { return m_surface1; }
    QString surface2() const { return m_surface2; }
    QString surface3() const { return m_surface3; }
    QString text1() const { return m_text1; }
    QString text2() const { return m_text2; }
    QString text3() const { return m_text3; }
    QString text4() const { return m_text4; }
    QString border() const { return m_border; }
    int radius() const { return 0; }

    QString mode() const { return m_mode; }
    QString detectedMode() const { return m_detectedMode; }
    QString selection() const { return m_selection; }
    QString muted() const { return m_muted; }

    QString themeMode() const { return m_themeMode; }
    Q_INVOKABLE void setThemeMode(const QString &mode);

    // Omarchy Standard Getters
    QString uiFont() const { return m_uiFont; }
    QString monoFont() const { return QStringLiteral("JetBrainsMono Nerd Font"); }
    QString canvas() const { return m_canvas.isEmpty() ? m_background : m_canvas; }
    QString surfaceTop() const { return m_surfaceTop; }
    QString surfaceBottom() const { return m_surfaceBottom; }
    QString hairline() const { return m_hairline; }
    QString controlBorder() const { return m_controlBorder; }
    int panelRadius() const { return 0; }
    int controlRadius() const { return 0; }
    bool rounded() const { return false; }
    QString danger() const { return m_danger; }
    QString good() const { return m_good; }
    QString warning() const { return m_warning; }
    QString dangerText() const { return m_dangerText; }
    QString goodText() const { return m_goodText; }
    QString warningText() const { return m_warningText; }
    QString accentText() const { return m_accentText; }

    // Zebra Striping & Component Slots
    QString rowEven() const { return m_rowEven; }
    QString rowOdd() const { return m_rowOdd; }
    QString trackBg() const { return m_trackBg; }
    QString pillBg() const { return m_pillBg; }

    // v5.0.0 Row State, Ultra & Badge Getters
    QString ultraRowBg() const { return m_ultraRowBg; }
    QString ultraActiveRowBg() const { return m_ultraActiveRowBg; }
    QString ultraText() const { return m_ultraText; }
    QString ultraSubText() const { return m_ultraSubText; }
    QString ultraActiveText() const { return m_ultraActiveText; }
    QString activeRowBg() const { return m_activeRowBg; }
    QString selectedRowBg() const { return m_selectedRowBg; }
    QString blockedRowBg() const { return m_blockedRowBg; }
    QString focusRing() const { return m_focusRing; }
    QString badgeUltraBg() const { return m_badgeUltraBg; }
    QString badgeUltraFg() const { return m_badgeUltraFg; }
    QString badgeUltraBorder() const { return m_badgeUltraBorder; }
    QString badgeProBg() const { return m_badgeProBg; }
    QString badgeProFg() const { return m_badgeProFg; }
    QString badgeProBorder() const { return m_badgeProBorder; }
    QString badgeFreeBg() const { return m_badgeFreeBg; }
    QString badgeFreeFg() const { return m_badgeFreeFg; }
    QString badgeFreeBorder() const { return m_badgeFreeBorder; }

    // Canonical Omarchy Color Algorithms
    Q_INVOKABLE static QHash<QString, QString> readColors(const QString &path);
    Q_INVOKABLE static double contrast(const QString &a, const QString &b);
    Q_INVOKABLE static QString mix(const QString &from, const QString &to, double amount);
    Q_INVOKABLE static QString withAlpha(const QString &color, double alpha);
    Q_INVOKABLE static QString readable(const QString &color, const QString &foreground, const QStringList &surfaces, double ratio = 4.5);

    // Static helper for isolated file parsing & testing
    static void parsePalette(const QString &path,
                             QString &mode, QString &accent, QString &selection, QString &muted,
                             QString &background, QString &surface1, QString &surface2, QString &surface3,
                             QString &text1, QString &text2, QString &text3, QString &text4, QString &border);

signals:
    void changed();
    void themeModeChanged();

private:
    void reload();
    void refreshRounding();

    QString m_directory;
    QString m_mode = "dark";
    QString m_themeMode = "system";
    QString m_detectedMode = "dark";
    QString m_accent = "#8BCBB1";
    QString m_selection = "#233F35";
    QString m_muted = "#64887B";
    QString m_background = "#0F1D18";
    QString m_surface1 = "#12221D";
    QString m_surface2 = "#0F1D18";
    QString m_surface3 = "#1B3028";
    QString m_text1 = "#E6F0EA";
    QString m_text2 = "#CEE0D6";
    QString m_text3 = "#91AD9F";
    QString m_text4 = "#64887B";
    QString m_border = "#14E6F0EA";
    int m_radius = 0;

    QString m_uiFont = "sans-serif";
    QString m_canvas = "#0A1410";
    QString m_surfaceTop = "#12221D";
    QString m_surfaceBottom = "#142620";
    QString m_hairline = "#14E6F0EA";
    QString m_controlBorder = "#29E6F0EA";
    QString m_danger = "#D88D91";
    QString m_good = "#8BCBB1";
    QString m_warning = "#DBBC7F";
    QString m_dangerText = "#D88D91";
    QString m_goodText = "#8BCBB1";
    QString m_warningText = "#DBBC7F";
    QString m_accentText = "#8BCBB1";

    QString m_rowEven = "#0F1D18";
    QString m_rowOdd = "#162922";
    QString m_trackBg = "#17E6F0EA";
    QString m_pillBg = "#12E6F0EA";

    QString m_ultraRowBg = "#1A190F";
    QString m_ultraActiveRowBg = "#222013";
    QString m_ultraText = "#F2ECDC";
    QString m_ultraSubText = "#C2B89B";
    QString m_ultraActiveText = "#E7CE8A";
    QString m_activeRowBg = "#152E25";
    QString m_selectedRowBg = "#1F3A30";
    QString m_blockedRowBg = "#201416";
    QString m_focusRing = "#8BCBB1";
    QString m_badgeUltraBg = "#2A2411";
    QString m_badgeUltraFg = "#E7CE8A";
    QString m_badgeUltraBorder = "#9E7C30";
    QString m_badgeProBg = "#172C24";
    QString m_badgeProFg = "#9AD0B9";
    QString m_badgeProBorder = "#41705E";
    QString m_badgeFreeBg = "#18211D";
    QString m_badgeFreeFg = "#95A69E";
    QString m_badgeFreeBorder = "#384740";

    QFileSystemWatcher m_watcher;
    QTimer m_debounce;
    QString m_hyprctl;
};

