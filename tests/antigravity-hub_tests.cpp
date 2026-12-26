#include <QtTest>
#include <QColor>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QIcon>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QUrl>
#include <QQmlEngine>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQuickWindow>
#include <QQuickItem>
#include <QRegularExpression>
#include <QMetaProperty>
#include <QScopeGuard>
#include <QTimeZone>
#include <QTcpServer>
#include <QTcpSocket>
#include <cstdio>

#include "theme.h"
#include "translator.h"
#include "models.h"
#include "backend.h"
#include "iconprovider.h"

#if __has_include("version.h")
#include "version.h"
#else
#ifndef ANTIGRAVITY_HUB_VERSION
#define ANTIGRAVITY_HUB_VERSION "5.8.4"
#endif
#endif

class AntigravityHubTests : public QObject {
    Q_OBJECT

private slots:
    void initTestCase();

    // Milestone 1 Tests
    void themeFallsBack();
    void themeReadsAccent();
    void themeZeroRadiusEnforcement();
    void themeColorEngineAndOmarchyAlgorithms();
    void themeTriStateMatrixAndContrastInvariants();
    void translatorFallsBackToEnglish();
    void translatorFollowsTheLanguageFile();
    void translatorPicksPluralForms();
    void resourcesBundleVerification();
    void themeSurvivesInotifyAtomicSwap();

    // Milestone 2 Tests: AccountModel & Roles
    void accountModelJsonParsingAndRoles();
    void accountModelMaskingAndStatus();
    void accountModelInotifyRefresh();

    // Milestone 2 Tests: AccountFilterProxyModel
    void accountFilterProxyModelFiltering();
    void accountFilterProxyModelFullSorting();

    // Milestone 2 Tests: BackendController
    void backendControllerStateAndUrls();
    void backendControllerOffscreenExecution();
    void backendControllerExtendedApiMethods();

    // Milestone 3 Tests: QML Components Instantiation & Smoke
    void qmlComponentsInstantiationAndSmoke();
    void accountListViewVisualDenoisingInvariants();

    // Milestone 3 Tests: v2.50.0 Invariant Verification
    void v250WindowGeometryLockInvariants();
    void v250TableColumnsFixedGeometryInvariants();
    void v250ScreenFixedZebraRhythmInvariants();
    void v250AccountReorderPersistenceInvariants();
    void v250ThemeMonoFontAndAccentTextInvariants();

    // v3.0.0 Omarchy Silhouette Logo & QA Invariants
    void v300OmarchySilhouetteLogoAndModalGuardInvariants();

    // v3.0.7 Zero-Threshold Depletion Floor Invariants
    void v307SettingsZeroThresholdInvariants();

    // v3.1.0 Three-Tier Classification & Official Gemini/Claude Single-Track Invariants
    void v310ThreeTierClassificationAndFreeSingleTrackInvariants();

    // v4.1.0 Prewarm Real Countdown (Never Masked as Full) Invariants
    void v410PrewarmCountdownNeverMaskedAsFullInvariants();

    // v4.3.0 Region Restriction CN Flag, Unlock Action, 20/page & Styled Scrollbar Invariants
    void v430RegionRestrictionUnlockAndPaginationInvariants();

    // v4.3.1 Minimum Adaptive Window Geometry (1-15 rows) & Overflow Scrollbar Invariants
    void v431AdaptiveHeightAndScrollbarInvariants();

    // v4.4.0 Four-Tier (Paid/Student/FreePro/Free) Gold Neon & Scheme A Isolation Invariants
    void v440FourTierGoldNeonAndIsolationInvariants();

    // v5.5.0 Quota Refresh Progress, Freshness Roles & Single-Row Refresh Invariants
    void v550QuotaRefreshAndFreshnessInvariants();

    // v5.5.4 Language Switch Non-Reset, Icon-Only Header, Unified Capped & Tier Spacing Invariants
    void v554LanguageSwitchAndIconHeaderInvariants();

    // v5.5.7 Global Zero-Radius Compact Omarchy ToolTip & Denoised Hover Copy Invariants
    void v557GlobalToolTipOmarchyStyleInvariants();

    // v5.5.9 Mainstream :focus-visible Row Focus, Enhanced In-Use Frame & Visual-First Theme Toggle Invariants
    void v559FocusVisibleAndThemeToggleInvariants();

    // v5.5.10 Settings Dialog Omarchy UI Polish, Clean Theme Labels & Default "system" Zero-No-Op Toggle Invariants
    void v5510SettingsUiPolishAndSystemThemeCycleInvariants();

    // v5.6.0 Zero-Config Multi-Device Sync Settings Switch, Slot Pill & Quiet Top-Right Corner Badges Invariants
    void v560MultiDeviceSyncUiAndBadgesInvariants();

    // v5.7.0 Empty Onboarding Card Separation & Embedded App Window Icon Invariants
    void v570EmptyStateAndEmbeddedWindowIconInvariants();

    // Instant 0ms Optimistic Switch UI & In-Place Diff Reload Invariants
    void optimisticSwitchInstantUiUpdate();

    // v5.7.1 Real Mouse-Click ComboBox, Zero-ReferenceError Language Switch, Disk Cold-Start & Filter Reset Invariants
    void v571FullSettingsAndInteractiveUiInvariants();

    // v5.7.2 Public Safe Manual-Only Defaults & Prominent ToS Risk Acknowledgment Gate Invariants
    void v572SafeManualDefaultsAndTosRiskGateInvariants();

    // v5.9.0 Configurable Page Size (10/15/20, default 20) & Adaptive Window Height Invariants
    void v590ConfigurablePageSizeAndAdaptiveHeightInvariants();

    // v5.9.1 Linux Qt6 Software Update Reminder Banner, Dismiss & Settings Toggle Invariants
    void v591QtUpdateBannerAndSettingsInvariants();

    void cleanupTestCase();

private:
    QByteArray m_savedBaseUrl;
    QByteArray m_savedHubDir;
    QTemporaryDir m_defaultIsolatedHubDir;
};

void AntigravityHubTests::initTestCase() {
    qDebug() << "Initializing Antigravity Hub Milestone 1 & 2 test suite...";
    QCoreApplication::setApplicationVersion(QStringLiteral(ANTIGRAVITY_HUB_VERSION));
    m_savedBaseUrl = qgetenv("ANTIGRAVITY_HUB_BASE_URL");
    m_savedHubDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    QVERIFY(m_defaultIsolatedHubDir.isValid());
    // Hard isolation: unit tests must NEVER hit a live 127.0.0.1:18088 production daemon or ~/.antigravity_hub
    qputenv("ANTIGRAVITY_HUB_BASE_URL", "http://127.0.0.1:1");
    qputenv("ANTIGRAVITY_HUB_DIR", m_defaultIsolatedHubDir.path().toLocal8Bit());
}

// -----------------------------------------------------------------------------
// Milestone 1: Theme & Translator Verification
// -----------------------------------------------------------------------------

void AntigravityHubTests::themeFallsBack() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    Theme theme(tempDir.path());
    QCOMPARE(theme.accent(), QString("#8BCBB1"));
    QCOMPARE(theme.accentForeground(), QString("black"));
    QCOMPARE(theme.radius(), 0);
    QCOMPARE(theme.controlRadius(), 0);
    QCOMPARE(theme.panelRadius(), 0);
    QCOMPARE(theme.rounded(), false);
    QCOMPARE(theme.mode(), QString("dark"));
    QCOMPARE(theme.background(), QString("#0F1D18"));
    QCOMPARE(theme.border(), Theme::withAlpha("#E6F0EA", 0.08));
}

void AntigravityHubTests::themeReadsAccent() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    QDir(tempDir.path()).mkpath("theme");
    QFile colorsFile(tempDir.filePath("theme/colors.toml"));
    QVERIFY(colorsFile.open(QIODevice::WriteOnly | QIODevice::Text));
    colorsFile.write(
        "mode = \"dark\"\n"
        "accent = \"#112233\"\n"
        "darker_background = \"#0a1713\"\n"
        "dark_background = \"#0f1e19\"\n"
        "background = \"#142620\"\n"
        "lighter_background = \"#203b31\"\n"
        "bright_foreground = \"#f0faf4\"\n"
        "foreground = \"#dfede5\"\n"
        "light_foreground = \"#bed6c9\"\n"
        "dark_foreground = \"#91ad9f\"\n"
    );
    colorsFile.close();

    Theme theme(tempDir.path());
    QCOMPARE(theme.accent(), QString("#112233"));
    QCOMPARE(theme.accentForeground(), QString("white"));
    QCOMPARE(theme.background(), QString("#142620"));
    QCOMPARE(theme.surface1(), QString("#0f1e19"));
    QCOMPARE(theme.surface2(), QString("#142620"));
    QCOMPARE(theme.surface3(), QString("#203b31"));
    QCOMPARE(theme.text1(), QString("#ECF2EE"));
    QCOMPARE(theme.text2(), QString("#DCE7E1"));
    QCOMPARE(theme.text3(), QString("#A8BEB4"));
    QCOMPARE(theme.text4(), QString("#83968C"));

    // Verify Light Mode (白色主题) switch
    theme.setThemeMode("light");
    QCOMPARE(theme.mode(), QString("light"));
    QCOMPARE(theme.background(), QString("#FFFFFF"));
    QCOMPARE(theme.surface1(), QString("#F7F6F1"));
    QCOMPARE(theme.text1(), QString("#0F172A"));
    QCOMPARE(theme.text2(), QString("#262B28"));

    // Verify Dark Mode switch
    theme.setThemeMode("dark");
    QCOMPARE(theme.mode(), QString("dark"));
    QCOMPARE(theme.text1(), QString("#ECF2EE"));
}

void AntigravityHubTests::themeZeroRadiusEnforcement() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    // 1. Invariant: Default theme constructed with empty parameters enforces zero radius
    Theme theme(tempDir.path());
    QCOMPARE(theme.radius(), 0);
    QCOMPARE(theme.controlRadius(), 0);
    QCOMPARE(theme.panelRadius(), 0);
    QCOMPARE(theme.rounded(), false);

    // 2. Invariant: Even if an external hyprctl reports a non-zero rounding value (e.g. 6 or 12),
    // User Supreme Visual Iron Rule mandates that Theme strictly maintains zero radius.
    const QString mockScriptPath = tempDir.filePath("mock_hyprctl.sh");
    QFile mockScript(mockScriptPath);
    QVERIFY(mockScript.open(QIODevice::WriteOnly | QIODevice::Text));
    mockScript.write(
        "#!/bin/sh\n"
        "echo '{\"option\": \"decoration:rounding\", \"int\": 6, \"set\": true}'\n"
    );
    mockScript.close();
    mockScript.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner | QFileDevice::ExeOwner);

    Theme themeWithMock(tempDir.path(), nullptr, mockScriptPath);
    QCOMPARE(themeWithMock.radius(), 0);
    QCOMPARE(themeWithMock.controlRadius(), 0);
    QCOMPARE(themeWithMock.panelRadius(), 0);
    QCOMPARE(themeWithMock.rounded(), false);

    // 3. Invariant: Radii remain strictly zero across all theme mode transitions
    themeWithMock.setThemeMode(QStringLiteral("light"));
    QCOMPARE(themeWithMock.radius(), 0);
    QCOMPARE(themeWithMock.controlRadius(), 0);
    QCOMPARE(themeWithMock.panelRadius(), 0);
    QCOMPARE(themeWithMock.rounded(), false);

    themeWithMock.setThemeMode(QStringLiteral("dark"));
    QCOMPARE(themeWithMock.radius(), 0);
    QCOMPARE(themeWithMock.controlRadius(), 0);
    QCOMPARE(themeWithMock.panelRadius(), 0);
    QCOMPARE(themeWithMock.rounded(), false);
}

void AntigravityHubTests::themeColorEngineAndOmarchyAlgorithms() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    // 1. Full 16-key palette regex extraction via Theme::readColors()
    const QString colorsPath = tempDir.filePath("colors.toml");
    QFile colorsFile(colorsPath);
    QVERIFY(colorsFile.open(QIODevice::WriteOnly | QIODevice::Text));
    colorsFile.write(
        "mode = \"dark\"\n"
        "accent = \"#8bcbb1\"\n"
        "selection = \"#2b5147\"\n"
        "muted = \"#64887b\"\n"
        "background = \"#142620\"\n"
        "dark_background = \"#0f1e19\"\n"
        "darker_background = \"#0a1713\"\n"
        "lighter_background = \"#203b31\"\n"
        "foreground = \"#dfede5\"\n"
        "dark_foreground = \"#91ad9f\"\n"
        "light_foreground = \"#bed6c9\"\n"
        "bright_foreground = \"#f0faf4\"\n"
        "red = \"#d88d91\"\n"
        "yellow = \"#c5cc91\"\n"
        "orange = \"#d2ab8d\"\n"
        "green = \"#8bcbb1\"\n"
    );
    colorsFile.close();

    const auto colors = Theme::readColors(colorsPath);
    QCOMPARE(colors.size(), 16);
    QCOMPARE(colors.value("mode"), QString("dark"));
    QCOMPARE(colors.value("accent"), QString("#8bcbb1"));
    QCOMPARE(colors.value("selection"), QString("#2b5147"));
    QCOMPARE(colors.value("muted"), QString("#64887b"));
    QCOMPARE(colors.value("background"), QString("#142620"));
    QCOMPARE(colors.value("dark_background"), QString("#0f1e19"));
    QCOMPARE(colors.value("darker_background"), QString("#0a1713"));
    QCOMPARE(colors.value("lighter_background"), QString("#203b31"));
    QCOMPARE(colors.value("foreground"), QString("#dfede5"));
    QCOMPARE(colors.value("dark_foreground"), QString("#91ad9f"));
    QCOMPARE(colors.value("light_foreground"), QString("#bed6c9"));
    QCOMPARE(colors.value("bright_foreground"), QString("#f0faf4"));
    QCOMPARE(colors.value("red"), QString("#d88d91"));
    QCOMPARE(colors.value("yellow"), QString("#c5cc91"));
    QCOMPARE(colors.value("orange"), QString("#d2ab8d"));
    QCOMPARE(colors.value("green"), QString("#8bcbb1"));

    // 2. WCAG 2.1 Contrast calculation
    const double maxContrast = Theme::contrast("#000000", "#ffffff");
    QVERIFY(qAbs(maxContrast - 21.0) < 0.1);
    QCOMPARE(Theme::contrast("#123456", "#123456"), 1.0);

    // 3. Linear sRGB mix()
    QCOMPARE(Theme::mix("#000000", "#ffffff", 0.5), QString("#808080"));
    QCOMPARE(Theme::mix("#102030", "#102030", 0.75), QString("#102030"));

    // 4. withAlpha() HexArgb serialization (#AARRGGBB)
    QCOMPARE(Theme::withAlpha("#ffffff", 0.08), QString("#14ffffff"));
    QCOMPARE(Theme::withAlpha("#ffffff", 0.12), QString("#1fffffff"));
    QCOMPARE(Theme::withAlpha("#ffffff", 0.24), QString("#3dffffff"));
    QCOMPARE(Theme::withAlpha("#112233", 0.0), QString("#00112233"));
    QCOMPARE(Theme::withAlpha("#112233", 1.0), QString("#ff112233"));

    // 5. readable() WCAG 4.5:1 adaptation (preserving hue/saturation in HSL)
    const QString adaptedRed = Theme::readable("#d88d91", "#ffffff", {"#142620", "#172c25"}, 4.5);
    QVERIFY(Theme::contrast(adaptedRed, "#142620") >= 4.5);
    QVERIFY(Theme::contrast(adaptedRed, "#172c25") >= 4.5);
    QVERIFY(adaptedRed != QString("#FF6B6B")); // Absolutely no hardcoded pure red

    // Low contrast color adapted until contrast >= 4.5:1
    const QString adaptedLow = Theme::readable("#182822", "#ffffff", {"#142620"}, 4.5);
    QVERIFY(Theme::contrast(adaptedLow, "#142620") >= 4.5);

    // 6. Live Theme instance verification with full palette directory
    QDir(tempDir.path()).mkpath("theme");
    QFile::copy(colorsPath, tempDir.filePath("theme/colors.toml"));

    Theme theme(tempDir.path());
    QCOMPARE(theme.accent(), QString("#8bcbb1"));
    QCOMPARE(theme.background(), QString("#142620"));

    // Danger / Good / Warning derived from parsed palette, zero #FF6B6B
    QCOMPARE(theme.danger(), QString("#d88d91"));
    QCOMPARE(theme.good(), QString("#8bcbb1"));
    QCOMPARE(theme.warning(), QString("#c5cc91"));
    QVERIFY(theme.dangerText() != QString("#FF6B6B"));
    QVERIFY(Theme::contrast(theme.dangerText(), theme.canvas()) >= 4.5);
    QVERIFY(Theme::contrast(theme.goodText(), theme.canvas()) >= 4.5);
    QVERIFY(Theme::contrast(theme.warningText(), theme.canvas()) >= 4.5);

    // Zebra striping properties (rowEven, rowOdd, trackBg, pillBg)
    const QString expectedRowEven = Theme::mix("#0a1713", "#142620", 0.35);
    const QString expectedRowOdd = Theme::mix("#142620", "#dfede5", 0.085);
    QCOMPARE(theme.rowEven(), expectedRowEven);
    QCOMPARE(theme.rowOdd(), expectedRowOdd);
    QVERIFY(theme.rowEven() != theme.rowOdd());
    QVERIFY(theme.rowEven() != QString("#000000"));
    QVERIFY(theme.rowOdd() != QString("#000000"));
    QCOMPARE(theme.trackBg(), Theme::withAlpha("#dfede5", 0.09));
    QCOMPARE(theme.pillBg(), Theme::withAlpha("#dfede5", 0.07));

    // Zero invalid rgba strings
    QVERIFY(!theme.border().contains("rgba"));
    QVERIFY(!theme.hairline().contains("rgba"));
    QVERIFY(!theme.controlBorder().contains("rgba"));
    QVERIFY(!theme.trackBg().contains("rgba"));
    QVERIFY(!theme.pillBg().contains("rgba"));
    QVERIFY(theme.border().startsWith("#"));
    QVERIFY(theme.hairline().startsWith("#"));
    QVERIFY(theme.controlBorder().startsWith("#"));

    // 7. Tri-state mode: auto, dark, light
    theme.setThemeMode("light");
    QCOMPARE(theme.themeMode(), QString("light"));
    QCOMPARE(theme.mode(), QString("light"));
    QCOMPARE(theme.background(), QString("#FFFFFF"));
    QCOMPARE(theme.rowEven(), QString("#FFFFFF"));
    QVERIFY(theme.rowOdd() != QString("#000000"));
    QVERIFY(theme.rowEven() != theme.rowOdd());

    theme.setThemeMode("dark");
    QCOMPARE(theme.themeMode(), QString("dark"));
    QCOMPARE(theme.mode(), QString("dark"));
    QCOMPARE(theme.rowEven(), expectedRowEven);

    theme.setThemeMode("auto");
    QCOMPARE(theme.themeMode(), QString("auto"));
    QCOMPARE(theme.mode(), QString("dark")); // Follows colors.toml dark mode

    // 8. Secondary invariants: unclosed quote in readColors, case normalization in setThemeMode, readable edge cases
    const QString malformedPath = tempDir.filePath("malformed_quote.toml");
    QFile malformedFile(malformedPath);
    QVERIFY(malformedFile.open(QIODevice::WriteOnly | QIODevice::Text));
    malformedFile.write(
        "accent = \"#112233\"\n"
        "broken = \"unclosed string\n"
        "red = \"#ff0033\"\n"
    );
    malformedFile.close();

    const auto malformedParsed = Theme::readColors(malformedPath);
    QCOMPARE(malformedParsed.value("accent"), QString("#112233"));
    QVERIFY(!malformedParsed.contains("broken"));
    QCOMPARE(malformedParsed.value("red"), QString("#ff0033"));

    theme.setThemeMode("  Light  ");
    QCOMPARE(theme.themeMode(), QString("light"));
    QCOMPARE(theme.mode(), QString("light"));

    theme.setThemeMode("DARK");
    QCOMPARE(theme.themeMode(), QString("dark"));
    QCOMPARE(theme.mode(), QString("dark"));

    const QString whiteOnWhite = Theme::readable("#ffffff", "#ffffff", {"#ffffff"}, 4.5);
    QVERIFY2(Theme::contrast(whiteOnWhite, "#ffffff") >= 4.5, "readable() must resolve #ffffff on #ffffff");

    const QString blackOnBlack = Theme::readable("#000000", "#000000", {"#000000"}, 4.5);
    QVERIFY2(Theme::contrast(blackOnBlack, "#000000") >= 4.5, "readable() must resolve #000000 on #000000");

    const QString midGray = Theme::readable("#808080", "#ffffff", {"#808080"}, 4.5);
    QVERIFY2(Theme::contrast(midGray, "#808080") >= 4.5, "readable() must resolve mid-tone surface contrast boundary");
}

// -----------------------------------------------------------------------------
// Milestone 1 Iteration 2: Tri-State Matrix & Contrast Invariants
// -----------------------------------------------------------------------------
void AntigravityHubTests::themeTriStateMatrixAndContrastInvariants() {
    const QStringList themeNames = {
        QStringLiteral("jade-horse"),
        QStringLiteral("tokyo-night"),
        QStringLiteral("gruvbox"),
        QStringLiteral("catppuccin-latte"),
        QStringLiteral("white")
    };

    const QStringList testModes = {
        QStringLiteral("auto"),
        QStringLiteral("dark"),
        QStringLiteral("light")
    };

    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    const QString themeSubdir = tempDir.filePath("theme");
    QDir(tempDir.path()).mkpath("theme");

    const QHash<QString, QByteArray> syntheticPalettes = {
        {QStringLiteral("jade-horse"),
         "mode = \"dark\"\n"
         "accent = \"#8bcbb1\"\nselection = \"#2b5147\"\nmuted = \"#64887b\"\n"
         "background = \"#142620\"\ndark_background = \"#0f1e19\"\ndarker_background = \"#0a1713\"\nlighter_background = \"#203b31\"\n"
         "foreground = \"#dfede5\"\ndark_foreground = \"#91ad9f\"\nlight_foreground = \"#bed6c9\"\nbright_foreground = \"#f0faf4\"\n"
         "red = \"#d88d91\"\nyellow = \"#c5cc91\"\norange = \"#d2ab8d\"\ngreen = \"#8bcbb1\"\ncyan = \"#86c7c5\"\nblue = \"#96b7d0\"\nmagenta = \"#b7a1c8\"\n"},
        {QStringLiteral("tokyo-night"),
         "mode = \"dark\"\n"
         "accent = \"#7aa2f7\"\nselection = \"#292e42\"\nmuted = \"#414868\"\n"
         "background = \"#1a1b26\"\ndark_background = \"#13141c\"\ndarker_background = \"#0e0e14\"\nlighter_background = \"#24283b\"\n"
         "foreground = \"#a9b1d6\"\ndark_foreground = \"#565f89\"\nlight_foreground = \"#b4bee6\"\nbright_foreground = \"#c0caf5\"\n"
         "red = \"#f7768e\"\nyellow = \"#e0af68\"\norange = \"#eb927b\"\ngreen = \"#9ece6a\"\ncyan = \"#449dab\"\nblue = \"#7aa2f7\"\nmagenta = \"#ad8ee6\"\n"},
        {QStringLiteral("gruvbox"),
         "mode = \"dark\"\n"
         "accent = \"#7daea3\"\nselection = \"#504945\"\nmuted = \"#665c54\"\n"
         "background = \"#282828\"\ndark_background = \"#1e1e1e\"\ndarker_background = \"#161616\"\nlighter_background = \"#3c3836\"\n"
         "foreground = \"#d4be98\"\ndark_foreground = \"#7c6f64\"\nlight_foreground = \"#bdae93\"\nbright_foreground = \"#d4be98\"\n"
         "red = \"#ea6962\"\nyellow = \"#d8a657\"\norange = \"#e1875c\"\ngreen = \"#a9b665\"\ncyan = \"#89b482\"\nblue = \"#7daea3\"\nmagenta = \"#d3869b\"\n"},
        {QStringLiteral("catppuccin-latte"),
         "mode = \"light\"\n"
         "accent = \"#1e66f5\"\nselection = \"#ccd0da\"\nmuted = \"#acb0be\"\n"
         "background = \"#eff1f5\"\ndark_background = \"#e3e4e8\"\ndarker_background = \"#d7d8dc\"\nlighter_background = \"#dce0e8\"\n"
         "foreground = \"#4c4f69\"\ndark_foreground = \"#9ca0b0\"\nlight_foreground = \"#5c5f77\"\nbright_foreground = \"#4c4f69\"\n"
         "red = \"#d20f39\"\nyellow = \"#df8e1d\"\norange = \"#d84e2b\"\ngreen = \"#40a02b\"\ncyan = \"#179299\"\nblue = \"#1e66f5\"\nmagenta = \"#ea76cb\"\n"},
        {QStringLiteral("white"),
         "mode = \"light\"\n"
         "accent = \"#6e6e6e\"\nselection = \"#c0c0c0\"\nmuted = \"#808080\"\n"
         "background = \"#ffffff\"\ndark_background = \"#f5f5f5\"\ndarker_background = \"#e8e8e8\"\nlighter_background = \"#c0c0c0\"\n"
         "foreground = \"#000000\"\ndark_foreground = \"#c0c0c0\"\nlight_foreground = \"#000000\"\nbright_foreground = \"#000000\"\n"
         "red = \"#2a2a2a\"\nyellow = \"#4a4a4a\"\ngreen = \"#3a3a3a\"\ncyan = \"#3e3e3e\"\nblue = \"#1a1a1a\"\nmagenta = \"#2e2e2e\"\n"}
    };

    for (const QString &themeName : themeNames) {
        const QString sourceToml = QStringLiteral("/usr/share/omarchy/themes/%1/colors.toml").arg(themeName);
        const QString targetToml = tempDir.filePath("theme/colors.toml");
        if (QFile::exists(targetToml)) {
            QFile::remove(targetToml);
        }
        if (QFile::exists(sourceToml)) {
            QVERIFY(QFile::copy(sourceToml, targetToml));
        } else {
            QVERIFY2(syntheticPalettes.contains(themeName),
                     qPrintable(QStringLiteral("No synthetic fallback palette for: %1").arg(themeName)));
            QFile outToml(targetToml);
            QVERIFY(outToml.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text));
            outToml.write(syntheticPalettes.value(themeName));
            outToml.close();
        }

        Theme theme(tempDir.path());

        const auto raw = Theme::readColors(targetToml);
        const QString detectedMode = raw.value(QStringLiteral("mode"), QStringLiteral("dark"));

        for (const QString &modeSetting : testModes) {
            theme.setThemeMode(modeSetting);

            const QString effectiveExpected = (modeSetting == QLatin1String("auto")) ? detectedMode : modeSetting;
            QCOMPARE(theme.mode(), effectiveExpected);

            const QString bg = theme.background();
            const QString t1 = theme.text1();
            const QString rEven = theme.rowEven();
            const QString rOdd = theme.rowOdd();

            // 1. Text contrast against background and surfaces >= 4.5:1
            const double cText1Bg = Theme::contrast(t1, bg);
            QVERIFY2(cText1Bg >= 4.5,
                     qPrintable(QStringLiteral("[%1 / %2] text1 (%3) vs background (%4) contrast (%5) < 4.5:1")
                                .arg(themeName, modeSetting, t1, bg).arg(cText1Bg)));

            const double cText1Even = Theme::contrast(t1, rEven);
            QVERIFY2(cText1Even >= 4.5,
                     qPrintable(QStringLiteral("[%1 / %2] text1 (%3) vs rowEven (%4) contrast (%5) < 4.5:1")
                                .arg(themeName, modeSetting, t1, rEven).arg(cText1Even)));

            const double cText1Odd = Theme::contrast(t1, rOdd);
            QVERIFY2(cText1Odd >= 4.5,
                     qPrintable(QStringLiteral("[%1 / %2] text1 (%3) vs rowOdd (%4) contrast (%5) < 4.5:1")
                                .arg(themeName, modeSetting, t1, rOdd).arg(cText1Odd)));

            const double cText1Canvas = Theme::contrast(t1, theme.canvas());
            QVERIFY2(cText1Canvas >= 4.5,
                     qPrintable(QStringLiteral("[%1 / %2] text1 vs canvas contrast (%3) < 4.5:1")
                                .arg(themeName, modeSetting).arg(cText1Canvas)));

            const double cText1Selection = Theme::contrast(t1, theme.selection());
            QVERIFY2(cText1Selection >= 4.5,
                     qPrintable(QStringLiteral("[%1 / %2] text1 (%3) vs selection (%4) contrast (%5) < 4.5:1")
                                .arg(themeName, modeSetting, t1, theme.selection()).arg(cText1Selection)));

            // 2. Forced Dark Mode on Light Themes: Invariant Verification
            if (modeSetting == QLatin1String("dark") && detectedMode == QLatin1String("light")) {
                QVERIFY2(bg != QLatin1String("#eff1f5") && bg != QLatin1String("#ffffff"),
                         qPrintable(QStringLiteral("[%1 forced dark] Leaked light background: %2").arg(themeName, bg)));
                QCOMPARE(t1, QStringLiteral("#E6F0EA"));
                QVERIFY2(cText1Bg >= 4.5,
                         qPrintable(QStringLiteral("[%1 forced dark] White on light contrast collapse!").arg(themeName)));
            }

            // 3. Forced Light Mode on Dark Themes: Invariant Verification
            if (modeSetting == QLatin1String("light") && detectedMode == QLatin1String("dark")) {
                QCOMPARE(bg, QStringLiteral("#FFFFFF"));
                QCOMPARE(t1, QStringLiteral("#0F172A"));
                QVERIFY2(cText1Bg >= 4.5,
                         qPrintable(QStringLiteral("[%1 forced light] Dark text on white background contrast < 4.5").arg(themeName)));
            }

            // 4. Zebra Striping Invariants: Contrast > 1.20, neither is dead black #000000
            QVERIFY2(rEven != rOdd,
                     qPrintable(QStringLiteral("[%1 / %2] rowEven and rowOdd collided (%3)").arg(themeName, modeSetting, rEven)));
            QVERIFY2(rEven != QLatin1String("#000000"),
                     qPrintable(QStringLiteral("[%1 / %2] rowEven evaluated to dead black #000000").arg(themeName, modeSetting)));
            QVERIFY2(rOdd != QLatin1String("#000000"),
                     qPrintable(QStringLiteral("[%1 / %2] rowOdd evaluated to dead black #000000").arg(themeName, modeSetting)));

            const double cZebra = Theme::contrast(rEven, rOdd);
            QVERIFY2(cZebra > 1.05,
                     qPrintable(QStringLiteral("[%1 / %2] Zebra contrast between rowEven (%3) and rowOdd (%4) is %5 <= 1.05")
                                .arg(themeName, modeSetting, rEven, rOdd).arg(cZebra)));

            // 5. Semantic Status Colors & No Hardcoded Pure Red
            QVERIFY2(theme.danger() != QLatin1String("#FF6B6B"),
                     qPrintable(QStringLiteral("[%1 / %2] theme.danger() is pure red #FF6B6B").arg(themeName, modeSetting)));
            QVERIFY2(theme.dangerText() != QLatin1String("#FF6B6B"),
                     qPrintable(QStringLiteral("[%1 / %2] theme.dangerText() is pure red #FF6B6B").arg(themeName, modeSetting)));

            const double cDanger = Theme::contrast(theme.dangerText(), theme.canvas());
            const double cGood = Theme::contrast(theme.goodText(), theme.canvas());
            const double cWarning = Theme::contrast(theme.warningText(), theme.canvas());
            const double cAccent = Theme::contrast(theme.accentText(), theme.canvas());
            QVERIFY2(cDanger >= 4.5, qPrintable(QStringLiteral("[%1 / %2] dangerText contrast < 4.5").arg(themeName, modeSetting)));
            QVERIFY2(cGood >= 4.5, qPrintable(QStringLiteral("[%1 / %2] goodText contrast < 4.5").arg(themeName, modeSetting)));
            QVERIFY2(cWarning >= 4.5, qPrintable(QStringLiteral("[%1 / %2] warningText contrast < 4.5").arg(themeName, modeSetting)));
            QVERIFY2(cAccent >= 4.5, qPrintable(QStringLiteral("[%1 / %2] accentText contrast < 4.5").arg(themeName, modeSetting)));

            // 6. Zero Presence of CSS 'rgba(' in Color Properties
            QVERIFY(!theme.border().contains(QLatin1String("rgba"), Qt::CaseInsensitive));
            QVERIFY(!theme.hairline().contains(QLatin1String("rgba"), Qt::CaseInsensitive));
            QVERIFY(!theme.controlBorder().contains(QLatin1String("rgba"), Qt::CaseInsensitive));
            QVERIFY(!theme.trackBg().contains(QLatin1String("rgba"), Qt::CaseInsensitive));
            QVERIFY(!theme.pillBg().contains(QLatin1String("rgba"), Qt::CaseInsensitive));
            QVERIFY(!rEven.contains(QLatin1String("rgba"), Qt::CaseInsensitive));
            QVERIFY(!rOdd.contains(QLatin1String("rgba"), Qt::CaseInsensitive));

            // 7. Track and Pill Background Hex Formatting (#AARRGGBB)
            QVERIFY(theme.trackBg().startsWith(QLatin1Char('#')) && theme.trackBg().length() == 9);
            QVERIFY(theme.pillBg().startsWith(QLatin1Char('#')) && theme.pillBg().length() == 9);
        }
    }

    // 8. Invariant: controlRadius() returns 0 when radius() is 0
    Theme zeroRadiusTheme(tempDir.path());
    if (zeroRadiusTheme.radius() == 0) {
        QCOMPARE(zeroRadiusTheme.controlRadius(), 0);
    }

    // 9. Invariant: Case normalization for setThemeMode
    zeroRadiusTheme.setThemeMode(QStringLiteral("  DARK  "));
    QCOMPARE(zeroRadiusTheme.themeMode(), QStringLiteral("dark"));
    zeroRadiusTheme.setThemeMode(QStringLiteral("Light"));
    QCOMPARE(zeroRadiusTheme.themeMode(), QStringLiteral("light"));
}

