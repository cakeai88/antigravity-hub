import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.Material 2.15
import QtQuick.Layouts 1.15
import QtQuick.Controls.impl 2.15
import QtQuick.Window 2.15

Rectangle {
    id: headerBarRoot
    height: 40
    radius: 0
    clip: true
    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1aE6F0EA"
    border.width: 1
    color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop :
           ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#0F1D18")

    // Subtle top-edge machined hairline highlight
    Rectangle {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 1
        height: 1
        radius: 0
        color: (theme && theme.mode === "light") ? "#FFFFFF" : "#0DFFFFFF"
    }

    signal openSettings()
    signal openAddAccount()
    signal rotationModeRequested(string targetMode)
    signal rotationDisableRequested()

    // Window drag area behind buttons
    MouseArea {
        id: headerDragArea
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        onPressed: function(mouse) {
            var win = Window.window;
            if (win && typeof win.startSystemMove === "function") {
                win.startSystemMove();
            }
            mouse.accepted = true;
        }
    }

    function normalizeRotationKey(rawMode) {
        var m = String(rawMode || "").trim().toLowerCase();
        if (!m || m === "off") return "off";
        if (m === "gemini" || m === "ultra_only" || m === "pro_only" || m === "opus_55" || m === "free_only") {
            return m;
        }
        if (m === "paid_pro" || m === "paid_pro_only" || m === "all_pro" || m === "all_pro_only" || m === "pro") {
            return "pro_only";
        }
        if (m === "opus_55_only" || m === "claude" || m === "claude_only") {
            return "opus_55";
        }
        if (m === "ultra" || m === "20x_ultra") {
            return "ultra_only";
        }
        if (m === "free") {
            return "free_only";
        }
        return "off";
    }

    // Modal guard & dismissal for Main.qml
    readonly property bool isModalOpen: addAccountDialog.visible || (rotationCombo.popup && rotationCombo.popup.visible)
    function closeModals() {
        if (addAccountDialog.visible) addAccountDialog.close();
        if (rotationCombo.popup && rotationCombo.popup.visible) rotationCombo.popup.close();
    }
    function openAddAccountDialog() {
        headerBarRoot.openAddAccount();
        addAccountDialog.open();
    }

    AddAccountDialog {
        id: addAccountDialog
        objectName: "addAccountDialog"
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 8
        anchors.rightMargin: 8
        spacing: 4

        // =====================================================================
        // LEFT GROUP: Logo + Title (Version moved to Settings; clean 560px bar)
        // =====================================================================

        // 1. Omarchy Monochrome Silhouette Logo
        IconImage {
            id: logoIcon
            source: "qrc:/assets/logo.svg"
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            width: 15
            height: 15
            sourceSize: Qt.size(15, 15)
            Layout.alignment: Qt.AlignVCenter

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Antigravity Hub")
                onClicked: {
                    if (backend && !backend.isRefreshing) backend.refreshQuota(true);
                }
            }
        }

        // 2. Application Title
        Text {
            id: titleLabel
            objectName: "titleLabel"
            text: qsTr("Antigravity Hub")
            font.family: theme.uiFont
            font.weight: Font.DemiBold
            font.pixelSize: 12
            renderType: Text.NativeRendering
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            Layout.alignment: Qt.AlignVCenter
        }

        // Generous Elastic Spacer pushing action controls to the right
        Item {
            Layout.fillWidth: true
            Layout.minimumWidth: 8
        }

        // =====================================================================
        // RIGHT GROUP: Compact Fixed-Width Non-Jittering Action Controls
        // =====================================================================

        // 1. Add Account Capsule (52px)
        Rectangle {
            id: addAccountCapsule
            objectName: "addAccountCapsule"
            height: 26
            Layout.preferredWidth: 52
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            color: (theme && theme.mode === "light") ?
                   (addAccountMouse.containsMouse ? "#DCE8E2" : "#E9F1ED") :
                   (addAccountMouse.containsMouse ? "#1F3F33" : "#173027")
            border.color: addAccountCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                          ((theme && theme.mode === "light") ? "#4D7C6B" : "#4E8B74")
            border.width: 1

            Keys.onReturnPressed: headerBarRoot.openAddAccountDialog()
            Keys.onSpacePressed: headerBarRoot.openAddAccountDialog()

            Text {
                id: addAccountLabel
                objectName: "addAccountLabel"
                anchors.centerIn: parent
                width: parent.width - 6
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                text: "+ " + qsTr("Add")
                font.family: theme.uiFont
                font.pixelSize: 11
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.mode === "light") ? "#164436" : "#A7DFC5"
            }

            MouseArea {
                id: addAccountMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Import accounts or sync from keychain")
                onClicked: headerBarRoot.openAddAccountDialog()
            }
        }

        // 2. Manual Refresh Icon Capsule (26px idle, expands to 54px with live done/total)
        Rectangle {
            id: refreshCapsule
            objectName: "refreshCapsule"
            readonly property bool isRefreshing: Boolean(backend && backend.isRefreshing)
            readonly property bool showProgressText: isRefreshing && Boolean(backend && backend.refreshTotal > 0)
            height: 26
            Layout.preferredWidth: showProgressText ? 54 : 26
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            function formatLastSyncShort() {
                var ts = (backend && backend.lastPoolSyncTs) ? Number(backend.lastPoolSyncTs) : 0;
                if (!ts || ts <= 0) return qsTr("Never");
                var diff = Math.max(0, Math.floor(Date.now() / 1000) - ts);
                if (diff < 60) return qsTr("Just now");
                if (diff < 3600) return qsTr("%1m ago").arg(Math.floor(diff / 60));
                if (diff < 86400) return qsTr("%1h ago").arg(Math.floor(diff / 3600));
                return qsTr("%1d ago").arg(Math.floor(diff / 86400));
            }

            function formatLastSync() {
                var ts = (backend && backend.lastPoolSyncTs) ? Number(backend.lastPoolSyncTs) : 0;
                if (!ts || ts <= 0) return qsTr("Never synced");
                var diff = Math.max(0, Math.floor(Date.now() / 1000) - ts);
                if (diff < 60) return qsTr("Synced just now");
                if (diff < 3600) return qsTr("Synced %1m ago").arg(Math.floor(diff / 60));
                return qsTr("Synced %1h ago").arg(Math.floor(diff / 3600));
            }

            color: refreshMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#162922") :
                   ((theme && theme.surface2) ? theme.surface2 : "#0F1D18")
            border.color: refreshCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                          (refreshMouse.containsMouse ?
                              ((theme && theme.accent) ? theme.accent : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                              ((theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA"))
            border.width: 1
            opacity: refreshCapsule.isRefreshing ? 0.85 : 1.0

            Keys.onReturnPressed: {
                if (backend && !backend.isRefreshing) {
                    backend.refreshQuota(true);
                }
            }
            Keys.onSpacePressed: {
                if (backend && !backend.isRefreshing) {
                    backend.refreshQuota(true);
                }
            }

            RowLayout {
                anchors.centerIn: parent
                spacing: refreshCapsule.showProgressText ? 3 : 0

                AppIcon {
                    id: refreshIcon
                    name: "refresh"
                    size: refreshCapsule.showProgressText ? 11 : 13
                    tint: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                    RotationAnimation on rotation {
                        running: refreshCapsule.isRefreshing
                        from: 0; to: 360; duration: 900
                        loops: Animation.Infinite
                        onRunningChanged: {
                            if (!running) refreshIcon.rotation = 0;
                        }
                    }
                }

                Text {
                    id: refreshLabel
                    visible: refreshCapsule.showProgressText
                    text: refreshCapsule.showProgressText ? (backend.refreshDone + "/" + backend.refreshTotal) : ""
                    font.family: theme.monoFont
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                }
            }

            MouseArea {
                id: refreshMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: (refreshCapsule.isRefreshing && backend && backend.refreshTotal > 0) ?
                              (qsTr("Refreshing") + "\t" + backend.refreshDone + "/" + backend.refreshTotal) :
                              (qsTr("Refresh All") + "\t[R]\n" + qsTr("Synced") + "\t" + refreshCapsule.formatLastSyncShort())
                onClicked: {
                    if (backend && !backend.isRefreshing) {
                        backend.refreshQuota(true);
                    }
                }
            }
        }

        // 3. Privacy Mask Icon Capsule (26px, eye / eye-off vector icon)
        Rectangle {
            id: maskCapsule
            objectName: "maskCapsule"
            height: 26
            Layout.preferredWidth: 26
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            color: (backend && backend.masked) ?
                   ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                   (maskMouse.containsMouse ?
                       ((theme && theme.surface3) ? theme.surface3 : "#162922") :
                       ((theme && theme.surface2) ? theme.surface2 : "#0F1D18"))
            border.color: maskCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                          ((backend && backend.masked) ?
                              ((theme && theme.accent) ? theme.accent : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                              (maskMouse.containsMouse ?
                                  ((theme && theme.accent) ? theme.accent : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                                  ((theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA")))
            border.width: 1

            function toggleMaskAndPersist() {
                if (!backend) return;
                var nextMask = !backend.masked;
                backend.setMasked(nextMask);
                if (typeof backend.persistPreferencePatch === "function") {
                    backend.persistPreferencePatch({ "account_mask": nextMask });
                }
            }

            Keys.onReturnPressed: maskCapsule.toggleMaskAndPersist()
            Keys.onSpacePressed: maskCapsule.toggleMaskAndPersist()

            AppIcon {
                id: maskIcon
                anchors.centerIn: parent
                name: (backend && backend.masked) ? "eye-off" : "eye"
                size: 13
                tint: (backend && backend.masked) ?
                      ((theme && theme.accentText) ? theme.accentText : ((theme && theme.mode === "light") ? "#164436" : "#A7DFC5")) :
                      ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE")
            }

            MouseArea {
                id: maskMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: (backend && backend.masked) ?
                              (qsTr("Unmask") + "\t[M]") :
                              (qsTr("Mask emails") + "\t[M]")
                onClicked: maskCapsule.toggleMaskAndPersist()
            }
        }

        // 4. Theme Cycle Capsule (26px)
        Rectangle {
            id: themeCapsule
            objectName: "themeCapsule"
            height: 26
            Layout.preferredWidth: 26
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            readonly property string currentThemeMode: {
                var m = (backend && backend.themeMode) ? backend.themeMode : "system";
                return (m === "dark" || m === "light") ? m : "system";
            }
            function cycleTheme() {
                if (!backend) return;
                var sysEffective = (theme && theme.detectedMode === "light") ? "light" : "dark";
                var curEffective = (theme && theme.mode === "light") ? "light" : "dark";
                var next;
                if (currentThemeMode === "system") {
                    // Following OS -> immediately flip to the opposite visual mode
                    next = (curEffective === "dark") ? "light" : "dark";
                } else if (curEffective === "dark") {
                    // Explicit dark -> immediately flip to light (using "system" if OS is light)
                    next = (sysEffective === "light") ? "system" : "light";
                } else {
                    // Explicit light -> immediately flip to dark (using "system" if OS is dark)
                    next = (sysEffective === "dark") ? "system" : "dark";
                }
                backend.setThemeMode(next);
                if (typeof backend.persistPreferencePatch === "function") {
                    backend.persistPreferencePatch({ "theme_mode": next });
                }
            }

            color: themeMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#162922") :
                   ((theme && theme.surface2) ? theme.surface2 : "#0F1D18")
            border.color: themeCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                          (themeMouse.containsMouse ?
                              ((theme && theme.accent) ? theme.accent : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                              ((theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA"))
            border.width: 1

            Keys.onReturnPressed: themeCapsule.cycleTheme()
            Keys.onSpacePressed: themeCapsule.cycleTheme()

            Text {
                anchors.centerIn: parent
                text: themeCapsule.currentThemeMode === "light" ? "☀" :
                      (themeCapsule.currentThemeMode === "dark" ? "☾" : "◐")
                font.pixelSize: 12
                renderType: Text.NativeRendering
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            }

            MouseArea {
                id: themeMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Theme") + "\t" +
                              (themeCapsule.currentThemeMode === "light" ? qsTr("Light") :
                               (themeCapsule.currentThemeMode === "dark" ? qsTr("Dark") : qsTr("Follow System")))
                onClicked: themeCapsule.cycleTheme()
            }
        }

        // 5. Settings Icon Capsule (26px, universal gear vector icon)
        Rectangle {
            id: settingsCapsule
            objectName: "settingsCapsule"
            height: 26
            Layout.preferredWidth: 26
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            color: settMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#162922") :
                   ((theme && theme.surface2) ? theme.surface2 : "#0F1D18")
            border.color: settingsCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                          (settMouse.containsMouse ?
                              ((theme && theme.accent) ? theme.accent : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1")) :
                              ((theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA"))
            border.width: 1

            Keys.onReturnPressed: headerBarRoot.openSettings()
            Keys.onSpacePressed: headerBarRoot.openSettings()

            AppIcon {
                id: settingsIcon
                anchors.centerIn: parent
                name: "gear"
                size: 13
                tint: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            }

            MouseArea {
                id: settMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Console settings") + "\t[S]"
                onClicked: headerBarRoot.openSettings()
            }
        }

        // 6. Simplified 6-Mode Rotation Dropdown Selector (88px, zero truncation in EN & ZH)
        ComboBox {
            id: rotationCombo
            objectName: "rotationCombo"
            Layout.preferredHeight: 26
            Layout.preferredWidth: 88
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true
            textRole: "label"
            valueRole: "key"

            property string currentMode: headerBarRoot.normalizeRotationKey(backend ? backend.rotationMode : "off")

            model: [
                { key: "gemini", label: qsTr("All · Gemini"), accentCol: (theme && theme.accent) ? theme.accent : "#72B499" },
                { key: "ultra_only", label: qsTr("Ultra Only"), accentCol: (theme && theme.mode === "light") ? "#714B0C" : "#EED284" },
                { key: "pro_only", label: qsTr("PRO Only"), accentCol: (theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1" },
                { key: "opus_55", label: qsTr("Claude Only"), accentCol: (theme && theme.mode === "light") ? "#8C3B2B" : "#E0A38D" },
                { key: "free_only", label: qsTr("FREE Only"), accentCol: (theme && theme.mode === "light") ? "#565B54" : "#AEB5AA" },
                { key: "off", label: qsTr("Rotation Off"), accentCol: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#8E9F96" }
            ]

            currentIndex: {
                for (var i = 0; i < model.length; ++i) {
                    if (model[i].key === currentMode) return i;
                }
                return 5;
            }

            onActivated: function(idx) {
                if (backend && idx >= 0 && idx < model.length) {
                    var targetKey = model[idx].key;
                    if (targetKey === currentMode) {
                        return;
                    }
                    if (currentMode === "off" && targetKey !== "off") {
                        currentIndex = 5;
                        headerBarRoot.rotationModeRequested(targetKey);
                        return;
                    }
                    if (currentMode !== "off" && targetKey === "off") {
                        for (var j = 0; j < model.length; ++j) {
                            if (model[j].key === currentMode) {
                                currentIndex = j;
                                break;
                            }
                        }
                        headerBarRoot.rotationDisableRequested();
                        return;
                    }
                    if (typeof backend.setRotationMode === "function") {
                        backend.setRotationMode(targetKey, false, "qt_header");
                    } else {
                        backend.toggleRotation();
                    }
                }
            }

            ToolTip.visible: hovered && !(popup && popup.visible)
            ToolTip.text: qsTr("Select auto-rotation mode")

            indicator: Text {
                x: rotationCombo.width - width - 6
                y: rotationCombo.topPadding + (rotationCombo.availableHeight - height) / 2
                text: "▼"
                font.pixelSize: 8
                renderType: Text.NativeRendering
                color: {
                    if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#714B0C" : "#EED284";
                    if (rotationCombo.currentMode === "pro_only") return (theme && theme.mode === "light") ? "#1B4D3E" : "#95C4AF";
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#8C3B2B" : "#E0A38D";
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#525750" : "#B5BCB1";
                    if (rotationCombo.currentMode === "gemini") return (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#E6F0EA");
                    return (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#8E9F96";
                }
            }

            background: Rectangle {
                radius: 0
                border.width: 1
                color: {
                    if (rotationCombo.currentMode === "ultra_only") {
                        return rotationCombo.hovered ?
                               ((theme && theme.mode === "light") ? "#EFE0AC" : Qt.alpha("#C29534", 0.30)) :
                               ((theme && theme.mode === "light") ? "#F7ECC6" : Qt.alpha("#C29534", 0.20));
                    }
                    if (rotationCombo.currentMode === "pro_only") {
                        return rotationCombo.hovered ?
                               ((theme && theme.mode === "light") ? "#DCE8E2" : Qt.alpha("#4E947A", 0.24)) :
                               ((theme && theme.mode === "light") ? "#E8F0EC" : Qt.alpha("#4E947A", 0.16));
                    }
                    if (rotationCombo.currentMode === "opus_55") {
                        return rotationCombo.hovered ?
                               ((theme && theme.mode === "light") ? "#EEDDD6" : Qt.alpha("#C97B63", 0.24)) :
                               ((theme && theme.mode === "light") ? "#F7EBE6" : Qt.alpha("#C97B63", 0.16));
                    }
                    if (rotationCombo.currentMode === "free_only") {
                        return rotationCombo.hovered ?
                               ((theme && theme.mode === "light") ? "#E4E4DE" : Qt.alpha("#AEB5AA", 0.22)) :
                               ((theme && theme.mode === "light") ? "#EEEEEA" : Qt.alpha("#AEB5AA", 0.14));
                    }
                    return rotationCombo.hovered ?
                           ((theme && theme.surface3) ? theme.surface3 : "#162922") :
                           ((theme && theme.surface2) ? theme.surface2 : "#0F1D18");
                }
                border.color: {
                    if (rotationCombo.activeFocus) return (theme && theme.focusRing) ? theme.focusRing : "#72B499";
                    if (rotationCombo.currentMode === "gemini") return (theme && theme.accent) ? theme.accent : "#72B499";
                    if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#C29534" : "#9E7826";
                    if (rotationCombo.currentMode === "pro_only") return (theme && theme.mode === "light") ? "#7FA393" : "#396654";
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#BA7D6A" : "#8F5644";
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#A6ABA3" : "#6B7268";
                    return (theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA";
                }
            }

            contentItem: RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 7
                anchors.rightMargin: 16
                spacing: 5

                Rectangle {
                    width: 5
                    height: 5
                    radius: 0
                    Layout.alignment: Qt.AlignVCenter
                    color: {
                        if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#B8841E" : "#EED284";
                        if (rotationCombo.currentMode === "pro_only") return (theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1";
                        if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#9A4230" : "#E0A38D";
                        if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#565B54" : "#AEB5AA";
                        if (rotationCombo.currentMode === "gemini") return (theme && theme.accent) ? theme.accent : "#72B499";
                        return (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#8E9F96";
                    }
                }

                Text {
                    Layout.fillWidth: true
                    text: rotationCombo.displayText
                    font.family: theme.uiFont
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: {
                        if (rotationCombo.currentMode === "gemini") {
                            return (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#ECF2EE");
                        }
                        if (rotationCombo.currentMode === "ultra_only") {
                            return (theme && theme.mode === "light") ? "#714B0C" : "#EED284";
                        }
                        if (rotationCombo.currentMode === "pro_only") {
                            return (theme && theme.mode === "light") ? "#1B4D3E" : "#95C4AF";
                        }
                        if (rotationCombo.currentMode === "opus_55") {
                            return (theme && theme.mode === "light") ? "#8C3B2B" : "#E0A38D";
                        }
                        if (rotationCombo.currentMode === "free_only") {
                            return (theme && theme.mode === "light") ? "#525750" : "#B5BCB1";
                        }
                        return (theme && theme.text1) ? theme.text1 : "#ECF2EE";
                    }
                }
            }

            delegate: ItemDelegate {
                width: rotationCombo.popup.width - 6
                height: 28
                padding: 0
                leftPadding: 8
                rightPadding: 8
                highlighted: rotationCombo.highlightedIndex === index
                contentItem: RowLayout {
                    spacing: 6
                    Rectangle {
                        width: 5
                        height: 5
                        radius: 0
                        Layout.alignment: Qt.AlignVCenter
                        color: modelData.accentCol
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                        text: modelData.label
                        font.family: theme.uiFont
                        font.pixelSize: 11
                        font.weight: rotationCombo.currentIndex === index ? Font.DemiBold : Font.Normal
                        renderType: Text.NativeRendering
                        verticalAlignment: Text.AlignVCenter
                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                    }
                    Text {
                        visible: rotationCombo.currentIndex === index
                        Layout.alignment: Qt.AlignVCenter
                        text: "✓"
                        font.family: theme.monoFont
                        font.pixelSize: 10
                        font.weight: Font.Bold
                        renderType: Text.NativeRendering
                        color: modelData.accentCol
                    }
                }
                background: Rectangle {
                    color: highlighted ?
                           ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                           (rotationCombo.currentIndex === index ?
                               ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#142620") :
                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"))
                    radius: 0
                }
            }

            popup: Popup {
                x: Math.round(rotationCombo.width - width)
                y: rotationCombo.height + 2
                width: Math.max(rotationCombo.width, 124)
                implicitHeight: Math.min(220, contentItem.contentHeight + 6)
                padding: 3
                contentItem: ListView {
                    clip: true
                    implicitHeight: contentHeight
                    model: rotationCombo.delegateModel
                    currentIndex: rotationCombo.highlightedIndex
                    highlightMoveDuration: 0
                    boundsBehavior: Flickable.StopAtBounds
                }
                background: Rectangle {
                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                    border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                    border.width: 1
                    radius: 0
                }
            }
        }
    }

    // 2px bottom-edge ink-pine progress bar during active refresh
    Rectangle {
        id: headerRefreshProgress
        visible: Boolean(backend && backend.isRefreshing)
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        height: 2
        radius: 0
        width: (backend && backend.refreshTotal > 0) ?
               Math.max(12, Math.round(parent.width * Math.min(1.0, backend.refreshDone / backend.refreshTotal))) :
               Math.round(parent.width * 0.25)
        color: (theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1"

        Behavior on width {
            NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
        }
    }
}
