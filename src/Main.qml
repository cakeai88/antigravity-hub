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
    readonly property int maxPageRows: (accountListView && accountListView.pageSize > 0) ? accountListView.pageSize : 20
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
        + ((rotationOffBanner && rotationOffBanner.visible) ? 32 : 0)
        + ((manualLockBanner && manualLockBanner.visible) ? 32 : 0)
        + ((updateBanner && updateBanner.visible) ? 32 : 0)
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

    onActiveChanged: {
        if (!active && accountListView && typeof accountListView.clearKeyboardFocus === "function") {
            accountListView.clearKeyboardFocus();
        }
    }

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
    onHeightChanged: {
        if (startupHeightGuardTimer.running && height > adaptiveWindowHeight + 40) {
            startupHeightGuardTimer.stop();
            if (heightReleaseTimer.running) {
                heightReleaseTimer.stop();
            }
            if (minimumHeight !== 496) {
                minimumHeight = 496;
            }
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
                               (tosRiskConfirmDialog && tosRiskConfirmDialog.visible) ||
                               (disableRotationConfirmDialog && disableRotationConfirmDialog.visible) ||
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
            if (backend) {
                var nextMask = !backend.masked;
                backend.setMasked(nextMask);
                if (typeof backend.persistPreferencePatch === "function") {
                    backend.persistPreferencePatch({ "account_mask": nextMask });
                }
            }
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
            if (disableRotationConfirmDialog && disableRotationConfirmDialog.visible && typeof disableRotationConfirmDialog.close === "function") {
                disableRotationConfirmDialog.close();
            } else if (tosRiskConfirmDialog && tosRiskConfirmDialog.visible && typeof tosRiskConfirmDialog.close === "function") {
                tosRiskConfirmDialog.close();
            } else if (helpOverlay && helpOverlay.visible && typeof helpOverlay.close === "function") {
                helpOverlay.close();
            } else if (settingsDialog && settingsDialog.visible) {
                if (typeof settingsDialog.closeOpenComboPopup === "function" && settingsDialog.closeOpenComboPopup()) {
                    return;
                }
                if (typeof settingsDialog.close === "function") {
                    settingsDialog.close();
                }
            } else if (headerBar && headerBar.isModalOpen && typeof headerBar.closeModals === "function") {
                headerBar.closeModals();
            } else if (filterBar && filterBar.isModalOpen && typeof filterBar.closeModals === "function") {
                filterBar.closeModals();
            } else if (accountListView && accountListView.isModalOpen && typeof accountListView.closeModals === "function") {
                accountListView.closeModals();
            } else if (accountListView && accountListView.keyboardFocusVisible && typeof accountListView.clearKeyboardFocus === "function") {
                accountListView.clearKeyboardFocus();
            } else if (filterBar && typeof filterBar.clearOrUnfocus === "function") {
                filterBar.clearOrUnfocus();
            }
        }
    }

    // =========================================================================
    // GLOBAL ZERO-RADIUS OMARCHY HUD TOOLTIP SYSTEM (100x Structured Card + Pill)
    // =========================================================================
    Component {
        id: hubToolTipBgComponent
        Rectangle {
            id: tipBgRect
            objectName: "hubGlobalToolTipBg"
            property var ownerTip: null
            readonly property string rawTipText: ownerTip ? String(ownerTip.text || "") : ""
            readonly property bool hasAlert: rawTipText.indexOf("\t!CN") >= 0 || rawTipText.indexOf("\t!Capped") >= 0
            readonly property bool hasWarning: rawTipText.indexOf("\n!") >= 0
            readonly property bool isLight: Boolean(theme && theme.mode === "light")

            radius: 0
            color: isLight ? "#FAFDFB" : "#0A1713"
            border.width: 1
            border.color: isLight ? "#B3C7BD" : "#2D5245"

            // Subtle 1px top inner specular highlight
            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: 1
                anchors.rightMargin: 1
                anchors.topMargin: 1
                height: 1
                color: tipBgRect.isLight ? "#FFFFFF" : "#1B362C"
            }

            // Signature 2px architectural left accent stripe (semantic: crimson / amber / emerald)
            Rectangle {
                objectName: "hubGlobalToolTipAccent"
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.leftMargin: 1
                anchors.topMargin: 1
                anchors.bottomMargin: 1
                width: 2
                color: tipBgRect.hasAlert ?
                       (tipBgRect.isLight ? "#C92A2A" : "#E05252") :
                       (tipBgRect.hasWarning ?
                           (tipBgRect.isLight ? "#C27803" : "#E2A238") :
                           (tipBgRect.isLight ? "#1E6B52" : "#58A887"))
            }
        }
    }

    Component {
        id: hubToolTipContentComponent
        Item {
            id: tipContentRoot
            objectName: "hubGlobalToolTipContent"
            property var ownerTip: null
            property alias font: headerTitleText.font
            property alias text: headerTitleText.text
            readonly property bool isLight: Boolean(theme && theme.mode === "light")
            readonly property string rawText: ownerTip ? String(ownerTip.text || "") : ""

            readonly property var parsed: {
                var src = rawText;
                var rawLines = src.length > 0 ? src.split("\n") : [];
                var cleanLines = [];
                for (var i = 0; i < rawLines.length; ++i) {
                    if (rawLines[i].length > 0) cleanLines.push(rawLines[i]);
                }
                var first = cleanLines.length > 0 ? cleanLines[0] : "";
                var hTab = first.indexOf("\t");
                var title = hTab >= 0 ? first.slice(0, hTab) : first;
                var badge = hTab >= 0 ? first.slice(hTab + 1) : "";
                var bodyRows = [];
                for (var j = 1; j < cleanLines.length; ++j) {
                    var ln = cleanLines[j];
                    if (ln.charAt(0) === "!") {
                        bodyRows.push({ kind: "warn", key: "", val: ln.slice(1) });
                    } else {
                        var tIdx = ln.indexOf("\t");
                        if (tIdx >= 0) {
                            bodyRows.push({ kind: "kv", key: ln.slice(0, tIdx), val: ln.slice(tIdx + 1) });
                        } else {
                            bodyRows.push({ kind: "note", key: "", val: ln });
                        }
                    }
                }
                return {
                    isCard: bodyRows.length > 0,
                    title: title,
                    badge: badge,
                    rows: bodyRows
                };
            }

            readonly property string badgeKind: {
                var b = parsed.badge;
                if (!b || b.length === 0) return "none";
                if (b.charAt(0) === "[" && b.charAt(b.length - 1) === "]") return "keycap";
                if (b === "ULTRA" || b === "PRO" || b === "FREE") return "tier";
                if (b.charAt(0) === "!") return "alert";
                if (b.charAt(b.length - 1) === "%") return "pct";
                return "mono";
            }

            readonly property string badgeDisplay: {
                var b = parsed.badge;
                if (badgeKind === "keycap") return b.slice(1, b.length - 1);
                if (badgeKind === "alert") return b.slice(1);
                return b;
            }

            function badgePctColor(bText) {
                var num = parseInt(bText, 10);
                if (isNaN(num)) return isLight ? "#154235" : "#8BCBB1";
                if (num <= 0 || num < 15) return isLight ? "#DC2626" : "#F87171";
                if (num < 50) return isLight ? "#B45309" : "#F0B24C";
                return isLight ? "#154235" : "#7DC4A7";
            }

            implicitWidth: Math.min(264, Math.max(parsed.isCard ? 176 : 0, Math.ceil(cardCol.implicitWidth)))
            implicitHeight: Math.ceil(cardCol.implicitHeight)

            ColumnLayout {
                id: cardCol
                anchors.fill: parent
                spacing: tipContentRoot.parsed.isCard ? 5 : 0

                // Row 0: Primary Header (Title + Optional Keycap / Tier Pill / Semantic Metric)
                RowLayout {
                    id: headerRow
                    Layout.fillWidth: true
                    spacing: 12

                    Text {
                        id: headerTitleText
                        objectName: "hubGlobalToolTipText"
                        Layout.fillWidth: true
                        Layout.maximumWidth: tipContentRoot.badgeKind === "none" ? 244 : 186
                        text: tipContentRoot.parsed.title
                        font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                        font.pixelSize: tipContentRoot.parsed.isCard ? 11 : 10
                        font.weight: tipContentRoot.parsed.isCard ? Font.DemiBold : Font.Medium
                        renderType: Text.NativeRendering
                        color: tipContentRoot.isLight ? "#13261E" : "#EAF3EE"
                        elide: Text.ElideRight
                        wrapMode: tipContentRoot.parsed.isCard ? Text.NoWrap : Text.WordWrap
                        maximumLineCount: tipContentRoot.parsed.isCard ? 1 : 2
                        verticalAlignment: Text.AlignVCenter
                    }

                    // Keycap / Tier Micro-Pill Badge
                    Rectangle {
                        visible: tipContentRoot.badgeKind === "keycap" || tipContentRoot.badgeKind === "tier"
                        Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                        implicitWidth: pillBadgeText.implicitWidth + 8
                        implicitHeight: 15
                        radius: 0
                        color: {
                            if (tipContentRoot.badgeKind === "keycap") {
                                return tipContentRoot.isLight ? "#E8F0EC" : "#142921";
                            }
                            if (tipContentRoot.parsed.badge === "ULTRA") {
                                return tipContentRoot.isLight ? "#FDF4E3" : "#221B0D";
                            }
                            if (tipContentRoot.parsed.badge === "PRO") {
                                return tipContentRoot.isLight ? "#E8F4EE" : "#12261F";
                            }
                            return tipContentRoot.isLight ? "#EEF2F0" : "#16241F";
                        }
                        border.width: 1
                        border.color: {
                            if (tipContentRoot.badgeKind === "keycap") {
                                return tipContentRoot.isLight ? "#B7C9C0" : "#2D5043";
                            }
                            if (tipContentRoot.parsed.badge === "ULTRA") {
                                return tipContentRoot.isLight ? "#D29B32" : "#74571B";
                            }
                            if (tipContentRoot.parsed.badge === "PRO") {
                                return tipContentRoot.isLight ? "#7EB39E" : "#2E5B4B";
                            }
                            return tipContentRoot.isLight ? "#C5D2CC" : "#2B4038";
                        }

                        Text {
                            id: pillBadgeText
                            anchors.centerIn: parent
                            text: tipContentRoot.badgeDisplay
                            font.family: theme.monoFont
                            font.pixelSize: 9
                            font.weight: Font.Bold
                            font.letterSpacing: 0.3
                            renderType: Text.NativeRendering
                            color: {
                                if (tipContentRoot.badgeKind === "keycap") {
                                    return tipContentRoot.isLight ? "#2A473B" : "#B9D5C8";
                                }
                                if (tipContentRoot.parsed.badge === "ULTRA") {
                                    return tipContentRoot.isLight ? "#8A5600" : "#F3C669";
                                }
                                if (tipContentRoot.parsed.badge === "PRO") {
                                    return tipContentRoot.isLight ? "#154235" : "#8BCBB1";
                                }
                                return tipContentRoot.isLight ? "#5B7267" : "#8FA59A";
                            }
                        }
                    }

                    // Inline Semantic Metric / Alert Badge (%, Capped, CN, Mode)
                    Text {
                        visible: tipContentRoot.badgeKind === "alert" ||
                                 tipContentRoot.badgeKind === "pct" ||
                                 tipContentRoot.badgeKind === "mono"
                        Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                        text: tipContentRoot.badgeDisplay
                        font.family: theme.monoFont
                        font.pixelSize: 10
                        font.weight: (tipContentRoot.badgeKind === "mono") ? Font.Medium : Font.Bold
                        renderType: Text.NativeRendering
                        color: {
                            if (tipContentRoot.badgeKind === "alert") {
                                return tipContentRoot.isLight ? "#DC2626" : "#F87171";
                            }
                            if (tipContentRoot.badgeKind === "pct") {
                                return tipContentRoot.badgePctColor(tipContentRoot.badgeDisplay);
                            }
                            return tipContentRoot.isLight ? "#1E5B47" : "#8BCBB1";
                        }
                    }
                }

                // Hairline Separator (only for structured multi-row cards)
                Rectangle {
                    visible: tipContentRoot.parsed.isCard
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: tipContentRoot.isLight ? "#DCE8E2" : "#1C352C"
                }

                // Structured Body Rows (Key-Value Grid / Secondary Note / Semantic Amber Notice)
                ColumnLayout {
                    visible: tipContentRoot.parsed.isCard
                    Layout.fillWidth: true
                    spacing: 3

                    Repeater {
                        model: tipContentRoot.parsed.rows
                        delegate: Item {
                            id: bodyRowItem
                            readonly property var rowData: modelData
                            Layout.fillWidth: true
                            implicitWidth: rowData.kind === "kv" ? kvRow.implicitWidth :
                                           (rowData.kind === "warn" ? warnRow.implicitWidth : noteText.implicitWidth)
                            implicitHeight: rowData.kind === "kv" ? kvRow.implicitHeight :
                                            (rowData.kind === "warn" ? warnRow.implicitHeight : noteText.implicitHeight)

                            // Key-Value Aligned Row
                            RowLayout {
                                id: kvRow
                                visible: bodyRowItem.rowData.kind === "kv"
                                anchors.fill: parent
                                spacing: 14

                                Text {
                                    text: bodyRowItem.rowData.key
                                    font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                                    font.pixelSize: 10
                                    font.weight: Font.Normal
                                    renderType: Text.NativeRendering
                                    color: tipContentRoot.isLight ? "#5B7267" : "#7F998E"
                                    Layout.alignment: Qt.AlignVCenter
                                }

                                Item { Layout.fillWidth: true }

                                Text {
                                    text: bodyRowItem.rowData.val
                                    font.family: theme.monoFont
                                    font.pixelSize: 10
                                    font.weight: Font.Medium
                                    renderType: Text.NativeRendering
                                    color: tipContentRoot.isLight ? "#1E352B" : "#D3E3DC"
                                    Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                                    elide: Text.ElideRight
                                    Layout.maximumWidth: 176
                                }
                            }

                            // Amber Warning / Action Notice Row (with 4px square Omarchy pip)
                            RowLayout {
                                id: warnRow
                                visible: bodyRowItem.rowData.kind === "warn"
                                anchors.fill: parent
                                spacing: 6

                                Rectangle {
                                    width: 4
                                    height: 4
                                    radius: 0
                                    Layout.alignment: Qt.AlignVCenter
                                    color: tipContentRoot.isLight ? "#C27803" : "#EAB348"
                                }

                                Text {
                                    text: bodyRowItem.rowData.val
                                    Layout.fillWidth: true
                                    Layout.maximumWidth: 234
                                    font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                                    font.pixelSize: 10
                                    font.weight: Font.Medium
                                    lineHeight: 1.2
                                    renderType: Text.NativeRendering
                                    color: tipContentRoot.isLight ? "#9A5B00" : "#F3C669"
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    Layout.alignment: Qt.AlignVCenter
                                }
                            }

                            // Plain Secondary Note Row
                            Text {
                                id: noteText
                                visible: bodyRowItem.rowData.kind === "note"
                                anchors.left: parent.left
                                anchors.right: parent.right
                                text: bodyRowItem.rowData.val
                                font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                                font.pixelSize: 10
                                font.weight: Font.Normal
                                lineHeight: 1.2
                                renderType: Text.NativeRendering
                                color: tipContentRoot.isLight ? "#445D52" : "#A4BCB0"
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
        }
    }

    Component {
        id: hubToolTipEnterComponent
        Transition {
            NumberAnimation { property: "opacity"; from: 0.0; to: 1.0; easing.type: Easing.OutQuad; duration: 85 }
        }
    }

    Component {
        id: hubToolTipExitComponent
        Transition {
            NumberAnimation { property: "opacity"; from: 1.0; to: 0.0; easing.type: Easing.InQuad; duration: 65 }
        }
    }

    function getGlobalToolTip() {
        return rootContainer.ToolTip.toolTip;
    }

    function applyHubToolTipStyle() {
        var tt = rootContainer.ToolTip.toolTip;
        if (!tt) return;
        tt.objectName = "hubGlobalToolTip";
        tt.leftInset = 0;
        tt.rightInset = 0;
        tt.topInset = 0;
        tt.bottomInset = 0;
        tt.leftPadding = Qt.binding(function() { return String(tt.text || "").indexOf("\n") >= 0 ? 11 : 10; });
        tt.rightPadding = Qt.binding(function() { return String(tt.text || "").indexOf("\n") >= 0 ? 9 : 8; });
        tt.topPadding = Qt.binding(function() { return String(tt.text || "").indexOf("\n") >= 0 ? 6 : 4; });
        tt.bottomPadding = Qt.binding(function() { return String(tt.text || "").indexOf("\n") >= 0 ? 6 : 4; });
        tt.margins = 6;
        tt.y = Qt.binding(function() {
            var h = tt.implicitHeight > 0 ? tt.implicitHeight : 24;
            if (tt.parent && typeof tt.parent.mapToItem === "function" && rootContainer) {
                var pos = tt.parent.mapToItem(rootContainer, 0, 0);
                if (pos && pos.y < h + 14) {
                    return (tt.parent.height || 26) + 6;
                }
            }
            return -h - 8;
        });
        tt.font.family = (theme && theme.uiFont) ? theme.uiFont : "sans-serif";
        tt.font.pixelSize = 10;
        var hostItem = (tt.contentItem && tt.contentItem.parent) ? tt.contentItem.parent : rootContainer;
        tt.background = hubToolTipBgComponent.createObject(hostItem, { ownerTip: tt });
        tt.contentItem = hubToolTipContentComponent.createObject(hostItem, { ownerTip: tt });
        var enterTr = hubToolTipEnterComponent.createObject(tt);
        var exitTr = hubToolTipExitComponent.createObject(tt);
        if (enterTr) tt.enter = enterTr;
        if (exitTr) tt.exit = exitTr;
    }

    // =========================================================================
    // ROOT MIRRORED CONTAINER (RTL Internationalization Support)
    // =========================================================================
    Item {
        id: rootContainer
        objectName: "rootContainer"
        anchors.fill: parent
        LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true
        Component.onCompleted: appWindow.applyHubToolTipStyle()

        // Passive window-wide pointer observer: any mouse click anywhere dismisses keyboard J/K focus ring without stealing events
        PointHandler {
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onActiveChanged: {
                if (active && accountListView && accountListView.keyboardFocusVisible) {
                    accountListView.clearKeyboardFocus();
                }
            }
        }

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
                onRotationModeRequested: function(targetMode) {
                    tosRiskConfirmDialog.pendingMode = targetMode;
                    tosRiskConfirmDialog.open();
                }
                onRotationDisableRequested: {
                    disableRotationConfirmDialog.open();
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

            // 1.55. Auto-Rotation Disabled Observability Banner (26px, zero-blue ink-green style)
            Rectangle {
                id: rotationOffBanner
                objectName: "rotationOffBanner"
                readonly property bool isLight: Boolean(theme && theme.mode === "light")
                readonly property string updatedAtText: String((backend && backend.rotationUpdatedAt) || "").trim()
                readonly property string metaSummary: updatedAtText
                readonly property bool isOffMode: Boolean(backend && backend.rotationMode === "off")
                property bool dismissed: false
                onIsOffModeChanged: if (!isOffMode) dismissed = false
                visible: isOffMode && !dismissed
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? 26 : 0
                radius: 0
                color: isLight ? "#E9F1ED" : "#173027"
                border.color: isLight ? "#4D7C6B" : "#4E8B74"
                border.width: 1
                clip: true

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 8
                    spacing: 8

                    Rectangle {
                        width: 5
                        height: 5
                        radius: 0
                        Layout.alignment: Qt.AlignVCenter
                        color: rotationOffBanner.isLight ? "#1B4D3E" : "#4E947A"
                    }

                    Text {
                        Layout.fillWidth: true
                        text: rotationOffBanner.metaSummary.length > 0
                              ? qsTr("Auto-rotation is off (%1)").arg(rotationOffBanner.metaSummary)
                              : qsTr("Auto-rotation is off")
                        font.family: theme.uiFont
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        renderType: Text.NativeRendering
                        elide: Text.ElideRight
                        color: rotationOffBanner.isLight ? "#164436" : "#A7DFC5"
                    }

                    Rectangle {
                        objectName: "bannerEnableRotationButton"
                        height: 18
                        implicitWidth: enableRotText.implicitWidth + 12
                        radius: 0
                        color: enableRotMouse.containsMouse ?
                               (rotationOffBanner.isLight ? "#DBE7E1" : "#203F34") :
                               (rotationOffBanner.isLight ? "#FFFFFF" : "#142620")
                        border.color: rotationOffBanner.isLight ? "#4D7C6B" : "#4E8B74"
                        border.width: 1

                        Text {
                            id: enableRotText
                            anchors.centerIn: parent
                            text: qsTr("Enable")
                            font.family: theme.uiFont
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: rotationOffBanner.isLight ? "#164436" : "#A7DFC5"
                        }

                        MouseArea {
                            id: enableRotMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                tosRiskConfirmDialog.pendingMode = "gemini";
                                tosRiskConfirmDialog.open();
                            }
                        }
                    }

                    Rectangle {
                        objectName: "bannerDismissRotationButton"
                        width: 18
                        height: 18
                        radius: 0
                        color: dismissRotMouse.containsMouse ?
                               (rotationOffBanner.isLight ? "#DBE7E1" : "#203F34") :
                               (rotationOffBanner.isLight ? "#FFFFFF" : "#142620")
                        border.color: rotationOffBanner.isLight ? "#4D7C6B" : "#4E8B74"
                        border.width: 1

                        Text {
                            anchors.centerIn: parent
                            text: "×"
                            font.family: theme.uiFont
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: rotationOffBanner.isLight ? "#164436" : "#A7DFC5"
                        }

                        MouseArea {
                            id: dismissRotMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            ToolTip.visible: dismissRotMouse.containsMouse
                            ToolTip.delay: 350
                            ToolTip.text: qsTr("Close")
                            onClicked: rotationOffBanner.dismissed = true
                        }
                    }
                }
            }

            // 1.56. Manual Override Lock Banner (26px, zero-blue terracotta style)
            Rectangle {
                id: manualLockBanner
                objectName: "manualLockBanner"
                readonly property bool isLight: Boolean(theme && theme.mode === "light")
                readonly property int remSec: (backend && backend.manualLockRemaining) ? Number(backend.manualLockRemaining) : 0
                readonly property string formattedRemaining: {
                    var sec = Math.max(0, remSec);
                    var mins = Math.floor(sec / 60);
                    var s = sec % 60;
                    if (mins > 0) {
                        return mins + "m " + (s < 10 ? "0" : "") + s + "s";
                    }
                    return s + "s";
                }
                visible: Boolean(backend && backend.isManualLocked)
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? 26 : 0
                radius: 0
                color: isLight ? "#FDF1E8" : "#241913"
                border.color: isLight ? "#C97A40" : "#B86E38"
                border.width: 1
                clip: true

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 8
                    spacing: 8

                    Rectangle {
                        width: 5
                        height: 5
                        radius: 0
                        Layout.alignment: Qt.AlignVCenter
                        color: manualLockBanner.isLight ? "#B45309" : "#EB9E5C"
                    }

                    Text {
                        Layout.fillWidth: true
                        text: qsTr("Manual lock active (%1 left)").arg(manualLockBanner.formattedRemaining)
                        font.family: theme.uiFont
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        renderType: Text.NativeRendering
                        elide: Text.ElideRight
                        color: manualLockBanner.isLight ? "#8C4214" : "#F0B684"
                    }

                    Rectangle {
                        objectName: "bannerUnlockManualButton"
                        height: 18
                        implicitWidth: unlockManualText.implicitWidth + 12
                        radius: 0
                        color: unlockManualMouse.containsMouse ?
                               (manualLockBanner.isLight ? "#F5D8C2" : "#3B261A") :
                               (manualLockBanner.isLight ? "#FAE6D7" : "#2E1E15")
                        border.color: manualLockBanner.isLight ? "#B45309" : "#D48448"
                        border.width: 1

                        Text {
                            id: unlockManualText
                            anchors.centerIn: parent
                            text: qsTr("Unlock Override")
                            font.family: theme.uiFont
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: manualLockBanner.isLight ? "#8C4214" : "#F5C79B"
                        }

                        MouseArea {
                            id: unlockManualMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend && typeof backend.unlockManualOverride === "function") {
                                    backend.unlockManualOverride();
                                }
                            }
                        }
                    }
                }
            }

            // 1.6. Software Update Reminder Banner (26px, visible when update is available and enabled)
            Rectangle {
                id: updateBanner
                objectName: "updateBanner"
                readonly property var uInfo: (backend && backend.updateInfo) ? backend.updateInfo : ({})
                readonly property var uApply: (uInfo && uInfo.apply) ? uInfo.apply : ({})
                readonly property bool isApplying: Boolean(backend && backend.updateApplying)
                readonly property string latestVer: String((uInfo && uInfo.latest_version) || "")
                readonly property string curVer: String((uInfo && uInfo.current_version) || Qt.application.version || "")
                readonly property bool canSelf: Boolean(uInfo && uInfo.can_self_update)
                readonly property string relUrl: String((uInfo && uInfo.release_url) || "")
                readonly property int applyPct: Number((uApply && uApply.progress_pct) || 0)

                visible: Boolean(backend && backend.updateBannerVisible)
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? 26 : 0
                radius: 0
                color: Qt.alpha((theme && theme.accent) ? theme.accent : "#7CC8AA", (theme && theme.mode === "light") ? 0.10 : 0.14)
                border.color: (theme && theme.accent) ? theme.accent : "#7CC8AA"
                border.width: 1
                clip: true

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 8
                    spacing: 6

                    AppIcon {
                        name: "refresh"
                        size: 12
                        tint: (theme && theme.accentText) ? theme.accentText : "#9EE0C5"
                    }

                    Text {
                        Layout.fillWidth: true
                        text: updateBanner.isApplying
                              ? qsTr("Updating to v%1 (%2%)...").arg(updateBanner.latestVer || updateBanner.curVer).arg(updateBanner.applyPct)
                              : qsTr("Update available: v%1 (current v%2)").arg(updateBanner.latestVer).arg(updateBanner.curVer)
                        font.family: theme.uiFont
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        renderType: Text.NativeRendering
                        elide: Text.ElideRight
                        color: (theme && theme.text1) ? theme.text1 : "#E6F0EA"
                    }

                    Rectangle {
                        objectName: "bannerApplyUpdateButton"
                        visible: !updateBanner.isApplying
                        height: 18
                        implicitWidth: applyUpdateText.implicitWidth + 12
                        radius: 0
                        color: applyUpdateMouse.containsMouse ?
                               Qt.alpha((theme && theme.accent) ? theme.accent : "#7CC8AA", 0.34) :
                               Qt.alpha((theme && theme.accent) ? theme.accent : "#7CC8AA", 0.22)
                        border.color: (theme && theme.accent) ? theme.accent : "#7CC8AA"
                        border.width: 1

                        Text {
                            id: applyUpdateText
                            anchors.centerIn: parent
                            text: updateBanner.canSelf ? qsTr("Update Now") : qsTr("Download")
                            font.family: theme.uiFont
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: (theme && theme.accentText) ? theme.accentText : "#9EE0C5"
                        }

                        MouseArea {
                            id: applyUpdateMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend && typeof backend.applyUpdate === "function") {
                                    backend.applyUpdate();
                                }
                            }
                        }
                    }

                    Rectangle {
                        objectName: "bannerReleaseNotesButton"
                        visible: updateBanner.relUrl.length > 0
                        height: 18
                        implicitWidth: relNotesText.implicitWidth + 10
                        radius: 0
                        color: relNotesMouse.containsMouse ?
                               Qt.alpha((theme && theme.text1) ? theme.text1 : "#E6F0EA", 0.10) :
                               "transparent"
                        border.color: (theme && theme.controlBorder) ? theme.controlBorder : "#355E4F"
                        border.width: 1

                        Text {
                            id: relNotesText
                            anchors.centerIn: parent
                            text: qsTr("Notes")
                            font.family: theme.uiFont
                            font.pixelSize: 10
                            font.weight: Font.Medium
                            renderType: Text.NativeRendering
                            color: (theme && theme.text2) ? theme.text2 : "#B8D0C4"
                        }

                        MouseArea {
                            id: relNotesMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend && typeof backend.openReleaseUrl === "function") {
                                    backend.openReleaseUrl(updateBanner.relUrl);
                                }
                            }
                        }
                    }

                    Rectangle {
                        objectName: "bannerDismissUpdateButton"
                        visible: !updateBanner.isApplying && updateBanner.latestVer.length > 0
                        height: 18
                        width: 18
                        radius: 0
                        color: dismissUpdMouse.containsMouse ?
                               Qt.alpha((theme && theme.text1) ? theme.text1 : "#E6F0EA", 0.12) :
                               "transparent"
                        border.color: dismissUpdMouse.containsMouse ?
                                      ((theme && theme.controlBorder) ? theme.controlBorder : "#355E4F") :
                                      "transparent"
                        border.width: 1

                        Text {
                            anchors.centerIn: parent
                            text: "✕"
                            font.family: theme.uiFont
                            font.pixelSize: 10
                            renderType: Text.NativeRendering
                            color: (theme && theme.text2) ? theme.text2 : "#B8D0C4"
                        }

                        MouseArea {
                            id: dismissUpdMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            ToolTip.visible: containsMouse
                            ToolTip.delay: 350
                            ToolTip.text: qsTr("Dismiss")
                            onClicked: {
                                if (backend && typeof backend.dismissUpdateBanner === "function") {
                                    backend.dismissUpdateBanner(updateBanner.latestVer);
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
                onAddAccountRequested: {
                    if (headerBar && typeof headerBar.openAddAccountDialog === "function") {
                        headerBar.openAddAccountDialog();
                    }
                }
                onResetFiltersRequested: {
                    if (filterBar && typeof filterBar.clearSearch === "function") {
                        filterBar.clearSearch();
                    }
                    if (proxyModel) {
                        proxyModel.filterText = "";
                        proxyModel.statusTab = "all";
                        proxyModel.tierFilter = "";
                    }
                }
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
            onRiskAckRequiredToast: function(title, message) {
                toastNotification.show(title, message, true);
            }
        }

        // Prominent ToS Risk Confirmation Dialog (Header Quick Auto-Rotation Guard)
        Dialog {
            id: tosRiskConfirmDialog
            objectName: "tosRiskConfirmDialog"
            property string pendingMode: ""
            readonly property bool isLight: Boolean(theme && theme.mode === "light")

            title: ""
            header: null
            footer: null
            modal: true
            focus: true
            dim: true
            closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
            parent: Overlay.overlay
            anchors.centerIn: parent
            width: Math.min(440, (Overlay.overlay ? Overlay.overlay.width : 544) - 36)
            padding: 0

            background: Rectangle {
                radius: 0
                color: tosRiskConfirmDialog.isLight ? "#FFFFFF" : "#111F1A"
                border.color: tosRiskConfirmDialog.isLight ? "#D97706" : "#C87A2B"
                border.width: 1
            }

            Overlay.modal: Rectangle {
                color: "#A0060C0A"
            }

            contentItem: ColumnLayout {
                spacing: 0

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 40
                    color: tosRiskConfirmDialog.isLight ? "#FFF6E8" : "#281B11"

                    Rectangle {
                        width: 3
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        color: tosRiskConfirmDialog.isLight ? "#B45309" : "#F0A143"
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 12
                        spacing: 8

                        Rectangle {
                            width: 16
                            height: 16
                            radius: 0
                            color: tosRiskConfirmDialog.isLight ? "#B45309" : "#D9822B"

                            Text {
                                anchors.centerIn: parent
                                text: "!"
                                font.family: theme.monoFont
                                font.pixelSize: 11
                                font.weight: Font.Bold
                                renderType: Text.NativeRendering
                                color: tosRiskConfirmDialog.isLight ? "#FFFFFF" : "#120B05"
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            text: qsTr("TERMS OF SERVICE & ACCOUNT RISK WARNING")
                            font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                            font.pixelSize: 12
                            font.weight: Font.Bold
                            renderType: Text.NativeRendering
                            color: tosRiskConfirmDialog.isLight ? "#9A4808" : "#F6C277"
                        }
                    }

                    Rectangle {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        height: 1
                        color: tosRiskConfirmDialog.isLight ? "#D97706" : "#C87A2B"
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.margins: 14
                    spacing: 10

                    Text {
                        Layout.fillWidth: true
                        text: qsTr("Enabling auto-rotation may violate the Google Antigravity Additional Terms of Service (quota circumvention or automated credential switching) and can lead to Antigravity access restriction or suspension.")
                        font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                        font.pixelSize: 11
                        renderType: Text.NativeRendering
                        wrapMode: Text.WordWrap
                        lineHeight: 1.45
                        color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                    }

                    Text {
                        Layout.fillWidth: true
                        text: qsTr("All automation features are disabled by default (manual switching only). Continuing means you fully understand these risks and accept sole responsibility.")
                        font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        renderType: Text.NativeRendering
                        wrapMode: Text.WordWrap
                        lineHeight: 1.45
                        color: tosRiskConfirmDialog.isLight ? "#9A4808" : "#F6C277"
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 46
                    color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop : (tosRiskConfirmDialog.isLight ? "#F7F6F1" : "#0D1A15")

                    Rectangle {
                        anchors.top: parent.top
                        width: parent.width
                        height: 1
                        color: (theme && theme.border) ? theme.border : "#18E6F0EA"
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 14
                        spacing: 8

                        Item { Layout.fillWidth: true }

                        Button {
                            id: tosConfirmCancelBtn
                            objectName: "tosConfirmCancelBtn"
                            text: qsTr("Cancel (Keep Off)")
                            Layout.preferredHeight: 28
                            Layout.minimumWidth: 110
                            padding: 0
                            leftPadding: 10
                            rightPadding: 10
                            flat: true
                            focus: true
                            background: Rectangle {
                                radius: 0
                                color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A2E27") : "transparent"
                                border.color: (theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA"
                                border.width: 1
                            }
                            contentItem: Text {
                                text: parent.text
                                font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                                font.pixelSize: 11
                                font.weight: Font.Medium
                                renderType: Text.NativeRendering
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                            }
                            onClicked: {
                                tosRiskConfirmDialog.pendingMode = "";
                                tosRiskConfirmDialog.close();
                            }
                        }

                        Button {
                            id: tosConfirmOkBtn
                            objectName: "tosConfirmOkBtn"
                            text: qsTr("Enable at My Own Risk")
                            Layout.preferredHeight: 28
                            Layout.minimumWidth: 132
                            padding: 0
                            leftPadding: 12
                            rightPadding: 12
                            background: Rectangle {
                                radius: 0
                                color: tosRiskConfirmDialog.isLight ? "#B45309" : "#D9822B"
                                border.color: tosRiskConfirmDialog.isLight ? "#92400E" : "#F0A143"
                                border.width: 1
                                opacity: parent.pressed ? 0.86 : (parent.hovered ? 0.94 : 1.0)
                            }
                            contentItem: Text {
                                text: parent.text
                                font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                                font.pixelSize: 11
                                font.weight: Font.Bold
                                renderType: Text.NativeRendering
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                color: tosRiskConfirmDialog.isLight ? "#FFFFFF" : "#120B05"
                            }
                            onClicked: {
                                var modeToApply = tosRiskConfirmDialog.pendingMode;
                                tosRiskConfirmDialog.pendingMode = "";
                                tosRiskConfirmDialog.close();
                                if (backend && modeToApply.length > 0) {
                                    if (typeof backend.setRotationMode === "function") {
                                        backend.setRotationMode(modeToApply, true, "qt_header");
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // Lightweight Confirmation Dialog when disabling active auto-rotation from HeaderBar
        Dialog {
            id: disableRotationConfirmDialog
            objectName: "disableRotationConfirmDialog"
            readonly property bool isLight: Boolean(theme && theme.mode === "light")

            title: ""
            header: null
            footer: null
            modal: true
            focus: true
            dim: true
            closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
            parent: Overlay.overlay
            anchors.centerIn: parent
            width: Math.min(380, (Overlay.overlay ? Overlay.overlay.width : 544) - 48)
            padding: 0

            background: Rectangle {
                radius: 0
                color: disableRotationConfirmDialog.isLight ? "#FFFFFF" : "#111F1A"
                border.color: disableRotationConfirmDialog.isLight ? "#C89D54" : "#8A6D3B"
                border.width: 1
            }

            Overlay.modal: Rectangle {
                color: "#90060C0A"
            }

            contentItem: ColumnLayout {
                spacing: 0

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 36
                    color: disableRotationConfirmDialog.isLight ? "#FAF4E8" : "#1D1B14"

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 12
                        spacing: 8

                        Text {
                            Layout.fillWidth: true
                            text: qsTr("Disable Auto-Rotation")
                            font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                            font.pixelSize: 12
                            font.weight: Font.Bold
                            renderType: Text.NativeRendering
                            color: disableRotationConfirmDialog.isLight ? "#7A5418" : "#E6C78A"
                        }
                    }

                    Rectangle {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        height: 1
                        color: disableRotationConfirmDialog.isLight ? "#C89D54" : "#8A6D3B"
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.margins: 14
                    spacing: 6

                    Text {
                        Layout.fillWidth: true
                        text: qsTr("Switch to manual mode and turn off automatic account rotation?")
                        font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                        font.pixelSize: 11
                        renderType: Text.NativeRendering
                        wrapMode: Text.WordWrap
                        lineHeight: 1.4
                        color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 42
                    color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop : (disableRotationConfirmDialog.isLight ? "#F7F6F1" : "#0D1A15")

                    Rectangle {
                        anchors.top: parent.top
                        width: parent.width
                        height: 1
                        color: (theme && theme.border) ? theme.border : "#18E6F0EA"
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 14
                        spacing: 8

                        Item { Layout.fillWidth: true }

                        Button {
                            id: disableRotCancelBtn
                            objectName: "disableRotCancelBtn"
                            text: qsTr("Cancel")
                            Layout.preferredHeight: 26
                            Layout.minimumWidth: 72
                            padding: 0
                            leftPadding: 10
                            rightPadding: 10
                            flat: true
                            focus: true
                            background: Rectangle {
                                radius: 0
                                color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A2E27") : "transparent"
                                border.color: (theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA"
                                border.width: 1
                            }
                            contentItem: Text {
                                text: parent.text
                                font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                                font.pixelSize: 11
                                font.weight: Font.Medium
                                renderType: Text.NativeRendering
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                            }
                            onClicked: disableRotationConfirmDialog.close()
                        }

                        Button {
                            id: disableRotConfirmBtn
                            objectName: "disableRotConfirmBtn"
                            text: qsTr("Turn Off")
                            Layout.preferredHeight: 26
                            Layout.minimumWidth: 84
                            padding: 0
                            leftPadding: 12
                            rightPadding: 12
                            background: Rectangle {
                                radius: 0
                                color: disableRotationConfirmDialog.isLight ? "#B45309" : "#C88A38"
                                border.color: disableRotationConfirmDialog.isLight ? "#92400E" : "#E6B45A"
                                border.width: 1
                                opacity: parent.pressed ? 0.86 : (parent.hovered ? 0.94 : 1.0)
                            }
                            contentItem: Text {
                                text: parent.text
                                font.family: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
                                font.pixelSize: 11
                                font.weight: Font.Bold
                                renderType: Text.NativeRendering
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                color: disableRotationConfirmDialog.isLight ? "#FFFFFF" : "#120B05"
                            }
                            onClicked: {
                                disableRotationConfirmDialog.close();
                                if (backend && typeof backend.setRotationMode === "function") {
                                    backend.setRotationMode("off", false, "qt_header");
                                }
                            }
                        }
                    }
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