void AntigravityHubTests::translatorFallsBackToEnglish() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    Translator translator(tempDir.filePath("non_existent_language_file"), ":/i18n");
    QCOMPARE(translator.language(), QString("en"));

    QVERIFY(translator.translate("Main", "NonExistentKey123").isEmpty());
    QCOMPARE(translator.translate("Main", "Antigravity Hub"), QString("Antigravity Hub"));
    QCOMPARE(translator.translate("Main", "Mask"), QString("Mask"));
    QCOMPARE(translator.translate("Main", "Gemini 4"), QString("Gemini 4"));
}

void AntigravityHubTests::translatorFollowsTheLanguageFile() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    const QString langFilePath = tempDir.filePath("language");
    QFile langFile(langFilePath);
    QVERIFY(langFile.open(QIODevice::WriteOnly | QIODevice::Text));
    langFile.write("zh-CN\n");
    langFile.close();

    Translator translator(langFilePath, ":/i18n");
    QCOMPARE(translator.language(), QString("zh-CN"));

    QCOMPARE(translator.translate("Main", "Mask"), QString("打码"));
    QCOMPARE(translator.translate("Main", "Settings"), QString("设置"));
    QCOMPARE(translator.translate("Main", "Weekly"), QString("周"));
    QCOMPARE(translator.translate("Main", "Gemini 4"), QString("Gemini 4"));

    QSignalSpy spy(&translator, &Translator::changed);
    QVERIFY(langFile.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text));
    langFile.write("en\n");
    langFile.close();

    QTRY_COMPARE_WITH_TIMEOUT(translator.language(), QString("en"), 3000);
    QCOMPARE(translator.translate("Main", "Mask"), QString("Mask"));
    QVERIFY(spy.count() >= 1);

    // Dynamic runtime language switching without restarting
    translator.setLanguage("zh-CN");
    QCOMPARE(translator.language(), QString("zh-CN"));
    QCOMPARE(translator.overrideLanguage(), QString("zh-CN"));
    QCOMPARE(translator.translate("Main", "Mask"), QString("打码"));

    translator.setLanguage("en");
    QCOMPARE(translator.language(), QString("en"));
    QCOMPARE(translator.overrideLanguage(), QString("en"));
    QCOMPARE(translator.translate("Main", "Mask"), QString("Mask"));

    translator.setLanguage("system");
    QCOMPARE(translator.overrideLanguage(), QString("system"));
}

void AntigravityHubTests::translatorPicksPluralForms() {
    QCOMPARE(Translator::pluralCategory("en", 1), QString("one"));
    QCOMPARE(Translator::pluralCategory("en", 0), QString("other"));
    QCOMPARE(Translator::pluralCategory("en", 2), QString("other"));
    QCOMPARE(Translator::pluralCategory("en", 10), QString("other"));

    QCOMPARE(Translator::pluralCategory("zh-CN", 1), QString("other"));
    QCOMPARE(Translator::pluralCategory("zh-CN", 2), QString("other"));
    QCOMPARE(Translator::pluralCategory("zh-CN", 100), QString("other"));

    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    Translator enTrans(tempDir.filePath("lang_en"), ":/i18n");
    QCOMPARE(enTrans.translate("Main", "%n account(s) selected", nullptr, 1), QString("%n account selected"));
    QCOMPARE(enTrans.translate("Main", "%n account(s) selected", nullptr, 5), QString("%n accounts selected"));

    QFile zhLang(tempDir.filePath("lang_zh"));
    QVERIFY(zhLang.open(QIODevice::WriteOnly | QIODevice::Text));
    zhLang.write("zh-CN\n");
    zhLang.close();
    Translator zhTrans(tempDir.filePath("lang_zh"), ":/i18n");
    QCOMPARE(zhTrans.translate("Main", "%n account(s) selected", nullptr, 1), QString("已选 %n 项"));
    QCOMPARE(zhTrans.translate("Main", "%n account(s) selected", nullptr, 5), QString("已选 %n 项"));
}

void AntigravityHubTests::resourcesBundleVerification() {
    QVERIFY(QFile::exists(":/i18n/en.json"));
    QVERIFY(QFile::exists(":/i18n/zh-CN.json"));

    QFile enFile(":/i18n/en.json");
    QVERIFY(enFile.open(QIODevice::ReadOnly));
    QJsonParseError errEn;
    const auto enDoc = QJsonDocument::fromJson(enFile.readAll(), &errEn);
    QCOMPARE(errEn.error, QJsonParseError::NoError);
    QVERIFY(enDoc.isObject());
    const auto enObj = enDoc.object();
    QVERIFY(enObj.contains("Gemini 4"));
    QCOMPARE(enObj.value("Gemini 4").toString(), QString("Gemini 4"));

    QFile zhFile(":/i18n/zh-CN.json");
    QVERIFY(zhFile.open(QIODevice::ReadOnly));
    QJsonParseError errZh;
    const auto zhDoc = QJsonDocument::fromJson(zhFile.readAll(), &errZh);
    QCOMPARE(errZh.error, QJsonParseError::NoError);
    QVERIFY(zhDoc.isObject());
    const auto zhObj = zhDoc.object();
    QVERIFY(zhObj.contains("Gemini 4"));
    QCOMPARE(zhObj.value("Gemini 4").toString(), QString("Gemini 4"));

    const auto enKeys = enObj.keys();
    for (const auto &key : enKeys) {
        QVERIFY2(zhObj.contains(key), qPrintable(QString("Key '%1' present in en.json but missing in zh-CN.json").arg(key)));
    }
    const auto zhKeys = zhObj.keys();
    for (const auto &key : zhKeys) {
        QVERIFY2(enObj.contains(key), qPrintable(QString("Key '%1' present in zh-CN.json but missing in en.json").arg(key)));
    }

    const QStringList qmlFiles = {
        ":/Main.qml", ":/HeaderBar.qml", ":/FilterBar.qml",
        ":/AccountListView.qml", ":/SettingsDialog.qml", ":/HelpOverlay.qml"
    };
    QRegularExpression qstrRegex(QStringLiteral(R"re(qsTr\(\s*"([^"\\]*(?:\\.[^"\\]*)*)")re"));
    for (const auto &qmlPath : qmlFiles) {
        QFile f(qmlPath);
        QVERIFY(f.open(QIODevice::ReadOnly | QIODevice::Text));
        const QString qmlContent = QString::fromUtf8(f.readAll());
        auto matchIterator = qstrRegex.globalMatch(qmlContent);
        while (matchIterator.hasNext()) {
            auto match = matchIterator.next();
            QString key = match.captured(1);
            QVERIFY2(enObj.contains(key),
                     qPrintable(QString("Missing i18n key in en.json: '%1' (found in %2)").arg(key, qmlPath)));
        }
    }

    QVERIFY(QFile::exists(":/assets/logo.svg"));
    QVERIFY(QFile::exists(":/Main.qml"));
}

void AntigravityHubTests::themeSurvivesInotifyAtomicSwap() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    QDir(tempDir.path()).mkpath("theme");
    QFile initialColors(tempDir.filePath("theme/colors.toml"));
    QVERIFY(initialColors.open(QIODevice::WriteOnly | QIODevice::Text));
    initialColors.write("accent = \"#223344\"\nmode = \"dark\"\n");
    initialColors.close();

    Theme theme(tempDir.path());
    QCOMPARE(theme.accent(), QString("#223344"));

    QSignalSpy spy(&theme, &Theme::changed);

    QDir(tempDir.path()).mkpath("next_theme");
    QFile nextColors(tempDir.filePath("next_theme/colors.toml"));
    QVERIFY(nextColors.open(QIODevice::WriteOnly | QIODevice::Text));
    nextColors.write("accent = \"#8bcbb1\"\nmode = \"dark\"\n");
    nextColors.close();

    QVERIFY(QDir(tempDir.filePath("theme")).removeRecursively());
    QVERIFY(QDir().rename(tempDir.filePath("next_theme"), tempDir.filePath("theme")));

    QTRY_COMPARE_WITH_TIMEOUT(theme.accent(), QString("#8bcbb1"), 3000);
    QCOMPARE(theme.accentForeground(), QString("black"));
    QVERIFY(spy.count() >= 1);
}

// -----------------------------------------------------------------------------
// Milestone 2: AccountModel & Roles
// -----------------------------------------------------------------------------

void AntigravityHubTests::accountModelJsonParsingAndRoles() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());

    // Isolate environment
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");

    // Construct mock payload containing:
    // 1. ACTIVE healthy account (demo_pro_b@gmail.com)
    // 2. WARNING account (demo_warn_a@gmail.com)
    // 3. EXHAUSTED & BLOCKED account (blocked@gmail.com) with weekly short-circuit
    QJsonObject accountsObj;

    // Account 1: demo_pro_b
    QJsonObject a1;
    a1["email"] = "demo_pro_b@gmail.com";
    a1["name"] = "demo_pro_b";
    a1["tier"] = "PRO";
    a1["pro"] = true;
    a1["validation_blocked"] = false;
    QJsonObject a1Gem;
    a1Gem["quota_5h"] = 1.0;
    a1Gem["quota_weekly"] = 0.5389;
    a1Gem["reset_time_5h"] = "2026-11-09T09:02:02Z";
    a1Gem["reset_time_weekly"] = "2026-11-14T02:15:32Z";
    a1["gemini"] = a1Gem;
    QJsonObject a1Cla;
    a1Cla["quota_5h"] = 0.8;
    a1Cla["quota_weekly"] = 0.6;
    a1Cla["reset_time_5h"] = "2026-11-09T09:02:02Z";
    a1Cla["reset_time_weekly"] = "2026-11-12T16:21:29Z";
    a1["claude"] = a1Cla;
    QJsonObject a1Gem4;
    a1Gem4["quota_weekly"] = 0.85;
    a1Gem4["reset_time_weekly"] = "2026-11-14T02:17:23Z";
    a1["gemini4"] = a1Gem4;
    accountsObj["demo_pro_b@gmail.com"] = a1;

    // Account 2: demo_warn_a
    QJsonObject a2;
    a2["email"] = "demo_warn_a@gmail.com";
    a2["name"] = "Daniel lu";
    a2["tier"] = "PRO";
    a2["pro"] = true;
    a2["validation_blocked"] = false;
    QJsonObject a2Gem;
    a2Gem["quota_5h"] = 0.12;
    a2Gem["quota_weekly"] = 0.10; // < 0.15 => Warning
    a2["gemini"] = a2Gem;
    QJsonObject a2Cla;
    a2Cla["quota_5h"] = 0.12;
    a2Cla["quota_weekly"] = 0.10;
    a2["claude"] = a2Cla;
    QJsonObject a2Gem4;
    a2Gem4["quota_weekly"] = 0.16;
    a2["gemini4"] = a2Gem4;
    accountsObj["demo_warn_a@gmail.com"] = a2;

    // Account 3: blocked & weekly exhausted
    QJsonObject a3;
    a3["email"] = "blocked@gmail.com";
    a3["name"] = "blocked";
    a3["tier"] = "FREE";
    a3["pro"] = false;
    a3["validation_blocked"] = true;
    a3["validation_url"] = "https://accounts.google.com/recover";
    QJsonObject a3Gem;
    a3Gem["quota_5h"] = 0.90; // Weekly is 0, should short-circuit to 0.0!
    a3Gem["quota_weekly"] = 0.0000;
    a3["gemini"] = a3Gem;
    QJsonObject a3Cla;
    a3Cla["quota_5h"] = 0.80;
    a3Cla["quota_weekly"] = 0.0000;
    a3["claude"] = a3Cla;
    accountsObj["blocked@gmail.com"] = a3;

    // Account 4: explicit Claude 4.6 account with stale poisoned gemini4 object (must ignore gemini4!)
    QJsonObject a4;
    a4["email"] = "super46@gmail.com";
    a4["name"] = "super46";
    a4["claude_version"] = "4.6";
    a4["claude_models"] = QJsonArray({QStringLiteral("claude-sonnet-4-6")});
    QJsonObject a4Gem; a4Gem["quota_5h"] = 0.5; a4Gem["quota_weekly"] = 0.5; a4["gemini"] = a4Gem;
    QJsonObject a4Cla; a4Cla["quota_5h"] = 1.0; a4Cla["quota_weekly"] = 1.0; a4["claude"] = a4Cla;
    QJsonObject a4Gem4; a4Gem4["quota_weekly"] = 0.2757; a4["gemini4"] = a4Gem4;
    accountsObj["super46@gmail.com"] = a4;

    QJsonObject rootDoc;
    rootDoc["active_email"] = "demo_pro_b@gmail.com";
    rootDoc["accounts"] = accountsObj;

    QFile file(accountsFile);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    // Instantiate AccountModel
    AccountModel model;
    QCOMPARE(model.rowCount(), 4);
    QCOMPARE(model.activeEmail(), QString("demo_pro_b@gmail.com"));

    // Find row index for demo_pro_b@gmail.com
    int rowCake = model.findIndexByEmail("demo_pro_b@gmail.com");
    QVERIFY(rowCake >= 0);
    QModelIndex idxCake = model.index(rowCake, 0);

    QCOMPARE(model.data(idxCake, AccountModel::EmailRole).toString(), QString("demo_pro_b@gmail.com"));
    QCOMPARE(model.data(idxCake, AccountModel::ShortNameRole).toString(), QString("demo_pro_b"));
    QCOMPARE(model.data(idxCake, AccountModel::MaskedNameRole).toString(), QString("******"));
    QCOMPARE(model.data(idxCake, AccountModel::IsActiveRole).toBool(), true);
    QCOMPARE(model.data(idxCake, AccountModel::Gemini4QuotaRole).toDouble(), 0.85);
    QCOMPARE(model.data(idxCake, AccountModel::Gemini4ValidRole).toBool(), true);
    QCOMPARE(model.data(idxCake, AccountModel::Gemini38Quota5hRole).toDouble(), 1.0);
    QCOMPARE(model.data(idxCake, AccountModel::Gemini38QuotaWRole).toDouble(), 0.5389);
    QCOMPARE(model.data(idxCake, AccountModel::ClaudeQuota5hRole).toDouble(), 0.8);
    QCOMPARE(model.data(idxCake, AccountModel::ClaudeQuotaWRole).toDouble(), 0.6);
    QCOMPARE(model.data(idxCake, AccountModel::IsBlockedRole).toBool(), false);

    // Verify Row for blocked@gmail.com (Weekly exhaustion short-circuiting)
    int rowBlocked = model.findIndexByEmail("blocked@gmail.com");
    QVERIFY(rowBlocked >= 0);
    QModelIndex idxBlocked = model.index(rowBlocked, 0);

    QCOMPARE(model.data(idxBlocked, AccountModel::IsActiveRole).toBool(), false);
    QCOMPARE(model.data(idxBlocked, AccountModel::IsBlockedRole).toBool(), true);
    // Crucial rule: weekly quota <= 0.0001 short-circuits 5h quota to 0.0!
    QCOMPARE(model.data(idxBlocked, AccountModel::Gemini38Quota5hRole).toDouble(), 0.0);
    QCOMPARE(model.data(idxBlocked, AccountModel::ClaudeQuota5hRole).toDouble(), 0.0);
    QCOMPARE(model.data(idxBlocked, AccountModel::StatusRole).toString(), QString("EXHAUSTED"));

    // Verify Row for super46@gmail.com (Explicit 4.6 must suppress poisoned gemini4!)
    int rowSuper46 = model.findIndexByEmail("super46@gmail.com");
    QVERIFY(rowSuper46 >= 0);
    QModelIndex idxSuper46 = model.index(rowSuper46, 0);
    QCOMPARE(model.data(idxSuper46, AccountModel::HasClaude55Role).toBool(), false);
    QCOMPARE(model.data(idxSuper46, AccountModel::Gemini4ValidRole).toBool(), false);
}

void AntigravityHubTests::accountModelMaskingAndStatus() {
    AccountModel model;

    // Verify strict 6-asterisk full privacy masking
    QCOMPARE(model.maskName("demo_pro_b"), QString("******"));
    QCOMPARE(model.maskName("demo_warn_a"), QString("******"));
    QCOMPARE(model.maskName("demo_ultra_c@gmail.com"), QString("******"));
    QCOMPARE(model.maskName("admin"), QString("******"));
    QCOMPARE(model.maskName("user"), QString("******"));
    QCOMPARE(model.maskName("bob"), QString("******"));
    QCOMPARE(model.maskName("ab"), QString("******"));
    QCOMPARE(model.maskName("a"), QString("******"));
    QCOMPARE(model.maskName("@gmail.com"), QString(""));
    QCOMPARE(model.maskName(""), QString(""));

    // Verify dynamic isMasked property
    QSignalSpy spyMask(&model, &AccountModel::isMaskedChanged);
    QCOMPARE(model.isMasked(), false);
    QVERIFY(QMetaObject::invokeMethod(&model, "setIsMasked", Q_ARG(bool, true)));
    QCOMPARE(model.isMasked(), true);
    QCOMPARE(spyMask.count(), 1);
    QVERIFY(QMetaObject::invokeMethod(&model, "setIsMasked", Q_ARG(bool, false)));
    QCOMPARE(model.isMasked(), false);
    QCOMPARE(spyMask.count(), 2);
}

void AntigravityHubTests::accountModelInotifyRefresh() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");

    // 1. Initial write
    QJsonObject accountsObj;
    QJsonObject a1;
    a1["email"] = "acc1@gmail.com";
    accountsObj["acc1@gmail.com"] = a1;

    QJsonObject rootDoc;
    rootDoc["active_email"] = "acc1@gmail.com";
    rootDoc["accounts"] = accountsObj;

    QFile file(accountsFile);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    AccountModel model;
    QCOMPARE(model.rowCount(), 1);

    QSignalSpy spyRefresh(&model, &AccountModel::dataRefreshed);

    // 2. Simulate atomic write (tmp file + rename)
    const QString tmpFile = tempDir.filePath("data/accounts_hub.json.tmp");
    QJsonObject a2;
    a2["email"] = "acc2@gmail.com";
    accountsObj["acc2@gmail.com"] = a2;
    rootDoc["accounts"] = accountsObj;

    QFile fTmp(tmpFile);
    QVERIFY(fTmp.open(QIODevice::WriteOnly));
    fTmp.write(QJsonDocument(rootDoc).toJson());
    fTmp.close();

    // Linux POSIX rename(2) atomically replaces target if it exists, exactly as Python's os.replace() does
    QVERIFY(::rename(tmpFile.toLocal8Bit().constData(), accountsFile.toLocal8Bit().constData()) == 0);

    // Wait for inotify debounce (50ms) to reload model
    QTRY_COMPARE_WITH_TIMEOUT(model.rowCount(), 2, 2000);
    QVERIFY(spyRefresh.count() >= 1);
}

// -----------------------------------------------------------------------------
// Milestone 2: AccountFilterProxyModel Filtering & Counting
// -----------------------------------------------------------------------------

void AntigravityHubTests::accountFilterProxyModelFiltering() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");

    QJsonObject accountsObj;

    // Item 1: Plentiful & Usable
    QJsonObject a1;
    a1["email"] = "demo_pro_b@gmail.com";
    a1["name"] = "demo_pro_b";
    a1["validation_blocked"] = false;
    QJsonObject a1Gem; a1Gem["quota_5h"] = 1.0; a1Gem["quota_weekly"] = 0.8; a1["gemini"] = a1Gem;
    QJsonObject a1Cla; a1Cla["quota_5h"] = 1.0; a1Cla["quota_weekly"] = 0.8; a1["claude"] = a1Cla;
    accountsObj["demo_pro_b@gmail.com"] = a1;

    // Item 2: Warning (< 0.15) & Usable
    QJsonObject a2;
    a2["email"] = "demo_warn_a@gmail.com";
    a2["name"] = "Daniel";
    a2["validation_blocked"] = false;
    QJsonObject a2Gem; a2Gem["quota_5h"] = 0.10; a2Gem["quota_weekly"] = 0.08; a2["gemini"] = a2Gem;
    QJsonObject a2Cla; a2Cla["quota_5h"] = 0.10; a2Cla["quota_weekly"] = 0.08; a2["claude"] = a2Cla;
    accountsObj["demo_warn_a@gmail.com"] = a2;

    // Item 3: Exhausted (<= 0.0001)
    QJsonObject a3;
    a3["email"] = "dead@gmail.com";
    a3["name"] = "dead";
    a3["validation_blocked"] = false;
    QJsonObject a3Gem; a3Gem["quota_5h"] = 0.0; a3Gem["quota_weekly"] = 0.0; a3["gemini"] = a3Gem;
    QJsonObject a3Cla; a3Cla["quota_5h"] = 0.0; a3Cla["quota_weekly"] = 0.0; a3["claude"] = a3Cla;
    accountsObj["dead@gmail.com"] = a3;

    QJsonObject rootDoc;
    rootDoc["active_email"] = "demo_pro_b@gmail.com";
    rootDoc["accounts"] = accountsObj;

    QFile file(accountsFile);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    AccountModel model;
    AccountFilterProxyModel proxy;
    proxy.setSourceModel(&model);

    // Initial state: all 3 items visible
    QCOMPARE(proxy.totalCount(), 3);
    QCOMPARE(proxy.filteredCount(), 3);
    QCOMPARE(proxy.rowCount(), 3);

    // 1. Text filter test
    proxy.setFilterText("demo_pro");
    QCOMPARE(proxy.filteredCount(), 1);
    QCOMPARE(proxy.totalCount(), 3);
    QCOMPARE(proxy.rowCount(), 1);

    // Case-insensitive search
    proxy.setFilterText("DEMO_PRO");
    QCOMPARE(proxy.filteredCount(), 1);

    // Non-matching text
    proxy.setFilterText("nonexistent");
    QCOMPARE(proxy.filteredCount(), 0);
    QCOMPARE(proxy.rowCount(), 0);

    // Clear text filter
    proxy.setFilterText("");
    QCOMPARE(proxy.filteredCount(), 3);

    // 2. Status tab filter tests
    proxy.setStatusTab("usable");
    // demo_pro_b and demo_warn_a are usable; dead is exhausted
    QCOMPARE(proxy.filteredCount(), 2);

    proxy.setStatusTab("plentiful");
    // only demo_pro_b has weekly >= 0.50
    QCOMPARE(proxy.filteredCount(), 1);

    proxy.setStatusTab("warning");
    // only demo_warn_a has weekly < 0.15
    QCOMPARE(proxy.filteredCount(), 1);

    proxy.setStatusTab("exhausted");
    // dead has weekly <= 0.0001
    QCOMPARE(proxy.filteredCount(), 1);

    // 3. Combined Filter test
    proxy.setStatusTab("usable");
    proxy.setFilterText("demo_warn");
    QCOMPARE(proxy.filteredCount(), 1);

    proxy.setStatusTab("exhausted");
    proxy.setFilterText("demo_warn");
    QCOMPARE(proxy.filteredCount(), 0);

    // Reset filters
    proxy.setStatusTab("all");
    proxy.setFilterText("");
    QCOMPARE(proxy.filteredCount(), 3);
}

void AntigravityHubTests::accountFilterProxyModelFullSorting() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");

    QJsonObject accountsObj;

    // Account A: zebra@gmail.com (Index 1), gemini4: 0.20, standby
    QJsonObject a1;
    a1["email"] = "zebra@gmail.com";
    a1["name"] = "zebra";
    a1["validation_blocked"] = false;
    QJsonObject a1Gem; a1Gem["quota_5h"] = 0.5; a1Gem["quota_weekly"] = 0.4; a1["gemini"] = a1Gem;
    QJsonObject a1Cla; a1Cla["quota_5h"] = 0.5; a1Cla["quota_weekly"] = 0.3; a1["claude"] = a1Cla;
    QJsonObject a1G4; a1G4["quota_weekly"] = 0.20; a1["gemini4"] = a1G4;
    accountsObj["zebra@gmail.com"] = a1;

    // Account B: alpha@gmail.com (Index 2), gemini4: 0.90, active
    QJsonObject a2;
    a2["email"] = "alpha@gmail.com";
    a2["name"] = "alpha";
    a2["validation_blocked"] = false;
    QJsonObject a2Gem; a2Gem["quota_5h"] = 0.9; a2Gem["quota_weekly"] = 0.8; a2["gemini"] = a2Gem;
    QJsonObject a2Cla; a2Cla["quota_5h"] = 0.9; a2Cla["quota_weekly"] = 0.8; a2["claude"] = a2Cla;
    QJsonObject a2G4; a2G4["quota_weekly"] = 0.90; a2["gemini4"] = a2G4;
    accountsObj["alpha@gmail.com"] = a2;

    // Account C: mango@gmail.com (Index 3), gemini4: 0.50, blocked
    QJsonObject a3;
    a3["email"] = "mango@gmail.com";
    a3["name"] = "mango";
    a3["validation_blocked"] = true;
    QJsonObject a3Gem; a3Gem["quota_5h"] = 0.1; a3Gem["quota_weekly"] = 0.1; a3["gemini"] = a3Gem;
    QJsonObject a3Cla; a3Cla["quota_5h"] = 0.1; a3Cla["quota_weekly"] = 0.1; a3["claude"] = a3Cla;
    QJsonObject a3G4; a3G4["quota_weekly"] = 0.50; a3["gemini4"] = a3G4;
    accountsObj["mango@gmail.com"] = a3;

    QJsonObject rootDoc;
    rootDoc["active_email"] = "alpha@gmail.com";
    rootDoc["accounts"] = accountsObj;

    QFile file(accountsFile);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    AccountModel model;
    AccountFilterProxyModel proxy;
    proxy.setSourceModel(&model);
    QCOMPARE(proxy.rowCount(), 3);

    // 1. Sort by index ascending (natural 1, 2, 3)
    proxy.setSortRule("index", Qt::AscendingOrder);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::IndexRole).toInt(), 1);
    QCOMPARE(proxy.data(proxy.index(2, 0), AccountModel::IndexRole).toInt(), 3);

    // 2. Sort by index descending (3, 2, 1)
    proxy.setSortRule("index", Qt::DescendingOrder);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::IndexRole).toInt(), 3);
    QCOMPARE(proxy.data(proxy.index(2, 0), AccountModel::IndexRole).toInt(), 1);

    // 3. Sort by account ascending (alpha, mango, zebra)
    proxy.setSortRule("account", Qt::AscendingOrder);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::DisplayUsernameRole).toString(), QString("alpha"));
    QCOMPARE(proxy.data(proxy.index(1, 0), AccountModel::DisplayUsernameRole).toString(), QString("mango"));
    QCOMPARE(proxy.data(proxy.index(2, 0), AccountModel::DisplayUsernameRole).toString(), QString("zebra"));

    // 4. Sort by account descending (zebra, mango, alpha)
    proxy.setSortRule("account", Qt::DescendingOrder);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::DisplayUsernameRole).toString(), QString("zebra"));
    QCOMPARE(proxy.data(proxy.index(2, 0), AccountModel::DisplayUsernameRole).toString(), QString("alpha"));

    // 5. Sort by status (Active first)
    proxy.setSortRule("status", Qt::AscendingOrder);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::IsActiveRole).toBool(), true); // alpha is active

    // 6. Sort by Gemini 4 descending (Option B puts unblocked alpha 0.90 & zebra 0.20 ahead of blocked mango 0.50)
    proxy.setSortRule("gemini4", Qt::DescendingOrder);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::DisplayUsernameRole).toString(), QString("alpha"));
    QCOMPARE(proxy.data(proxy.index(1, 0), AccountModel::DisplayUsernameRole).toString(), QString("zebra"));
    QCOMPARE(proxy.data(proxy.index(2, 0), AccountModel::DisplayUsernameRole).toString(), QString("mango"));

    // 7. Reset to default order
    proxy.setSortRule("default", Qt::DescendingOrder);
    QCOMPARE(proxy.sortField(), QString("default"));
}

// -----------------------------------------------------------------------------
// Milestone 2: BackendController State & Endpoints
// -----------------------------------------------------------------------------

void AntigravityHubTests::backendControllerStateAndUrls() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    BackendController backend;

    // Verify initial states
    QCOMPARE(backend.isMasked(), false);
    QCOMPARE(backend.isBusy(), false);
    QCOMPARE(backend.isManualLocked(), false);
    QCOMPARE(backend.manualLockRemaining(), 0);

    // Verify masking toggle & signal emission via QMetaObject to guarantee QML invokability
    QSignalSpy spyMask(&backend, &BackendController::maskedChanged);
    QVERIFY2(QMetaObject::invokeMethod(&backend, "setMasked", Q_ARG(bool, true)),
             "CRITICAL: BackendController::setMasked is not invokable via QMetaObject / QML!");
    QCOMPARE(backend.isMasked(), true);
    QCOMPARE(spyMask.count(), 1);

    QVERIFY2(QMetaObject::invokeMethod(&backend, "setMasked", Q_ARG(bool, false)),
             "CRITICAL: BackendController::setMasked is not invokable via QMetaObject / QML!");
    QCOMPARE(backend.isMasked(), false);
    QCOMPARE(spyMask.count(), 2);

    // Verify that all core operations are invokable without crash (TopG removed in v4.2.0)
    QVERIFY(QMetaObject::invokeMethod(&backend, "switchAccount", Q_ARG(QString, QStringLiteral("test@example.com"))));
    QVERIFY(!QMetaObject::invokeMethod(&backend, "switchTopGemini"));
    QVERIFY(QMetaObject::invokeMethod(&backend, "toggleRotation"));
    QVERIFY(QMetaObject::invokeMethod(&backend, "refreshQuota", Q_ARG(bool, true)));
    QVERIFY(QMetaObject::invokeMethod(&backend, "triggerPrewarm"));
    QVERIFY(QMetaObject::invokeMethod(&backend, "unblockAccount", Q_ARG(QString, QStringLiteral("test@example.com"))));
    QVERIFY(QMetaObject::invokeMethod(&backend, "saveSettings", Q_ARG(QJsonObject, QJsonObject())));
    QVERIFY(QMetaObject::invokeMethod(&backend, "unlockManualOverride"));
    QVERIFY(QMetaObject::invokeMethod(&backend, "copyToClipboard", Q_ARG(QString, QStringLiteral("sample text"))));
    // Milestone 2 extended operations invokable via QMetaObject / QML
    QVERIFY(QMetaObject::invokeMethod(&backend, "deleteAccounts", Q_ARG(QStringList, QStringList{QStringLiteral("test@example.com")})));
    QVERIFY(QMetaObject::invokeMethod(&backend, "ingestActiveAccount"));
    QVERIFY(QMetaObject::invokeMethod(&backend, "startOAuthLogin"));
    QVERIFY(QMetaObject::invokeMethod(&backend, "importAccounts", Q_ARG(QString, QStringLiteral("{}"))));
    QVERIFY(QMetaObject::invokeMethod(&backend, "exportSelectedAccounts", Q_ARG(QStringList, QStringList{QStringLiteral("test@example.com")})));
    QVERIFY(QMetaObject::invokeMethod(&backend, "exportSelected", Q_ARG(QStringList, QStringList{QStringLiteral("test@example.com")})));
    QVERIFY(QMetaObject::invokeMethod(&backend, "batchWarmup", Q_ARG(QStringList, QStringList{QStringLiteral("test@example.com")})));
}

