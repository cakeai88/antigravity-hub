import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.Material 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15

ApplicationWindow {
    id: appWindow
    visible: true

    // Slim locked 544px width with adaptive height (9 to 20 rows, max 20 per page)
    readonly property int defaultWindowWidth: 544
    readonly property int baseChromeHeight: 154
    readonly property int rowHeightPx: 38
    readonly property int minAdaptiveRows: 9
    readonly property int maxPageRows: 20
    property bool cliHeightLocked: false
    readonly property int adaptiveVisibleRows: {
        var cnt = (accountModel && accountModel.totalAccounts > 0) ? accountModel.totalAccounts : 15;
        return Math.max(minAdaptiveRows, Math.min(maxPageRows, cnt));
    }
    readonly property int screenMaxContentHeight: (Screen && Screen.desktopAvailableHeight >= 640)
        ? Math.max(496, Screen.desktopAvailableHeight - 48)
        : (baseChromeHeight + maxPageRows * rowHeightPx)
    readonly property int extraChromeHeight: ((accountListView && accountListView.selectedCount > 0) ? 38 : 0)
        + ((offlineBanner && offlineBanner.visible) ? 32 : 0)
    readonly property int adaptiveWindowHeight: Math.min(
        screenMaxContentHeight,
        baseChromeHeight + adaptiveVisibleRows * rowHeightPx + extraChromeHeight
    )

    minimumWidth: 544
    maximumWidth: 544
    width: 544
    onWidthChanged: {
        if (width !== 544) {
            width = 544;
        }
    }
    minimumHeight: 496
    height: adaptiveWindowHeight

    // Pulse Wayland xdg_toplevel min_size briefly when compositor (e.g. Omarchy workspace-modes.lua 0.68x cap)
    // shrinks a newly opened floating window below adaptiveWindowHeight, then restore 496 so manual resize stays unlocked.
    property int _heightEnforceTicks: 0
    function enforceAdaptiveHeightIfClamped() {
        if (cliHeightLocked || !visible) return;
        var target = adaptiveWindowHeight;
        if (target < 496) return;
        if (height < target) {
            minimumHeight = target;
            height = target;
            heightReleaseTimer.restart();
        }
    }
    Timer {
        id: heightReleaseTimer
        interval: 260
        repeat: false
        onTriggered: {
            if (appWindow.minimumHeight !== 496) {
                appWindow.minimumHeight = 496;
            }
        }
    }
    Timer {
        id: startupHeightGuardTimer
        interval: 180
        repeat: true
        onTriggered: {
            appWindow._heightEnforceTicks += 1;
            appWindow.enforceAdaptiveHeightIfClamped();
            if (appWindow._heightEnforceTicks >= 4) {
                stop();
            }
        }
    }
    Component.onCompleted: {
        _heightEnforceTicks = 0;
        startupHeightGuardTimer.restart();
    }
    onAdaptiveWindowHeightChanged: {
        if (!cliHeightLocked && height !== adaptiveWindowHeight) {
            height = adaptiveWindowHeight;
            enforceAdaptiveHeightIfClamped();
        }
    }
    title: qsTr("Antigravity Hub")

    // Dynamic Omarchy Design System & Typography
    color: (theme && theme.canvas) ? theme.canvas : ((theme && theme.background) ? theme.background : "#0F1D18")
    font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
    Material.theme: (theme && theme.mode === "light") ? Material.Light : Material.Dark
    Material.accent: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
    Material.background: (theme && theme.background && theme.background.charAt(0) === '#') ? theme.background : "#0F1D18"
    Material.foreground: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
    Material.roundedScale: theme ? theme.controlRadius : Material.NotRounded

    // Focus guard: prevents single-character shortcuts from intercepting text input
    property bool isInputFocused: {
        var item = appWindow.activeFocusItem;
        return item !== null &&
               ("cursorPosition" in item) &&
               !item.readOnly;
    }

    // Modal guard: suppresses background shortcuts when a modal dialog or dropdown popup is active
    property bool isModalOpen: (helpOverlay && helpOverlay.visible) ||
                               (settingsDialog && settingsDialog.visible) ||
                               (headerBar && headerBar.isModalOpen) ||
                               (filterBar && filterBar.isModalOpen) ||
                               (accountListView && accountListView.isModalOpen)

    // =========================================================================
    // GLOBAL KEYBOARD SHORTCUT DISPATCH
    // =========================================================================

    // / or Ctrl+F -> Focus Search Bar
    Shortcut {
        sequence: "/"
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (filterBar && typeof filterBar.focusSearch === "function") {
                filterBar.focusSearch();
            }
        }
    }
    Shortcut {
        sequence: "Ctrl+F"
        enabled: !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (filterBar && typeof filterBar.focusSearch === "function") {
                filterBar.focusSearch();
            }
        }
    }

    // j / J / Down -> Navigate to Next Row
    Shortcut {
        sequences: ["j", "Shift+J", "Down"]
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (accountListView && typeof accountListView.selectNext === "function") {
                accountListView.selectNext();
            }
        }
    }

    // k / K / Up -> Navigate to Previous Row
    Shortcut {
        sequences: ["k", "Shift+K", "Up"]
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (accountListView && typeof accountListView.selectPrevious === "function") {
                accountListView.selectPrevious();
            }
        }
    }

    // Enter / Return -> Switch to Selected Account
    Shortcut {
        sequences: ["Return", "Enter"]
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (accountListView && typeof accountListView.activateCurrent === "function") {
                accountListView.activateCurrent();
            }
        }
    }

    // m / M -> Toggle Sensitive Handle Masking
    Shortcut {
        sequences: ["m", "Shift+M"]
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (backend) backend.masked = !backend.masked;
        }
    }

    // r / R / Ctrl+R / F5 -> Asynchronously Refresh All Quotas
    Shortcut {
        sequences: ["r", "Shift+R"]
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (backend && !backend.isRefreshing) backend.refreshQuota(true);
        }
    }
    Shortcut {
        sequences: ["Ctrl+R", "F5"]
        enabled: !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (backend && !backend.isRefreshing) backend.refreshQuota(true);
        }
    }

    // s / S / Ctrl+, -> Open Preferences / Settings Dialog
    Shortcut {
        sequences: ["s", "Shift+S"]
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (settingsDialog && typeof settingsDialog.open === "function") {
                settingsDialog.open();
            }
        }
    }
    Shortcut {
        sequence: "Ctrl+,"
        enabled: !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: {
            if (settingsDialog && typeof settingsDialog.open === "function") {
                settingsDialog.open();
            }
        }
    }

    // ? / Shift+/ / F1 -> Toggle Keyboard Shortcut Help Overlay
    Shortcut {
        sequences: ["?", "Shift+/", "F1"]
        enabled: !appWindow.isInputFocused && ((helpOverlay && helpOverlay.visible) || !appWindow.isModalOpen)
        context: Qt.ApplicationShortcut
        onActivated: {
            if (helpOverlay) {
                if (typeof helpOverlay.toggle === "function") {
                    helpOverlay.toggle();
                } else if (typeof helpOverlay.open === "function") {
                    if (helpOverlay.visible) helpOverlay.close();
                    else helpOverlay.open();
                }
            }
        }
    }

    // q / Q -> Clean Application Quit
    Shortcut {
        sequences: ["q", "Shift+Q"]
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: Qt.quit()
    }

    // PgUp / PgDn -> Page Navigation
    Shortcut {
        sequence: "PgDown"
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: accountListView.gotoPage(accountListView.currentPage + 1)
    }
    Shortcut {
        sequence: "PgUp"
        enabled: !appWindow.isInputFocused && !appWindow.isModalOpen
        context: Qt.ApplicationShortcut
        onActivated: accountListView.gotoPage(accountListView.currentPage - 1)
    }

    // Esc -> Dismiss Overlays, Popups, or Search Focus in Hierarchical Order
    Shortcut {
        sequence: "Escape"
        context: Qt.ApplicationShortcut
        onActivated: {
            if (helpOverlay && helpOverlay.visible && typeof helpOverlay.close === "function") {
                helpOverlay.close();
            } else if (settingsDialog && settingsDialog.visible && typeof settingsDialog.close === "function") {
                settingsDialog.close();
            } else if (headerBar && headerBar.isModalOpen && typeof headerBar.closeModals === "function") {
                headerBar.closeModals();
            } else if (filterBar && filterBar.isModalOpen && typeof filterBar.closeModals === "function") {
                filterBar.closeModals();
            } else if (accountListView && accountListView.isModalOpen && typeof accountListView.closeModals === "function") {
                accountListView.closeModals();
            } else if (filterBar && typeof filterBar.clearOrUnfocus === "function") {
                filterBar.clearOrUnfocus();
            }
        }
    }

    // =========================================================================
    // ROOT MIRRORED CONTAINER (RTL Internationalization Support)
    // =========================================================================
    Item {
        id: rootContainer
        anchors.fill: parent
        LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true

        ColumnLayout {
            id: mainColumn
            anchors.fill: parent
            anchors.leftMargin: 8
            anchors.rightMargin: 8
            anchors.topMargin: 8
            anchors.bottomMargin: 8
            spacing: 6

            // 1. Header Bar (40px)
            HeaderBar {
                id: headerBar
                Layout.fillWidth: true
                Layout.preferredHeight: 40
                onOpenSettings: {
                    if (settingsDialog && typeof settingsDialog.open === "function") {
                        settingsDialog.open();
                    }
                }
            }

            // 1.5. Offline Backend Banner (26px, visible only when daemon is unreachable)
            Rectangle {
                id: offlineBanner
                objectName: "offlineBanner"
                visible: Boolean(backend && !backend.isDaemonActive)
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? 26 : 0
                radius: 0
                color: Qt.alpha((theme && theme.danger) ? theme.danger : "#F87171", 0.14)
                border.color: (theme && theme.danger) ? theme.danger : "#F87171"
                border.width: 1
                clip: true

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 8
                    spacing: 8

                    AppIcon {
                        name: "warning"
                        size: 13
                        tint: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5"
                    }

                    Text {
                        Layout.fillWidth: true
                        text: qsTr("Background daemon offline")
                        font.family: theme.uiFont
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        renderType: Text.NativeRendering
                        elide: Text.ElideRight
                        color: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5"
                    }

                    Rectangle {
                        height: 18
                        implicitWidth: restartText.implicitWidth + 12
                        radius: 0
                        color: restartMouse.containsMouse ?
                               Qt.alpha((theme && theme.danger) ? theme.danger : "#F87171", 0.30) :
                               Qt.alpha((theme && theme.danger) ? theme.danger : "#F87171", 0.18)
                        border.color: (theme && theme.danger) ? theme.danger : "#F87171"
                        border.width: 1

                        Text {
                            id: restartText
                            anchors.centerIn: parent
                            text: qsTr("Restart")
                            font.family: theme.uiFont
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5"
                        }

                        MouseArea {
                            id: restartMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend && typeof backend.restartDaemon === "function") {
                                    backend.restartDaemon();
                                }
                            }
                        }
                    }
                }
            }

            // 2. Control & Filter Bar (28px)
            FilterBar {
                id: filterBar
                Layout.fillWidth: true
                Layout.preferredHeight: 28
            }

            // 3. Account Quota Matrix Table View (fills remaining vertical space)
            AccountListView {
                id: accountListView
                objectName: "accountListView"
                Layout.fillWidth: true
                Layout.fillHeight: true
            }
        }

        // =====================================================================
        // MODALS & OVERLAYS
        // =====================================================================

        // Settings Dialog Modal
        SettingsDialog {
            id: settingsDialog
            objectName: "settingsDialog"
            onAddAccountRequested: {
                settingsDialog.close();
                if (headerBar && typeof headerBar.openAddAccountDialog === "function") {
                    headerBar.openAddAccountDialog();
                }
            }
        }

        // Shortcut Help Overlay
        HelpOverlay {
            id: helpOverlay
            objectName: "helpOverlay"
            anchors.centerIn: parent
        }

        // Floating Toast Notification (Top-Center, Non-Blocking, 3px Left Accent Stripe)
        Rectangle {
            id: toastNotification
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            anchors.topMargin: 58
            z: 999
            visible: opacity > 0
            opacity: 0.0
            radius: 0
            height: 36
            width: Math.min(toastContentRow.implicitWidth + 36, Math.max(240, rootContainer.width - 80))
            color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : ((theme && theme.surface2) ? theme.surface2 : "#12221D")
            border.color: isErrorToast ?
                          ((theme && theme.dangerText) ? theme.dangerText : "#FCA5A5") :
                          ((theme && theme.goodText) ? theme.goodText : "#8BCBB1")
            border.width: 1

            property bool isErrorToast: false
            property string toastTitle: ""
            property string toastMessage: ""

            // Left semantic status indicator bar (3px)
            Rectangle {
                width: 3
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                radius: 0
                color: toastNotification.isErrorToast ?
                       ((theme && theme.dangerText) ? theme.dangerText : "#FCA5A5") :
                       ((theme && theme.goodText) ? theme.goodText : "#8BCBB1")
            }

            RowLayout {
                id: toastContentRow
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: 8

                AppIcon {
                    name: toastNotification.isErrorToast ? "warning" : "check"
                    size: 14
                    tint: toastNotification.isErrorToast ?
                          ((theme && theme.dangerText) ? theme.dangerText : "#FCA5A5") :
                          ((theme && theme.goodText) ? theme.goodText : "#8BCBB1")
                }

                Text {
                    Layout.fillWidth: true
                    text: {
                        if (toastNotification.toastTitle.length > 0) {
                            return toastNotification.toastTitle + ": " + toastNotification.toastMessage;
                        }
                        return toastNotification.toastMessage;
                    }
                    font.family: theme.uiFont
                    font.pixelSize: 12
                    renderType: Text.NativeRendering
                    elide: Text.ElideRight
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                }
            }

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    toastTimer.stop();
                    toastFadeOut.start();
                }
            }

            Timer {
                id: toastTimer
                interval: 2800
                onTriggered: toastFadeOut.start()
            }

            NumberAnimation {
                id: toastFadeIn
                target: toastNotification
                property: "opacity"
                from: 0.0; to: 1.0; duration: 160
                easing.type: Easing.OutCubic
            }
            NumberAnimation {
                id: toastFadeOut
                target: toastNotification
                property: "opacity"
                from: 1.0; to: 0.0; duration: 220
                easing.type: Easing.InCubic
            }

            function show(title, msg, isErr) {
                toastTitle = title || "";
                toastMessage = msg || "";
                isErrorToast = !!isErr;
                toastTimer.stop();
                toastFadeIn.start();
                toastTimer.start();
            }
        }

        // Backend Signal Connections for UI Notifications
        Connections {
            target: backend
            ignoreUnknownSignals: true
            function onNotificationRequested(title, message, isError) {
                toastNotification.show(title, message, isError);
            }
            function onOperationCompleted(operation, success, message) {
                toastNotification.show(operation, message, !success);
            }
        }
    }
}
