#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QCommandLineParser>
#include <QQmlContext>
#include <QPointer>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QTimer>
#include <QDir>
#include <QFileInfo>
#include <QIcon>

#include "theme.h"
#include "translator.h"
#include "backend.h"
#include "models.h"
#include "iconprovider.h"

#if __has_include("version.h")
#include "version.h"
#else
#ifndef ANTIGRAVITY_HUB_VERSION
#define ANTIGRAVITY_HUB_VERSION "5.9.7"
#endif
#endif

int main(int argc, char *argv[])
{
    // Suppress redundant Qt Wayland client-side decorations (CSD)
    // Ensures Hyprland's hyprbars is the single canonical window titlebar
    qputenv("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1");

    // 1. Initialize GUI Application
    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("antigravity-hub"));
    app.setApplicationVersion(QStringLiteral(ANTIGRAVITY_HUB_VERSION));
    app.setOrganizationName(QStringLiteral("Omarchy"));
    app.setOrganizationDomain(QStringLiteral("omarchy.org"));

    // Parse standard CLI flags (--version, -v, --help, -h) and offscreen screenshot flags
    QCommandLineParser parser;
    parser.setApplicationDescription(QStringLiteral("Omarchy native account manager and quota hub for Antigravity"));
    parser.addHelpOption();
    parser.addVersionOption();
    QCommandLineOption screenshotOpt(QStringLiteral("screenshot"),
                                     QStringLiteral("Capture main window to PNG and exit"),
                                     QStringLiteral("path"));
    QCommandLineOption themeOpt(QStringLiteral("theme"),
                                QStringLiteral("Override theme mode (auto|dark|light)"),
                                QStringLiteral("mode"));
    QCommandLineOption langOpt(QStringLiteral("lang"),
                               QStringLiteral("Override UI language (zh-CN|en)"),
                               QStringLiteral("code"));
    QCommandLineOption maskedOpt(QStringLiteral("masked"),
                                 QStringLiteral("Start with privacy masking enabled"));
    QCommandLineOption widthOpt(QStringLiteral("width"),
                                QStringLiteral("Override initial window width"),
                                QStringLiteral("px"));
    QCommandLineOption heightOpt(QStringLiteral("height"),
                                 QStringLiteral("Override initial window height"),
                                 QStringLiteral("px"));
    QCommandLineOption dialogOpt(QStringLiteral("dialog"),
                                 QStringLiteral("Open a secondary dialog on startup (settings|add|help)"),
                                 QStringLiteral("name"));
    parser.addOption(screenshotOpt);
    parser.addOption(themeOpt);
    parser.addOption(langOpt);
    parser.addOption(maskedOpt);
    parser.addOption(widthOpt);
    parser.addOption(heightOpt);
    parser.addOption(dialogOpt);
    parser.process(app);

    // Crucial Omarchy / Wayland desktop binding:
    // Guarantees Hyprland window rules 'class:^(antigravity-hub)$' and XDG taskbar matching
    app.setDesktopFileName(QStringLiteral("antigravity-hub"));
    app.setWindowIcon(QIcon::fromTheme(QStringLiteral("antigravity-hub"),
                                       QIcon(QStringLiteral(":/assets/app-icon.svg"))));

    // 2. Set Qt Quick Controls 2 Style (must precede QML engine creation)
    QQuickStyle::setStyle(QStringLiteral("Material"));

    // 3. Register QML Types for QML Type System & Enums
    qmlRegisterType<AccountModel>("AntigravityHub", 1, 0, "AccountModel");
    qmlRegisterType<AccountFilterProxyModel>("AntigravityHub", 1, 0, "AccountFilterProxyModel");
    qmlRegisterType<BackendController>("AntigravityHub", 1, 0, "BackendController");
    qmlRegisterUncreatableType<Theme>("AntigravityHub", 1, 0, "Theme",
        QStringLiteral("Theme is instantiated in C++ and exposed via contextProperty"));
    qmlRegisterUncreatableType<Translator>("AntigravityHub", 1, 0, "Translator",
        QStringLiteral("Translator is instantiated in C++ and exposed via contextProperty"));

    // 4. Instantiate Core C++ Engines & Controllers (RAII on stack)
    Theme theme;

    Translator translator;
    app.installTranslator(&translator);

    BackendController backend;

    AccountModel accountModel;
    AccountFilterProxyModel proxyModel;
    proxyModel.setSourceModel(&accountModel);

    // ★ v2.50.0 新增: 注入 AccountModel 引用及双向信号槽绑定
    backend.setAccountModel(&accountModel);
    QObject::connect(&backend, &BackendController::accountsReordered,
                     &accountModel, &AccountModel::reorderAccounts);
    QObject::connect(&backend, &BackendController::accountsReloadRequested,
                     &accountModel, &AccountModel::reload);

    // Synchronize masking toggle between BackendController and AccountModel
    QObject::connect(&backend, &BackendController::maskedChanged,
                     [&backend, &accountModel]() {
        accountModel.setIsMasked(backend.isMasked());
    });
    QObject::connect(&accountModel, &AccountModel::isMaskedChanged,
                     [&backend](bool masked) {
        if (backend.isMasked() != masked) {
            backend.setMasked(masked);
        }
    });

    // Synchronize activeEmail between AccountModel and BackendController
    QObject::connect(&accountModel, &AccountModel::activeEmailChanged,
                     &backend, &BackendController::setActiveEmail);

    // Synchronize themeMode between BackendController and Theme (CLI --theme pins override)
    const bool cliThemePinned = parser.isSet(themeOpt);
    const QString cliThemeMode = cliThemePinned ? parser.value(themeOpt).trimmed().toLower() : QString();
    const bool cliLangPinned = parser.isSet(langOpt);
    QObject::connect(&backend, &BackendController::themeModeChanged,
                     [&backend, &theme, cliThemePinned, cliThemeMode]() {
        theme.setThemeMode(cliThemePinned ? cliThemeMode : backend.themeMode());
    });

    // Synchronize language between BackendController and Translator
    QObject::connect(&backend, &BackendController::languageChanged,
                     [&translator, cliLangPinned](const QString &lang) {
        if (!cliLangPinned) {
            translator.setLanguage(lang);
        }
    });

    // Apply synchronously-loaded disk preferences BEFORE QML loads (zero startup language/theme/mask flash)
    if (!cliLangPinned && !backend.language().isEmpty()) {
        translator.setLanguage(backend.language());
    }
    if (!cliThemePinned && !backend.themeMode().isEmpty()) {
        theme.setThemeMode(backend.themeMode());
    }
    if (!parser.isSet(maskedOpt)) {
        accountModel.setIsMasked(backend.isMasked());
    }

    // 5. Initialize QML Application Engine
    QQmlApplicationEngine engine;
    engine.addImageProvider(QStringLiteral("icons"), new IconProvider());

    // Zero-restart dynamic internationalization hot-reload
    QObject::connect(&translator, &Translator::changed,
                     &engine, &QQmlEngine::retranslate);

    // 6. Inject Singletons and Models into QML Root Context
    QQmlContext *rootCtx = engine.rootContext();
    rootCtx->setContextProperty(QStringLiteral("theme"), &theme);
    rootCtx->setContextProperty(QStringLiteral("translator"), &translator);
    rootCtx->setContextProperty(QStringLiteral("backend"), &backend);
    rootCtx->setContextProperty(QStringLiteral("backendController"), &backend); // Defensive alias
    rootCtx->setContextProperty(QStringLiteral("accountModel"), &accountModel);
    rootCtx->setContextProperty(QStringLiteral("proxyModel"), &proxyModel);
    rootCtx->setContextProperty(QStringLiteral("accountFilterProxyModel"), &proxyModel); // Defensive alias

    // 7. Load Main QML Scene
    const QUrl url(QStringLiteral("qrc:/Main.qml"));
    QObject::connect(&engine, &QQmlApplicationEngine::objectCreated,
                     &app, [url](QObject *obj, const QUrl &objUrl) {
        if (!obj && url == objUrl) {
            QCoreApplication::exit(-1);
        }
    }, Qt::QueuedConnection);

    engine.load(url);
    if (engine.rootObjects().isEmpty()) {
        return -1;
    }

    // Apply CLI overrides after scene creation so bindings and singletons settle cleanly
    if (parser.isSet(langOpt)) {
        const QString lang = parser.value(langOpt).trimmed();
        if (!lang.isEmpty()) {
            translator.setLanguage(lang);
        }
    }
    if (parser.isSet(themeOpt)) {
        const QString mode = parser.value(themeOpt).trimmed().toLower();
        if (mode == QLatin1String("auto") || mode == QLatin1String("dark") || mode == QLatin1String("light")) {
            backend.setThemeMode(mode);
            theme.setThemeMode(mode);
        }
    }
    if (parser.isSet(maskedOpt)) {
        backend.setMasked(true);
        accountModel.setIsMasked(true);
    }

    if (auto *rootWin = qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst())) {
        QPointer<QQuickWindow> safeWin(rootWin);
        if (parser.isSet(widthOpt)) {
            bool ok = false;
            const int w = parser.value(widthOpt).toInt(&ok);
            if (ok && w > 0) rootWin->setWidth(w);
        }
        if (parser.isSet(heightOpt)) {
            bool ok = false;
            const int h = parser.value(heightOpt).toInt(&ok);
            if (ok && h > 0) {
                rootWin->setProperty("cliHeightLocked", true);
                rootWin->setHeight(h);
            }
        }
        if (parser.isSet(dialogOpt)) {
            const QString dlgName = parser.value(dialogOpt).trimmed().toLower();
            QTimer::singleShot(120, &app, [safeWin, dlgName]() {
                if (!safeWin) {
                    return;
                }
                QObject *target = nullptr;
                if (dlgName == QLatin1String("settings")) {
                    target = safeWin->findChild<QObject *>(QStringLiteral("settingsDialog"));
                } else if (dlgName == QLatin1String("add")) {
                    target = safeWin->findChild<QObject *>(QStringLiteral("addAccountDialog"));
                } else if (dlgName == QLatin1String("help")) {
                    target = safeWin->findChild<QObject *>(QStringLiteral("helpOverlay"));
                }
                if (target) {
                    QMetaObject::invokeMethod(target, "open");
                }
            });
        }
        if (parser.isSet(screenshotOpt)) {
            const QString outPath = parser.value(screenshotOpt);
            QTimer::singleShot(350, &app, [safeWin, outPath, &app]() {
                if (!safeWin) {
                    app.exit(1);
                    return;
                }
                const QFileInfo fi(outPath);
                if (!fi.dir().exists()) {
                    fi.dir().mkpath(QStringLiteral("."));
                }
                const QImage img = safeWin->grabWindow();
                const bool saved = !img.isNull() && img.save(outPath);
                app.exit(saved ? 0 : 1);
            });
        }
    }

    // 8. Execute Application Event Loop
    return app.exec();
}