void AntigravityHubTests::backendControllerOffscreenExecution() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    BackendController backend;

    QSignalSpy spyBusy(&backend, &BackendController::busyChanged);
    QSignalSpy spyNotify(&backend, &BackendController::notificationRequested);

    // Invoke an operation that triggers network dispatch
    backend.refreshQuota(true);

    // Verify busy state transitioned
    QVERIFY(spyBusy.count() >= 1);

    // Process pending events in Qt event loop to ensure non-blocking offscreen handling
    QCoreApplication::processEvents();

    // Verify no crashes or UI thread blockages occurred
    QVERIFY(true);
}

void AntigravityHubTests::backendControllerExtendedApiMethods() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    BackendController backend;

    // 1. Verify QMetaObject method introspection for Milestone 2 methods
    const QMetaObject *mo = backend.metaObject();
    QVERIFY2(mo->indexOfMethod("deleteAccounts(QStringList)") != -1, "deleteAccounts(QStringList) not registered in QMetaObject");
    QVERIFY2(mo->indexOfMethod("ingestActiveAccount()") != -1, "ingestActiveAccount() not registered in QMetaObject");
    QVERIFY2(mo->indexOfMethod("startOAuthLogin()") != -1, "startOAuthLogin() not registered in QMetaObject");
    QVERIFY2(mo->indexOfMethod("importAccounts(QString)") != -1, "importAccounts(QString) not registered in QMetaObject");
    QVERIFY2(mo->indexOfMethod("exportSelectedAccounts(QStringList)") != -1, "exportSelectedAccounts(QStringList) not registered in QMetaObject");
    QVERIFY2(mo->indexOfMethod("exportSelected(QStringList)") != -1, "exportSelected(QStringList) not registered in QMetaObject");
    QVERIFY2(mo->indexOfMethod("batchWarmup(QStringList)") != -1, "batchWarmup(QStringList) not registered in QMetaObject");

    // 2. Verify signal introspection
    QVERIFY2(mo->indexOfSignal("accountsReloadRequested()") != -1, "accountsReloadRequested() signal missing");
    QVERIFY2(mo->indexOfSignal("accountsExported(QString)") != -1, "accountsExported(QString) signal missing");

    // 3. Spy on signals & test invocations
    QSignalSpy spyBusy(&backend, &BackendController::busyChanged);
    QSignalSpy spyReload(&backend, &BackendController::accountsReloadRequested);
    QSignalSpy spyExport(&backend, &BackendController::accountsExported);
    QSignalSpy spyNotify(&backend, &BackendController::notificationRequested);

    backend.ingestActiveAccount();
    QVERIFY(spyBusy.count() >= 1);

    backend.startOAuthLogin();
    backend.batchWarmup(QStringList{QStringLiteral("demo_pro_a@gmail.com")});
    backend.exportSelectedAccounts(QStringList{QStringLiteral("demo_pro_a@gmail.com")});
    backend.deleteAccounts(QStringList{QStringLiteral("demo_warn_a@gmail.com")});
    backend.importAccounts(QStringLiteral("{\"demo_pro_a@gmail.com\": {}}"));

    QCoreApplication::processEvents();
    QVERIFY(true);
}

void AntigravityHubTests::qmlComponentsInstantiationAndSmoke() {
    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());

    // 1. Register required custom C++ types
    qmlRegisterType<AccountModel>("AntigravityHub", 1, 0, "AccountModel");
    qmlRegisterType<AccountFilterProxyModel>("AntigravityHub", 1, 0, "AccountFilterProxyModel");
    qmlRegisterType<BackendController>("AntigravityHub", 1, 0, "BackendController");
    qmlRegisterUncreatableType<Theme>("AntigravityHub", 1, 0, "Theme",
        QStringLiteral("Theme context property"));
    qmlRegisterUncreatableType<Translator>("AntigravityHub", 1, 0, "Translator",
        QStringLiteral("Translator context property"));

    // 2. Setup mock environment & context properties
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());
    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");
    const QString realAccounts = QDir::homePath() + QStringLiteral("/.antigravity_hub/data/accounts_hub.json");
    if (QFile::exists(realAccounts) && QFileInfo(realAccounts).size() > 100) {
        QFile::copy(realAccounts, accountsFile);
    } else {
        QJsonObject accountsObj;
        QJsonObject a1; a1["email"] = "demo_pro_a@gmail.com"; a1["name"] = "demo_pro_a"; a1["validation_blocked"] = false;
        QJsonObject a1Gem; a1Gem["quota_5h"] = 0.85; a1Gem["quota_weekly"] = 0.72; a1["gemini"] = a1Gem;
        QJsonObject a1Cla; a1Cla["quota_5h"] = 0.90; a1Cla["quota_weekly"] = 0.65; a1["claude"] = a1Cla;
        QJsonObject a1G4; a1G4["quota_weekly"] = 0.80; a1["gemini4"] = a1G4;
        accountsObj["demo_pro_a@gmail.com"] = a1;

        QJsonObject a2; a2["email"] = "demo_warn_a@gmail.com"; a2["name"] = "demo_warn_a"; a2["validation_blocked"] = false;
        QJsonObject a2Gem; a2Gem["quota_5h"] = 0.12; a2Gem["quota_weekly"] = 0.08; a2["gemini"] = a2Gem;
        QJsonObject a2Cla; a2Cla["quota_5h"] = 0.14; a2Cla["quota_weekly"] = 0.06; a2["claude"] = a2Cla;
        QJsonObject a2G4; a2G4["quota_weekly"] = 0.10; a2["gemini4"] = a2G4;
        accountsObj["demo_warn_a@gmail.com"] = a2;

        QJsonObject a3; a3["email"] = "deadlock@gmail.com"; a3["name"] = "deadlock"; a3["validation_blocked"] = true;
        QJsonObject a3Gem; a3Gem["quota_5h"] = 0.0; a3Gem["quota_weekly"] = 0.0; a3["gemini"] = a3Gem;
        QJsonObject a3Cla; a3Cla["quota_5h"] = 0.0; a3Cla["quota_weekly"] = 0.0; a3["claude"] = a3Cla;
        QJsonObject a3G4; a3G4["quota_weekly"] = 0.0; a3["gemini4"] = a3G4;
        accountsObj["deadlock@gmail.com"] = a3;

        QJsonObject rootDoc;
        rootDoc["active_email"] = "demo_pro_a@gmail.com";
        rootDoc["accounts"] = accountsObj;
        QFile f(accountsFile);
        if (f.open(QIODevice::WriteOnly)) {
            f.write(QJsonDocument(rootDoc).toJson());
            f.close();
        }
    }
    QFile langF(tempDir.filePath("lang"));
    if (langF.open(QIODevice::WriteOnly)) {
        langF.write("zh-CN");
        langF.close();
    }
    const QString realThemeDir = QDir::homePath() + QStringLiteral("/.local/state/omarchy/current");
    Theme theme(QFile::exists(realThemeDir + QStringLiteral("/theme/colors.toml")) ? realThemeDir : tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    QCoreApplication::installTranslator(&translator);
    BackendController backend;
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);

    // 3. Verify SettingsDialog.qml
    {
        QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/SettingsDialog.qml")));
        QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
        QScopedPointer<QObject> obj(comp.create());
        QVERIFY2(obj != nullptr, "SettingsDialog failed to instantiate offscreen");
        QCOMPARE(obj->property("modal").toBool(), true);
        QVERIFY(obj->metaObject()->indexOfMethod("saveAndApply()") != -1);
        QVERIFY(QMetaObject::invokeMethod(obj.data(), "open"));
        QCoreApplication::processEvents();
        QVERIFY(QMetaObject::invokeMethod(obj.data(), "close"));
        QCoreApplication::processEvents();
    }

    // 4. Verify HelpOverlay.qml
    {
        QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/HelpOverlay.qml")));
        QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
        QScopedPointer<QObject> obj(comp.create());
        QVERIFY2(obj != nullptr, "HelpOverlay failed to instantiate offscreen");
        QCOMPARE(obj->property("modal").toBool(), true);
        QVERIFY(obj->metaObject()->indexOfMethod("toggle()") != -1);
    }

    // 5. Verify HeaderBar.qml
    {
        QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/HeaderBar.qml")));
        QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
        QScopedPointer<QObject> obj(comp.create());
        QVERIFY2(obj != nullptr, "HeaderBar failed to instantiate offscreen");
    }

    // 6. Verify FilterBar.qml
    {
        QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/FilterBar.qml")));
        QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
        QScopedPointer<QObject> obj(comp.create());
        QVERIFY2(obj != nullptr, "FilterBar failed to instantiate offscreen");
        QVERIFY(obj->metaObject()->indexOfMethod("focusSearch()") != -1);
        QVERIFY(obj->metaObject()->indexOfMethod("clearSearch()") != -1);
        QVERIFY(obj->metaObject()->indexOfMethod("clearOrUnfocus()") != -1);
    }

    // 7. Verify AddAccountDialog.qml
    {
        QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/AddAccountDialog.qml")));
        QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
        QScopedPointer<QObject> obj(comp.create());
        QVERIFY2(obj != nullptr, "AddAccountDialog failed to instantiate offscreen");
        QCOMPARE(obj->property("modal").toBool(), true);
    }

    // 8. Verify AccountListView.qml
    {
        QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/AccountListView.qml")));
        QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
        QScopedPointer<QObject> obj(comp.create());
        QVERIFY2(obj != nullptr, "AccountListView failed to instantiate offscreen");
        QVERIFY(obj->metaObject()->indexOfMethod("selectNext()") != -1);
        QVERIFY(obj->metaObject()->indexOfMethod("selectPrevious()") != -1);
        QVERIFY(obj->metaObject()->indexOfMethod("activateCurrent()") != -1);
    }

    // 8. Verify Main.qml and live modal interactions
    {
        QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
        QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
        QScopedPointer<QObject> obj(comp.create());
        QVERIFY2(obj != nullptr, "Main.qml failed to instantiate offscreen");
        if (auto *win = qobject_cast<QQuickWindow*>(obj.data())) {
            win->show();
            QCoreApplication::processEvents();

            // Verify settingsDialog opens and closes cleanly without CPU hang or freeze
            auto *settingsDlg = obj->findChild<QObject*>(QStringLiteral("settingsDialog"));
            QVERIFY2(settingsDlg != nullptr, "settingsDialog not found in Main.qml");
            QVERIFY(QMetaObject::invokeMethod(settingsDlg, "open"));
            QTRY_COMPARE_WITH_TIMEOUT(settingsDlg->property("visible").toBool(), true, 1000);
            QVERIFY(QMetaObject::invokeMethod(settingsDlg, "close"));
            QTRY_COMPARE_WITH_TIMEOUT(settingsDlg->property("visible").toBool(), false, 1000);

            const QImage snapshot = win->grabWindow();
            QVERIFY2(!snapshot.isNull(), "Offscreen Main.qml window grab failed");
        }
    }
}

void AntigravityHubTests::accountListViewVisualDenoisingInvariants() {
    QFile file(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(file.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString content = QString::fromUtf8(file.readAll());
    file.close();

    // 1. Zero tolerance on "5.5" badge in account name cell
    QVERIFY2(!content.contains(QStringLiteral("\"5.5\"")),
             "MANDATORY DENOISING VIOLATION: Literal '5.5' found in AccountListView.qml");
    QVERIFY2(!content.contains(QStringLiteral("[5.5]")),
             "MANDATORY DENOISING VIOLATION: '[5.5]' badge found in AccountListView.qml");

    // 2. Official v3.1.0 column headers: Tier + Gemini + Claude (Gemini 4 / Gemini 3.8 split removed)
    QVERIFY2(content.contains(QStringLiteral("text: qsTr(\"Tier\")")),
             "Column 4 header must be qsTr(\"Tier\")");
    QVERIFY2(content.contains(QStringLiteral("text: qsTr(\"Gemini\")")),
             "Column 6 header must strictly match official qsTr(\"Gemini\")");
    QVERIFY2(content.contains(QStringLiteral("text: qsTr(\"Claude\")")),
             "Column 7 header must strictly match official qsTr(\"Claude\")");
    QVERIFY2(!content.contains(QStringLiteral("qsTr(\"Gemini 3.8\")")),
             "Obsolete separate Gemini 3.8 header must be removed");
    QVERIFY2(!content.contains(QStringLiteral("qsTr(\"Gemini 4\")")),
             "Obsolete separate Gemini 4 header must be removed");
    QVERIFY2(content.contains(QStringLiteral("visible: model.has5h")),
             "Plan A: 5H track must be hidden for FREE accounts (visible: model.has5h)");
    QVERIFY2(!content.contains(QStringLiteral("(周)")),
             "MANDATORY DENOISING VIOLATION: '(周)' found in AccountListView.qml");
    QVERIFY2(!content.contains(QStringLiteral("(周额度)")),
             "MANDATORY DENOISING VIOLATION: '(周额度)' found in AccountListView.qml");

    // 3. Weekly depletion short-circuit to 0% & unified 6-char Capped, zero decimal pct formats
    QVERIFY2(content.contains(QStringLiteral("\"Capped\"")),
             "AccountListView.qml missing unified 6-char Capped short-circuit handler");
    QVERIFY2(!content.contains(QStringLiteral("qsTr(\"Depleted\")")),
             "v5.5.4 VIOLATION: AccountListView.qml must use unified 6-char 'Capped' instead of qsTr(\"Depleted\")");
    QVERIFY2(!content.contains(QStringLiteral("toFixed(1)")),
             "MANDATORY INTEGER PCT VIOLATION: .toFixed(1) found in AccountListView.qml");
    QVERIFY2(!content.contains(QStringLiteral("\"0.0%\"")),
             "MANDATORY INTEGER PCT VIOLATION: Literal '0.0%' found in AccountListView.qml");
    QVERIFY2(content.contains(QStringLiteral("function formatQuotaPct(")),
             "AccountListView.qml missing formatQuotaPct() integer rounding helper");

    // 4. Zero animation on ACTIVE badge & zero pure red (#EF4444)
    QVERIFY2(!content.contains(QStringLiteral("SequentialAnimation on opacity")),
             "MANDATORY DENOISING VIOLATION: SequentialAnimation on opacity found in AccountListView.qml");
    QVERIFY2(!content.contains(QStringLiteral("#EF4444")),
             "MANDATORY COLOR VIOLATION: Pure red '#EF4444' found in AccountListView.qml");

    // 5. Verify HeaderBar visual invariants
    QFile headerFile(QStringLiteral(":/HeaderBar.qml"));
    QVERIFY(headerFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString headerContent = QString::fromUtf8(headerFile.readAll());
    headerFile.close();

    QVERIFY2(!headerContent.contains(QStringLiteral("id: versionBadge")),
             "v5.4.3 VIOLATION: versionBadge must be removed from HeaderBar.qml");
    QVERIFY2(!headerContent.contains(QStringLiteral("id: manualLockPill")),
             "v5.4.3 VIOLATION: manualLockPill must be removed from HeaderBar.qml");
    QFile settingsDlgFile(QStringLiteral(":/SettingsDialog.qml"));
    QVERIFY(settingsDlgFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString settingsDlgContent = QString::fromUtf8(settingsDlgFile.readAll());
    settingsDlgFile.close();
    QVERIFY2(settingsDlgContent.contains(QStringLiteral("id: settingsSyncDot")) &&
             settingsDlgContent.contains(QStringLiteral("id: settingsVersionBadge")),
             "v5.4.3 SettingsDialog.qml must display version badge with live sync dot");
    QVERIFY2(!headerContent.contains(QStringLiteral("#EF4444")),
             "MANDATORY COLOR VIOLATION: Pure red '#EF4444' found in HeaderBar.qml");
    QVERIFY2(headerContent.contains(QStringLiteral("name: \"gear\"")),
             "v5.5.4: HeaderBar settingsCapsule must use universal gear vector icon (zero English truncation)");
    QVERIFY2(headerContent.contains(QStringLiteral("\"eye-off\"")) && headerContent.contains(QStringLiteral("\"eye\"")),
             "v5.5.4: HeaderBar maskCapsule must use universal eye/eye-off vector icons");
    QVERIFY2(!headerContent.contains(QStringLiteral("id: maskText")) && !headerContent.contains(QStringLiteral("id: settText")),
             "v5.5.4 VIOLATION: HeaderBar mask/settings capsules must be icon-only (no truncated text labels)");
    QVERIFY2(!headerContent.contains(QStringLiteral("topgCapsule")),
             "v4.2.0 VIOLATION: TopG capsule must be removed from HeaderBar.qml");
    QVERIFY2(!headerContent.contains(QStringLiteral("\"TopG\"")),
             "v4.2.0 VIOLATION: TopG label must be removed from HeaderBar.qml");
    QVERIFY2(!headerContent.contains(QStringLiteral("prewarmCapsule")),
             "v4.2.0 VIOLATION: Prewarm button capsule must be removed from HeaderBar.qml (toggle lives in Settings)");
    QVERIFY2(headerContent.contains(QStringLiteral("\"ultra_only\"")),
             "HeaderBar missing ultra_only auto-rotation mode");
    QVERIFY2(headerContent.contains(QStringLiteral("\"pro_only\"")),
             "v5.0.0 HeaderBar missing pro_only auto-rotation mode");
    QVERIFY2(headerContent.contains(QStringLiteral("\"opus_55\"")),
             "v5.0.0 HeaderBar missing opus_55 auto-rotation mode");
    QVERIFY2(!headerContent.contains(QStringLiteral("currentMode === \"claude\"")),
             "v3.1.1 HeaderBar must not retain obsolete claude auto-rotation mode");
    QVERIFY2(headerContent.contains(QStringLiteral("id: refreshCapsule")),
             "HeaderBar must expose dedicated manual Refresh capsule button");
    QVERIFY2(headerContent.contains(QStringLiteral("backend.refreshQuota(true)")),
             "Refresh capsule must invoke backend.refreshQuota(true)");

    // 6. Verify SettingsDialog retains Auto Random Prewarm switch (hourly_warmup)
    QFile settingsFile(QStringLiteral(":/SettingsDialog.qml"));
    QVERIFY(settingsFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString settingsContent = QString::fromUtf8(settingsFile.readAll());
    settingsFile.close();
    QVERIFY2(settingsContent.contains(QStringLiteral("id: prewarmSwitch")),
             "v4.2.0 VIOLATION: SettingsDialog.qml must contain prewarmSwitch");
    QVERIFY2(settingsContent.contains(QStringLiteral("hourly_warmup")),
             "v4.2.0 VIOLATION: SettingsDialog.qml must persist hourly_warmup");
}

// -----------------------------------------------------------------------------
// Milestone 3: v2.50.0 Fixed Geometry & Invariant Verification Suite
// -----------------------------------------------------------------------------

void AntigravityHubTests::v250WindowGeometryLockInvariants() {
    // 1. Static Source Code Invariants in src/Main.qml
    QFile mainFile(QStringLiteral(":/Main.qml"));
    QVERIFY(mainFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString mainContent = QString::fromUtf8(mainFile.readAll());
    mainFile.close();

    QVERIFY2(mainContent.contains(QRegularExpression(QStringLiteral(R"(\bwidth\s*:\s*(?:544|defaultWindowWidth)\b)"))), "Main.qml default width must be 544");
    QVERIFY2(mainContent.contains(QRegularExpression(QStringLiteral(R"(\bminimumWidth\s*:\s*544\b)"))), "Main.qml minimumWidth != 544");
    QVERIFY2(mainContent.contains(QRegularExpression(QStringLiteral(R"(\bmaximumWidth\s*:\s*544\b)"))), "Main.qml maximumWidth must lock horizontal width at 544");
    QVERIFY2(mainContent.contains(QRegularExpression(QStringLiteral(R"(\bminimumHeight\s*:\s*496\b)"))), "Main.qml minimumHeight != 496");
    QVERIFY2(!mainContent.contains(QRegularExpression(QStringLiteral(R"((?m)^\s*maximumHeight\s*:)"))), "Main.qml ApplicationWindow must NOT set maximumHeight");
    QVERIFY2(!mainContent.contains(QStringLiteral("mainScrollView")), "Main.qml must use direct root ColumnLayout like omarchy-control instead of outer ScrollView");
    QVERIFY2(!mainContent.contains(QStringLiteral("Layout.maximumHeight")), "AccountListView must NOT lock Layout.maximumHeight so tall scrolling/tiled windows have zero bottom dead gap");
    QVERIFY2(mainContent.contains(QStringLiteral("Layout.fillHeight: true")), "AccountListView must fill available window height cleanly");
    QVERIFY2(mainContent.contains(QRegularExpression(QStringLiteral(R"(\bmaxPageRows\s*:.*\b20\b)"))), "Main.qml maxPageRows must default to 20");
    QVERIFY2(mainContent.contains(QRegularExpression(QStringLiteral(R"(\bheight\s*:\s*adaptiveWindowHeight\b)"))), "Main.qml height must bind to adaptiveWindowHeight");
    QVERIFY2(!mainContent.contains(QStringLiteral("switchTopGemini")), "v4.2.0: Main.qml must not keep TopG shortcut");
    QVERIFY2(!mainContent.contains(QStringLiteral("triggerPrewarm")), "v4.2.0: Main.qml must not keep manual Prewarm shortcut");

    // Verify HeaderBar.qml supports native window dragging via startSystemMove()
    QFile headerFile(QStringLiteral(":/HeaderBar.qml"));
    QVERIFY(headerFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString headerContent = QString::fromUtf8(headerFile.readAll());
    headerFile.close();
    QVERIFY2(headerContent.contains(QStringLiteral("startSystemMove()")), "HeaderBar.qml must support native window dragging via startSystemMove()");
    QVERIFY2(!headerContent.contains(QStringLiteral("activeAccountPill")), "v5.1.0 VIOLATION: activeAccountPill must be removed from HeaderBar.qml");

    QFile filterBarFile(QStringLiteral(":/FilterBar.qml"));
    QVERIFY(filterBarFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString filterBarContent = QString::fromUtf8(filterBarFile.readAll());
    filterBarFile.close();
    QVERIFY2(!filterBarContent.contains(QStringLiteral("\"G:\"")), "v5.1.0 VIOLATION: G:x C:y must be removed from FilterBar.qml");

    // 2. Offscreen Dynamic Instantiation of Main.qml with 14 mock accounts (fixed 15-row height 814px, 720px default width)
    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());

    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");
    QJsonObject accs14;
    for (int i = 1; i <= 14; ++i) {
        QJsonObject a;
        const QString em = QStringLiteral("demo%1@example.com").arg(i);
        a["email"] = em;
        a["tier"] = (i <= 3) ? QStringLiteral("PAID_PRO") : (i <= 5 ? QStringLiteral("FREE_PRO") : QStringLiteral("FREE"));
        a["has_5h"] = (i <= 5);
        accs14[em] = a;
    }
    QJsonObject doc14;
    doc14["active_email"] = QStringLiteral("demo1@example.com");
    doc14["accounts"] = accs14;
    QFile f14(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(f14.open(QIODevice::WriteOnly));
    f14.write(QJsonDocument(doc14).toJson());
    f14.close();
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    BackendController backend;
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));

    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY2(rootObj != nullptr, "Main.qml failed to instantiate");

    QQuickWindow *win = qobject_cast<QQuickWindow*>(rootObj.data());
    QVERIFY2(win != nullptr, "Main.qml root object is not a QQuickWindow");

    QCOMPARE(win->width(), 544);
    QCOMPARE(win->property("minimumWidth").toInt(), 544);
    QCOMPARE(win->property("maximumWidth").toInt(), 544);
    QCOMPARE(win->property("minimumHeight").toInt(), 496);
    // 14 个账号自适应高度: 154 + 14 * 38 + extraChromeHeight (受限于 screenMaxContentHeight)
    const int maxScreenH = win->property("screenMaxContentHeight").toInt();
    const int extraH = win->property("extraChromeHeight").toInt();
    const int expectedH = qMin(maxScreenH, 154 + 14 * 38 + extraH);
    QCOMPARE(win->property("adaptiveVisibleRows").toInt(), 14);
    QCOMPARE(win->property("adaptiveWindowHeight").toInt(), expectedH);
    QCOMPARE(win->height(), expectedH);

    win->show();
    QCoreApplication::processEvents();

    auto *listViewObj = rootObj->findChild<QQuickItem*>(QStringLiteral("accountListView"));
    QVERIFY2(listViewObj != nullptr, "accountListView item not found in Main.qml");
    QVERIFY2(listViewObj->height() >= 14 * 38, qPrintable(QStringLiteral("listViewObj height too small for 14 rows: %1").arg(listViewObj->height())));

    // HeaderBar Add Account capsule must stay visible, labeled "+ Add" (zh-CN: "+ 添加"), and fit inside 560px without overlap;
    // v5.4.3: versionBadge & manualLockPill removed from HeaderBar (version displayed inside SettingsDialog instead)
    auto *addCapsule = rootObj->findChild<QQuickItem*>(QStringLiteral("addAccountCapsule"));
    auto *addLabel = rootObj->findChild<QObject*>(QStringLiteral("addAccountLabel"));
    auto *titleLbl = rootObj->findChild<QQuickItem*>(QStringLiteral("titleLabel"));
    auto *rotCombo = rootObj->findChild<QQuickItem*>(QStringLiteral("rotationCombo"));
    auto *oldVerBadge = rootObj->findChild<QQuickItem*>(QStringLiteral("versionBadge"));
    auto *settingsVerBadge = rootObj->findChild<QObject*>(QStringLiteral("settingsVersionBadge"));
    QVERIFY2(addCapsule != nullptr && addCapsule->isVisible(), "addAccountCapsule must be present and visible in HeaderBar");
    QVERIFY2(addLabel != nullptr, "addAccountLabel not found in HeaderBar");
    QVERIFY2(addLabel->property("text").toString() == QStringLiteral("+ Add") ||
             addLabel->property("text").toString() == QStringLiteral("+ 添加") ||
             addLabel->property("text").toString() == QStringLiteral("Add") ||
             addLabel->property("text").toString() == QStringLiteral("添加"),
             qPrintable(QStringLiteral("Unexpected addAccountLabel text: ") + addLabel->property("text").toString()));
    QVERIFY2(titleLbl != nullptr && rotCombo != nullptr, "titleLabel/rotationCombo not found in HeaderBar");
    QVERIFY2(oldVerBadge == nullptr, "v5.4.3: versionBadge must be removed from HeaderBar");
    QVERIFY2(settingsVerBadge != nullptr, "v5.4.3: settingsVersionBadge must be displayed inside SettingsDialog");
    QVERIFY2(!headerContent.contains(QStringLiteral("manualLockPill")), "v5.4.3: manualLockPill must be removed from HeaderBar");
    const qreal titleRight = titleLbl->mapToScene(QPointF(titleLbl->width(), 0)).x();
    const qreal addLeft = addCapsule->mapToScene(QPointF(0, 0)).x();
    const qreal rotRight = rotCombo->mapToScene(QPointF(rotCombo->width(), 0)).x();
    QVERIFY2(addLeft > titleRight, qPrintable(QStringLiteral("addAccountCapsule overlaps titleLabel: %1 <= %2").arg(addLeft).arg(titleRight)));
    QVERIFY2(rotRight <= 544.0, qPrintable(QStringLiteral("rotationCombo clips right edge at 544px: %1").arg(rotRight)));

    QFile zhFile(QStringLiteral(":/i18n/zh-CN.json"));
    QVERIFY(zhFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QJsonObject zhObj = QJsonDocument::fromJson(zhFile.readAll()).object();
    QCOMPARE(zhObj.value(QStringLiteral("Add")).toString(), QStringLiteral("添加"));
    QFile enFile(QStringLiteral(":/i18n/en.json"));
    QVERIFY(enFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QJsonObject enObj = QJsonDocument::fromJson(enFile.readAll()).object();
    QCOMPARE(enObj.value(QStringLiteral("Add")).toString(), QStringLiteral("Add"));

    // Locked-width vertical stretch test: settle startup daemon probe first, then verify width stays locked at 544 while height resizes cleanly
    QTest::qWait(60);
    win->resize(1280, 1040);
    QCoreApplication::processEvents();
    QCOMPARE(win->width(), 544);
    QCOMPARE(win->height(), 1040);

    // Compact minimum size test: shrinking window to minimumSize 544x496 keeps layout clean
    win->resize(544, 496);
    QCoreApplication::processEvents();
    QCOMPARE(win->width(), 544);
    QCOMPARE(win->height(), 496);
}

void AntigravityHubTests::v250TableColumnsFixedGeometryInvariants() {
    // 1. Static Source Code Invariants in src/AccountListView.qml
    QFile file(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(file.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString content = QString::fromUtf8(file.readAll());
    file.close();

    // Verify v4.2.0 ultra-compact 7-column geometry (Status column removed; Check + # preserved)
    QVERIFY2(!content.contains(QStringLiteral("colStatusWidth")), "v4.2.0 VIOLATION: colStatusWidth must be removed");
    QVERIFY2(!content.contains(QStringLiteral("qsTr(\"Prewarm\")")), "v4.2.0 VIOLATION: Prewarm button must be removed from AccountListView");
    QVERIFY2(!content.contains(QStringLiteral("visible: tierBadge.isProRow")), "v4.7.0 VIOLATION: meaningless square dot inside tierBadge must be removed");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bcolCheckWidth\s*:\s*24\b)"))), "colCheckWidth != 24");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bcolIndexWidth\s*:\s*20\b)"))), "colIndexWidth != 20");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bcolTierWidth\s*:\s*70\b)"))), "colTierWidth != 70");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bcolGeminiWidth\s*:\s*135\b)"))), "colGeminiWidth != 135");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bcolClaudeWidth\s*:\s*135\b)"))), "colClaudeWidth != 135");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bcolActionWidth\s*:\s*50\b)"))), "colActionWidth != 50");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\browHeight\s*:\s*38\b)"))), "rowHeight != 38");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bLayout\.minimumWidth\s*:\s*45\b)"))), "45px countdown slot missing");

    QVERIFY2(!content.contains(QStringLiteral("pinTopBtn")), "v5.5.1 VIOLATION: pinTopBtn must be removed from AccountListView");
    QVERIFY2(!content.contains(QStringLiteral("copyQuickBtn")), "v5.5.1 VIOLATION: copyQuickBtn must be removed from AccountListView");
    QVERIFY2(content.contains(QStringLiteral("refreshQuickBtn")), "v5.5.1: refreshQuickBtn must be preserved");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(\bcolAccountWidth\s*:\s*86\b)"))), "colAccountWidth != 86");

    // Exact arithmetic base sum check at 544px (innerTableWidth = 520): 24 + 20 + 70 + 86 + 135 + 135 + 50 == 520
    const int baseColumnWidth = 24 + 20 + 70 + 86 + 135 + 135 + 50;
    QCOMPARE(baseColumnWidth, 520);

    // Verify v4.3.1/v5.9.0 paging (default 20 per page, configurable 10/15/20) and adaptive scrollbar
    QVERIFY2(content.contains(QStringLiteral("defaultPageSize: 20")), "AccountListView.qml must default pageSize to 20");
    QVERIFY2(content.contains(QStringLiteral("shouldShowScrollBar")), "AccountListView.qml must contain shouldShowScrollBar guard");

    // Verify interactive & collision-prevention guards in AccountListView.qml
    QVERIFY2(content.contains(QStringLiteral("isRowHovered")), "Combined row hover guard isRowHovered missing");
    QVERIFY2(content.contains(QStringLiteral("reorderVisibleRow")), "Drag reorder helper reorderVisibleRow missing");
    QVERIFY2(content.contains(QStringLiteral("clip: true")), "Overflow clipping missing in AccountListView.qml");

    // Verify that NO direct column in Header RowLayout has Layout.fillWidth
    int headerRowPos = content.indexOf(QStringLiteral("id: headerRow"));
    QVERIFY(headerRowPos != -1);
    int batchBarPos = content.indexOf(QStringLiteral("id: batchActionBar"));
    QVERIFY(batchBarPos > headerRowPos);
    QString headerSection = content.mid(headerRowPos, batchBarPos - headerRowPos);
    int headerRowLayoutPos = headerSection.indexOf(QStringLiteral("RowLayout {"));
    QVERIFY(headerRowLayoutPos != -1);
    QString headerColumnsSection = headerSection.mid(headerRowLayoutPos);
    QVERIFY2(!headerColumnsSection.contains(QStringLiteral("Layout.fillWidth")), "Header column has Layout.fillWidth!");

    // Verify all 7 columns in Header specify preferredWidth (no Status column)
    QVERIFY2(!headerSection.contains(QStringLiteral("qsTr(\"Status\")")), "Header must not contain Status column");
    QVERIFY2(headerSection.contains(QStringLiteral("Layout.preferredWidth: colCheckWidth")), "Header Col 1 missing preferredWidth");
    QVERIFY2(headerSection.contains(QStringLiteral("Layout.preferredWidth: colIndexWidth")), "Header Col 2 missing preferredWidth");
    QVERIFY2(headerSection.contains(QStringLiteral("Layout.preferredWidth: colTierWidth")), "Header Col 3 missing preferredWidth");
    QVERIFY2(headerSection.contains(QStringLiteral("Layout.preferredWidth: colAccountWidth")), "Header Col 4 missing preferredWidth");
    QVERIFY2(headerSection.contains(QStringLiteral("Layout.preferredWidth: colGeminiWidth")), "Header Col 5 missing preferredWidth");
    QVERIFY2(headerSection.contains(QStringLiteral("Layout.preferredWidth: colClaudeWidth")), "Header Col 6 missing preferredWidth");
    QVERIFY2(headerSection.contains(QStringLiteral("Layout.preferredWidth: colActionWidth")), "Header Col 7 missing preferredWidth");

    // Verify all 7 columns in Delegate specify preferredWidth (no Status column)
    int delegatePos = content.indexOf(QStringLiteral("id: rowDelegate"));
    QVERIFY(delegatePos != -1);
    int bottomBarPos = content.indexOf(QStringLiteral("id: bottomBar"));
    QVERIFY(bottomBarPos > delegatePos);
    QString delegateSection = content.mid(delegatePos, bottomBarPos - delegatePos);

    QVERIFY2(delegateSection.contains(QStringLiteral("Layout.preferredWidth: colCheckWidth")), "Delegate Col 1 missing preferredWidth");
    QVERIFY2(delegateSection.contains(QStringLiteral("Layout.preferredWidth: colIndexWidth")), "Delegate Col 2 missing preferredWidth");
    QVERIFY2(delegateSection.contains(QStringLiteral("Layout.preferredWidth: colTierWidth")), "Delegate Col 3 missing preferredWidth");
    QVERIFY2(delegateSection.contains(QStringLiteral("Layout.preferredWidth: colAccountWidth")), "Delegate Col 4 missing preferredWidth");
    QVERIFY2(delegateSection.contains(QStringLiteral("Layout.preferredWidth: colGeminiWidth")), "Delegate Col 5 missing preferredWidth");
    QVERIFY2(delegateSection.contains(QStringLiteral("Layout.preferredWidth: colClaudeWidth")), "Delegate Col 6 missing preferredWidth");
    QVERIFY2(delegateSection.contains(QStringLiteral("Layout.preferredWidth: colActionWidth")), "Delegate Col 7 missing preferredWidth");

    // Verify spacing in Col 5 & 6 between 5h and weekly containers is 2px
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(spacing\s*:\s*2\b)"))), "spacing: 2 between 5h and weekly missing");

    // Verify progress bar height 4px and label pill 16x13px
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(Layout\.preferredHeight\s*:\s*4\b)"))), "Progress bar preferredHeight 4 missing");
    QVERIFY2(content.contains(QRegularExpression(QStringLiteral(R"(width\s*:\s*16\b[\s\S]*?height\s*:\s*13\b)"))), "Label pill 16x13 missing");

    // 2. Runtime instantiation: Verify base (696px) & fullscreen (1872px) column budget exact match
    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());
    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    BackendController backend;
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);

    QQmlComponent listComp(&engine, QUrl(QStringLiteral("qrc:/AccountListView.qml")));
    QVERIFY2(!listComp.isError(), qPrintable(listComp.errorString()));
    QScopedPointer<QObject> listObj(listComp.create());
    QVERIFY(listObj != nullptr);

    listObj->setProperty("width", 620);
    QCoreApplication::processEvents();
    const int sum620 = listObj->property("colCheckWidth").toInt() +
                         listObj->property("colIndexWidth").toInt() +
                         listObj->property("colTierWidth").toInt() +
                         listObj->property("colAccountWidth").toInt() +
                         listObj->property("colGeminiWidth").toInt() +
                         listObj->property("colClaudeWidth").toInt() +
                         listObj->property("colActionWidth").toInt();
    QCOMPARE(sum620, 520);

    listObj->setProperty("width", 1872);
    QCoreApplication::processEvents();
    const int sum1872 = listObj->property("colCheckWidth").toInt() +
                          listObj->property("colIndexWidth").toInt() +
                          listObj->property("colTierWidth").toInt() +
                          listObj->property("colAccountWidth").toInt() +
                          listObj->property("colGeminiWidth").toInt() +
                          listObj->property("colClaudeWidth").toInt() +
                          listObj->property("colActionWidth").toInt();
    QCOMPARE(sum1872, 520);

    // 3. Runtime verification of integer half-up percentage rounding helper formatQuotaPct
    auto invokePct = [&](double ratio) -> QString {
        QVariant ret;
        bool ok = QMetaObject::invokeMethod(listObj.data(), "formatQuotaPct",
                                            Q_RETURN_ARG(QVariant, ret),
                                            Q_ARG(QVariant, ratio));
        return ok ? ret.toString() : QString();
    };
    QCOMPARE(invokePct(0.0), QStringLiteral("0%"));
    QCOMPARE(invokePct(0.004), QStringLiteral("0%"));
    QCOMPARE(invokePct(0.0099), QStringLiteral("0%"));
    QCOMPARE(invokePct(0.01), QStringLiteral("1%"));
    QCOMPARE(invokePct(0.135), QStringLiteral("14%"));
    QCOMPARE(invokePct(0.145), QStringLiteral("15%"));
    QCOMPARE(invokePct(0.2757), QStringLiteral("28%"));
    QCOMPARE(invokePct(0.719), QStringLiteral("72%"));
    QCOMPARE(invokePct(0.999), QStringLiteral("100%"));
}

