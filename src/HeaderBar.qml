import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.Material 2.15
import QtQuick.Layouts 1.15
import QtQuick.Controls.impl 2.15
import QtQuick.Window 2.15

Rectangle {
    id: headerBarRoot
    height: 42
    radius: 0
    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1aECF2EE"
    border.width: 1
    color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop :
           ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#13221D")

    signal openSettings()
    signal openAddAccount()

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

    readonly property string currentActiveEmail: (accountModel && accountModel.activeEmail && accountModel.activeEmail.length > 0) ?
                                                 accountModel.activeEmail :
                                                 (backend ? backend.activeEmail : "")

    function formatActiveDisplay(email) {
        if (!email || email.length === 0) return "";
        if (backend && backend.masked) {
            var atIdx = email.indexOf("@");
            var prefix = atIdx > 0 ? email.slice(0, atIdx) : email;
            if (prefix.length <= 2) return prefix.charAt(0) + "***";
            return prefix.charAt(0) + "***" + prefix.slice(-2);
        }
        var atPos = email.indexOf("@");
        return atPos > 0 ? email.slice(0, atPos) : email;
    }

    function normalizeRotationKey(rawMode) {
        if (!rawMode) return "gemini";
        if (rawMode === "paid_pro" || rawMode === "paid_pro_only" || rawMode === "all_pro" || rawMode === "all_pro_only" || rawMode === "pro") {
            return "pro_only";
        }
        if (rawMode === "opus_55_only" || rawMode === "claude" || rawMode === "claude_only") {
            return "opus_55";
        }
        return rawMode;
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
        spacing: 6

        // =====================================================================
        // LEFT GROUP: Logo + Title + Sync Pulse Version Badge + Active Pill
        // =====================================================================

        // 1. Omarchy Monochrome Silhouette Logo
        IconImage {
            id: logoIcon
            source: "qrc:/assets/logo.svg"
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            width: 16
            height: 16
            sourceSize: Qt.size(16, 16)
            Layout.alignment: Qt.AlignVCenter

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Antigravity Hub")
                onClicked: {
                    if (backend) backend.refreshQuota(false);
                }
            }
        }

        // 2. Application Title
        Text {
            id: titleLabel
            text: qsTr("Antigravity Hub")
            font.family: theme.uiFont
            font.weight: Font.DemiBold
            font.pixelSize: 13
            renderType: Text.NativeRendering
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            Layout.alignment: Qt.AlignVCenter
        }

        // 3. Semantic Version Tag with Live Sync Pulse Dot
        Rectangle {
            id: versionBadge
            objectName: "versionBadge"
            height: 22
            implicitWidth: verRow.implicitWidth + 10
            radius: 0
            color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : ((theme && theme.surface2) ? theme.surface2 : "#162620")
            border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1aECF2EE"
            border.width: 1
            Layout.alignment: Qt.AlignVCenter

            RowLayout {
                id: verRow
                anchors.centerIn: parent
                spacing: 5

                Rectangle {
                    id: syncDot
                    width: 6
                    height: 6
                    radius: 0
                    Layout.alignment: Qt.AlignVCenter
                    color: (backend && !backend.isDaemonActive) ?
                           ((theme && theme.danger) ? theme.danger : "#F87171") :
                           ((theme && theme.good) ? theme.good : "#34D399")

                    SequentialAnimation on opacity {
                        running: Boolean(backend && backend.busy)
                        loops: Animation.Infinite
                        NumberAnimation { from: 1.0; to: 0.25; duration: 600; easing.type: Easing.InOutSine }
                        NumberAnimation { from: 0.25; to: 1.0; duration: 600; easing.type: Easing.InOutSine }
                        onRunningChanged: {
                            if (!running) syncDot.opacity = 1.0;
                        }
                    }
                }

                Text {
                    id: verText
                    text: qsTr("v%1").arg(Qt.application.version || "5.0.0")
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    renderType: Text.NativeRendering
                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                }
            }
        }

        // 4. Compact Active Account Pill
        Rectangle {
            id: activeAccountPill
            objectName: "activeAccountPill"
            visible: headerBarRoot.currentActiveEmail.length > 0
            height: 22
            Layout.minimumWidth: 96
            Layout.maximumWidth: 230
            Layout.preferredWidth: activePillRow.implicitWidth + 12
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            color: (theme && theme.activeRowBg && theme.activeRowBg.charAt(0) === '#') ? theme.activeRowBg :
                   Qt.alpha((theme && theme.good) ? theme.good : "#34D399", 0.14)
            border.color: (theme && theme.good) ? theme.good : "#34D399"
            border.width: 1

            RowLayout {
                id: activePillRow
                anchors.fill: parent
                anchors.leftMargin: 6
                anchors.rightMargin: 6
                spacing: 5

                Rectangle {
                    width: 5
                    height: 5
                    radius: 0
                    color: (theme && theme.good) ? theme.good : "#34D399"
                    Layout.alignment: Qt.AlignVCenter
                }

                Text {
                    text: qsTr("ACTIVE")
                    font.family: theme.monoFont
                    font.pixelSize: 9
                    font.weight: Font.Bold
                    renderType: Text.NativeRendering
                    color: (theme && theme.goodText) ? theme.goodText : "#6EE7B7"
                    Layout.alignment: Qt.AlignVCenter
                }

                Text {
                    Layout.fillWidth: true
                    text: headerBarRoot.formatActiveDisplay(headerBarRoot.currentActiveEmail)
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    elide: Text.ElideRight
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
                    Layout.alignment: Qt.AlignVCenter
                }
            }
        }

        // Elastic Spacer pushing action controls to the right
        Item {
            Layout.fillWidth: true
            Layout.minimumWidth: 8
        }

        // =====================================================================
        // RIGHT GROUP: Fixed-Width Non-Jittering Action Controls
        // =====================================================================

        // 0. Manual Protection Lock Pill (visible only when active)
        Rectangle {
            id: manualLockPill
            visible: Boolean(backend && backend.isManualLocked)
            height: 28
            implicitWidth: lockPillText.implicitWidth + 10
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true
            color: Qt.alpha((theme && theme.mode === "light") ? "#D97706" : "#F59E0B", 0.16)
            border.color: manualLockPill.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                          ((theme && theme.mode === "light") ? "#D97706" : "#F59E0B")
            border.width: 1

            Keys.onReturnPressed: if (backend) backend.unlockManualOverride()
            Keys.onSpacePressed: if (backend) backend.unlockManualOverride()

            Text {
                id: lockPillText
                anchors.centerIn: parent
                text: {
                    var mins = (backend && backend.manualLockRemaining > 0) ? Math.ceil(backend.manualLockRemaining / 60) : 1;
                    return qsTr("🔒 %1m").arg(mins);
                }
                font.family: theme.monoFont
                font.pixelSize: 10
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.mode === "light") ? "#B45309" : "#FBBF24"
            }

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Unlock Protection")
                onClicked: {
                    if (backend) backend.unlockManualOverride();
                }
            }
        }

        // 1. Add Account Capsule (+ Add)
        Rectangle {
            id: addAccountCapsule
            objectName: "addAccountCapsule"
            height: 28
            implicitWidth: Math.max(54, addAccountLabel.implicitWidth + 14)
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            color: addAccountMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                   Qt.alpha((theme && theme.accent) ? theme.accent : "#34D399", 0.16)
            border.color: addAccountCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                          ((theme && theme.accent) ? theme.accent : "#34D399")
            border.width: 1

            Keys.onReturnPressed: headerBarRoot.openAddAccountDialog()
            Keys.onSpacePressed: headerBarRoot.openAddAccountDialog()

            Text {
                id: addAccountLabel
                objectName: "addAccountLabel"
                anchors.centerIn: parent
                text: "+ " + qsTr("Add")
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#ECF2EE")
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

        // 2. Manual Refresh Capsule (fixed width, spinning icon, zero horizontal jitter)
        Rectangle {
            id: refreshCapsule
            property bool pendingRefresh: false
            readonly property bool isRefreshing: pendingRefresh && backend && backend.busy
            height: 28
            Layout.preferredWidth: Math.max(62, refreshLabel.implicitWidth + 28)
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            Connections {
                target: backend
                function onBusyChanged() {
                    if (backend && !backend.busy) {
                        refreshCapsule.pendingRefresh = false;
                    }
                }
            }

            color: refreshMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                   ((theme && theme.surface2) ? theme.surface2 : "#162620")
            border.color: refreshCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                          (refreshMouse.containsMouse ?
                              ((theme && theme.accent) ? theme.accent : "#34D399") :
                              ((theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"))
            border.width: 1
            opacity: (backend && backend.busy) ? 0.78 : 1.0

            Keys.onReturnPressed: {
                if (backend && !backend.busy) {
                    refreshCapsule.pendingRefresh = true;
                    backend.refreshQuota(true);
                }
            }
            Keys.onSpacePressed: {
                if (backend && !backend.busy) {
                    refreshCapsule.pendingRefresh = true;
                    backend.refreshQuota(true);
                }
            }

            RowLayout {
                anchors.centerIn: parent
                spacing: 4

                AppIcon {
                    id: refreshIcon
                    name: "refresh"
                    size: 12
                    tint: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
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
                    text: qsTr("Refresh")
                    font.family: theme.uiFont
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
                }
            }

            MouseArea {
                id: refreshMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Refresh quotas (R)")
                onClicked: {
                    if (backend && !backend.busy) {
                        refreshCapsule.pendingRefresh = true;
                        backend.refreshQuota(true);
                    }
                }
            }
        }

        // 3. Mask Capsule (fixed width so Mask/Unmask never shifts layout)
        Rectangle {
            id: maskCapsule
            height: 28
            Layout.preferredWidth: 58
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            color: (backend && backend.masked) ?
                   ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                   (maskMouse.containsMouse ?
                       ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                       ((theme && theme.surface2) ? theme.surface2 : "#162620"))
            border.color: maskCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                          ((backend && backend.masked) ?
                              ((theme && theme.accent) ? theme.accent : "#34D399") :
                              ((theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"))
            border.width: 1

            Keys.onReturnPressed: if (backend) backend.masked = !backend.masked
            Keys.onSpacePressed: if (backend) backend.masked = !backend.masked

            Text {
                id: maskText
                anchors.centerIn: parent
                text: (backend && backend.masked) ? qsTr("Unmask") : qsTr("Mask")
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            }

            MouseArea {
                id: maskMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Toggle masking (M)")
                onClicked: {
                    if (backend) backend.masked = !backend.masked;
                }
            }
        }

        // 4. Theme Cycle Capsule (auto -> dark -> light)
        Rectangle {
            id: themeCapsule
            objectName: "themeCapsule"
            height: 28
            width: 28
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            readonly property string currentThemeMode: (backend && backend.themeMode) ? backend.themeMode : "auto"
            function cycleTheme() {
                if (!backend) return;
                var next = "dark";
                if (currentThemeMode === "auto") next = "dark";
                else if (currentThemeMode === "dark") next = "light";
                else next = "auto";
                backend.setThemeMode(next);
            }

            color: themeMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                   ((theme && theme.surface2) ? theme.surface2 : "#162620")
            border.color: themeCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                          (themeMouse.containsMouse ?
                              ((theme && theme.accent) ? theme.accent : "#34D399") :
                              ((theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"))
            border.width: 1

            Keys.onReturnPressed: themeCapsule.cycleTheme()
            Keys.onSpacePressed: themeCapsule.cycleTheme()

            Text {
                anchors.centerIn: parent
                text: themeCapsule.currentThemeMode === "light" ? "☀" :
                      (themeCapsule.currentThemeMode === "dark" ? "☾" : "◐")
                font.pixelSize: 13
                renderType: Text.NativeRendering
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            }

            MouseArea {
                id: themeMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Theme: %1").arg(themeCapsule.currentThemeMode)
                onClicked: themeCapsule.cycleTheme()
            }
        }

        // 5. Settings Capsule
        Rectangle {
            id: settingsCapsule
            height: 28
            Layout.preferredWidth: Math.max(48, settText.implicitWidth + 14)
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true

            color: settMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                   ((theme && theme.surface2) ? theme.surface2 : "#162620")
            border.color: settingsCapsule.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                          (settMouse.containsMouse ?
                              ((theme && theme.accent) ? theme.accent : "#34D399") :
                              ((theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"))
            border.width: 1

            Keys.onReturnPressed: headerBarRoot.openSettings()
            Keys.onSpacePressed: headerBarRoot.openSettings()

            Text {
                id: settText
                anchors.centerIn: parent
                text: qsTr("Settings")
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
            }

            MouseArea {
                id: settMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Console settings (S)")
                onClicked: headerBarRoot.openSettings()
            }
        }

        // 6. Simplified 6-Mode Rotation Dropdown Selector
        ComboBox {
            id: rotationCombo
            objectName: "rotationCombo"
            Layout.preferredHeight: 28
            Layout.preferredWidth: 118
            Layout.alignment: Qt.AlignVCenter
            activeFocusOnTab: true
            textRole: "label"
            valueRole: "key"

            property string currentMode: headerBarRoot.normalizeRotationKey(backend ? backend.rotationMode : "gemini")

            model: [
                { key: "gemini", label: qsTr("All · Gemini"), accentCol: (theme && theme.accent) ? theme.accent : "#34D399" },
                { key: "ultra_only", label: qsTr("Ultra Only"), accentCol: (theme && theme.mode === "light") ? "#B45309" : "#FDE047" },
                { key: "pro_only", label: qsTr("PRO Only"), accentCol: (theme && theme.mode === "light") ? "#D97706" : "#F59E0B" },
                { key: "opus_55", label: qsTr("Claude Only"), accentCol: (theme && theme.mode === "light") ? "#E11D48" : "#FB7185" },
                { key: "free_only", label: qsTr("FREE Only"), accentCol: (theme && theme.mode === "light") ? "#0284C7" : "#38BDF8" },
                { key: "off", label: qsTr("Rotation Off"), accentCol: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF" }
            ]

            currentIndex: {
                for (var i = 0; i < model.length; ++i) {
                    if (model[i].key === currentMode) return i;
                }
                return 0;
            }

            onActivated: function(idx) {
                if (backend && idx >= 0 && idx < model.length) {
                    if (typeof backend.setRotationMode === "function") {
                        backend.setRotationMode(model[idx].key);
                    } else {
                        backend.toggleRotation();
                    }
                }
            }

            ToolTip.visible: hovered && !(popup && popup.visible)
            ToolTip.text: qsTr("Select auto-rotation mode")

            indicator: Text {
                x: rotationCombo.width - width - 8
                y: rotationCombo.topPadding + (rotationCombo.availableHeight - height) / 2
                text: "▼"
                font.pixelSize: 8
                color: {
                    if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#78350F" : "#FDE047";
                    if (rotationCombo.currentMode === "pro_only") return (theme && theme.mode === "light") ? "#B45309" : "#FBBF24";
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#BE123C" : "#FDA4AF";
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#0369A1" : "#7DD3FC";
                    if (rotationCombo.currentMode === "gemini") return (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#ECF2EE");
                    return (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF";
                }
            }

            background: Rectangle {
                radius: 0
                border.width: 1
                color: {
                    if (rotationCombo.hovered) return (theme && theme.surface3) ? theme.surface3 : "#1C2E27";
                    if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#FEF08A" : Qt.alpha("#FACC15", 0.22);
                    if (rotationCombo.currentMode === "pro_only") return (theme && theme.mode === "light") ? "#FEF3C7" : Qt.alpha("#F59E0B", 0.15);
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#FFE4E6" : Qt.alpha("#FB7185", 0.16);
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#E0F2FE" : Qt.alpha("#38BDF8", 0.16);
                    return (theme && theme.surface2) ? theme.surface2 : "#162620";
                }
                border.color: {
                    if (rotationCombo.activeFocus) return (theme && theme.focusRing) ? theme.focusRing : "#34D399";
                    if (rotationCombo.currentMode === "gemini") return (theme && theme.accent) ? theme.accent : "#34D399";
                    if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#B45309" : "#FDE047";
                    if (rotationCombo.currentMode === "pro_only") return (theme && theme.mode === "light") ? "#D97706" : "#F59E0B";
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#E11D48" : "#FB7185";
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#0284C7" : "#38BDF8";
                    return (theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE";
                }
            }

            contentItem: Text {
                leftPadding: 8
                rightPadding: 20
                text: rotationCombo.displayText
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                color: {
                    if (rotationCombo.currentMode === "gemini") {
                        return (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#ECF2EE");
                    }
                    if (rotationCombo.currentMode === "ultra_only") {
                        return (theme && theme.mode === "light") ? "#78350F" : "#FDE047";
                    }
                    if (rotationCombo.currentMode === "pro_only") {
                        return (theme && theme.mode === "light") ? "#B45309" : "#FBBF24";
                    }
                    if (rotationCombo.currentMode === "opus_55") {
                        return (theme && theme.mode === "light") ? "#BE123C" : "#FDA4AF";
                    }
                    if (rotationCombo.currentMode === "free_only") {
                        return (theme && theme.mode === "light") ? "#0369A1" : "#7DD3FC";
                    }
                    return (theme && theme.text1) ? theme.text1 : "#ECF2EE";
                }
            }

            delegate: ItemDelegate {
                width: rotationCombo.popup.width - 4
                height: 28
                highlighted: rotationCombo.highlightedIndex === index
                contentItem: RowLayout {
                    spacing: 6
                    Rectangle {
                        width: 5
                        height: 5
                        radius: 0
                        color: modelData.accentCol
                    }
                    Text {
                        Layout.fillWidth: true
                        text: modelData.label
                        font.family: theme.uiFont
                        font.pixelSize: 11
                        font.bold: rotationCombo.currentIndex === index
                        renderType: Text.NativeRendering
                        verticalAlignment: Text.AlignVCenter
                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
                    }
                }
                background: Rectangle {
                    color: highlighted ?
                           ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                           ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620")
                    radius: 0
                }
            }

            popup: Popup {
                x: rotationCombo.width - width
                y: rotationCombo.height + 2
                width: Math.max(rotationCombo.width, 136)
                implicitHeight: Math.min(220, contentItem.contentHeight + 4)
                padding: 2
                contentItem: ListView {
                    clip: true
                    implicitHeight: contentHeight
                    model: rotationCombo.delegateModel
                    currentIndex: rotationCombo.highlightedIndex
                    highlightMoveDuration: 0
                    boundsBehavior: Flickable.StopAtBounds
                }
                background: Rectangle {
                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"
                    border.color: (theme && theme.accent) ? theme.accent : "#34D399"
                    border.width: 1
                    radius: 0
                }
            }
        }
    }
}