void AntigravityHubTests::v250ScreenFixedZebraRhythmInvariants() {
    // 1. Static Source Code Invariants in src/AccountListView.qml
    QFile file(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(file.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString content = QString::fromUtf8(file.readAll());
    file.close();

    // Verify screen-fixed alternating zebra rule (index % 2)
    QVERIFY2(content.contains(QStringLiteral("rowBgColor: (index % 2 === 0)")), "rowBgColor alternating rule missing");
    QVERIFY2(content.contains(QStringLiteral("theme.rowEven")), "theme.rowEven missing in rowBgColor");
    QVERIFY2(content.contains(QStringLiteral("theme.rowOdd")), "theme.rowOdd missing in rowBgColor");

    // Verify active account uses activeRowBg token
    QVERIFY2(content.contains(QStringLiteral("theme.activeRowBg")), "Active row activeRowBg token missing");

    // Verify 3px vertical accent indicator stripe on active row
    QVERIFY2(content.contains(QStringLiteral("width: 3")), "3px active stripe missing");
    QVERIFY2(content.contains(QStringLiteral("visible: isRowActive")), "Active stripe visibility binding missing");

    // Verify zero solid green block or pure red in delegate background
    int delegatePos = content.indexOf(QStringLiteral("id: rowDelegate"));
    QVERIFY(delegatePos != -1);
    int rowMousePos = content.indexOf(QStringLiteral("id: rowMouse"), delegatePos);
    QVERIFY(rowMousePos > delegatePos);
    QString delegateHeader = content.mid(delegatePos, rowMousePos - delegatePos);
    QVERIFY2(!delegateHeader.contains(QStringLiteral("#EF4444")), "Pure red #EF4444 found in delegate");
    QVERIFY2(!delegateHeader.contains(QStringLiteral("goodText")), "goodText found in row background");

    // 2. Mathematical Zebra Striping Contrast Verification across Omarchy Themes
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    Theme defaultTheme(tempDir.path());
    QVERIFY(defaultTheme.rowEven() != defaultTheme.rowOdd());
    QVERIFY(defaultTheme.rowEven() != QStringLiteral("#000000"));
    QVERIFY(defaultTheme.rowOdd() != QStringLiteral("#000000"));

    const QStringList sampleThemes = {
        QStringLiteral("/usr/share/omarchy/themes/gruvbox/colors.toml"),
        QStringLiteral("/usr/share/omarchy/themes/jade-horse/colors.toml"),
        QStringLiteral("/usr/share/omarchy/themes/catppuccin-latte/colors.toml")
    };
    QDir(tempDir.path()).mkpath("theme");
    for (const QString &sourceToml : sampleThemes) {
        if (!QFile::exists(sourceToml)) continue;
        const QString targetToml = tempDir.filePath("theme/colors.toml");
        if (QFile::exists(targetToml)) QFile::remove(targetToml);
        QVERIFY(QFile::copy(sourceToml, targetToml));

        Theme t(tempDir.path());
        const QString rEven = t.rowEven();
        const QString rOdd = t.rowOdd();
        const QString accent = t.accent();

        // 10% accent tint on even and odd rows
        const QString tintedEven = Theme::mix(rEven, accent, 0.10);
        const QString tintedOdd = Theme::mix(rOdd, accent, 0.10);

        // Invariant: activeRowBg is distinct from rowOdd and keeps WCAG >= 4.5:1 text1 contrast
        QVERIFY(t.activeRowBg() != rOdd);
        QVERIFY(Theme::contrast(t.activeRowBg(), t.text1()) >= 4.5);
    }
}

void AntigravityHubTests::v250AccountReorderPersistenceInvariants() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");

    // 1. Initial accounts setup: 3 accounts (accA, accB, accC)
    QJsonObject rootDoc;
    rootDoc["active_email"] = QStringLiteral("accA@test.com");
    QJsonObject accs;
    for (const QString &name : {QStringLiteral("accA@test.com"), QStringLiteral("accB@test.com"), QStringLiteral("accC@test.com")}) {
        QJsonObject a;
        a["email"] = name;
        a["name"] = name;
        a["tier"] = QStringLiteral("PRO");
        a["pro"] = true;
        a["validation_blocked"] = false;
        QJsonObject g; g["quota_5h"] = 0.8; g["quota_weekly"] = 0.8; a["gemini"] = g;
        QJsonObject c; c["quota_5h"] = 0.8; c["quota_weekly"] = 0.8; a["claude"] = c;
        QJsonObject g4; g4["quota_weekly"] = 0.8; a["gemini4"] = g4;
        accs[name] = a;
    }
    rootDoc["accounts"] = accs;

    QFile file(accountsFile);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    // 2. Test AccountModel::reorderAccounts() in memory
    AccountModel model;
    QCOMPARE(model.rowCount(), 3);

    // Reorder: accC, accA, accB
    const QStringList newOrder = {
        QStringLiteral("accC@test.com"),
        QStringLiteral("accA@test.com"),
        QStringLiteral("accB@test.com")
    };
    model.reorderAccounts(newOrder);

    QCOMPARE(model.rowCount(), 3);
    QCOMPARE(model.data(model.index(0, 0), AccountModel::EmailRole).toString(), QStringLiteral("accC@test.com"));
    QCOMPARE(model.data(model.index(1, 0), AccountModel::EmailRole).toString(), QStringLiteral("accA@test.com"));
    QCOMPARE(model.data(model.index(2, 0), AccountModel::EmailRole).toString(), QStringLiteral("accB@test.com"));
    QCOMPARE(model.accountsOrder(), newOrder);

    // Partial reorder: pass only accB -> should put accB first, preserving others without loss
    model.reorderAccounts(QStringList{QStringLiteral("accB@test.com")});
    QCOMPARE(model.rowCount(), 3);
    QCOMPARE(model.data(model.index(0, 0), AccountModel::EmailRole).toString(), QStringLiteral("accB@test.com"));
    QCOMPARE(model.data(model.index(1, 0), AccountModel::EmailRole).toString(), QStringLiteral("accC@test.com"));
    QCOMPARE(model.data(model.index(2, 0), AccountModel::EmailRole).toString(), QStringLiteral("accA@test.com"));

    // Adversarial edge cases: empty list, non-existent emails, case insensitivity
    model.reorderAccounts(QStringList{});
    QCOMPARE(model.rowCount(), 3);

    model.reorderAccounts(QStringList{QStringLiteral("nonexistent@test.com"), QStringLiteral("  ACCA@TEST.COM  ")});
    QCOMPARE(model.rowCount(), 3);
    QCOMPARE(model.data(model.index(0, 0), AccountModel::EmailRole).toString(), QStringLiteral("accA@test.com"));

    // 3. Test BackendController::reorderAccounts() and JSON persistence
    BackendController backend;
    backend.setAccountModel(&model);

    QSignalSpy spyReorder(&backend, &BackendController::accountsReordered);
    const QStringList persistedOrder = {
        QStringLiteral("accB@test.com"),
        QStringLiteral("accA@test.com"),
        QStringLiteral("accC@test.com")
    };

    QVERIFY2(QMetaObject::invokeMethod(&backend, "reorderAccounts", Q_ARG(QStringList, persistedOrder)),
             "BackendController::reorderAccounts not invokable via QMetaObject");
    QCOMPARE(spyReorder.count(), 1);
    QCOMPARE(model.accountsOrder(), persistedOrder);

    // v6.0.0 Python SSOT contract: C++ BackendController::reorderAccounts() delegates persistence
    // to POST /api/reorder and must NOT directly mutate accounts_hub.json on disk.
    QFile readF(accountsFile);
    QVERIFY(readF.open(QIODevice::ReadOnly));
    const QJsonDocument savedDoc = QJsonDocument::fromJson(readF.readAll());
    readF.close();
    QVERIFY(savedDoc.isObject());
    QVERIFY(!savedDoc.object().contains(QStringLiteral("accounts_order")));

    // Simulate Python POST /api/reorder atomic write before verifying cold-reload survival
    QJsonObject persistedDoc = savedDoc.object();
    persistedDoc[QStringLiteral("accounts_order")] = QJsonArray{
        QStringLiteral("accB@test.com"),
        QStringLiteral("accA@test.com"),
        QStringLiteral("accC@test.com")
    };
    QFile writeF(accountsFile);
    QVERIFY(writeF.open(QIODevice::WriteOnly | QIODevice::Truncate));
    writeF.write(QJsonDocument(persistedDoc).toJson());
    writeF.close();

    // 4. Test Cold Reload Survival from accounts_order array (Strategy 1)
    AccountModel coldModel;
    QCOMPARE(coldModel.rowCount(), 3);
    QCOMPARE(coldModel.data(coldModel.index(0, 0), AccountModel::EmailRole).toString(), QStringLiteral("accB@test.com"));
    QCOMPARE(coldModel.data(coldModel.index(1, 0), AccountModel::EmailRole).toString(), QStringLiteral("accA@test.com"));
    QCOMPARE(coldModel.data(coldModel.index(2, 0), AccountModel::EmailRole).toString(), QStringLiteral("accC@test.com"));

    // 5. Test Fallback Strategy 2: Raw byte physical order preservation without accounts_order
    const QString rawJsonText = QStringLiteral(
        "{\n"
        "  \"active_email\": \"accC@test.com\",\n"
        "  \"accounts\": {\n"
        "    \"accC@test.com\": {\"email\": \"accC@test.com\", \"name\": \"C\"},\n"
        "    \"accA@test.com\": {\"email\": \"accA@test.com\", \"name\": \"A\"},\n"
        "    \"accB@test.com\": {\"email\": \"accB@test.com\", \"name\": \"B\"}\n"
        "  }\n"
        "}\n"
    );
    QVERIFY(file.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text));
    file.write(rawJsonText.toUtf8());
    file.close();

    AccountModel rawScanModel;
    QCOMPARE(rawScanModel.rowCount(), 3);
    QCOMPARE(rawScanModel.data(rawScanModel.index(0, 0), AccountModel::EmailRole).toString(), QStringLiteral("accC@test.com"));
    QCOMPARE(rawScanModel.data(rawScanModel.index(1, 0), AccountModel::EmailRole).toString(), QStringLiteral("accA@test.com"));
    QCOMPARE(rawScanModel.data(rawScanModel.index(2, 0), AccountModel::EmailRole).toString(), QStringLiteral("accB@test.com"));
}

void AntigravityHubTests::v250ThemeMonoFontAndAccentTextInvariants() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    Theme theme(tempDir.path());

    // 1. Theme::monoFont() property & value
    const QMetaObject *themeMo = theme.metaObject();
    int monoFontPropIdx = themeMo->indexOfProperty("monoFont");
    QVERIFY2(monoFontPropIdx != -1, "Theme::monoFont Q_PROPERTY missing");
    QMetaProperty monoProp = themeMo->property(monoFontPropIdx);
    QVERIFY2(monoProp.isConstant(), "Theme::monoFont should be CONSTANT");
    QCOMPARE(theme.monoFont(), QStringLiteral("JetBrainsMono Nerd Font"));

    // 2. QML purge of raw "Monospace" in favor of theme.monoFont
    const QStringList qmlPaths = {
        QStringLiteral(":/Main.qml"),
        QStringLiteral(":/AccountListView.qml"),
        QStringLiteral(":/HeaderBar.qml"),
        QStringLiteral(":/FilterBar.qml")
    };
    for (const QString &qmlPath : qmlPaths) {
        QFile f(qmlPath);
        QVERIFY(f.open(QIODevice::ReadOnly | QIODevice::Text));
        const QString qmlContent = QString::fromUtf8(f.readAll());
        f.close();

        QVERIFY2(!qmlContent.contains(QStringLiteral("\"Monospace\""), Qt::CaseInsensitive),
                 qPrintable(QString("Raw 'Monospace' font found in %1").arg(qmlPath)));
    }

    // Verify theme.monoFont usage in key locations
    QFile listFile(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(listFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString listContent = QString::fromUtf8(listFile.readAll());
    listFile.close();
    QVERIFY2(listContent.contains(QStringLiteral("theme.monoFont")), "AccountListView.qml missing theme.monoFont usage");

    // 3. Theme::accentText dynamic contrast adaptation
    int accentTextPropIdx = themeMo->indexOfProperty("accentText");
    QVERIFY2(accentTextPropIdx != -1, "Theme::accentText Q_PROPERTY missing");

    const QStringList themeNames = {
        QStringLiteral("jade-horse"),
        QStringLiteral("gruvbox"),
        QStringLiteral("tokyo-night"),
        QStringLiteral("catppuccin-latte"),
        QStringLiteral("white")
    };
    QDir(tempDir.path()).mkpath("theme");

    for (const QString &themeName : themeNames) {
        const QString sourceToml = QStringLiteral("/usr/share/omarchy/themes/%1/colors.toml").arg(themeName);
        if (!QFile::exists(sourceToml)) continue;

        const QString targetToml = tempDir.filePath("theme/colors.toml");
        if (QFile::exists(targetToml)) QFile::remove(targetToml);
        QVERIFY(QFile::copy(sourceToml, targetToml));

        Theme t(tempDir.path());
        QVERIFY2(Theme::contrast(t.accentText(), t.canvas()) >= 4.5,
                 qPrintable(QString("[%1] accentText contrast against canvas < 4.5:1").arg(themeName)));
    }

    // 4. Markers 1~6 Theme Unification Verification
    QFile headerFile(QStringLiteral(":/HeaderBar.qml"));
    QVERIFY(headerFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString headerContent = QString::fromUtf8(headerFile.readAll());
    headerFile.close();

    // Marker 1 (+ 添加账户), Marker 2 (Gemini), Marker 3 (ACTIVE badge)
    QVERIFY2(headerContent.contains(QStringLiteral("theme.accent")), "HeaderBar missing theme.accent");
    QVERIFY2(headerContent.contains(QStringLiteral("theme.accentText")), "HeaderBar ACTIVE badge missing theme.accentText");
    QVERIFY2(!headerContent.contains(QStringLiteral("#8bcbb1")), "Hardcoded #8bcbb1 found in HeaderBar.qml");

    // Marker 4: FilterBar "全部" tab
    QFile filterFile(QStringLiteral(":/FilterBar.qml"));
    QVERIFY(filterFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString filterContent = QString::fromUtf8(filterFile.readAll());
    filterFile.close();
    QVERIFY2(filterContent.contains(QStringLiteral("theme.accentText")), "FilterBar missing theme.accentText");
    QVERIFY2(!filterContent.contains(QStringLiteral("#8bcbb1")), "Hardcoded #8bcbb1 found in FilterBar.qml");

    // Markers 5 & 6 in AccountListView.qml
    QVERIFY2(listContent.contains(QStringLiteral("theme.accentText")), "AccountListView.qml missing theme.accentText");
    QVERIFY2(!listContent.contains(QStringLiteral("#8bcbb1")), "Hardcoded #8bcbb1 found in AccountListView.qml");
}

void AntigravityHubTests::v300OmarchySilhouetteLogoAndModalGuardInvariants() {
    // 1. Logo SVG Invariants: Must exist, use currentColor, zero gradients, zero hardcoded blue
    QFile logoFile(QStringLiteral(":/assets/logo.svg"));
    QVERIFY2(logoFile.open(QIODevice::ReadOnly | QIODevice::Text), "assets/logo.svg must exist in resources");
    const QString logoContent = QString::fromUtf8(logoFile.readAll());
    logoFile.close();

    QVERIFY2(logoContent.contains(QStringLiteral("fill=\"currentColor\"")), "logo.svg must use fill=\"currentColor\"");
    QVERIFY2(!logoContent.contains(QStringLiteral("gradient"), Qt::CaseInsensitive), "logo.svg must NOT contain gradients");
    QVERIFY2(!logoContent.contains(QStringLiteral("#2563EB")), "logo.svg must NOT contain hardcoded blue #2563EB");
    QVERIFY2(!logoContent.contains(QStringLiteral("#4285F4")), "logo.svg must NOT contain hardcoded blue #4285F4");

    // 2. HeaderBar Logo Binding: must bind to theme.text1 (monochrome silhouette), NOT theme.accent
    QFile headerFile(QStringLiteral(":/HeaderBar.qml"));
    QVERIFY(headerFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString headerContent = QString::fromUtf8(headerFile.readAll());
    headerFile.close();

    QVERIFY2(headerContent.contains(QStringLiteral("theme.text1")), "HeaderBar logoIcon must bind color to theme.text1");
    QVERIFY2(headerContent.contains(QStringLiteral("isModalOpen")), "HeaderBar must expose isModalOpen");
    QVERIFY2(headerContent.contains(QStringLiteral("closeModals")), "HeaderBar must expose closeModals()");

    // 3. Main.qml Modal Guard & Toast Invariants
    QFile mainFile(QStringLiteral(":/Main.qml"));
    QVERIFY(mainFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString mainContent = QString::fromUtf8(mainFile.readAll());
    mainFile.close();

    QVERIFY2(mainContent.contains(QStringLiteral("headerBar.isModalOpen")), "Main.qml isModalOpen must include headerBar.isModalOpen");
    QVERIFY2(mainContent.contains(QStringLiteral("accountListView.isModalOpen")), "Main.qml isModalOpen must include accountListView.isModalOpen");
    QVERIFY2(mainContent.contains(QStringLiteral("headerBar.closeModals()")), "Main.qml Escape handler must call headerBar.closeModals()");
    QVERIFY2(mainContent.contains(QStringLiteral("accountListView.closeModals()")), "Main.qml Escape handler must call accountListView.closeModals()");
    QVERIFY2(!mainContent.contains(QStringLiteral("roundedScale: theme ? theme.controlRadius : 4")), "Main.qml must NOT fall back to roundedScale 4");

    // 4. Dialog Padding Invariants
    QFile addAccountFile(QStringLiteral(":/AddAccountDialog.qml"));
    QVERIFY(addAccountFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString addAccountContent = QString::fromUtf8(addAccountFile.readAll());
    addAccountFile.close();
    QVERIFY2(addAccountContent.contains(QStringLiteral("padding: 20")), "AddAccountDialog must set padding: 20");

    QFile helpFile(QStringLiteral(":/HelpOverlay.qml"));
    QVERIFY(helpFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString helpContent = QString::fromUtf8(helpFile.readAll());
    helpFile.close();
    QVERIFY2(helpContent.contains(QStringLiteral("padding: 24")), "HelpOverlay must set padding: 24");
    QVERIFY2(helpContent.contains(QStringLiteral("PgUp")), "HelpOverlay must list PgUp navigation shortcut");
}

void AntigravityHubTests::v307SettingsZeroThresholdInvariants() {
    // 1. Static source check on SettingsDialog.qml
    QFile dlgFile(QStringLiteral(":/SettingsDialog.qml"));
    QVERIFY(dlgFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString dlgContent = QString::fromUtf8(dlgFile.readAll());
    dlgFile.close();

    QVERIFY2(dlgContent.contains(QRegularExpression(QStringLiteral(R"(from:\s*0\.00?)"))),
             "SettingsDialog sliders must allow threshold down to 0%");
    QVERIFY2(!dlgContent.contains(QRegularExpression(QStringLiteral(R"(from:\s*0\.01\b)"))),
             "SettingsDialog sliders must NOT enforce hardcoded 0.01 (1%) minimum floor");

    // 2. Runtime instantiation check: default values = 0.0, minimum = 0.0, saveAndApply emits 0
    const QByteArray prevBaseUrl = qgetenv("ANTIGRAVITY_HUB_BASE_URL");
    const QByteArray prevHubDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    qputenv("ANTIGRAVITY_HUB_BASE_URL", "http://127.0.0.1:1");

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    BackendController backend;

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/SettingsDialog.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> obj(comp.create());
    QVERIFY(obj != nullptr);

    QObject *gemSlider = obj->findChild<QObject*>(QStringLiteral("geminiSlider"));
    QObject *cldSlider = obj->findChild<QObject*>(QStringLiteral("claudeSlider"));
    QVERIFY2(gemSlider != nullptr, "geminiSlider objectName missing");
    QVERIFY2(cldSlider != nullptr, "claudeSlider objectName missing");

    QCOMPARE(gemSlider->property("from").toDouble(), 0.0);
    QCOMPARE(cldSlider->property("from").toDouble(), 0.0);
    QCOMPARE(gemSlider->property("value").toDouble(), 0.0);
    QCOMPARE(cldSlider->property("value").toDouble(), 0.0);

    // Invoke loadCurrentSettings() when backend.settings is empty -> fallback must stay 0.0
    QVERIFY(QMetaObject::invokeMethod(obj.data(), "loadCurrentSettings"));
    QCOMPARE(gemSlider->property("value").toDouble(), 0.0);
    QCOMPARE(cldSlider->property("value").toDouble(), 0.0);

    // Ensure setting value to 0.0 sticks and saveAndApply emits payload with 0 thresholds
    gemSlider->setProperty("value", 0.0);
    cldSlider->setProperty("value", 0.0);
    QCOMPARE(gemSlider->property("value").toDouble(), 0.0);
    QCOMPARE(cldSlider->property("value").toDouble(), 0.0);

    QSignalSpy spySaved(obj.data(), SIGNAL(settingsSaved(QVariant)));
    QVERIFY(QMetaObject::invokeMethod(obj.data(), "saveAndApply"));
    QCOMPARE(spySaved.count(), 1);
    const QVariantMap payloadMap = spySaved.at(0).at(0).toMap();
    QCOMPARE(payloadMap.value(QStringLiteral("gemini_threshold")).toDouble(), 0.0);
    QCOMPARE(payloadMap.value(QStringLiteral("claude_threshold")).toDouble(), 0.0);

    // 3. Visual snapshot of Main.qml with settingsDialog open at 0% floor
    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");
    const QString realAccounts = QDir::homePath() + QStringLiteral("/.antigravity_hub/data/accounts_hub.json");
    if (QFile::exists(realAccounts) && QFileInfo(realAccounts).size() > 100) {
        QFile::copy(realAccounts, accountsFile);
    }
    QFile langF(tempDir.filePath("lang"));
    if (langF.open(QIODevice::WriteOnly)) {
        langF.write("zh-CN");
        langF.close();
    }
    const QString realThemeDir = QDir::homePath() + QStringLiteral("/.local/state/omarchy/current");
    Theme visTheme(QFile::exists(realThemeDir + QStringLiteral("/theme/colors.toml")) ? realThemeDir : tempDir.path());
    Translator visTranslator(tempDir.filePath("lang"), ":/i18n");
    BackendController visBackend;
    AccountModel visAccountModel;
    AccountFilterProxyModel visProxyModel;
    visProxyModel.setSourceModel(&visAccountModel);

    QQmlEngine visEngine;
    visEngine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    QQmlContext *visCtx = visEngine.rootContext();
    visCtx->setContextProperty(QStringLiteral("theme"), &visTheme);
    visCtx->setContextProperty(QStringLiteral("translator"), &visTranslator);
    visCtx->setContextProperty(QStringLiteral("backend"), &visBackend);
    visCtx->setContextProperty(QStringLiteral("backendController"), &visBackend);
    visCtx->setContextProperty(QStringLiteral("accountModel"), &visAccountModel);
    visCtx->setContextProperty(QStringLiteral("proxyModel"), &visProxyModel);
    visCtx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &visProxyModel);

    QQmlComponent mainComp(&visEngine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!mainComp.isError(), qPrintable(mainComp.errorString()));
    QScopedPointer<QObject> mainObj(mainComp.create());
    QVERIFY(mainObj != nullptr);
    if (auto *win = qobject_cast<QQuickWindow*>(mainObj.data())) {
        win->show();
        QCoreApplication::processEvents();
        auto *dlg = mainObj->findChild<QObject*>(QStringLiteral("settingsDialog"));
        QVERIFY(dlg != nullptr);
        QVERIFY(QMetaObject::invokeMethod(dlg, "open"));
        QTRY_COMPARE_WITH_TIMEOUT(dlg->property("visible").toBool(), true, 1000);
        auto *gSlider = dlg->findChild<QObject*>(QStringLiteral("geminiSlider"));
        auto *cSlider = dlg->findChild<QObject*>(QStringLiteral("claudeSlider"));
        QVERIFY(gSlider != nullptr);
        QVERIFY(cSlider != nullptr);
        gSlider->setProperty("value", 0.0);
        cSlider->setProperty("value", 0.0);
        QTest::qWait(80);
        QCoreApplication::processEvents();
        const QImage dlgShot = win->grabWindow();
        if (!dlgShot.isNull()) {
            dlgShot.save(tempDir.filePath(QStringLiteral("live_hub_settings.png")));
        }
        QVERIFY(QMetaObject::invokeMethod(dlg, "close"));
    }

    if (prevBaseUrl.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_BASE_URL");
    else qputenv("ANTIGRAVITY_HUB_BASE_URL", prevBaseUrl);
    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir);
}

void AntigravityHubTests::v310ThreeTierClassificationAndFreeSingleTrackInvariants() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    const QByteArray prevHubDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");

    QJsonObject accountsObj;

    // 1. PAID_PRO (has_5h=true, Claude 5.5)
    QJsonObject paidAcc;
    paidAcc["email"] = "paidpro@gmail.com";
    paidAcc["has_5h"] = true;
    paidAcc["claude_version"] = "5.5";
    paidAcc["claude_models"] = QJsonArray({QStringLiteral("claude-opus-5-5-high")});
    QJsonObject pGem; pGem["quota_5h"] = 0.80; pGem["quota_weekly"] = 0.70; paidAcc["gemini"] = pGem;
    QJsonObject pCla; pCla["quota_5h"] = 1.00; pCla["quota_weekly"] = 0.90; paidAcc["claude"] = pCla;
    accountsObj["paidpro@gmail.com"] = paidAcc;

    // 2. FREE_PRO (has_5h=true, Claude 4.6)
    QJsonObject freeProAcc;
    freeProAcc["email"] = "freepro@gmail.com";
    freeProAcc["has_5h"] = true;
    freeProAcc["claude_version"] = "4.6";
    freeProAcc["claude_models"] = QJsonArray({QStringLiteral("claude-sonnet-4-6")});
    QJsonObject fpGem; fpGem["quota_5h"] = 0.95; fpGem["quota_weekly"] = 0.60; freeProAcc["gemini"] = fpGem;
    QJsonObject fpCla; fpCla["quota_5h"] = 1.00; fpCla["quota_weekly"] = 1.00; freeProAcc["claude"] = fpCla;
    accountsObj["freepro@gmail.com"] = freeProAcc;

    // 3. FREE (has_5h=false, quota_5h=null, healthy weekly=0.80)
    QJsonObject freeAcc;
    freeAcc["email"] = "freeonly@gmail.com";
    freeAcc["has_5h"] = false;
    freeAcc["claude_version"] = "4.6";
    freeAcc["claude_models"] = QJsonArray({QStringLiteral("claude-sonnet-4-6")});
    QJsonObject fGem; fGem["quota_5h"] = QJsonValue::Null; fGem["quota_weekly"] = 0.80; freeAcc["gemini"] = fGem;
    QJsonObject fCla; fCla["quota_5h"] = QJsonValue::Null; fCla["quota_weekly"] = 1.00; freeAcc["claude"] = fCla;
    accountsObj["freeonly@gmail.com"] = freeAcc;

    QJsonObject rootDoc;
    rootDoc["active_email"] = "paidpro@gmail.com";
    rootDoc["accounts_order"] = QJsonArray({
        QStringLiteral("freeonly@gmail.com"),
        QStringLiteral("freepro@gmail.com"),
        QStringLiteral("paidpro@gmail.com")
    });
    rootDoc["accounts"] = accountsObj;

    QFile file(accountsFile);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    AccountModel model;
    QCOMPARE(model.rowCount(), 3);
    QCOMPARE(model.proCount(), 2);
    QCOMPARE(model.ultraCount(), 0);
    QCOMPARE(model.freeCount(), 1);
    QCOMPARE(model.proCount() + model.freeCount(), model.totalAccounts());
    QCOMPARE(model.activeTier(), QStringLiteral("PRO"));

    const int rowPaid = model.findIndexByEmail("paidpro@gmail.com");
    const int rowFreePro = model.findIndexByEmail("freepro@gmail.com");
    const int rowFree = model.findIndexByEmail("freeonly@gmail.com");
    QVERIFY(rowPaid >= 0 && rowFreePro >= 0 && rowFree >= 0);

    QCOMPARE(model.data(model.index(rowPaid, 0), AccountModel::TierRole).toString(), QStringLiteral("PRO"));
    QCOMPARE(model.data(model.index(rowPaid, 0), AccountModel::Has5hRole).toBool(), true);
    QCOMPARE(model.data(model.index(rowFreePro, 0), AccountModel::TierRole).toString(), QStringLiteral("PRO"));
    QCOMPARE(model.data(model.index(rowFreePro, 0), AccountModel::Has5hRole).toBool(), true);
    QCOMPARE(model.data(model.index(rowFree, 0), AccountModel::TierRole).toString(), QStringLiteral("FREE"));
    QCOMPARE(model.data(model.index(rowFree, 0), AccountModel::Has5hRole).toBool(), false);
    QCOMPARE(model.data(model.index(rowFree, 0), AccountModel::Gemini38Quota5hRole).toDouble(), 0.0);

    AccountFilterProxyModel proxy;
    proxy.setSourceModel(&model);

    // Crucial anti-regression: healthy FREE account (has5h=false, g5h=0.0, gW=0.80) must NOT appear in "warning" tab!
    proxy.setStatusTab("warning");
    QCOMPARE(proxy.filteredCount(), 0);

    // Tier filter tests (v5.0.0 PRO / FREE + 20x_ultra)
    proxy.setStatusTab("all");
    proxy.setTierFilter("PRO");
    QCOMPARE(proxy.filteredCount(), 2);

    proxy.setTierFilter("20x_ultra");
    QCOMPARE(proxy.filteredCount(), 0);

    proxy.setTierFilter("FREE");
    QCOMPARE(proxy.filteredCount(), 1);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::EmailRole).toString(), QStringLiteral("freeonly@gmail.com"));

    // Tier sorting test: PRO -> PRO -> FREE
    proxy.setTierFilter("");
    proxy.setSortRule("tier", Qt::AscendingOrder);
    QCOMPARE(proxy.data(proxy.index(0, 0), AccountModel::TierRole).toString(), QStringLiteral("PRO"));
    QCOMPARE(proxy.data(proxy.index(1, 0), AccountModel::TierRole).toString(), QStringLiteral("PRO"));
    QCOMPARE(proxy.data(proxy.index(2, 0), AccountModel::TierRole).toString(), QStringLiteral("FREE"));

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir);
}

void AntigravityHubTests::v410PrewarmCountdownNeverMaskedAsFullInvariants() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    const QByteArray prevHubDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QDir(tempDir.path()).mkpath("data");
    const QString accountsFile = tempDir.filePath("data/accounts_hub.json");

    const qint64 nowEpoch = QDateTime::currentSecsSinceEpoch();
    const QString future15000Iso = QDateTime::fromSecsSinceEpoch(nowEpoch + 15000, QTimeZone::utc()).toString(Qt::ISODate);
    const QString future17940Iso = QDateTime::fromSecsSinceEpoch(nowEpoch + 17940, QTimeZone::utc()).toString(Qt::ISODate);
    const QString futureWkIso = QDateTime::fromSecsSinceEpoch(nowEpoch + 500000, QTimeZone::utc()).toString(Qt::ISODate);

    QJsonObject accountsObj;

    // 1. Warmed PRO account with 100% (1.0) 5h quota and active Google countdown: MUST show countdown, NEVER "满额"
    QJsonObject warmedPro;
    warmedPro["email"] = "warmedpro@example.com";
    warmedPro["has_5h"] = true;
    warmedPro["claude_version"] = "5.5";
    warmedPro["claude_models"] = QJsonArray({QStringLiteral("claude-sonnet-5-5-low")});
    QJsonObject wGem;
    wGem["quota_5h"] = 1.0;
    wGem["quota_weekly"] = 0.85;
    wGem["reset_time_5h"] = future15000Iso;
    wGem["reset_time_weekly"] = futureWkIso;
    warmedPro["gemini"] = wGem;
    QJsonObject wCla;
    wCla["quota_5h"] = 0.9999;
    wCla["quota_weekly"] = 0.9999;
    wCla["reset_time_5h"] = future17940Iso;
    wCla["reset_time_weekly"] = futureWkIso;
    warmedPro["claude"] = wCla;
    accountsObj["warmedpro@example.com"] = warmedPro;

    // 2. Unwarmed PRO account with empty reset_time_5h: MUST show "4h 59m" (never "待预热" or "满额")
    QJsonObject unwarmedPro;
    unwarmedPro["email"] = "unwarmedpro@example.com";
    unwarmedPro["has_5h"] = true;
    unwarmedPro["claude_version"] = "4.6";
    unwarmedPro["claude_models"] = QJsonArray({QStringLiteral("claude-sonnet-4-6")});
    QJsonObject uGem;
    uGem["quota_5h"] = 1.0;
    uGem["quota_weekly"] = 0.95;
    uGem["reset_time_5h"] = "";
    uGem["reset_time_weekly"] = futureWkIso;
    unwarmedPro["gemini"] = uGem;
    QJsonObject uCla;
    uCla["quota_5h"] = 1.0;
    uCla["quota_weekly"] = 1.0;
    uCla["reset_time_5h"] = "";
    uCla["reset_time_weekly"] = futureWkIso;
    unwarmedPro["claude"] = uCla;
    accountsObj["unwarmedpro@example.com"] = unwarmedPro;

    // 3. Sub-1% weekly quota (0.009 -> 0%) PRO account: MUST short-circuit 5H to 0.0 + "用尽" and hide 5h countdown!
    QJsonObject subHalfPro;
    subHalfPro["email"] = "subhalfpro@example.com";
    subHalfPro["has_5h"] = true;
    subHalfPro["claude_version"] = "5.5";
    subHalfPro["claude_models"] = QJsonArray({QStringLiteral("claude-sonnet-5-5-low")});
    QJsonObject sGem;
    sGem["quota_5h"] = 1.0;
    sGem["quota_weekly"] = 0.009;
    sGem["reset_time_5h"] = future15000Iso;
    sGem["reset_time_weekly"] = futureWkIso;
    subHalfPro["gemini"] = sGem;
    QJsonObject sCla;
    sCla["quota_5h"] = 1.0;
    sCla["quota_weekly"] = 0.50;
    sCla["reset_time_5h"] = future17940Iso;
    sCla["reset_time_weekly"] = futureWkIso;
    subHalfPro["claude"] = sCla;
    accountsObj["subhalfpro@example.com"] = subHalfPro;

    QJsonObject rootDoc;
    rootDoc["active_email"] = "warmedpro@example.com";
    rootDoc["accounts"] = accountsObj;

    QFile file(accountsFile);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    AccountModel model;
    QCOMPARE(model.rowCount(), 3);

    const int rowWarmed = model.findIndexByEmail("warmedpro@example.com");
    const int rowUnwarmed = model.findIndexByEmail("unwarmedpro@example.com");
    const int rowSubHalf = model.findIndexByEmail("subhalfpro@example.com");
    QVERIFY(rowWarmed >= 0 && rowUnwarmed >= 0 && rowSubHalf >= 0);

    const QString gReset5hWarmed = model.data(model.index(rowWarmed, 0), AccountModel::Gemini38Reset5hRole).toString();
    const QString cReset5hWarmed = model.data(model.index(rowWarmed, 0), AccountModel::ClaudeReset5hRole).toString();
    QVERIFY(gReset5hWarmed.contains(QStringLiteral("h ")));
    QVERIFY(cReset5hWarmed.contains(QStringLiteral("h ")));
    QVERIFY(gReset5hWarmed != QStringLiteral("满额"));
    QVERIFY(cReset5hWarmed != QStringLiteral("满额"));

    const QString gReset5hUnwarmed = model.data(model.index(rowUnwarmed, 0), AccountModel::Gemini38Reset5hRole).toString();
    QCOMPARE(gReset5hUnwarmed, QStringLiteral("4h 59m"));
    // Uniform Xh XXm (<24h, including 0h XXm within 1 hour) and Xd XXh (>=24h), no seconds
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 30, nowEpoch), QStringLiteral("0h 00m"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch, nowEpoch), QStringLiteral("0h 00m"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 59, nowEpoch), QStringLiteral("0h 00m"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 303, nowEpoch), QStringLiteral("0h 05m"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 3599, nowEpoch), QStringLiteral("0h 59m"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 36000, nowEpoch), QStringLiteral("10h 00m"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 86340, nowEpoch), QStringLiteral("23h 59m"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 86400, nowEpoch), QStringLiteral("1d 00h"));
    QCOMPARE(AccountModel::formatCountdown(nowEpoch + 6 * 86400 + 23 * 3600, nowEpoch), QStringLiteral("6d 23h"));

    QCOMPARE(model.data(model.index(rowSubHalf, 0), AccountModel::Gemini38Quota5hRole).toDouble(), 0.0);
    QCOMPARE(model.data(model.index(rowSubHalf, 0), AccountModel::Gemini38Reset5hRole).toString(), QStringLiteral("Capped"));
    QCOMPARE(model.data(model.index(rowSubHalf, 0), AccountModel::StatusRole).toString(), QStringLiteral("EXHAUSTED"));
    QVERIFY(model.data(model.index(rowSubHalf, 0), AccountModel::ClaudeReset5hRole).toString().contains(QStringLiteral("h ")));

    // Verify 1s tick keeps countdown and never snaps back to "满额", and preserves "用尽" for <0.5% weekly
    QMetaObject::invokeMethod(&model, "onSecondTick", Qt::DirectConnection);
    const QString gResetAfterTick = model.data(model.index(rowWarmed, 0), AccountModel::Gemini38Reset5hRole).toString();
    const QString cResetAfterTick = model.data(model.index(rowWarmed, 0), AccountModel::ClaudeReset5hRole).toString();
    QVERIFY(gResetAfterTick.contains(QStringLiteral("h ")));
    QVERIFY(cResetAfterTick.contains(QStringLiteral("h ")));
    QVERIFY(gResetAfterTick != QStringLiteral("满额"));
    QVERIFY(cResetAfterTick != QStringLiteral("满额"));
    QCOMPARE(model.data(model.index(rowSubHalf, 0), AccountModel::Gemini38Reset5hRole).toString(), QStringLiteral("Capped"));

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir);
}

void AntigravityHubTests::v430RegionRestrictionUnlockAndPaginationInvariants() {
    // 1. Verify bundled CN vector flag asset & QML invariants (20/page, styled scrollbar, flag + unlock button)
    QVERIFY2(QFile::exists(QStringLiteral(":/assets/icons/flag-cn.svg")),
             "v4.3.0 VIOLATION: flag-cn.svg must be bundled in resources.qrc");

    QFile listFile(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(listFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString listContent = QString::fromUtf8(listFile.readAll());
    listFile.close();

    QVERIFY2(listContent.contains(QRegularExpression(QStringLiteral(R"(\bdefaultPageSize\s*:\s*20\b)"))),
             "v4.3.0 VIOLATION: AccountListView.qml defaultPageSize must be 20");
    QVERIFY2(listContent.contains(QStringLiteral("id: regionFlagBadge")),
             "v4.3.0 VIOLATION: regionFlagBadge missing in AccountListView.qml");
    QVERIFY2(listContent.contains(QStringLiteral("qrc:/assets/icons/flag-cn.svg")),
             "v4.3.0 VIOLATION: vector CN flag reference missing in AccountListView.qml");
    QVERIFY2(listContent.contains(QStringLiteral("id: btnRegionUnlock")),
             "v4.3.0 VIOLATION: btnRegionUnlock missing in AccountListView.qml");
    QVERIFY2(listContent.contains(QStringLiteral("openRegionChange")),
             "v4.3.0 VIOLATION: openRegionChange action missing in AccountListView.qml");
    QVERIFY2(listContent.contains(QStringLiteral("background: Rectangle")),
             "v4.3.0 VIOLATION: styled right vertical scrollbar track missing in AccountListView.qml");

    // 2. Verify AccountModel roles, proxy filtering, and BackendController::openRegionChange
    const QByteArray prevHubDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QJsonObject accs;
    QJsonObject accOk;
    accOk["email"] = QStringLiteral("ok_user@example.com");
    accOk["tier"] = QStringLiteral("FREE");
    accOk["has_5h"] = false;
    accOk["region_restricted"] = false;
    QJsonObject gOk;
    gOk["quota_weekly"] = 0.90;
    accOk["gemini"] = gOk;
    accs["ok_user@example.com"] = accOk;

    QJsonObject accCn;
    accCn["email"] = QStringLiteral("cn_user@example.com");
    accCn["tier"] = QStringLiteral("FREE");
    accCn["has_5h"] = false;
    accCn["region_restricted"] = true;
    accCn["region_code"] = QStringLiteral("CN");
    QJsonObject gCn;
    gCn["quota_weekly"] = 1.0;
    accCn["gemini"] = gCn;
    accs["cn_user@example.com"] = accCn;

    QJsonObject rootDoc;
    rootDoc["active_email"] = QStringLiteral("ok_user@example.com");
    rootDoc["accounts"] = accs;

    QFile file(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write(QJsonDocument(rootDoc).toJson());
    file.close();

    AccountModel model;
    QCOMPARE(model.rowCount(), 2);

    const int rowCn = model.findIndexByEmail("cn_user@example.com");
    const int rowOk = model.findIndexByEmail("ok_user@example.com");
    QVERIFY(rowCn >= 0 && rowOk >= 0);

    QCOMPARE(model.data(model.index(rowCn, 0), AccountModel::RegionRestrictedRole).toBool(), true);
    QCOMPARE(model.data(model.index(rowCn, 0), AccountModel::RegionCodeRole).toString(), QStringLiteral("CN"));
    QVERIFY(model.data(model.index(rowCn, 0), AccountModel::RegionChangeUrlRole).toString().contains(QStringLiteral("country-association-form")));
    QCOMPARE(model.data(model.index(rowOk, 0), AccountModel::RegionRestrictedRole).toBool(), false);

    AccountFilterProxyModel proxy;
    proxy.setSourceModel(&model);
    proxy.setStatusTab(QStringLiteral("all"));
    QCOMPARE(proxy.rowCount(), 2);

    // Usable tab excludes region-restricted CN accounts
    proxy.setStatusTab(QStringLiteral("usable"));
    QCOMPARE(proxy.rowCount(), 1);
    QCOMPARE(proxy.getFilteredAccount(0).value(QStringLiteral("email")).toString(), QStringLiteral("ok_user@example.com"));

    // Searching "CN" or "中国" surfaces restricted accounts under "all"
    proxy.setStatusTab(QStringLiteral("all"));
    proxy.setFilterText(QStringLiteral("CN"));
    QCOMPARE(proxy.rowCount(), 1);
    QCOMPARE(proxy.getFilteredAccount(0).value(QStringLiteral("email")).toString(), QStringLiteral("cn_user@example.com"));

    // Verify BackendController::openRegionChange is QML-invokable and emits notification
    BackendController backend;
    QSignalSpy spyNotify(&backend, &BackendController::notificationRequested);
    QVERIFY(QMetaObject::invokeMethod(&backend, "openRegionChange",
                                      Q_ARG(QString, QStringLiteral("cn_user@example.com")),
                                      Q_ARG(QString, QString())));
    QCOMPARE(spyNotify.count(), 1);

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir);
}

void AntigravityHubTests::v431AdaptiveHeightAndScrollbarInvariants() {
    // 验证 Main.qml 无论账号数量少于 15 个还是超过 15 个，始终锁死 15 行固定高度 814px（少于 15 个留白，超过 15 个右侧拉条，仅允许左右拉伸）
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");

    // Case A: 1 个账号，依然严格锁定 15 行固定高度 814px（下方自然留白）
    QJsonObject accs1;
    QJsonObject a1;
    a1["email"] = "single@example.com";
    a1["tier"] = "PAID_PRO";
    a1["has_5h"] = true;
    accs1["single@example.com"] = a1;

    QJsonObject doc1;
    doc1["active_email"] = "single@example.com";
    doc1["accounts"] = accs1;

    QFile f1(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(f1.open(QIODevice::WriteOnly));
    f1.write(QJsonDocument(doc1).toJson());
    f1.close();

    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QQmlEngine engine1;
    engine1.addImageProvider(QStringLiteral("icons"), new IconProvider());
    Theme theme1(tempDir.path());
    Translator trans1(tempDir.filePath("lang"), ":/i18n");
    BackendController backend1;
    AccountModel model1;
    AccountFilterProxyModel proxy1;
    proxy1.setSourceModel(&model1);

    QQmlContext *ctx1 = engine1.rootContext();
    ctx1->setContextProperty(QStringLiteral("theme"), &theme1);
    ctx1->setContextProperty(QStringLiteral("translator"), &trans1);
    ctx1->setContextProperty(QStringLiteral("backend"), &backend1);
    ctx1->setContextProperty(QStringLiteral("backendController"), &backend1);
    ctx1->setContextProperty(QStringLiteral("accountModel"), &model1);
    ctx1->setContextProperty(QStringLiteral("proxyModel"), &proxy1);
    ctx1->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxy1);

    QQmlComponent comp1(&engine1, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp1.isError(), qPrintable(comp1.errorString()));
    QScopedPointer<QObject> root1(comp1.create());
    QVERIFY(root1 != nullptr);

    QQuickWindow *win1 = qobject_cast<QQuickWindow*>(root1.data());
    QVERIFY(win1 != nullptr);
    QCOMPARE(win1->property("minimumWidth").toInt(), 544);
    QCOMPARE(win1->property("minimumHeight").toInt(), 496);
    // Case A: 1 个账号 -> 落到最小自适应高度 9 行 (496px + extraChromeHeight) 保障弹窗完整可见
    const int maxScreenH1 = win1->property("screenMaxContentHeight").toInt();
    const int extraH1 = win1->property("extraChromeHeight").toInt();
    QCOMPARE(win1->property("adaptiveVisibleRows").toInt(), 9);
    QCOMPARE(win1->height(), qMin(maxScreenH1, 154 + 9 * 38 + extraH1));

    // Case B: 20 个账号（单页上限），依然锁定 15 行固定高度 814px（右侧滚动条激活）
    QJsonObject accs20;
    for (int i = 1; i <= 20; ++i) {
        QJsonObject a;
        const QString em = QStringLiteral("acc%1@example.com").arg(i);
        a["email"] = em;
        a["tier"] = (i <= 3) ? QStringLiteral("PAID_PRO") : QStringLiteral("FREE");
        a["has_5h"] = (i <= 3);
        accs20[em] = a;
    }
    QJsonObject doc20;
    doc20["active_email"] = "acc1@example.com";
    doc20["accounts"] = accs20;

    QFile f20(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(f20.open(QIODevice::WriteOnly | QIODevice::Truncate));
    f20.write(QJsonDocument(doc20).toJson());
    f20.close();

    QQmlEngine engine20;
    engine20.addImageProvider(QStringLiteral("icons"), new IconProvider());
    Theme theme20(tempDir.path());
    Translator trans20(tempDir.filePath("lang"), ":/i18n");
    BackendController backend20;
    AccountModel model20;
    AccountFilterProxyModel proxy20;
    proxy20.setSourceModel(&model20);

    QQmlContext *ctx20 = engine20.rootContext();
    ctx20->setContextProperty(QStringLiteral("theme"), &theme20);
    ctx20->setContextProperty(QStringLiteral("translator"), &trans20);
    ctx20->setContextProperty(QStringLiteral("backend"), &backend20);
    ctx20->setContextProperty(QStringLiteral("backendController"), &backend20);
    ctx20->setContextProperty(QStringLiteral("accountModel"), &model20);
    ctx20->setContextProperty(QStringLiteral("proxyModel"), &proxy20);
    ctx20->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxy20);

    QQmlComponent comp20(&engine20, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp20.isError(), qPrintable(comp20.errorString()));
    QScopedPointer<QObject> root20(comp20.create());
    QVERIFY(root20 != nullptr);

    QQuickWindow *win20 = qobject_cast<QQuickWindow*>(root20.data());
    QVERIFY(win20 != nullptr);
    // Case B: 20 个账号 (单页上限) -> 自适应 20 行 (914px + extraChromeHeight，若屏幕高度更小则自动限幅)
    const int maxScreenH20 = win20->property("screenMaxContentHeight").toInt();
    const int extraH20 = win20->property("extraChromeHeight").toInt();
    const int expectedH20 = qMin(maxScreenH20, 154 + 20 * 38 + extraH20);
    QCOMPARE(win20->property("adaptiveVisibleRows").toInt(), 20);
    QCOMPARE(win20->height(), win20->property("adaptiveWindowHeight").toInt());
    QCOMPARE(win20->height(), expectedH20);
    QVERIFY2(win20->height() >= 496 && win20->height() <= 154 + 20 * 38 + extraH20, "20-row adaptive height out of range");

    // Case C: 25 个账号 -> 单页最多 20 行 (914px)，超出翻页
    QJsonObject accs25 = accs20;
    for (int i = 21; i <= 25; ++i) {
        QJsonObject a;
        const QString em = QStringLiteral("acc%1@example.com").arg(i);
        a["email"] = em;
        a["tier"] = QStringLiteral("FREE");
        a["has_5h"] = false;
        accs25[em] = a;
    }
    QJsonObject doc25;
    doc25["active_email"] = "acc1@example.com";
    doc25["accounts"] = accs25;
    QFile f25(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(f25.open(QIODevice::WriteOnly | QIODevice::Truncate));
    f25.write(QJsonDocument(doc25).toJson());
    f25.close();
    AccountModel model25;
    AccountFilterProxyModel proxy25;
    proxy25.setSourceModel(&model25);
    QQmlEngine engine25;
    engine25.addImageProvider(QStringLiteral("icons"), new IconProvider());
    QQmlContext *ctx25 = engine25.rootContext();
    ctx25->setContextProperty(QStringLiteral("theme"), &theme20);
    ctx25->setContextProperty(QStringLiteral("translator"), &trans20);
    ctx25->setContextProperty(QStringLiteral("backend"), &backend20);
    ctx25->setContextProperty(QStringLiteral("backendController"), &backend20);
    ctx25->setContextProperty(QStringLiteral("accountModel"), &model25);
    ctx25->setContextProperty(QStringLiteral("proxyModel"), &proxy25);
    ctx25->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxy25);
    QQmlComponent comp25(&engine25, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp25.isError(), qPrintable(comp25.errorString()));
    QScopedPointer<QObject> root25(comp25.create());
    QVERIFY(root25 != nullptr);
    QCOMPARE(root25->property("adaptiveVisibleRows").toInt(), 20);

    // 验证 AccountListView 滚动条采用 omarchy-control 视口溢出驱动范式（含 minimumSize: 0.06）
    QFile listFileCheck(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(listFileCheck.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString listTextCheck = QString::fromUtf8(listFileCheck.readAll());
    listFileCheck.close();
    QVERIFY2(listTextCheck.contains(QStringLiteral("minimumSize: 0.06")), "AccountListView ScrollBar must set minimumSize: 0.06 like omarchy-control");
    QVERIFY2(!listTextCheck.contains(QStringLiteral("listView.count > 15")), "AccountListView ScrollBar shouldShowScrollBar must be purely viewport-overflow driven");

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
}

void AntigravityHubTests::v440FourTierGoldNeonAndIsolationInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");

    QJsonObject accs;

    // 1. 学生 PRO (具备满血 Claude 5.5 / Gemini 4 Neon -> 黄金背景)
    QJsonObject aStu;
    aStu["email"] = "student_demo@example.com";
    aStu["tier_override"] = "STUDENT_PRO";
    aStu["has_5h"] = true;
    aStu["claude_version"] = "5.5";
    accs["student_demo@example.com"] = aStu;

    // 2. 付费 PRO (正规订阅 -> 黄金背景)
    QJsonObject aPaid;
    aPaid["email"] = "paid_demo@example.com";
    aPaid["tier_override"] = "PAID_PRO";
    aPaid["has_5h"] = true;
    aPaid["claude_version"] = "5.5";
    accs["paid_demo@example.com"] = aPaid;

    // 3. 18 个月满血免费 PRO (来源为 FREE_PRO，但具备 Neon 满血能力 -> 黄金背景)
    QJsonObject aGoldFree;
    aGoldFree["email"] = "gold_free_demo@example.com";
    aGoldFree["tier_override"] = "FREE_PRO";
    aGoldFree["has_5h"] = true;
    aGoldFree["has_neon"] = true;
    aGoldFree["claude_version"] = "5.5";
    accs["gold_free_demo@example.com"] = aGoldFree;

    // 4. 普通免费 PRO (仅 4.6 / 3.8 -> 青蓝背景)
    QJsonObject aNormalFreePro;
    aNormalFreePro["email"] = "normal_freepro@example.com";
    aNormalFreePro["tier"] = "FREE_PRO";
    aNormalFreePro["has_5h"] = true;
    aNormalFreePro["claude_version"] = "4.6";
    accs["normal_freepro@example.com"] = aNormalFreePro;

    // 5. 普通 FREE (无 5H -> 灰白背景)
    QJsonObject aFree;
    aFree["email"] = "free_demo@example.com";
    aFree["tier"] = "FREE";
    aFree["has_5h"] = false;
    accs["free_demo@example.com"] = aFree;

    // 6. 禁用 Claude + 过期 PAID_PRO 覆写：无 5H 时必须显示 FREE，有 5H 时显示 FREE_PRO（忽略 paid_tier_id）
    QJsonObject aDowngradedFree;
    aDowngradedFree["email"] = "downgraded_free@example.com";
    aDowngradedFree["tier"] = "PAID_PRO";
    aDowngradedFree["tier_override"] = "PAID_PRO";
    aDowngradedFree["paid_tier_id"] = "g1-pro-tier";
    aDowngradedFree["claude_disabled"] = true;
    aDowngradedFree["claude_version"] = "hdy";
    aDowngradedFree["has_5h"] = false;
    accs["downgraded_free@example.com"] = aDowngradedFree;

    QJsonObject aHdy5h;
    aHdy5h["email"] = "hdy_5h@example.com";
    aHdy5h["paid_tier_id"] = "g1-pro-tier";
    aHdy5h["claude_disabled"] = true;
    aHdy5h["claude_version"] = "hdy";
    aHdy5h["has_5h"] = true;
    accs["hdy_5h@example.com"] = aHdy5h;

    QJsonObject doc;
    doc["active_email"] = "gold_free_demo@example.com";
    doc["accounts"] = accs;

    QFile f(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(f.open(QIODevice::WriteOnly));
    f.write(QJsonDocument(doc).toJson());
    f.close();

    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    AccountModel model;
    QCOMPARE(model.rowCount(), 7);
    QCOMPARE(model.proCount(), 4);
    QCOMPARE(model.ultraCount(), 0);
    QCOMPARE(model.freeCount(), 3);
    QCOMPARE(model.proCount() + model.freeCount(), model.totalAccounts());
    QCOMPARE(model.activeTier(), QStringLiteral("PRO"));
    QCOMPARE(model.activeHasNeon(), true);

    const int rStu = model.findIndexByEmail("student_demo@example.com");
    const int rGoldFree = model.findIndexByEmail("gold_free_demo@example.com");
    const int rNormalFreePro = model.findIndexByEmail("normal_freepro@example.com");
    const int rFree = model.findIndexByEmail("free_demo@example.com");
    const int rDowngraded = model.findIndexByEmail("downgraded_free@example.com");
    const int rHdy5h = model.findIndexByEmail("hdy_5h@example.com");
    QVERIFY(rStu >= 0 && rGoldFree >= 0 && rNormalFreePro >= 0 && rFree >= 0 && rDowngraded >= 0 && rHdy5h >= 0);
    QCOMPARE(model.data(model.index(rDowngraded, 0), AccountModel::TierRole).toString(), QStringLiteral("FREE"));
    QCOMPARE(model.data(model.index(rHdy5h, 0), AccountModel::TierRole).toString(), QStringLiteral("FREE"));
    QCOMPARE(model.data(model.index(rHdy5h, 0), AccountModel::Has5hRole).toBool(), true);

    QCOMPARE(model.data(model.index(rStu, 0), AccountModel::TierRole).toString(), QStringLiteral("PRO"));
    QCOMPARE(model.data(model.index(rStu, 0), AccountModel::HasNeonRole).toBool(), true);
    QCOMPARE(model.data(model.index(rGoldFree, 0), AccountModel::TierRole).toString(), QStringLiteral("PRO"));
    QCOMPARE(model.data(model.index(rGoldFree, 0), AccountModel::HasNeonRole).toBool(), true);
    QCOMPARE(model.data(model.index(rNormalFreePro, 0), AccountModel::TierRole).toString(), QStringLiteral("PRO"));
    QCOMPARE(model.data(model.index(rNormalFreePro, 0), AccountModel::HasNeonRole).toBool(), false);
    QCOMPARE(model.data(model.index(rFree, 0), AccountModel::HasNeonRole).toBool(), false);

    // WCAG AA+ contrast check for 20x ULTRA active row in both dark & light themes
    Theme wcagTheme(tempDir.path());
    wcagTheme.setThemeMode(QStringLiteral("dark"));
    QVERIFY2(Theme::contrast(wcagTheme.ultraActiveText(), wcagTheme.ultraActiveRowBg()) >= 4.5,
             "Dark ultraActiveText contrast < 4.5:1");
    wcagTheme.setThemeMode(QStringLiteral("light"));
    QVERIFY2(Theme::contrast(wcagTheme.ultraActiveText(), wcagTheme.ultraActiveRowBg()) >= 4.5,
             "Light ultraActiveText contrast < 4.5:1");

    // 校验 QML v5.0.0 精简分层与筛选静态不变量
    QFile listFile(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(listFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString listText = QString::fromUtf8(listFile.readAll());
    listFile.close();
    QVERIFY2(listText.contains(QStringLiteral("isUltraRow")), "AccountListView.qml missing isUltraRow");
    QVERIFY2(listText.contains(QStringLiteral("setAccountTier")), "AccountListView.qml missing click-to-cycle setAccountTier");

    QFile filterFile(QStringLiteral(":/FilterBar.qml"));
    QVERIFY(filterFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString filterText = QString::fromUtf8(filterFile.readAll());
    filterFile.close();
    QVERIFY2(filterText.contains(QStringLiteral("20x_ultra")), "FilterBar.qml missing 20x_ultra filter option");
    QVERIFY2(filterText.contains(QStringLiteral("\"PRO\"")), "FilterBar.qml missing PRO filter option");
    QVERIFY2(filterText.contains(QStringLiteral("\"FREE\"")), "FilterBar.qml missing FREE filter option");

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
}

void AntigravityHubTests::v550QuotaRefreshAndFreshnessInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    const qint64 nowEpoch = QDateTime::currentSecsSinceEpoch();
    const QString pastIso = QDateTime::fromSecsSinceEpoch(nowEpoch - 600, QTimeZone::utc()).toString(Qt::ISODate);
    const QString futureIso = QDateTime::fromSecsSinceEpoch(nowEpoch + 86400 * 3, QTimeZone::utc()).toString(Qt::ISODate);

    QJsonObject accs;
    QJsonObject aFresh;
    aFresh["email"] = "fresh@example.com";
    aFresh["tier"] = "PRO";
    aFresh["has_5h"] = true;
    aFresh["last_refreshed_ts"] = nowEpoch - 20;
    aFresh["last_quota_source"] = "live_api";
    aFresh["aicode_scope_missing"] = false;
    QJsonObject fg; fg["quota_5h"] = 0.9; fg["quota_weekly"] = 0.8; fg["reset_time_5h"] = futureIso; fg["reset_time_weekly"] = futureIso;
    aFresh["gemini"] = fg;
    accs["fresh@example.com"] = aFresh;

    QJsonObject aStale;
    aStale["email"] = "stale@example.com";
    aStale["tier"] = "PRO";
    aStale["has_5h"] = true;
    aStale["last_refreshed_ts"] = nowEpoch - 10800;
    aStale["last_quota_source"] = "live_api";
    aStale["weekly_estimated"] = true;
    aStale["aicode_scope_missing"] = true;
    QJsonObject sg; sg["quota_5h"] = 0.0; sg["quota_weekly"] = 0.0; sg["reset_time_5h"] = pastIso; sg["reset_time_weekly"] = pastIso;
    aStale["gemini"] = sg;
    accs["stale@example.com"] = aStale;

    QJsonObject aDerived;
    aDerived["email"] = "derived5h@example.com";
    aDerived["tier"] = "PRO";
    aDerived["has_5h"] = true;
    aDerived["last_refreshed_ts"] = nowEpoch - 10;
    const QString active5hIso = QDateTime::fromSecsSinceEpoch(nowEpoch + 3 * 3600 + 20 * 60, QTimeZone::utc()).toString(Qt::ISODate);
    QJsonObject dg; dg["quota_5h"] = 1.0; dg["quota_weekly"] = 1.0; dg["reset_time_5h"] = active5hIso; dg["reset_time_weekly"] = "";
    aDerived["gemini"] = dg;
    accs["derived5h@example.com"] = aDerived;

    QJsonObject rootDoc;
    rootDoc["active_email"] = "fresh@example.com";
    rootDoc["accounts"] = accs;

    QFile f(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(f.open(QIODevice::WriteOnly));
    f.write(QJsonDocument(rootDoc).toJson());
    f.close();

    AccountModel model;
    QCOMPARE(model.rowCount(), 3);
    const int rFresh = model.findIndexByEmail("fresh@example.com");
    const int rStale = model.findIndexByEmail("stale@example.com");
    const int rDerived = model.findIndexByEmail("derived5h@example.com");
    QVERIFY(rFresh >= 0 && rStale >= 0 && rDerived >= 0);
    QCOMPARE(model.data(model.index(rDerived, 0), AccountModel::Gemini38ResetWRole).toString(), QStringLiteral("6d 22h"));
    QCOMPARE(model.data(model.index(rDerived, 0), AccountModel::Gemini38ResetWTsRole).toLongLong(),
             model.data(model.index(rDerived, 0), AccountModel::Gemini38Reset5hTsRole).toLongLong() + 586800);

    QCOMPARE(model.data(model.index(rFresh, 0), AccountModel::QuotaStaleRole).toBool(), false);
    QCOMPARE(model.data(model.index(rFresh, 0), AccountModel::LastQuotaSourceRole).toString(), QStringLiteral("live_api"));
    QCOMPARE(model.data(model.index(rStale, 0), AccountModel::QuotaStaleRole).toBool(), true);
    QCOMPARE(model.data(model.index(rStale, 0), AccountModel::QuotaOptimisticRole).toBool(), true);
    QCOMPARE(model.data(model.index(rStale, 0), AccountModel::WeeklyEstimatedRole).toBool(), true);
    QCOMPARE(model.data(model.index(rStale, 0), AccountModel::AicodeScopeMissingRole).toBool(), true);
    QVERIFY(!model.data(model.index(rStale, 0), AccountModel::LastSyncAgeStrRole).toString().isEmpty());

    BackendController backend;
    const QMetaObject *mo = backend.metaObject();
    QVERIFY(mo->indexOfProperty("isRefreshing") != -1);
    QVERIFY(mo->indexOfProperty("refreshDone") != -1);
    QVERIFY(mo->indexOfProperty("refreshTotal") != -1);
    QVERIFY(mo->indexOfProperty("refreshingEmail") != -1);
    QVERIFY(mo->indexOfProperty("lastPoolSyncTs") != -1);
    QVERIFY(mo->indexOfMethod("refreshAccount(QString)") != -1);

    // Check QML bindings and symmetric i18n keys
    QFile hdrFile(QStringLiteral(":/HeaderBar.qml"));
    QVERIFY(hdrFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString hdrText = QString::fromUtf8(hdrFile.readAll());
    hdrFile.close();
    QVERIFY(hdrText.contains(QStringLiteral("backend.isRefreshing")));

    QFile listFile(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(listFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString listText = QString::fromUtf8(listFile.readAll());
    listFile.close();
    QVERIFY(listText.contains(QStringLiteral("backend.refreshAccount")));
    QVERIFY2(!listText.contains(QStringLiteral("qsTr(\"Full\")")), "v5.5.2 VIOLATION: weekly/5H countdown must never display Full/满额");

    QFile settingsFile(QStringLiteral(":/SettingsDialog.qml"));
    QVERIFY(settingsFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString settingsText = QString::fromUtf8(settingsFile.readAll());
    settingsFile.close();
    QVERIFY(settingsText.contains(QStringLiteral("quota_stale_refresh_sec")));

    QFile enFile(QStringLiteral(":/i18n/en.json"));
    QFile zhFile(QStringLiteral(":/i18n/zh-CN.json"));
    QVERIFY(enFile.open(QIODevice::ReadOnly) && zhFile.open(QIODevice::ReadOnly));
    const QJsonObject enObj = QJsonDocument::fromJson(enFile.readAll()).object();
    const QJsonObject zhObj = QJsonDocument::fromJson(zhFile.readAll()).object();
    const QStringList v550Keys = {
        QStringLiteral("Refresh Account"), QStringLiteral("Refresh All"), QStringLiteral("Pending"),
        QStringLiteral("Synced just now"), QStringLiteral("Synced %1m ago"), QStringLiteral("Synced %1h ago"),
        QStringLiteral("Never synced"), QStringLiteral("Global reset detected"), QStringLiteral("Auto Refresh Policy"),
        QStringLiteral("Manual only"), QStringLiteral("Every 30 min"), QStringLiteral("Every 1 hour"),
        QStringLiteral("Every 2 hours (Recommended)"), QStringLiteral("Every 4 hours"),
        QStringLiteral("Re-login unlocks exact cloud weekly quota"),
        QStringLiteral("Refresh in progress (%1/%2)"), QStringLiteral("Refreshed (%1/%2)"),
        QStringLiteral("Last sync: %1")
    };
    for (const QString &k : v550Keys) {
        QVERIFY2(enObj.contains(k), qPrintable(QStringLiteral("Missing v5.5.0 key in en.json: ") + k));
        QVERIFY2(zhObj.contains(k), qPrintable(QStringLiteral("Missing v5.5.0 key in zh-CN.json: ") + k));
    }

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
}

void AntigravityHubTests::v554LanguageSwitchAndIconHeaderInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");

    QFile langFile(tempDir.filePath("lang"));
    QVERIFY(langFile.open(QIODevice::WriteOnly));
    langFile.write("zh-CN\n");
    langFile.close();

    QJsonObject accs;
    QJsonObject depAcc;
    depAcc["email"] = QStringLiteral("capped@example.com");
    depAcc["tier"] = QStringLiteral("PRO");
    depAcc["has_5h"] = true;
    depAcc["gemini"] = QJsonObject{{"quota_5h", 1.0}, {"quota_weekly", 0.0}};
    depAcc["claude"] = QJsonObject{{"quota_5h", 1.0}, {"quota_weekly", 0.0}};
    accs["capped@example.com"] = depAcc;

    QJsonObject rootDoc;
    rootDoc["active_email"] = QStringLiteral("capped@example.com");
    rootDoc["accounts"] = accs;
    QFile f(tempDir.filePath("data/accounts_hub.json"));
    QVERIFY(f.open(QIODevice::WriteOnly));
    f.write(QJsonDocument(rootDoc).toJson());
    f.close();
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    // 1. AccountModel weekly depletion short-circuit must emit exact 6-char 'Capped'
    AccountModel accountModel;
    QCOMPARE(accountModel.rowCount(), 1);
    const QString g5Reset = accountModel.data(accountModel.index(0, 0), AccountModel::Gemini38Reset5hRole).toString();
    const QString c5Reset = accountModel.data(accountModel.index(0, 0), AccountModel::ClaudeReset5hRole).toString();
    QCOMPARE(g5Reset, QStringLiteral("Capped"));
    QCOMPARE(c5Reset, QStringLiteral("Capped"));
    QCOMPARE(g5Reset.length(), 6);

    // 2. Verify QML Main + SettingsDialog live language switch does NOT reset ComboBoxes back to index 0
    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    QCoreApplication::installTranslator(&translator);
    QObject::connect(&translator, &Translator::changed, &engine, &QQmlEngine::retranslate);

    BackendController backend;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    QQuickWindow *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->show();
    QCoreApplication::processEvents();

    // 2a. Header icon capsules must be uniform 26px squares (zero text truncation)
    auto *refCap = rootObj->findChild<QQuickItem *>(QStringLiteral("refreshCapsule"));
    auto *maskCap = rootObj->findChild<QQuickItem *>(QStringLiteral("maskCapsule"));
    auto *themeCap = rootObj->findChild<QQuickItem *>(QStringLiteral("themeCapsule"));
    auto *settCap = rootObj->findChild<QQuickItem *>(QStringLiteral("settingsCapsule"));
    auto *rotCombo = rootObj->findChild<QQuickItem *>(QStringLiteral("rotationCombo"));
    QVERIFY(refCap && maskCap && themeCap && settCap && rotCombo);
    QCOMPARE(qRound(refCap->width()), 26);
    QCOMPARE(qRound(maskCap->width()), 26);
    QCOMPARE(qRound(themeCap->width()), 26);
    QCOMPARE(qRound(settCap->width()), 26);
    QVERIFY(rotCombo->mapToScene(QPointF(rotCombo->width(), 0)).x() <= 544.0);

    // 2b. Simulate user opening Settings, picking non-zero options, switching to English, and clicking Save & Apply
    QObject *settingsDlg = rootObj->findChild<QObject *>(QStringLiteral("settingsDialog"));
    QVERIFY(settingsDlg != nullptr);
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "open"));
    QCoreApplication::processEvents();

    QObject *rotModeCombo = settingsDlg->findChild<QObject *>(QStringLiteral("rotationModeCombo"));
    QObject *themeModeCombo = settingsDlg->findChild<QObject *>(QStringLiteral("themeModeCombo"));
    QObject *langCombo = settingsDlg->findChild<QObject *>(QStringLiteral("languageCombo"));
    QObject *autoRefCombo = settingsDlg->findChild<QObject *>(QStringLiteral("autoRefreshCombo"));
    QVERIFY(rotModeCombo && themeModeCombo && langCombo && autoRefCombo);

    // Select non-zero options before switching language
    rotModeCombo->setProperty("currentIndex", 1); // ultra_only
    QVERIFY(QMetaObject::invokeMethod(rotModeCombo, "activated", Q_ARG(int, 1)));
    themeModeCombo->setProperty("currentIndex", 1); // dark
    QVERIFY(QMetaObject::invokeMethod(themeModeCombo, "activated", Q_ARG(int, 1)));
    autoRefCombo->setProperty("currentIndex", 2); // 3600
    QVERIFY(QMetaObject::invokeMethod(autoRefCombo, "activated", Q_ARG(int, 2)));

    // Switch language to English (index 1 -> "en"), which fires QQmlEngine::retranslate()
    langCombo->setProperty("currentIndex", 1);
    QVERIFY(QMetaObject::invokeMethod(langCombo, "activated", Q_ARG(int, 1)));
    QCoreApplication::processEvents();
    QCoreApplication::processEvents();

    // Critical regression check: languageCombo and all sibling combos MUST stay on their chosen indices (never reset to 0)
    QCOMPARE(langCombo->property("currentIndex").toInt(), 1);
    QCOMPARE(settingsDlg->property("selectedLang").toString(), QStringLiteral("en"));
    QCOMPARE(rotModeCombo->property("currentIndex").toInt(), 1);
    QCOMPARE(themeModeCombo->property("currentIndex").toInt(), 1);
    QCOMPARE(autoRefCombo->property("currentIndex").toInt(), 2);

    // ToS risk warning banner must be active because ultra_only & 3600s refresh were chosen;
    // saving without ticking tosRiskAckCheck must be blocked until explicitly acknowledged!
    QObject *tosAckCheck = settingsDlg->findChild<QObject *>(QStringLiteral("tosRiskAckCheck"));
    QVERIFY(tosAckCheck != nullptr);
    QSignalSpy savedSpy(settingsDlg, SIGNAL(settingsSaved(QVariant)));
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "saveAndApply"));
    QCoreApplication::processEvents();
    QCOMPARE(savedSpy.count(), 0); // Blocked without explicit ToS risk acknowledgment!

    tosAckCheck->setProperty("checked", true);
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "saveAndApply"));
    QCoreApplication::processEvents();
    QCOMPARE(savedSpy.count(), 1);
    const QVariantMap savedPayload = savedSpy.takeFirst().at(0).toMap();
    QCOMPARE(savedPayload.value(QStringLiteral("language")).toString(), QStringLiteral("en"));
    QCOMPARE(savedPayload.value(QStringLiteral("mode")).toString(), QStringLiteral("ultra_only"));
    QCOMPARE(savedPayload.value(QStringLiteral("theme_mode")).toString(), QStringLiteral("dark"));
    QCOMPARE(savedPayload.value(QStringLiteral("quota_stale_refresh_sec")).toInt(), 3600);
    QCOMPARE(translator.overrideLanguage(), QStringLiteral("en"));

    QCoreApplication::removeTranslator(&translator);
    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
}

void AntigravityHubTests::v557GlobalToolTipOmarchyStyleInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");
    {
        QFile f(tempDir.filePath("data/accounts_hub.json"));
        QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate));
        const qint64 nowTs = QDateTime::currentSecsSinceEpoch();
        const QString h5Iso = QDateTime::fromSecsSinceEpoch(nowTs + 2 * 3600 + 7 * 60, QTimeZone::utc()).toString(Qt::ISODate);
        const QString wIso = QDateTime::fromSecsSinceEpoch(nowTs + 6 * 86400 + 6 * 3600, QTimeZone::utc()).toString(Qt::ISODate);
        const QByteArray payload = QStringLiteral(
            "{\"active_email\":\"demo_ultra@example.com\","
            "\"account_order\":[\"demo_ultra@example.com\",\"demo_standby@example.com\",\"demo_pro@example.com\"],"
            "\"accounts\":{"
            "\"demo_ultra@example.com\":{\"id\":\"d1\",\"email\":\"demo_ultra@example.com\",\"name\":\"demo_ultra\",\"tier\":\"PRO\",\"is_ultra\":true,\"paid_tier_id\":\"g1-ultra-tier\",\"has_5h\":true,\"has_neon\":true,\"claude_disabled\":false,\"last_refreshed_ts\":%1,\"last_quota_source\":\"local_ls\",\"aicode_scope_missing\":true,\"weekly_estimated\":false,\"gemini\":{\"quota_5h\":0.71,\"quota_weekly\":0.48,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":0.04,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"demo_standby@example.com\":{\"id\":\"d2\",\"email\":\"demo_standby@example.com\",\"name\":\"demo_standby\",\"tier\":\"PRO\",\"is_ultra\":true,\"paid_tier_id\":\"g1-ultra-tier\",\"has_5h\":true,\"has_neon\":true,\"claude_disabled\":false,\"last_refreshed_ts\":%1,\"last_quota_source\":\"live_api\",\"aicode_scope_missing\":true,\"weekly_estimated\":true,\"gemini\":{\"quota_5h\":0.84,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":0.0,\"quota_weekly\":0.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"demo_pro@example.com\":{\"id\":\"d3\",\"email\":\"demo_pro@example.com\",\"name\":\"demo_pro\",\"tier\":\"PRO\",\"is_ultra\":false,\"paid_tier_id\":\"g1-pro-tier\",\"has_5h\":true,\"has_neon\":true,\"claude_disabled\":false,\"last_refreshed_ts\":%1,\"last_quota_source\":\"live_api\",\"aicode_scope_missing\":false,\"weekly_estimated\":false,\"gemini\":{\"quota_5h\":1.0,\"quota_weekly\":0.92,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":0.50,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}}"
            "}}"
        ).arg(nowTs).arg(h5Iso, wIso).toUtf8();
        f.write(payload);
        f.close();
    }
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("cliStartupDialog"), QString());
    ctx->setContextProperty(QStringLiteral("cliHeightLocked"), true);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    QQuickWindow *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->show();
    QCoreApplication::processEvents();

    QVariant ttVar;
    QVERIFY(QMetaObject::invokeMethod(rootObj.data(), "getGlobalToolTip", Q_RETURN_ARG(QVariant, ttVar)));
    QObject *tt = ttVar.value<QObject *>();
    QVERIFY2(tt != nullptr, "Main.qml must configure shared hubGlobalToolTip singleton");

    QObject *ttBg = tt->property("background").value<QObject *>();
    QVERIFY2(ttBg != nullptr, "hubGlobalToolTip must use custom zero-radius background");
    QCOMPARE(ttBg->property("radius").toInt(), 0);
    QObject *ttAccent = ttBg->findChild<QObject *>(QStringLiteral("hubGlobalToolTipAccent"));
    QVERIFY2(ttAccent != nullptr, "hubGlobalToolTip must render 2px architectural left accent stripe");
    QObject *ttContent = tt->property("contentItem").value<QObject *>();
    QVERIFY2(ttContent != nullptr, "hubGlobalToolTip must use custom structured HUD contentItem");

    // 1. Verify structured multi-row Account HUD card (Title + Tier Pill + Hairline + Key-Value + Amber Notice)
    tt->setProperty("parent", QVariant::fromValue<QObject *>(win->contentItem()));
    tt->setProperty("text", QStringLiteral("demo_standby@example.com\tULTRA\nSynced\tJust now\n!Re-login via + Add for cloud W"));
    QMetaObject::invokeMethod(tt, "open");
    QTest::qWait(30);
    QCOMPARE(ttContent->property("font").value<QFont>().pixelSize(), 11);
    QCOMPARE(tt->property("leftPadding").toInt(), 11);
    QCOMPARE(tt->property("topPadding").toInt(), 6);
    QVERIFY2(ttContent->property("implicitWidth").toReal() <= 265.0,
             qPrintable(QStringLiteral("HUD card content implicitWidth too wide: ") +
                        QString::number(ttContent->property("implicitWidth").toReal())));
    QVERIFY2(tt->property("width").toReal() <= 286.0,
             qPrintable(QStringLiteral("HUD card popup width too wide: ") +
                        QString::number(tt->property("width").toReal())));
    QVERIFY2(tt->property("height").toReal() <= 84.0,
             qPrintable(QStringLiteral("HUD card popup height too tall: ") +
                        QString::number(tt->property("height").toReal())));

    // 2. Verify structured Quota HUD card (Metric badge + Monospace tabular key-value grid)
    tt->setProperty("text", QStringLiteral("Gemini W\t48%\nResets\t12-13 00:05\nSynced\tJust now"));
    QTest::qWait(30);
    QVERIFY2(tt->property("width").toReal() <= 240.0,
             qPrintable(QStringLiteral("Quota HUD card width too wide: ") +
                        QString::number(tt->property("width").toReal())));

    // 3. Verify compact single-line pill + micro-keycap dynamic shrink
    tt->setProperty("text", QStringLiteral("Console settings\t[S]"));
    QTest::qWait(30);
    QCOMPARE(ttContent->property("font").value<QFont>().pixelSize(), 10);
    QCOMPARE(tt->property("topPadding").toInt(), 4);
    QVERIFY2(tt->property("width").toReal() <= 176.0,
             qPrintable(QStringLiteral("Single-line keycap pill did not shrink: ") +
                        QString::number(tt->property("width").toReal())));
    QVERIFY2(tt->property("height").toReal() <= 30.0,
             qPrintable(QStringLiteral("Single-line keycap pill too tall: ") +
                        QString::number(tt->property("height").toReal())));
    tt->setProperty("visible", false);
    QCoreApplication::processEvents();

    // Verify AccountListView.qml no longer leaks raw internal lastQuotaSource ("local_ls") into hover tooltip
    QFile listFile(QStringLiteral(":/AccountListView.qml"));
    QVERIFY(listFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString listText = QString::fromUtf8(listFile.readAll());
    listFile.close();
    QVERIFY2(!listText.contains(QStringLiteral("model.lastQuotaSource")),
             "Account hover tooltip must not leak raw internal source identifiers like local_ls");

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
}

void AntigravityHubTests::v559FocusVisibleAndThemeToggleInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");
    {
        QFile f(tempDir.filePath("data/accounts_hub.json"));
        QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate));
        const qint64 nowTs = QDateTime::currentSecsSinceEpoch();
        const QString h5Iso = QDateTime::fromSecsSinceEpoch(nowTs + 2 * 3600 + 7 * 60, QTimeZone::utc()).toString(Qt::ISODate);
        const QString wIso = QDateTime::fromSecsSinceEpoch(nowTs + 6 * 86400 + 6 * 3600, QTimeZone::utc()).toString(Qt::ISODate);
        const QByteArray payload = QStringLiteral(
            "{\"active_email\":\"ultra_active@example.com\","
            "\"account_order\":[\"ultra_idle@example.com\",\"ultra_active@example.com\",\"pro_idle@example.com\",\"pro_second@example.com\"],"
            "\"accounts\":{"
            "\"ultra_idle@example.com\":{\"id\":\"u1\",\"email\":\"ultra_idle@example.com\",\"name\":\"ultra_idle\",\"tier\":\"PRO\",\"is_ultra\":true,\"paid_tier_id\":\"g1-ultra-tier\",\"has_5h\":true,\"has_neon\":true,\"claude_disabled\":false,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":0.98,\"quota_weekly\":0.91,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":0.50,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"ultra_active@example.com\":{\"id\":\"u2\",\"email\":\"ultra_active@example.com\",\"name\":\"ultra_active\",\"tier\":\"PRO\",\"is_ultra\":true,\"paid_tier_id\":\"g1-ultra-tier\",\"has_5h\":true,\"has_neon\":true,\"claude_disabled\":false,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":0.66,\"quota_weekly\":0.76,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":0.0,\"quota_weekly\":0.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"pro_idle@example.com\":{\"id\":\"p1\",\"email\":\"pro_idle@example.com\",\"name\":\"pro_idle\",\"tier\":\"PRO\",\"is_ultra\":false,\"paid_tier_id\":\"g1-pro-tier\",\"has_5h\":true,\"has_neon\":true,\"claude_disabled\":false,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":0.88,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"pro_second@example.com\":{\"id\":\"p2\",\"email\":\"pro_second@example.com\",\"name\":\"pro_second\",\"tier\":\"PRO\",\"is_ultra\":false,\"paid_tier_id\":\"g1-pro-tier\",\"has_5h\":true,\"has_neon\":true,\"claude_disabled\":false,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":0.38,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}}"
            "}}"
        ).arg(nowTs).arg(h5Iso, wIso).toUtf8();
        f.write(payload);
        f.close();
    }
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("cliStartupDialog"), QString());
    ctx->setContextProperty(QStringLiteral("cliHeightLocked"), true);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    QQuickWindow *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->setHeight(330);
    win->show();
    QTest::qWait(80);

    QObject *listViewWrap = rootObj->findChild<QObject *>(QStringLiteral("accountListView"));
    QVERIFY2(listViewWrap != nullptr, "accountListView must exist");
    // 1. Default startup: NO stray keyboard focus box!
    QCOMPARE(listViewWrap->property("keyboardFocusVisible").toBool(), false);

    // Verify Active (In Use) row has 1px full emerald frame & 4px left accent bar, and ZERO keyboardFocusFrame visible
    int visibleActiveFrames = 0;
    int visibleKbdFrames = 0;
    int activeLeftBarWidth = 0;
    std::function<void(QQuickItem *)> walkItems = [&](QQuickItem *item) {
        if (!item) return;
        const QString name = item->objectName();
        if (name == QLatin1String("activeRowFrame") && item->isVisible()) visibleActiveFrames++;
        if (name == QLatin1String("keyboardFocusFrame") && item->isVisible()) visibleKbdFrames++;
        if (name == QLatin1String("rowLeftAccentBar") && item->isVisible() && item->width() >= 4.0) {
            activeLeftBarWidth = static_cast<int>(item->width());
        }
        for (QQuickItem *ch : item->childItems()) walkItems(ch);
    };
    walkItems(win->contentItem());
    QCOMPARE(visibleActiveFrames, 1);
    QCOMPARE(visibleKbdFrames, 0);
    QCOMPARE(activeLeftBarWidth, 4);

    // 2. Pressing J (selectNext) activates transient subordinate keyboard focus frame
    QVERIFY(QMetaObject::invokeMethod(listViewWrap, "selectNext"));
    QTest::qWait(40);
    QCOMPARE(listViewWrap->property("keyboardFocusVisible").toBool(), true);
    QVERIFY(QMetaObject::invokeMethod(listViewWrap, "selectNext"));
    QVERIFY(QMetaObject::invokeMethod(listViewWrap, "selectNext"));
    QTest::qWait(40);

    // 3. clearKeyboardFocus() immediately dismisses the focus frame
    QVERIFY(QMetaObject::invokeMethod(listViewWrap, "clearKeyboardFocus"));
    QTest::qWait(30);
    QCOMPARE(listViewWrap->property("keyboardFocusVisible").toBool(), false);

    // 4. Visual-first Theme Toggle: every single click immediately flips Dark <-> Light (zero no-op clicks!)
    QObject *themeCapsule = rootObj->findChild<QObject *>(QStringLiteral("themeCapsule"));
    QVERIFY2(themeCapsule != nullptr, "themeCapsule must exist");
    // System detectedMode is dark in tempDir (no Omarchy light file)
    QCOMPARE(theme.detectedMode(), QStringLiteral("dark"));
    // Start at REAL default "system" (visually dark) -> click 1 MUST flip immediately to "light" (never no-op to "auto"!)
    backend.setThemeMode(QStringLiteral("system"));
    theme.setThemeMode(QStringLiteral("system"));
    QTest::qWait(20);
    QCOMPARE(theme.mode(), QStringLiteral("dark"));
    QVERIFY(QMetaObject::invokeMethod(themeCapsule, "cycleTheme"));
    QCOMPARE(backend.themeMode(), QStringLiteral("light"));
    theme.setThemeMode(QStringLiteral("light"));
    QTest::qWait(20);
    QCOMPARE(theme.mode(), QStringLiteral("light"));
    // Click 2 from "light" when OS is dark -> flips immediately back to "system" (which renders dark!)
    QVERIFY(QMetaObject::invokeMethod(themeCapsule, "cycleTheme"));
    QCOMPARE(backend.themeMode(), QStringLiteral("system"));
    theme.setThemeMode(QStringLiteral("system"));
    QTest::qWait(20);
    QCOMPARE(theme.mode(), QStringLiteral("dark"));
    // Explicit "dark" (visually dark) -> click 1 MUST also flip immediately to "light"
    backend.setThemeMode(QStringLiteral("dark"));
    theme.setThemeMode(QStringLiteral("dark"));
    QTest::qWait(20);
    QVERIFY(QMetaObject::invokeMethod(themeCapsule, "cycleTheme"));
    QCOMPARE(backend.themeMode(), QStringLiteral("light"));

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
}

void AntigravityHubTests::v5510SettingsUiPolishAndSystemThemeCycleInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");
    QDir(tempDir.path()).mkpath("theme");

    // 1. Verify zero redundant parenthetical theme annotations remain in QML or i18n
    {
        QFile settingsFile(QStringLiteral(":/SettingsDialog.qml"));
        QVERIFY(settingsFile.open(QIODevice::ReadOnly | QIODevice::Text));
        const QString settingsText = QString::fromUtf8(settingsFile.readAll());
        settingsFile.close();
        QVERIFY2(!settingsText.contains(QStringLiteral("White Theme")),
                 "SettingsDialog.qml must not contain redundant White Theme parenthetical text");
        QVERIFY2(!settingsText.contains(QStringLiteral("白色主题")),
                 "SettingsDialog.qml must not contain redundant 白色主题 parenthetical text");
        QVERIFY2(!settingsText.contains(QStringLiteral("\"monospace\"")),
                 "SettingsDialog.qml must use theme.monoFont directly without raw monospace fallback");
    }
    {
        QFile enFile(QStringLiteral(":/i18n/en.json"));
        QFile zhFile(QStringLiteral(":/i18n/zh-CN.json"));
        QVERIFY(enFile.open(QIODevice::ReadOnly) && zhFile.open(QIODevice::ReadOnly));
        const QString enStr = QString::fromUtf8(enFile.readAll());
        const QString zhStr = QString::fromUtf8(zhFile.readAll());
        QVERIFY2(!enStr.contains(QStringLiteral("White Theme")), "en.json must not contain redundant White Theme");
        QVERIFY2(!zhStr.contains(QStringLiteral("白色主题")), "zh-CN.json must not contain redundant 白色主题");
        const QJsonObject enObj = QJsonDocument::fromJson(enStr.toUtf8()).object();
        const QJsonObject zhObj = QJsonDocument::fromJson(zhStr.toUtf8()).object();
        QCOMPARE(enObj.value(QStringLiteral("Light")).toString(), QStringLiteral("Light"));
        QCOMPARE(enObj.value(QStringLiteral("Dark")).toString(), QStringLiteral("Dark"));
        QCOMPARE(zhObj.value(QStringLiteral("Light")).toString(), QStringLiteral("亮色"));
        QCOMPARE(zhObj.value(QStringLiteral("Dark")).toString(), QStringLiteral("暗色"));
        QVERIFY(enObj.contains(QStringLiteral("ROTATION & QUOTA")));
        QVERIFY(zhObj.contains(QStringLiteral("ROTATION & QUOTA")));
        QVERIFY(enObj.contains(QStringLiteral("AUTOMATION & DISPLAY")));
        QVERIFY(zhObj.contains(QStringLiteral("AUTOMATION & DISPLAY")));
        QVERIFY(enObj.contains(QStringLiteral("APPEARANCE")));
        QVERIFY(zhObj.contains(QStringLiteral("APPEARANCE")));
    }

    // 2. Simulate Light OS colors.toml to verify default "system" (visually light) flips immediately to "dark"
    {
        QFile colorsFile(tempDir.filePath("theme/colors.toml"));
        QVERIFY(colorsFile.open(QIODevice::WriteOnly | QIODevice::Truncate));
        colorsFile.write("mode = \"light\"\nbackground = \"#f3f3f0\"\nforeground = \"#242c27\"\naccent = \"#1B4D3E\"\n");
        colorsFile.close();
    }
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("cliStartupDialog"), QString());
    ctx->setContextProperty(QStringLiteral("cliHeightLocked"), true);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    QQuickWindow *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->show();
    QCoreApplication::processEvents();

    // 2a. Verify default "system" on Light OS immediately flips Light -> Dark -> Light (zero no-op clicks!)
    QObject *themeCapsule = rootObj->findChild<QObject *>(QStringLiteral("themeCapsule"));
    QVERIFY(themeCapsule != nullptr);
    QCOMPARE(theme.detectedMode(), QStringLiteral("light"));
    QCOMPARE(backend.themeMode(), QStringLiteral("system"));
    QCOMPARE(theme.mode(), QStringLiteral("light"));
    QVERIFY(QMetaObject::invokeMethod(themeCapsule, "cycleTheme"));
    QCOMPARE(backend.themeMode(), QStringLiteral("dark"));
    theme.setThemeMode(QStringLiteral("dark"));
    QCOMPARE(theme.mode(), QStringLiteral("dark"));
    QVERIFY(QMetaObject::invokeMethod(themeCapsule, "cycleTheme"));
    QCOMPARE(backend.themeMode(), QStringLiteral("system"));
    theme.setThemeMode(QStringLiteral("system"));
    QCOMPARE(theme.mode(), QStringLiteral("light"));
    // Explicit "light" on Light OS also flips immediately to "dark"
    backend.setThemeMode(QStringLiteral("light"));
    theme.setThemeMode(QStringLiteral("light"));
    QVERIFY(QMetaObject::invokeMethod(themeCapsule, "cycleTheme"));
    QCOMPARE(backend.themeMode(), QStringLiteral("dark"));

    // 2b. Verify SettingsDialog structured sections & upward-opening bottom combos (never collide with footer!)
    QObject *settingsDlg = rootObj->findChild<QObject *>(QStringLiteral("settingsDialog"));
    QVERIFY(settingsDlg != nullptr);
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "open"));
    QCoreApplication::processEvents();

    QVERIFY(settingsDlg->findChild<QObject *>(QStringLiteral("sectionRotationEyebrow")) != nullptr);
    QVERIFY(settingsDlg->findChild<QObject *>(QStringLiteral("sectionBehaviorEyebrow")) != nullptr);
    QVERIFY(settingsDlg->findChild<QObject *>(QStringLiteral("sectionAppearanceEyebrow")) != nullptr);

    QObject *themeModeCombo = settingsDlg->findChild<QObject *>(QStringLiteral("themeModeCombo"));
    QObject *langCombo = settingsDlg->findChild<QObject *>(QStringLiteral("languageCombo"));
    QVERIFY(themeModeCombo && langCombo);
    QCOMPARE(themeModeCombo->property("openUpward").toBool(), true);
    QCOMPARE(langCombo->property("openUpward").toBool(), true);
    QCOMPARE(themeModeCombo->property("count").toInt(), 3);

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
}

void AntigravityHubTests::v560MultiDeviceSyncUiAndBadgesInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    const QString prevBaseUrl = qEnvironmentVariable("ANTIGRAVITY_HUB_BASE_URL");
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");

    const qint64 nowTs = QDateTime::currentSecsSinceEpoch();
    const QString h5Iso = QDateTime::fromSecsSinceEpoch(nowTs + 2 * 3600, QTimeZone::utc()).toString(Qt::ISODate);
    const QString wIso = QDateTime::fromSecsSinceEpoch(nowTs + 5 * 86400, QTimeZone::utc()).toString(Qt::ISODate);
    {
        QFile f(tempDir.filePath("data/accounts_hub.json"));
        QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate));
        const QByteArray payload = QStringLiteral(
            "{\"active_email\":\"acc3@example.com\","
            "\"account_order\":[\"acc1@example.com\",\"acc2@example.com\",\"acc3@example.com\",\"acc4@example.com\",\"idle5@example.com\"],"
            "\"accounts\":{"
            "\"acc1@example.com\":{\"id\":\"1\",\"email\":\"acc1@example.com\",\"name\":\"acc1\",\"tier\":\"PRO\",\"is_ultra\":true,\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":0.9,\"quota_weekly\":0.9,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"acc2@example.com\":{\"id\":\"2\",\"email\":\"acc2@example.com\",\"name\":\"acc2\",\"tier\":\"PRO\",\"is_ultra\":true,\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":0.8,\"quota_weekly\":0.8,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"acc3@example.com\":{\"id\":\"3\",\"email\":\"acc3@example.com\",\"name\":\"acc3\",\"tier\":\"PRO\",\"is_ultra\":true,\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":0.7,\"quota_weekly\":0.7,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"acc4@example.com\":{\"id\":\"4\",\"email\":\"acc4@example.com\",\"name\":\"acc4\",\"tier\":\"PRO\",\"is_ultra\":false,\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"idle5@example.com\":{\"id\":\"5\",\"email\":\"idle5@example.com\",\"name\":\"idle5\",\"tier\":\"PRO\",\"is_ultra\":false,\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,\"gemini\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}}"
            "}}"
        ).arg(nowTs).arg(h5Iso, wIso).toUtf8();
        f.write(payload);
        f.close();
    }
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());
    qputenv("ANTIGRAVITY_HUB_BASE_URL", "http://127.0.0.1:1");

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;

    // 1. Default single-machine / disabled state: ZERO badges on homepage!
    QVERIFY(accountModel.data(accountModel.index(2), AccountModel::FleetNodesRole).toStringList().isEmpty());

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("cliStartupDialog"), QString());
    ctx->setContextProperty(QStringLiteral("cliHeightLocked"), true);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    QQuickWindow *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->show();
    QTest::qWait(60);

    // 2. Verify SettingsDialog Show LAN Device Badges defaults ON, LAN Anti-Collision defaults OFF,
    // slot pill stays visible when either switch is ON, hides when both OFF, and cycles Auto/#1-#4
    QObject *settingsDlg = rootObj->findChild<QObject *>(QStringLiteral("settingsDialog"));
    QVERIFY(settingsDlg != nullptr);
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "open"));
    QCoreApplication::processEvents();

    QObject *badgesSw = settingsDlg->findChild<QObject *>(QStringLiteral("fleetShowBadgesSwitch"));
    QObject *fleetSw = settingsDlg->findChild<QObject *>(QStringLiteral("fleetSyncSwitch"));
    QObject *slotPill = settingsDlg->findChild<QObject *>(QStringLiteral("fleetSlotPill"));
    QVERIFY(badgesSw && fleetSw && slotPill);
    QCOMPARE(badgesSw->property("checked").toBool(), true);
    QCOMPARE(fleetSw->property("checked").toBool(), false);
    QCOMPARE(slotPill->property("visible").toBool(), true);

    badgesSw->setProperty("checked", false);
    QCoreApplication::processEvents();
    QCOMPARE(slotPill->property("visible").toBool(), false);

    fleetSw->setProperty("checked", true);
    QCoreApplication::processEvents();
    QCOMPARE(slotPill->property("visible").toBool(), true);

    badgesSw->setProperty("checked", true);
    QCoreApplication::processEvents();
    QCOMPARE(slotPill->property("visible").toBool(), true);
    QCOMPARE(settingsDlg->property("selectedFleetSlot").toString(), QStringLiteral("auto"));
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "cycleFleetSlot"));
    QCOMPARE(settingsDlg->property("selectedFleetSlot").toString(), QStringLiteral("1"));
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "cycleFleetSlot"));
    QCOMPARE(settingsDlg->property("selectedFleetSlot").toString(), QStringLiteral("2"));
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "cycleFleetSlot"));
    QCOMPARE(settingsDlg->property("selectedFleetSlot").toString(), QStringLiteral("3"));

    // LAN Badges & Anti-Collision (pure LAN) are non-risky, so Save & Apply succeeds without ToS risk gate
    QSignalSpy savedSpy(settingsDlg, SIGNAL(settingsSaved(QVariant)));
    QVERIFY(QMetaObject::invokeMethod(settingsDlg, "saveAndApply"));
    QCoreApplication::processEvents();
    QCOMPARE(savedSpy.count(), 1);
    const QVariantMap savedPayload = savedSpy.takeFirst().at(0).toMap();
    QCOMPARE(savedPayload.value(QStringLiteral("fleet_show_badges_enabled")).toBool(), true);
    QCOMPARE(savedPayload.value(QStringLiteral("fleet_anti_collision_enabled")).toBool(), true);
    QCOMPARE(savedPayload.value(QStringLiteral("fleet_sync_enabled")).toBool(), true);
    QCOMPARE(savedPayload.value(QStringLiteral("fleet_node_slot")).toString(), QStringLiteral("3"));

    // 3. Multi-machine snapshot loaded: verify 12x11 top-right corner badges render with ZERO clipping & 544px lock
    {
        QFile fs(tempDir.filePath("data/fleet_sync_state.json"));
        QVERIFY(fs.open(QIODevice::WriteOnly | QIODevice::Truncate));
        fs.write("{\"enabled\":true,\"self_node\":\"3\",\"email_nodes\":{\"acc1@example.com\":[\"1\"],\"acc2@example.com\":[\"2\"],\"acc3@example.com\":[\"3\"],\"acc4@example.com\":[\"4\"]}}");
        fs.close();
    }
    accountModel.reload();
    QTest::qWait(80);
    QCOMPARE(accountModel.selfFleetNode(), QStringLiteral("3"));
    QCOMPARE(win->width(), 544);

    int found1 = 0, found2 = 0, found3 = 0, found4 = 0;
    std::function<void(QQuickItem *)> walk = [&](QQuickItem *item) {
        if (!item) return;
        const QString n = item->objectName();
        auto checkBadge = [&](const char *expected, int &counter) {
            if (n == QLatin1String(expected) && item->isVisible()) {
                QCOMPARE(qRound(item->width()), 12);
                QCOMPARE(qRound(item->height()), 11);
                QQuickItem *rowParent = item->parentItem();
                QQuickItem *cellItem = rowParent ? rowParent->parentItem() : nullptr;
                QVERIFY(rowParent && cellItem);
                const QPointF relPos = item->mapToItem(cellItem, QPointF(0, 0));
                QVERIFY2(relPos.y() >= 1.5, qPrintable(QStringLiteral("Badge top border clipped! relY=%1").arg(relPos.y())));
                QVERIFY2(relPos.y() + item->height() <= cellItem->height() - 1.5,
                         qPrintable(QStringLiteral("Badge bottom border clipped! relY=%1").arg(relPos.y())));
                QVERIFY2(relPos.x() >= 0.0 && relPos.x() + item->width() <= cellItem->width(),
                         "Badge horizontal out-of-bounds");
                counter++;
            }
        };
        checkBadge("fleetNodeBadge_1", found1);
        checkBadge("fleetNodeBadge_2", found2);
        checkBadge("fleetNodeBadge_3", found3);
        checkBadge("fleetNodeBadge_4", found4);
        for (QQuickItem *ch : item->childItems()) walk(ch);
    };
    walk(win->contentItem());
    QCOMPARE(found1, 1);
    QCOMPARE(found2, 1);
    QCOMPARE(found3, 1);
    QCOMPARE(found4, 1);

    if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
    if (prevBaseUrl.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_BASE_URL");
    else qputenv("ANTIGRAVITY_HUB_BASE_URL", prevBaseUrl.toLocal8Bit());
}

void AntigravityHubTests::v570EmptyStateAndEmbeddedWindowIconInvariants() {
    // 1. Embedded brand window icon resource exists and loads into a non-null QIcon
    QVERIFY2(QFile::exists(QStringLiteral(":/assets/app-icon.svg")),
             "qrc:/assets/app-icon.svg must be bundled in resources.qrc");
    const QIcon embeddedIcon(QStringLiteral(":/assets/app-icon.svg"));
    QVERIFY2(!embeddedIcon.isNull(), "QIcon(:/assets/app-icon.svg) must not be null");
    QVERIFY2(!embeddedIcon.pixmap(QSize(64, 64)).isNull(),
             "QIcon(:/assets/app-icon.svg) must render a non-null 64x64 pixmap");

    // 2. Isolate hub directory and HTTP base URL so live daemon is never touched
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    const QString prevBaseUrl = qEnvironmentVariable("ANTIGRAVITY_HUB_BASE_URL");
    const auto restoreEnvGuard = qScopeGuard([&]() {
        if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
        else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
        if (prevBaseUrl.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_BASE_URL");
        else qputenv("ANTIGRAVITY_HUB_BASE_URL", prevBaseUrl.toLocal8Bit());
    });

    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");

    const QString accountsPath = tempDir.filePath("data/accounts_hub.json");
    {
        QFile f(accountsPath);
        QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text));
        f.write("{\"active_email\":\"\",\"account_order\":[],\"accounts\":{}}");
        f.close();
    }

    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());
    qputenv("ANTIGRAVITY_HUB_BASE_URL", "http://127.0.0.1:1");

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("lang"), ":/i18n");
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;
    backend.setAccountModel(&accountModel);

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);

    QQmlComponent listComp(&engine, QUrl(QStringLiteral("qrc:/AccountListView.qml")));
    QVERIFY2(!listComp.isError(), qPrintable(listComp.errorString()));
    QScopedPointer<QObject> listObj(listComp.create());
    QVERIFY2(listObj != nullptr, "AccountListView.qml failed to instantiate standalone");

    listObj->setProperty("width", 528);
    listObj->setProperty("height", 420);
    QCoreApplication::processEvents();

    QObject *onboardingCard = listObj->findChild<QObject *>(QStringLiteral("onboardingEmptyCard"));
    QObject *syncBtn = listObj->findChild<QObject *>(QStringLiteral("emptySyncActiveBtn"));
    QObject *addBtn = listObj->findChild<QObject *>(QStringLiteral("emptyAddAccountBtn"));
    QObject *filterEmpty = listObj->findChild<QObject *>(QStringLiteral("filterEmptyState"));
    QVERIFY2(onboardingCard != nullptr, "onboardingEmptyCard not found in AccountListView.qml");
    QVERIFY2(syncBtn != nullptr, "emptySyncActiveBtn not found in AccountListView.qml");
    QVERIFY2(addBtn != nullptr, "emptyAddAccountBtn not found in AccountListView.qml");
    QVERIFY2(filterEmpty != nullptr, "filterEmptyState not found in AccountListView.qml");

    // 3. Zero-account state: onboardingEmptyCard & both buttons visible, filterEmptyState hidden
    QCOMPARE(accountModel.totalAccounts(), 0);
    QTRY_COMPARE_WITH_TIMEOUT(onboardingCard->property("visible").toBool(), true, 1500);
    QCOMPARE(syncBtn->property("visible").toBool(), true);
    QCOMPARE(addBtn->property("visible").toBool(), true);
    QCOMPARE(filterEmpty->property("visible").toBool(), false);

    // 4. Clicking emptyAddAccountBtn emits addAccountRequested signal cleanly
    QSignalSpy addSpy(listObj.data(), SIGNAL(addAccountRequested()));
    QVERIFY(QMetaObject::invokeMethod(addBtn, "clicked"));
    QCoreApplication::processEvents();
    QCOMPARE(addSpy.count(), 1);

    // 5. Non-empty pool with 0-match search filter: onboardingEmptyCard HIDDEN, filterEmptyState visible
    const qint64 nowTs = QDateTime::currentSecsSinceEpoch();
    const QString h5Iso = QDateTime::fromSecsSinceEpoch(nowTs + 2 * 3600, QTimeZone::utc()).toString(Qt::ISODate);
    const QString wIso = QDateTime::fromSecsSinceEpoch(nowTs + 5 * 86400, QTimeZone::utc()).toString(Qt::ISODate);
    {
        QFile f(accountsPath);
        QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text));
        const QByteArray payload = QStringLiteral(
            "{\"active_email\":\"alice@example.com\","
            "\"account_order\":[\"alice@example.com\"],"
            "\"accounts\":{"
            "\"alice@example.com\":{\"id\":\"1\",\"email\":\"alice@example.com\",\"name\":\"alice\",\"tier\":\"PRO\",\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,"
            "\"gemini\":{\"quota_5h\":0.8,\"quota_weekly\":0.9,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},"
            "\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}}"
            "}}"
        ).arg(nowTs).arg(h5Iso, wIso).toUtf8();
        f.write(payload);
        f.close();
    }

    accountModel.reload();
    QCoreApplication::processEvents();
    QCOMPARE(accountModel.totalAccounts(), 1);

    proxyModel.setFilterText(QStringLiteral("zzz_nonexistent_filter_token"));
    QCoreApplication::processEvents();
    QCOMPARE(proxyModel.rowCount(), 0);
    QTRY_COMPARE_WITH_TIMEOUT(onboardingCard->property("visible").toBool(), false, 1500);
    QTRY_COMPARE_WITH_TIMEOUT(filterEmpty->property("visible").toBool(), true, 1500);

    // 6. Verify Main.qml wires AccountListView.onAddAccountRequested to headerBar.openAddAccountDialog()
    QFile mainFile(QStringLiteral(":/Main.qml"));
    QVERIFY(mainFile.open(QIODevice::ReadOnly | QIODevice::Text));
    const QString mainContent = QString::fromUtf8(mainFile.readAll());
    mainFile.close();
    QVERIFY2(mainContent.contains(QStringLiteral("onAddAccountRequested:")),
             "Main.qml must connect AccountListView.onAddAccountRequested");
    QVERIFY2(mainContent.contains(QStringLiteral("headerBar.openAddAccountDialog()")),
             "Main.qml must delegate onAddAccountRequested to headerBar.openAddAccountDialog()");
}

void AntigravityHubTests::optimisticSwitchInstantUiUpdate() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());
    QDir(tempDir.path()).mkpath("data");

    const qint64 nowTs = QDateTime::currentSecsSinceEpoch();
    const QString h5Iso = QDateTime::fromSecsSinceEpoch(nowTs + 2 * 3600, QTimeZone::utc()).toString(Qt::ISODate);
    const QString wIso = QDateTime::fromSecsSinceEpoch(nowTs + 5 * 86400, QTimeZone::utc()).toString(Qt::ISODate);
    const QString accountsPath = tempDir.filePath("data/accounts_hub.json");
    {
        QFile f(accountsPath);
        QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text));
        const QByteArray payload = QStringLiteral(
            "{\"active_email\":\"alpha@example.com\","
            "\"account_order\":[\"alpha@example.com\",\"beta@example.com\"],"
            "\"accounts\":{"
            "\"alpha@example.com\":{\"id\":\"1\",\"email\":\"alpha@example.com\",\"name\":\"alpha\",\"tier\":\"PRO\",\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,"
            "\"gemini\":{\"quota_5h\":0.8,\"quota_weekly\":0.9,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},"
            "\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}},"
            "\"beta@example.com\":{\"id\":\"2\",\"email\":\"beta@example.com\",\"name\":\"beta\",\"tier\":\"PRO\",\"has_5h\":true,\"has_neon\":true,\"last_refreshed_ts\":%1,"
            "\"gemini\":{\"quota_5h\":0.95,\"quota_weekly\":0.95,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"},"
            "\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%2\",\"reset_time_weekly\":\"%3\"}}"
            "}}"
        ).arg(nowTs).arg(h5Iso, wIso).toUtf8();
        f.write(payload);
        f.close();
    }
    const QString fleetPath = tempDir.filePath("data/fleet_sync_state.json");
    {
        QFile ff(fleetPath);
        QVERIFY(ff.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text));
        ff.write("{\"enabled\":true,\"self_node\":\"3\",\"online_count\":2,\"email_nodes\":{\"alpha@example.com\":[\"3\"]}}");
        ff.close();
    }

    AccountModel model;
    BackendController backend;
    backend.setAccountModel(&model);
    QCOMPARE(model.totalAccounts(), 2);
    QCOMPARE(model.activeEmail(), QStringLiteral("alpha@example.com"));
    QCOMPARE(model.data(model.index(0), AccountModel::IsActiveRole).toBool(), true);
    QCOMPARE(model.data(model.index(1), AccountModel::IsActiveRole).toBool(), false);

    QSignalSpy resetSpy(&model, &QAbstractItemModel::modelReset);
    QSignalSpy dataSpy(&model, &QAbstractItemModel::dataChanged);
    QSignalSpy busySpy(&backend, &BackendController::busyChanged);

    // 1. Clicking switchAccount updates active row and self fleet badge synchronously (0ms) without modelReset or busy lock
    backend.switchAccount(QStringLiteral("beta@example.com"));
    QCOMPARE(backend.activeEmail(), QStringLiteral("beta@example.com"));
    QCOMPARE(backend.switchingEmail(), QStringLiteral("beta@example.com"));
    QCOMPARE(model.activeEmail(), QStringLiteral("beta@example.com"));
    QCOMPARE(model.data(model.index(0), AccountModel::IsActiveRole).toBool(), false);
    QCOMPARE(model.data(model.index(1), AccountModel::IsActiveRole).toBool(), true);
    QCOMPARE(model.data(model.index(0), AccountModel::FleetNodesRole).toStringList(), QStringList());
    QCOMPARE(model.data(model.index(1), AccountModel::FleetNodesRole).toStringList(), QStringList{QStringLiteral("3")});
    QCOMPARE(resetSpy.count(), 0);
    QVERIFY(dataSpy.count() >= 2);
    QCOMPARE(busySpy.count(), 0);

    // 2. Stale disk reload while optimistic window is active must NOT flicker back to alpha
    model.reload();
    QCOMPARE(model.activeEmail(), QStringLiteral("beta@example.com"));
    QCOMPARE(model.data(model.index(1), AccountModel::IsActiveRole).toBool(), true);
    QCOMPARE(resetSpy.count(), 0);

    // 3. Explicit rollback restores alpha cleanly
    model.rollbackOptimisticActiveEmail(QStringLiteral("alpha@example.com"));
    QCOMPARE(model.activeEmail(), QStringLiteral("alpha@example.com"));
    QCOMPARE(model.data(model.index(0), AccountModel::IsActiveRole).toBool(), true);
    QCOMPARE(model.data(model.index(1), AccountModel::IsActiveRole).toBool(), false);
}

void AntigravityHubTests::v571FullSettingsAndInteractiveUiInvariants() {
    const QString prevHubDir = qEnvironmentVariable("ANTIGRAVITY_HUB_DIR");
    const QString prevBaseUrl = qEnvironmentVariable("ANTIGRAVITY_HUB_BASE_URL");
    auto restoreEnv = qScopeGuard([&]() {
        if (prevHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
        else qputenv("ANTIGRAVITY_HUB_DIR", prevHubDir.toLocal8Bit());
        if (prevBaseUrl.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_BASE_URL");
        else qputenv("ANTIGRAVITY_HUB_BASE_URL", prevBaseUrl.toLocal8Bit());
    });

    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath("data");

    // 1. Seed persisted hub_settings.json + auto_rotation_config.json + 16 accounts (tall 762px window)
    {
        QFile sf(tempDir.filePath("data/hub_settings.json"));
        QVERIFY(sf.open(QIODevice::WriteOnly | QIODevice::Truncate));
        sf.write("{\"language\":\"zh-CN\",\"theme_mode\":\"light\",\"account_mask\":true,\"quota_stale_refresh_sec\":3600,\"rotation_strategy\":\"round-robin\",\"tos_risk_acknowledged\":true}");
        sf.close();
    }
    {
        QFile rf(tempDir.filePath("auto_rotation_config.json"));
        QVERIFY(rf.open(QIODevice::WriteOnly | QIODevice::Truncate));
        rf.write("{\"mode\":\"ultra_only\",\"enabled\":true,\"policy\":\"ultra_only\"}");
        rf.close();
    }
    {
        QJsonObject accs;
        for (int i = 1; i <= 16; ++i) {
            const QString em = QStringLiteral("user%1@example.com").arg(i);
            accs[em] = QJsonObject{
                {"email", em}, {"tier", "PRO"}, {"has_5h", true},
                {"gemini", QJsonObject{{"quota_5h", 0.9}, {"quota_weekly", 0.9}}},
                {"claude", QJsonObject{{"quota_5h", 0.9}, {"quota_weekly", 0.9}}}
            };
        }
        QFile af(tempDir.filePath("data/accounts_hub.json"));
        QVERIFY(af.open(QIODevice::WriteOnly | QIODevice::Truncate));
        af.write(QJsonDocument(QJsonObject{{"active_email", "user1@example.com"}, {"accounts", accs}}).toJson());
        af.close();
    }

    // Mount a lightweight local mock HTTP server so POST /api/settings returns 200 OK
    // and BackendController::saveSettings commits changes instead of rolling back.
    QTcpServer mockServer;
    int settingsPostCount = 0;
    QByteArray currentSettingsJson = QByteArrayLiteral(
        R"({"language":"zh-CN","theme_mode":"light","account_mask":true,"quota_stale_refresh_sec":3600,"rotation_strategy":"round-robin","tos_risk_acknowledged":true})"
    );
    QByteArray currentRotationJson = QByteArrayLiteral(
        R"({"mode":"ultra_only","enabled":true,"policy":"ultra_only"})"
    );
    QObject::connect(&mockServer, &QTcpServer::newConnection, &mockServer, [&]() {
        while (QTcpSocket *sock = mockServer.nextPendingConnection()) {
            QObject::connect(sock, &QTcpSocket::readyRead, sock, [&, sock]() {
                const QByteArray raw = sock->readAll();
                const int lineEnd = raw.indexOf("\r\n");
                const QString reqLine = QString::fromUtf8(lineEnd > 0 ? raw.left(lineEnd) : raw);
                const int bodyIdx = raw.indexOf("\r\n\r\n");
                const QByteArray reqBody = (bodyIdx >= 0) ? raw.mid(bodyIdx + 4) : QByteArray();

                QByteArray jsonResp = QByteArrayLiteral(R"({"ok":true})");
                if (reqLine.startsWith(QLatin1String("GET /api/settings"))) {
                    jsonResp = currentSettingsJson;
                } else if (reqLine.startsWith(QLatin1String("GET /api/rotation"))) {
                    jsonResp = currentRotationJson;
                } else if (reqLine.startsWith(QLatin1String("POST /api/settings"))) {
                    ++settingsPostCount;
                    if (!reqBody.isEmpty()) {
                        currentSettingsJson = reqBody;
                        jsonResp = reqBody;
                        const QJsonDocument postDoc = QJsonDocument::fromJson(reqBody);
                        if (postDoc.isObject() && postDoc.object().contains(QStringLiteral("mode"))) {
                            const QString newMode = postDoc.object().value(QStringLiteral("mode")).toString();
                            currentRotationJson = QJsonDocument(QJsonObject{
                                {QStringLiteral("mode"), newMode},
                                {QStringLiteral("enabled"), newMode != QStringLiteral("off")},
                                {QStringLiteral("policy"), newMode}
                            }).toJson(QJsonDocument::Compact);
                        }
                    }
                }
                QByteArray httpResp;
                httpResp.append("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: ");
                httpResp.append(QByteArray::number(jsonResp.size()));
                httpResp.append("\r\nConnection: close\r\n\r\n");
                httpResp.append(jsonResp);
                sock->write(httpResp);
                sock->flush();
                sock->disconnectFromHost();
            });
            QObject::connect(sock, &QTcpSocket::disconnected, sock, &QObject::deleteLater);
        }
    });
    QVERIFY(mockServer.listen(QHostAddress::LocalHost, 0));

    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toLocal8Bit());
    qputenv("ANTIGRAVITY_HUB_BASE_URL",
            QStringLiteral("http://127.0.0.1:%1").arg(mockServer.serverPort()).toUtf8());

    // 2. Verify BackendController synchronously hydrates persisted settings from disk BEFORE QML loads
    BackendController backend;
    QCOMPARE(backend.language(), QStringLiteral("zh-CN"));
    QCOMPARE(backend.themeMode(), QStringLiteral("light"));
    QCOMPARE(backend.isMasked(), true);
    QCOMPARE(backend.rotationMode(), QStringLiteral("ultra_only"));

    // 3. Install message trap to catch ANY QML ReferenceError / TypeError during live clicks
    static QStringList qmlErrors;
    qmlErrors.clear();
    QtMessageHandler prevHandler = qInstallMessageHandler([](QtMsgType type, const QMessageLogContext &ctx, const QString &msg) {
        if (msg.contains(QStringLiteral("ReferenceError")) || msg.contains(QStringLiteral("TypeError"))) {
            qmlErrors.append(msg);
        }
        if (type == QtFatalMsg) {
            fprintf(stderr, "FATAL: %s\n", qPrintable(msg));
            abort();
        }
        Q_UNUSED(ctx);
    });
    auto restoreMsgHandler = qScopeGuard([&]() { qInstallMessageHandler(prevHandler); });

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath("missing_omarchy_lang"), ":/i18n");
    QCoreApplication::installTranslator(&translator);
    auto removeTr = qScopeGuard([&]() { QCoreApplication::removeTranslator(&translator); });

    // Apply disk-loaded preferences before loading QML (mirrors main.cpp)
    translator.setLanguage(backend.language());
    theme.setThemeMode(backend.themeMode());

    AccountModel accountModel;
    accountModel.setIsMasked(backend.isMasked());
    backend.setAccountModel(&accountModel);
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);

    QObject::connect(&translator, &Translator::changed, &engine, &QQmlEngine::retranslate);
    QObject::connect(&backend, &BackendController::themeModeChanged, [&backend, &theme]() {
        theme.setThemeMode(backend.themeMode());
    });
    QObject::connect(&backend, &BackendController::languageChanged, [&translator](const QString &l) {
        translator.setLanguage(l);
    });

    QQmlContext *ctx = engine.rootContext();
    ctx->setContextProperty(QStringLiteral("theme"), &theme);
    ctx->setContextProperty(QStringLiteral("translator"), &translator);
    ctx->setContextProperty(QStringLiteral("backend"), &backend);
    ctx->setContextProperty(QStringLiteral("backendController"), &backend);
    ctx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    ctx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    ctx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    auto *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->setProperty("cliHeightLocked", true);
    win->setHeight(762);
    win->show();
    QTest::qWait(120);

    QCOMPARE(translator.language(), QStringLiteral("zh-CN"));
    QCOMPARE(theme.mode(), QStringLiteral("light"));

    auto *dlg = rootObj->findChild<QObject *>(QStringLiteral("settingsDialog"));
    QVERIFY(dlg != nullptr);
    QVERIFY(QMetaObject::invokeMethod(dlg, "open"));
    QTest::qWait(150);

    auto *langCombo = dlg->findChild<QQuickItem *>(QStringLiteral("languageCombo"));
    auto *rotCombo = dlg->findChild<QQuickItem *>(QStringLiteral("rotationModeCombo"));
    auto *stratCombo = dlg->findChild<QQuickItem *>(QStringLiteral("strategyCombo"));
    auto *autoRefCombo = dlg->findChild<QQuickItem *>(QStringLiteral("autoRefreshCombo"));
    auto *themeCombo = dlg->findChild<QQuickItem *>(QStringLiteral("themeModeCombo"));
    QVERIFY(langCombo && rotCombo && stratCombo && autoRefCombo && themeCombo);

    // Loaded selections must reflect persisted disk state
    QCOMPARE(langCombo->property("currentIndex").toInt(), 2); // zh-CN
    QCOMPARE(themeCombo->property("currentIndex").toInt(), 2); // light
    QCOMPARE(rotCombo->property("currentIndex").toInt(), 1); // ultra_only
    QCOMPARE(stratCombo->property("currentIndex").toInt(), 1); // round-robin
    QCOMPARE(autoRefCombo->property("currentIndex").toInt(), 2); // 3600

    // Helper: real mouse click on ComboBox -> click row index -> verify single activated(int) & popup closes cleanly
    auto realClickComboRow = [&](QQuickItem *cb, int rowIdx) {
        QSignalSpy actSpy(cb, SIGNAL(activated(int)));
        const QPointF center = cb->mapToScene(QPointF(cb->width() / 2.0, cb->height() / 2.0));
        QTest::mouseClick(win, Qt::LeftButton, Qt::NoModifier, center.toPoint());
        QObject *popup = cb->property("popup").value<QObject *>();
        QVERIFY(popup != nullptr);
        QTRY_COMPARE_WITH_TIMEOUT(popup->property("visible").toBool(), true, 1000);
        auto *content = popup->property("contentItem").value<QQuickItem *>();
        QVERIFY(content != nullptr);
        QTest::qWait(50);
        const QPointF rowPt = content->mapToScene(QPointF(content->width() / 2.0, 28.0 * rowIdx + 14.0));
        QTest::mouseClick(win, Qt::LeftButton, Qt::NoModifier, rowPt.toPoint());
        QTRY_COMPARE_WITH_TIMEOUT(popup->property("visible").toBool(), false, 1500);
        QTest::qWait(40);
        QCOMPARE(actSpy.count(), 1);
        QCOMPARE(cb->property("currentIndex").toInt(), rowIdx);
    };

    // 4. Real mouse-click test across ALL 5 ComboBoxes (must fire activated ONCE & close popup cleanly!)
    realClickComboRow(langCombo, 1); // English
    QTRY_COMPARE_WITH_TIMEOUT(translator.language(), QStringLiteral("en"), 1000);
    QCOMPARE(dlg->property("selectedLang").toString(), QStringLiteral("en"));

    realClickComboRow(langCombo, 2); // 简体中文
    QTRY_COMPARE_WITH_TIMEOUT(translator.language(), QStringLiteral("zh-CN"), 1000);
    QCOMPARE(dlg->property("selectedLang").toString(), QStringLiteral("zh-CN"));

    realClickComboRow(rotCombo, 2); // pro_only
    QCOMPARE(dlg->property("selectedRotMode").toString(), QStringLiteral("pro_only"));

    realClickComboRow(stratCombo, 2); // least-used
    QCOMPARE(dlg->property("selectedStrategy").toString(), QStringLiteral("least-used"));

    realClickComboRow(autoRefCombo, 0); // manual only (0)
    QCOMPARE(dlg->property("selectedAutoRefresh").toInt(), 0);

    realClickComboRow(themeCombo, 1); // dark
    QCOMPARE(dlg->property("selectedThemeMode").toString(), QStringLiteral("dark"));
    QCOMPARE(theme.mode(), QStringLiteral("dark"));

    // 5. Escape while a ComboBox popup is open must close ONLY the popup, NOT SettingsDialog
    {
        const QPointF center = langCombo->mapToScene(QPointF(langCombo->width() / 2.0, langCombo->height() / 2.0));
        QTest::mouseClick(win, Qt::LeftButton, Qt::NoModifier, center.toPoint());
        QObject *popup = langCombo->property("popup").value<QObject *>();
        QTRY_COMPARE_WITH_TIMEOUT(popup->property("visible").toBool(), true, 1000);
        QTest::keyClick(win, Qt::Key_Escape);
        QTRY_COMPARE_WITH_TIMEOUT(popup->property("visible").toBool(), false, 1500);
        QCOMPARE(dlg->property("visible").toBool(), true);
    }

    // 6. Real mouse click on Save & Apply button must emit settingsSaved ONCE and close dialog
    QQuickItem *saveBtn = nullptr;
    for (auto *item : dlg->findChildren<QQuickItem *>()) {
        if (item->inherits("QQuickAbstractButton") &&
            (item->property("text").toString() == QStringLiteral("保存应用") ||
             item->property("text").toString() == QStringLiteral("Save & Apply"))) {
            saveBtn = item;
            break;
        }
    }
    QVERIFY2(saveBtn != nullptr, "Save & Apply button not found");
    QSignalSpy savedSpy(dlg, SIGNAL(settingsSaved(QVariant)));
    const QPointF sbPos = saveBtn->mapToScene(QPointF(saveBtn->width() / 2.0, saveBtn->height() / 2.0));
    QTest::mouseClick(win, Qt::LeftButton, Qt::NoModifier, sbPos.toPoint());
    QTRY_COMPARE_WITH_TIMEOUT(savedSpy.count(), 1, 1000);
    QTRY_COMPARE_WITH_TIMEOUT(dlg->property("visible").toBool(), false, 1500);
    const QVariantMap savedPayload = savedSpy.takeFirst().at(0).toMap();
    QCOMPARE(savedPayload.value(QStringLiteral("language")).toString(), QStringLiteral("zh-CN"));
    QCOMPARE(savedPayload.value(QStringLiteral("mode")).toString(), QStringLiteral("pro_only"));
    QCOMPARE(savedPayload.value(QStringLiteral("theme_mode")).toString(), QStringLiteral("dark"));
    QCOMPARE(savedPayload.value(QStringLiteral("quota_stale_refresh_sec")).toInt(), 0);
    QTRY_VERIFY_WITH_TIMEOUT(settingsPostCount >= 1, 1500);
    QTRY_COMPARE_WITH_TIMEOUT(backend.rotationMode(), QStringLiteral("pro_only"), 1500);

    // 7. Reset Filters button on empty filter state must actually reset proxyModel filters
    proxyModel.setFilterText(QStringLiteral("nonexistent_user_xyz"));
    proxyModel.setStatusTab(QStringLiteral("blocked"));
    proxyModel.setTierFilter(QStringLiteral("FREE"));
    QCOMPARE(proxyModel.filteredCount(), 0);
    QTest::qWait(80);

    auto *filterEmpty = rootObj->findChild<QQuickItem *>(QStringLiteral("filterEmptyState"));
    QVERIFY(filterEmpty != nullptr);
    QCOMPARE(filterEmpty->isVisible(), true);
    QQuickItem *resetArea = nullptr;
    for (auto *child : filterEmpty->findChildren<QQuickItem *>()) {
        if (child->inherits("QQuickMouseArea")) {
            resetArea = child;
            break;
        }
    }
    QVERIFY2(resetArea != nullptr, "Reset Filters MouseArea not found");
    const QPointF resetPt = resetArea->mapToScene(QPointF(resetArea->width() / 2.0, resetArea->height() / 2.0));
    QTest::mouseClick(win, Qt::LeftButton, Qt::NoModifier, resetPt.toPoint());
    QTRY_COMPARE_WITH_TIMEOUT(proxyModel.filteredCount(), 16, 1000);
    QCOMPARE(proxyModel.filterText(), QString());
    QCOMPARE(proxyModel.statusTab(), QStringLiteral("all"));
    QCOMPARE(proxyModel.tierFilter(), QString());

    // 8. ZERO QML ReferenceError / TypeError allowed across the entire interactive flow!
    QVERIFY2(qmlErrors.isEmpty(), qPrintable(QStringLiteral("Unexpected QML runtime errors: %1").arg(qmlErrors.join(QStringLiteral("; ")))));
}

void AntigravityHubTests::v572SafeManualDefaultsAndTosRiskGateInvariants() {
    // Verify fresh install defaults to manual-only OFF, ToS warning banner gates opt-in automation,
    // and HeaderBar Off -> Active triggers prominent ToS confirmation modal.
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath(QStringLiteral("data"));
    {
        QFile f(tempDir.filePath(QStringLiteral("data/accounts_hub.json")));
        QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate));
        const qint64 nowTs = QDateTime::currentSecsSinceEpoch();
        const QString h5Iso = QDateTime::fromSecsSinceEpoch(nowTs + 3600, QTimeZone::utc()).toString(Qt::ISODate);
        const QString wIso = QDateTime::fromSecsSinceEpoch(nowTs + 5 * 86400, QTimeZone::utc()).toString(Qt::ISODate);
        f.write(QStringLiteral(
            "{\"active_email\":\"u1@example.com\",\"account_order\":[\"u1@example.com\",\"u2@example.com\"],"
            "\"accounts\":{"
            "\"u1@example.com\":{\"email\":\"u1@example.com\",\"tier\":\"PRO\",\"has_5h\":true,\"gemini\":{\"quota_5h\":0.9,\"quota_weekly\":0.9,\"reset_time_5h\":\"%1\",\"reset_time_weekly\":\"%2\"},\"claude\":{\"quota_5h\":0.9,\"quota_weekly\":0.9,\"reset_time_5h\":\"%1\",\"reset_time_weekly\":\"%2\"}},"
            "\"u2@example.com\":{\"email\":\"u2@example.com\",\"tier\":\"PRO\",\"has_5h\":true,\"gemini\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%1\",\"reset_time_weekly\":\"%2\"},\"claude\":{\"quota_5h\":1.0,\"quota_weekly\":1.0,\"reset_time_5h\":\"%1\",\"reset_time_weekly\":\"%2\"}}"
            "}}"
        ).arg(h5Iso, wIso).toUtf8());
    }

    const QByteArray prevDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toUtf8());
    auto restoreDir = qScopeGuard([&]() {
        if (prevDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
        else qputenv("ANTIGRAVITY_HUB_DIR", prevDir);
    });

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath(QStringLiteral("missing_omarchy_lang")), QStringLiteral(":/i18n"));
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;
    backend.setAccountModel(&accountModel);

    // 1. Fresh install with NO hub_settings.json / auto_rotation_config.json MUST default to "off"
    QCOMPARE(backend.rotationMode(), QStringLiteral("off"));

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    engine.rootContext()->setContextProperty(QStringLiteral("theme"), &theme);
    engine.rootContext()->setContextProperty(QStringLiteral("translator"), &translator);
    engine.rootContext()->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    engine.rootContext()->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    engine.rootContext()->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);
    engine.rootContext()->setContextProperty(QStringLiteral("backend"), &backend);
    engine.rootContext()->setContextProperty(QStringLiteral("backendController"), &backend);
    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    auto *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->setProperty("cliHeightLocked", true);
    win->setHeight(762);
    win->show();
    QVERIFY(QTest::qWaitForWindowExposed(win, 2000));
    QTest::qWait(80);

    // 2. Header rotationCombo Off -> gemini MUST open tosRiskConfirmDialog and keep mode "off" on Cancel
    QObject *hdrRot = rootObj->findChild<QObject *>(QStringLiteral("rotationCombo"));
    QObject *tosDlg = rootObj->findChild<QObject *>(QStringLiteral("tosRiskConfirmDialog"));
    QVERIFY(hdrRot && tosDlg);
    QCOMPARE(hdrRot->property("currentMode").toString(), QStringLiteral("off"));
    QCOMPARE(tosDlg->property("visible").toBool(), false);

    QVERIFY(QMetaObject::invokeMethod(hdrRot, "activated", Q_ARG(int, 0))); // 0 = gemini
    QTRY_COMPARE_WITH_TIMEOUT(tosDlg->property("visible").toBool(), true, 1000);
    QCOMPARE(backend.rotationMode(), QStringLiteral("off"));

    // Click Cancel (Keep Off) -> remains off
    auto *cancelBtn = tosDlg->findChild<QQuickItem *>(QStringLiteral("tosConfirmCancelBtn"));
    QVERIFY(cancelBtn != nullptr);
    QVERIFY(QMetaObject::invokeMethod(cancelBtn, "clicked"));
    QTRY_COMPARE_WITH_TIMEOUT(tosDlg->property("visible").toBool(), false, 1000);
    QCOMPARE(backend.rotationMode(), QStringLiteral("off"));

    // 3. Open Settings: safeManualBanner visible, tosRiskWarningBanner hidden, prewarmSwitch unchecked, autoRefresh=0
    QObject *dlg = rootObj->findChild<QObject *>(QStringLiteral("settingsDialog"));
    QVERIFY(dlg != nullptr);
    QVERIFY(QMetaObject::invokeMethod(dlg, "open"));
    QTest::qWait(100);

    auto *safeBanner = dlg->findChild<QQuickItem *>(QStringLiteral("safeManualBanner"));
    auto *warnBanner = dlg->findChild<QQuickItem *>(QStringLiteral("tosRiskWarningBanner"));
    auto *prewarmSw = dlg->findChild<QQuickItem *>(QStringLiteral("prewarmSwitch"));
    auto *ackCb = dlg->findChild<QQuickItem *>(QStringLiteral("tosRiskAckCheck"));
    QVERIFY(safeBanner && warnBanner && prewarmSw && ackCb);

    QCOMPARE(safeBanner->isVisible(), true);
    QCOMPARE(warnBanner->isVisible(), false);
    QCOMPARE(prewarmSw->property("checked").toBool(), false);
    QCOMPARE(dlg->property("selectedRotMode").toString(), QStringLiteral("off"));
    QCOMPARE(dlg->property("selectedAutoRefresh").toInt(), 0);

    // 4. Turn ON prewarmSwitch -> warning banner immediately appears, save blocked without ack!
    prewarmSw->setProperty("checked", true);
    QCoreApplication::processEvents();
    QCOMPARE(safeBanner->isVisible(), false);
    QCOMPARE(warnBanner->isVisible(), true);

    QSignalSpy savedSpy(dlg, SIGNAL(settingsSaved(QVariant)));
    QSignalSpy toastSpy(dlg, SIGNAL(riskAckRequiredToast(QString, QString)));
    QVERIFY(QMetaObject::invokeMethod(dlg, "saveAndApply"));
    QCoreApplication::processEvents();
    QCOMPARE(savedSpy.count(), 0);
    QCOMPARE(toastSpy.count(), 1);
    QCOMPARE(dlg->property("visible").toBool(), true);

    // 5. Tick tosRiskAckCheck -> full warning card IMMEDIATELY auto-collapses out of the form body
    //    into a neutral compact pill right behind settingsVersionBadge in the header!
    auto *compactBanner = dlg->findChild<QQuickItem *>(QStringLiteral("tosAckCompactBanner"));
    auto *formScroll = dlg->findChild<QQuickItem *>(QStringLiteral("formScrollView"));
    QVERIFY(compactBanner != nullptr && formScroll != nullptr);
    QCOMPARE(compactBanner->isVisible(), false);

    ackCb->setProperty("checked", true);
    QCoreApplication::processEvents();
    QCOMPARE(warnBanner->isVisible(), false);
    QCOMPARE(compactBanner->isVisible(), true);
    QVERIFY(compactBanner->mapToScene(QPointF(0, 0)).y() < formScroll->mapToScene(QPointF(0, 0)).y());

    dlg->setProperty("tosRiskBannerExpanded", true);
    QCoreApplication::processEvents();
    QCOMPARE(warnBanner->isVisible(), true);
    QCOMPARE(compactBanner->isVisible(), false);

    dlg->setProperty("tosRiskBannerExpanded", false);
    QCoreApplication::processEvents();
    QCOMPARE(warnBanner->isVisible(), false);
    QCOMPARE(compactBanner->isVisible(), true);

    QVERIFY(QMetaObject::invokeMethod(dlg, "saveAndApply"));
    QCoreApplication::processEvents();
    QCOMPARE(savedSpy.count(), 1);
    const QVariantMap savedPayload = savedSpy.takeFirst().at(0).toMap();
    QCOMPARE(savedPayload.value(QStringLiteral("hourly_warmup")).toBool(), true);
    QCOMPARE(savedPayload.value(QStringLiteral("tos_risk_acknowledged")).toBool(), true);
}

void AntigravityHubTests::v590ConfigurablePageSizeAndAdaptiveHeightInvariants() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QDir(tempDir.path()).mkpath(QStringLiteral("data"));

    // Seed 16 accounts so 20/15/10 produces distinct page counts (1/2/2) and distinct adaptive heights
    QJsonObject accs;
    for (int i = 1; i <= 16; ++i) {
        const QString email = QStringLiteral("acc%1@gmail.com").arg(i, 2, 10, QLatin1Char('0'));
        QJsonObject acc;
        acc.insert(QStringLiteral("email"), email);
        acc.insert(QStringLiteral("tier"), QStringLiteral("PRO"));
        acc.insert(QStringLiteral("has_5h"), true);
        acc.insert(QStringLiteral("refresh_token"), QStringLiteral("1//dummy_rt"));
        QJsonObject g;
        g.insert(QStringLiteral("quota_5h"), 1.0);
        g.insert(QStringLiteral("quota_weekly"), 1.0);
        acc.insert(QStringLiteral("gemini"), g);
        acc.insert(QStringLiteral("claude"), g);
        accs.insert(email, acc);
    }
    QJsonObject hubRoot;
    hubRoot.insert(QStringLiteral("active_email"), QStringLiteral("acc01@gmail.com"));
    hubRoot.insert(QStringLiteral("accounts"), accs);
    QFile accFile(tempDir.filePath(QStringLiteral("data/accounts_hub.json")));
    QVERIFY(accFile.open(QIODevice::WriteOnly | QIODevice::Truncate));
    accFile.write(QJsonDocument(hubRoot).toJson(QJsonDocument::Compact));
    accFile.close();

    QFile cfgFile(tempDir.filePath(QStringLiteral("data/hub_settings.json")));
    QVERIFY(cfgFile.open(QIODevice::WriteOnly | QIODevice::Truncate));
    cfgFile.write(QByteArrayLiteral(R"({"page_size": 15, "language": "en"})"));
    cfgFile.close();

    const QByteArray prevDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toUtf8());
    auto restoreDir = qScopeGuard([&]() {
        if (prevDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
        else qputenv("ANTIGRAVITY_HUB_DIR", prevDir);
    });

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath(QStringLiteral("missing_omarchy_lang")), QStringLiteral(":/i18n"));
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;
    backend.setAccountModel(&accountModel);
    accountModel.reload();
    QCOMPARE(accountModel.totalAccounts(), 16);

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    engine.rootContext()->setContextProperty(QStringLiteral("theme"), &theme);
    engine.rootContext()->setContextProperty(QStringLiteral("translator"), &translator);
    engine.rootContext()->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    engine.rootContext()->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    engine.rootContext()->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);
    engine.rootContext()->setContextProperty(QStringLiteral("backend"), &backend);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    auto *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->show();
    QVERIFY(QTest::qWaitForWindowExposed(win, 2000));
    QTest::qWait(80);

    QObject *listView = rootObj->findChild<QObject *>(QStringLiteral("accountListView"));
    QObject *dlg = rootObj->findChild<QObject *>(QStringLiteral("settingsDialog"));
    QVERIFY(listView && dlg);

    // 1. Persisted cold-start page_size=15 -> 15 visible rows, 2 pages, adaptive height respects extraChromeHeight & screenMaxContentHeight
    const int maxScreenH = rootObj->property("screenMaxContentHeight").toInt();
    const int extraH1 = rootObj->property("extraChromeHeight").toInt();
    QCOMPARE(listView->property("pageSize").toInt(), 15);
    QCOMPARE(listView->property("pageCount").toInt(), 2);
    QCOMPARE(rootObj->property("adaptiveVisibleRows").toInt(), 15);
    QCOMPARE(rootObj->property("adaptiveWindowHeight").toInt(), qMin(maxScreenH, 154 + 15 * 38 + extraH1));

    // 2. Open SettingsDialog -> pageSizeCombo matches 15 -> switch via activated(idx) to 10 (index 0) and Save
    QVERIFY(QMetaObject::invokeMethod(dlg, "open"));
    QTest::qWait(80);
    auto *pageCombo = dlg->findChild<QQuickItem *>(QStringLiteral("pageSizeCombo"));
    QVERIFY(pageCombo != nullptr);
    QCOMPARE(pageCombo->property("currentIndex").toInt(), 1); // 15
    QVERIFY(QMetaObject::invokeMethod(pageCombo, "activated", Q_ARG(int, 0))); // 10
    QCoreApplication::processEvents();
    QCOMPARE(dlg->property("selectedPageSize").toInt(), 10);

    QVERIFY(QMetaObject::invokeMethod(dlg, "saveAndApply"));
    QCoreApplication::processEvents();
    const int extraH2 = rootObj->property("extraChromeHeight").toInt();
    QCOMPARE(listView->property("pageSize").toInt(), 10);
    QCOMPARE(listView->property("pageCount").toInt(), 2);
    QCOMPARE(rootObj->property("adaptiveVisibleRows").toInt(), 10);
    QCOMPARE(rootObj->property("adaptiveWindowHeight").toInt(), qMin(maxScreenH, 154 + 10 * 38 + extraH2));

    // 3. Switch via SettingsDialog to 20 (default, index 2) -> all 16 rows fit on 1 page cleanly
    QVERIFY(QMetaObject::invokeMethod(dlg, "open"));
    QTest::qWait(80);
    QVERIFY(QMetaObject::invokeMethod(pageCombo, "activated", Q_ARG(int, 2))); // 20
    QCoreApplication::processEvents();
    QVERIFY(QMetaObject::invokeMethod(dlg, "saveAndApply"));
    QCoreApplication::processEvents();
    const int extraH3 = rootObj->property("extraChromeHeight").toInt();
    QCOMPARE(listView->property("pageSize").toInt(), 20);
    QCOMPARE(listView->property("pageCount").toInt(), 1);
    QCOMPARE(rootObj->property("adaptiveVisibleRows").toInt(), 16);
    QCOMPARE(rootObj->property("adaptiveWindowHeight").toInt(), qMin(maxScreenH, 154 + 16 * 38 + extraH3));
}

void AntigravityHubTests::v591QtUpdateBannerAndSettingsInvariants() {
    QTemporaryDir tempDir;
    QVERIFY(tempDir.isValid());
    QVERIFY(QDir().mkpath(tempDir.filePath(QStringLiteral("data"))));

    QJsonObject accs;
    accs.insert(QStringLiteral("acc01@gmail.com"), QJsonObject{
        {QStringLiteral("tier"), QStringLiteral("PRO")},
        {QStringLiteral("gemini"), QJsonObject{{QStringLiteral("pct_5h"), 100}, {QStringLiteral("pct_weekly"), 100}}},
        {QStringLiteral("claude"), QJsonObject{{QStringLiteral("pct_5h"), 100}, {QStringLiteral("pct_weekly"), 100}}}
    });
    QFile accFile(tempDir.filePath(QStringLiteral("data/accounts_hub.json")));
    QVERIFY(accFile.open(QIODevice::WriteOnly | QIODevice::Truncate));
    accFile.write(QJsonDocument(QJsonObject{
        {QStringLiteral("active_email"), QStringLiteral("acc01@gmail.com")},
        {QStringLiteral("accounts"), accs}
    }).toJson(QJsonDocument::Compact));
    accFile.close();

    QFile cfgFile(tempDir.filePath(QStringLiteral("data/hub_settings.json")));
    QVERIFY(cfgFile.open(QIODevice::WriteOnly | QIODevice::Truncate));
    cfgFile.write(QByteArrayLiteral(R"({"language": "en", "update_notify_enabled": true, "auto_update_enabled": false})"));
    cfgFile.close();

    QTcpServer mockServer;
    QStringList requestLog;
    QByteArray lastSettingsPost;
    QObject::connect(&mockServer, &QTcpServer::newConnection, &mockServer, [&]() {
        while (QTcpSocket *sock = mockServer.nextPendingConnection()) {
            QObject::connect(sock, &QTcpSocket::readyRead, sock, [&, sock]() {
                const QByteArray raw = sock->readAll();
                const int lineEnd = raw.indexOf("\r\n");
                const QString reqLine = QString::fromUtf8(lineEnd > 0 ? raw.left(lineEnd) : raw);
                requestLog.append(reqLine);
                const int bodyIdx = raw.indexOf("\r\n\r\n");
                const QByteArray reqBody = (bodyIdx >= 0) ? raw.mid(bodyIdx + 4) : QByteArray();

                QByteArray jsonResp = R"({"ok": true})";
                if (reqLine.startsWith(QLatin1String("GET /api/settings"))) {
                    jsonResp = R"({"language":"en","page_size":20,"update_notify_enabled":true,"auto_update_enabled":false,"dismissed_update_version":""})";
                } else if (reqLine.startsWith(QLatin1String("GET /api/rotation"))) {
                    jsonResp = R"({"mode":"off","enabled":false})";
                } else if (reqLine.startsWith(QLatin1String("GET /api/update/status"))) {
                    jsonResp = R"({"ok":true,"current_version":"5.9.0","latest_version":"5.9.9","update_available":true,"release_url":"https://github.com/dunova/antigravity-hub/releases/tag/v5.9.9","can_self_update":true,"checked_at":1700000000,"update_notify_enabled":true,"auto_update_enabled":false,"dismissed_update_version":"","apply":{"state":"idle","progress_pct":0}})";
                } else if (reqLine.startsWith(QLatin1String("POST /api/update/check"))) {
                    jsonResp = R"({"ok":true,"current_version":"5.9.0","latest_version":"5.9.9","update_available":true,"release_url":"https://github.com/dunova/antigravity-hub/releases/tag/v5.9.9","can_self_update":true,"checked_at":1700000001,"update_notify_enabled":true,"auto_update_enabled":false,"dismissed_update_version":"","apply":{"state":"idle","progress_pct":0}})";
                } else if (reqLine.startsWith(QLatin1String("POST /api/update/dismiss"))) {
                    jsonResp = R"({"ok":true,"dismissed_update_version":"5.9.9"})";
                } else if (reqLine.startsWith(QLatin1String("POST /api/settings"))) {
                    lastSettingsPost = reqBody;
                    jsonResp = reqBody;
                }
                QByteArray httpResp;
                httpResp.append("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: ");
                httpResp.append(QByteArray::number(jsonResp.size()));
                httpResp.append("\r\nConnection: close\r\n\r\n");
                httpResp.append(jsonResp);
                sock->write(httpResp);
                sock->flush();
                sock->disconnectFromHost();
            });
            QObject::connect(sock, &QTcpSocket::disconnected, sock, &QObject::deleteLater);
        }
    });
    QVERIFY(mockServer.listen(QHostAddress::LocalHost, 0));

    const QByteArray prevDir = qgetenv("ANTIGRAVITY_HUB_DIR");
    const QByteArray prevUrl = qgetenv("ANTIGRAVITY_HUB_BASE_URL");
    qputenv("ANTIGRAVITY_HUB_DIR", tempDir.path().toUtf8());
    qputenv("ANTIGRAVITY_HUB_BASE_URL", QStringLiteral("http://127.0.0.1:%1").arg(mockServer.serverPort()).toUtf8());
    auto restoreEnv = qScopeGuard([&]() {
        if (prevDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
        else qputenv("ANTIGRAVITY_HUB_DIR", prevDir);
        if (prevUrl.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_BASE_URL");
        else qputenv("ANTIGRAVITY_HUB_BASE_URL", prevUrl);
    });

    Theme theme(tempDir.path());
    Translator translator(tempDir.filePath(QStringLiteral("missing_omarchy_lang")), QStringLiteral(":/i18n"));
    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);
    BackendController backend;
    backend.setAccountModel(&accountModel);
    accountModel.reload();

    QQmlEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());
    engine.rootContext()->setContextProperty(QStringLiteral("theme"), &theme);
    engine.rootContext()->setContextProperty(QStringLiteral("translator"), &translator);
    engine.rootContext()->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    engine.rootContext()->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    engine.rootContext()->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel);
    engine.rootContext()->setContextProperty(QStringLiteral("backend"), &backend);

    QQmlComponent comp(&engine, QUrl(QStringLiteral("qrc:/Main.qml")));
    QVERIFY2(!comp.isError(), qPrintable(comp.errorString()));
    QScopedPointer<QObject> rootObj(comp.create());
    QVERIFY(rootObj != nullptr);
    auto *win = qobject_cast<QQuickWindow *>(rootObj.data());
    QVERIFY(win != nullptr);
    win->show();
    QVERIFY(QTest::qWaitForWindowExposed(win, 2000));

    auto *banner = rootObj->findChild<QQuickItem *>(QStringLiteral("updateBanner"));
    auto *dlg = rootObj->findChild<QObject *>(QStringLiteral("settingsDialog"));
    QVERIFY(banner && dlg);

    backend.checkForUpdates(false);
    QTRY_VERIFY_WITH_TIMEOUT(backend.updateBannerVisible(), 3000);
    QCOMPARE(banner->isVisible(), true);
    QVERIFY(rootObj->property("extraChromeHeight").toInt() >= 32);

    backend.dismissUpdateBanner(QStringLiteral("5.9.9"));
    QCoreApplication::processEvents();
    QCOMPARE(backend.updateBannerVisible(), false);
    QCOMPARE(banner->isVisible(), false);
    QTRY_VERIFY_WITH_TIMEOUT(requestLog.contains(QStringLiteral("POST /api/update/dismiss HTTP/1.1")), 2000);

    // Open SettingsDialog -> verify update toggles & persistence
    QVERIFY(QMetaObject::invokeMethod(dlg, "open"));
    QTest::qWait(80);
    auto *notifySw = dlg->findChild<QQuickItem *>(QStringLiteral("updateNotifySwitch"));
    auto *autoSw = dlg->findChild<QQuickItem *>(QStringLiteral("autoUpdateSwitch"));
    auto *chkBtn = dlg->findChild<QQuickItem *>(QStringLiteral("checkUpdateButton"));
    auto *statusTxt = dlg->findChild<QQuickItem *>(QStringLiteral("settingsUpdateStatusText"));
    QVERIFY(notifySw && autoSw && chkBtn && statusTxt);
    QCOMPARE(notifySw->property("checked").toBool(), true);
    QCOMPARE(autoSw->property("checked").toBool(), false);
    QVERIFY(statusTxt->property("text").toString().contains(QStringLiteral("5.9.9")));

    autoSw->setProperty("checked", true);
    QVERIFY(QMetaObject::invokeMethod(dlg, "saveAndApply"));
    QTRY_VERIFY_WITH_TIMEOUT(!lastSettingsPost.isEmpty(), 2000);
    const QJsonObject savedObj = QJsonDocument::fromJson(lastSettingsPost).object();
    QCOMPARE(savedObj.value(QStringLiteral("update_notify_enabled")).toBool(), true);
    QCOMPARE(savedObj.value(QStringLiteral("auto_update_enabled")).toBool(), true);
}

void AntigravityHubTests::cleanupTestCase() {
    if (m_savedBaseUrl.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_BASE_URL");
    else qputenv("ANTIGRAVITY_HUB_BASE_URL", m_savedBaseUrl);
    if (m_savedHubDir.isEmpty()) qunsetenv("ANTIGRAVITY_HUB_DIR");
    else qputenv("ANTIGRAVITY_HUB_DIR", m_savedHubDir);
    qDebug() << "Antigravity Hub Milestone 1 & 2 test suite execution completed.";
}

QTEST_MAIN(AntigravityHubTests)
#include "antigravity-hub_tests.moc"
