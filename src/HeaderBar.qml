import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.Material 2.15
import QtQuick.Layouts 1.15
import QtQuick.Controls.impl 2.15
import QtQuick.Window 2.15

Rectangle {
    id: headerBarRoot
    height: 48
    radius: 0
    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
    border.width: 1
    color: (theme && theme.mode === "light") ?
           ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#FFFFFF") :
           ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#13141c")

    signal openSettings()
    signal openAddAccount()

    // 原生顶栏窗口拖拽区（位于按钮下方，不拦截任何按钮点击，按住空白或标题即可自由移动窗口）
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

    // Modal guard & dismissal for Main.qml
    readonly property bool isModalOpen: addAccountDialog.visible
    function closeModals() {
        if (addAccountDialog.visible) addAccountDialog.close();
    }

    AddAccountDialog {
        id: addAccountDialog
        objectName: "addAccountDialog"
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        spacing: 6

        // =====================================================================
        // LEFT GROUP: Logo + Title + ACTIVE Account Badge + Version Tag
        // =====================================================================

        // 1. Omarchy Monochrome Silhouette Logo (High-contrast, zero blue, zero gradients)
        IconImage {
            id: logoIcon
            source: "qrc:/assets/logo.svg"
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#0F172A"
            width: 22
            height: 22
            sourceSize: Qt.size(22, 22)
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
            font.pixelSize: 14
            renderType: Text.NativeRendering
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#dfede5"
            Layout.alignment: Qt.AlignVCenter
        }

        // 3. Current ACTIVE Account Highlight Badge (Static, no blinking animation)
        Rectangle {
            id: activeBadge
            height: 26
            implicitWidth: activeContentRow.implicitWidth + 12
            radius: 0
            Layout.alignment: Qt.AlignVCenter

            readonly property color lockColor: (theme && theme.mode === "light") ? "#D97706" : "#F59E0B"
            readonly property color activeColor: (theme && theme.accent) ? theme.accent : "#7daea3"

            // Adaptive coloring: warm amber for manual lock, crisp accent for active
            color: (backend && backend.isManualLocked) ?
                   Qt.alpha(lockColor, 0.15) :
                   Qt.alpha(activeColor, 0.15)
            border.color: (backend && backend.isManualLocked) ? lockColor : activeColor
            border.width: 1

            RowLayout {
                id: activeContentRow
                anchors.centerIn: parent
                spacing: 5

                // Static Solid Indicator Dot (No blinking/breathing)
                Rectangle {
                    id: breathingDot
                    width: 6
                    height: 6
                    radius: 0
                    color: (backend && backend.isManualLocked) ? activeBadge.lockColor : activeBadge.activeColor
                }

                // Badge Status Tag
                Text {
                    text: {
                        if (backend && backend.isManualLocked) {
                            var mins = Math.ceil(backend.manualLockRemaining / 60);
                            return qsTr("🔒 %1m").arg(mins > 0 ? mins : 1);
                        }
                        if (headerBarRoot.currentActiveEmail && headerBarRoot.currentActiveEmail.length > 0) {
                            return qsTr("ACTIVE");
                        }
                        return qsTr("Not Active");
                    }
                    font.weight: Font.DemiBold
                    font.pixelSize: 11
                    renderType: Text.NativeRendering
                    color: (backend && backend.isManualLocked) ?
                           activeBadge.lockColor :
                           ((theme && theme.accentText) ? theme.accentText : activeBadge.activeColor)
                }

                // Active Account Handle (Masked if masking enabled)
                Text {
                    text: {
                        var isM = (accountModel && accountModel.isMasked);
                        var rawEmail = headerBarRoot.currentActiveEmail;
                        if (!rawEmail || rawEmail.length === 0) return qsTr("None");
                        var atIdx = rawEmail.indexOf('@');
                        var uname = (atIdx > 0) ? rawEmail.substring(0, atIdx) : rawEmail;
                        if (isM && accountModel) {
                            return accountModel.maskName(uname);
                        }
                        return uname;
                    }
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    font.family: theme.monoFont
                    renderType: Text.NativeRendering
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                    elide: Text.ElideRight
                    Layout.maximumWidth: 96
                }

                // Active Account Tier Micro-Badge (Paid Pro / Student Pro / Free Pro / Free; Gemini 4 Neon = Gold)
                Rectangle {
                    id: activeTierPill
                    readonly property string tierCode: (accountModel && accountModel.activeTier) ? accountModel.activeTier : ""
                    readonly property bool isGoldNeon: Boolean(accountModel && accountModel.activeHasNeon)
                    readonly property bool isProTier: tierCode === "PAID_PRO" || tierCode === "FREE_PRO" || tierCode === "STUDENT_PRO"
                    visible: tierCode.length > 0
                    height: 16
                    implicitWidth: activeTierText.implicitWidth + 8
                    radius: 0
                    color: (isGoldNeon && tierCode !== "FREE") ? ((theme && theme.mode === "light") ? "#FEF3C7" : Qt.alpha("#F59E0B", 0.22)) :
                           (isProTier ? ((theme && theme.mode === "light") ? "#E0F2FE" : Qt.alpha("#06B6D4", 0.20)) :
                           ((theme && theme.mode === "light") ? "#F3F4F6" : Qt.alpha("#9CA3AF", 0.14)))
                    border.width: 1
                    border.color: (isGoldNeon && tierCode !== "FREE") ? ((theme && theme.mode === "light") ? "#D97706" : "#F59E0B") :
                                  (isProTier ? ((theme && theme.mode === "light") ? "#0284C7" : "#22D3EE") :
                                  ((theme && theme.mode === "light") ? "#9CA3AF" : "#6B7280"))

                    Text {
                        id: activeTierText
                        anchors.centerIn: parent
                        text: activeTierPill.tierCode === "PAID_PRO" ? qsTr("Paid Pro") :
                              (activeTierPill.tierCode === "STUDENT_PRO" ? qsTr("Student Pro") :
                              (activeTierPill.tierCode === "FREE_PRO" ? qsTr("Free Pro") : qsTr("Free")))
                        font.family: theme.monoFont
                        font.pixelSize: 9
                        font.weight: Font.Bold
                        renderType: Text.NativeRendering
                        color: (activeTierPill.isGoldNeon && activeTierPill.tierCode !== "FREE") ? ((theme && theme.mode === "light") ? "#B45309" : "#FBBF24") :
                               (activeTierPill.isProTier ? ((theme && theme.mode === "light") ? "#0369A1" : "#67E8F9") :
                               ((theme && theme.mode === "light") ? "#4B5563" : "#D1D5DB"))
                    }
                }
            }

            MouseArea {
                anchors.fill: parent
                cursorShape: (backend && backend.isManualLocked) ? Qt.PointingHandCursor : Qt.ArrowCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: {
                    if (backend && backend.isManualLocked) {
                        return qsTr("Unlock Protection");
                    }
                    return qsTr("Current active account") + (headerBarRoot.currentActiveEmail ? (": " + headerBarRoot.currentActiveEmail) : "");
                }
                onClicked: {
                    if (backend && backend.isManualLocked) {
                        backend.unlockManualOverride();
                    }
                }
            }
        }

        // 4. Semantic Version Tag
        Rectangle {
            id: versionBadge
            height: 22
            implicitWidth: verText.implicitWidth + 10
            radius: 0
            color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : ((theme && theme.surface2) ? theme.surface2 : "#1a2c26")
            border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#14ffffff"
            border.width: 1
            Layout.alignment: Qt.AlignVCenter

            Text {
                id: verText
                anchors.centerIn: parent
                text: qsTr("v%1").arg(Qt.application.version || "4.2.0")
                font.family: theme.monoFont
                font.pixelSize: 11
                renderType: Text.NativeRendering
                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#64887b"
            }
        }

        // Elastic Spacer pushing action capsules to the right
        Item {
            Layout.fillWidth: true
        }

        // =====================================================================
        // RIGHT GROUP: 5 Compact Action Capsules (Add Account, Refresh, Mask, Settings, Rotation)
        // =====================================================================

        // 0. Add Account Capsule (+ 添加账户)
        Rectangle {
            id: addAccountCapsule
            height: 28
            implicitWidth: addAccountRow.implicitWidth + 12
            radius: 0
            Layout.alignment: Qt.AlignVCenter

            color: addAccountMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#3c3836") :
                   Qt.alpha((theme && theme.accent) ? theme.accent : "#7daea3", 0.16)
            border.color: (theme && theme.accent) ? theme.accent : "#7daea3"
            border.width: 1

            RowLayout {
                id: addAccountRow
                anchors.centerIn: parent
                spacing: 4

                Text {
                    id: addAccountLabel
                    text: qsTr("+ Add Account")
                    font.family: theme.uiFont
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#FFFFFF")
                }
            }

            MouseArea {
                id: addAccountMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Import accounts or sync from keychain")
                onClicked: {
                    headerBarRoot.openAddAccount();
                    addAccountDialog.open();
                }
            }
        }

        // 0.5. Manual Refresh Capsule (手动刷新，按需查询避免后台轮询风控)
        Rectangle {
            id: refreshCapsule
            property bool pendingRefresh: false
            readonly property bool isRefreshing: pendingRefresh && backend && backend.busy
            height: 28
            implicitWidth: refreshText.implicitWidth + 12
            radius: 0
            Layout.alignment: Qt.AlignVCenter

            Connections {
                target: backend
                function onBusyChanged() {
                    if (backend && !backend.busy) {
                        refreshCapsule.pendingRefresh = false;
                    }
                }
            }

            color: refreshMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#3c3836") :
                   ((theme && theme.surface2) ? theme.surface2 : "#1c1c1c")
            border.color: refreshMouse.containsMouse ?
                          ((theme && theme.accent) ? theme.accent : "#7daea3") :
                          ((theme && theme.controlBorder) ? theme.controlBorder : "#3dffffff")
            border.width: 1
            opacity: (backend && backend.busy) ? 0.65 : 1.0

            Text {
                id: refreshText
                anchors.centerIn: parent
                text: refreshCapsule.isRefreshing ? qsTr("Refreshing...") : qsTr("Refresh")
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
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

        // 1. Mask Capsule (打码/明文)
        Rectangle {
            id: maskCapsule
            height: 28
            implicitWidth: maskText.implicitWidth + 12
            radius: 0
            Layout.alignment: Qt.AlignVCenter

            color: (backend && backend.masked) ?
                   ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#2b5147") :
                   (maskMouse.containsMouse ?
                       ((theme && theme.surface3) ? theme.surface3 : "#3c3836") :
                       ((theme && theme.surface2) ? theme.surface2 : "#1c1c1c"))
            border.color: (backend && backend.masked) ?
                          ((theme && theme.accent) ? theme.accent : "#7daea3") :
                          ((theme && theme.controlBorder) ? theme.controlBorder : "#3dffffff")
            border.width: 1

            Text {
                id: maskText
                anchors.centerIn: parent
                text: (backend && backend.masked) ? qsTr("Unmask") : qsTr("Mask")
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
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

        // 2. Settings Capsule (设置, 含自动预热开关)
        Rectangle {
            id: settingsCapsule
            height: 28
            implicitWidth: settText.implicitWidth + 12
            radius: 0
            Layout.alignment: Qt.AlignVCenter

            color: settMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#3c3836") :
                   ((theme && theme.surface2) ? theme.surface2 : "#1c1c1c")
            border.color: settMouse.containsMouse ?
                          ((theme && theme.accent) ? theme.accent : "#7daea3") :
                          ((theme && theme.controlBorder) ? theme.controlBorder : "#3dffffff")
            border.width: 1

            Text {
                id: settText
                anchors.centerIn: parent
                text: qsTr("Settings")
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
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

        // 3. Gemini Rotation Mode Capsule (3-state: Global Gemini -> Paid Pro Only -> Off)
        Rectangle {
            id: rotationCapsule
            height: 28
            implicitWidth: geminiText.implicitWidth + 12
            radius: 0
            Layout.alignment: Qt.AlignVCenter

            property string currentMode: backend ? backend.rotationMode : "gemini"

            color: {
                if (rotMouse.containsMouse) return (theme && theme.surface3) ? theme.surface3 : "#3c3836";
                if (currentMode === "paid_pro") return (theme && theme.mode === "light") ? "#FEF3C7" : Qt.alpha("#F59E0B", 0.15);
                if (currentMode === "opus_55") return (theme && theme.mode === "light") ? "#FFE4E6" : Qt.alpha("#FB7185", 0.16);
                if (currentMode === "all_pro") return (theme && theme.mode === "light") ? "#EDE9FE" : Qt.alpha("#A78BFA", 0.16);
                if (currentMode === "free_only") return (theme && theme.mode === "light") ? "#E0F2FE" : Qt.alpha("#38BDF8", 0.16);
                return (theme && theme.surface2) ? theme.surface2 : "#1c1c1c";
            }
            border.color: {
                if (currentMode === "gemini") return (theme && theme.accent) ? theme.accent : "#7daea3";
                if (currentMode === "paid_pro") return (theme && theme.mode === "light") ? "#D97706" : "#F59E0B";
                if (currentMode === "opus_55") return (theme && theme.mode === "light") ? "#E11D48" : "#FB7185";
                if (currentMode === "all_pro") return (theme && theme.mode === "light") ? "#7C3AED" : "#A78BFA";
                if (currentMode === "free_only") return (theme && theme.mode === "light") ? "#0284C7" : "#38BDF8";
                return (theme && theme.controlBorder) ? theme.controlBorder : "#3dffffff";
            }
            border.width: 1

            Text {
                id: geminiText
                anchors.centerIn: parent
                text: {
                    if (rotationCapsule.currentMode === "gemini") return qsTr("Global Gemini");
                    if (rotationCapsule.currentMode === "paid_pro") return qsTr("Paid Pro Only");
                    if (rotationCapsule.currentMode === "opus_55") return qsTr("Opus 5.5");
                    if (rotationCapsule.currentMode === "all_pro") return qsTr("All Pro");
                    if (rotationCapsule.currentMode === "free_only") return qsTr("Free Only");
                    return qsTr("Off");
                }
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: {
                    if (rotationCapsule.currentMode === "gemini") {
                        return (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#FFFFFF");
                    }
                    if (rotationCapsule.currentMode === "paid_pro") {
                        return (theme && theme.mode === "light") ? "#B45309" : "#FBBF24";
                    }
                    if (rotationCapsule.currentMode === "opus_55") {
                        return (theme && theme.mode === "light") ? "#BE123C" : "#FDA4AF";
                    }
                    if (rotationCapsule.currentMode === "all_pro") {
                        return (theme && theme.mode === "light") ? "#6D28D9" : "#C4B5FD";
                    }
                    if (rotationCapsule.currentMode === "free_only") {
                        return (theme && theme.mode === "light") ? "#0369A1" : "#7DD3FC";
                    }
                    return (theme && theme.text1) ? theme.text1 : "#FFFFFF";
                }
            }

            MouseArea {
                id: rotMouse
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: {
                    if (rotationCapsule.currentMode === "gemini") return qsTr("Auto-rotation: Global Gemini (all accounts, click for Paid Pro only)");
                    if (rotationCapsule.currentMode === "paid_pro") return qsTr("Auto-rotation: Paid Pro Only (click for Opus 5.5)");
                    if (rotationCapsule.currentMode === "opus_55") return qsTr("Auto-rotation: Opus 5.5 (Claude bucket + earliest weekly reset, click for All Pro)");
                    if (rotationCapsule.currentMode === "all_pro") return qsTr("Auto-rotation: All Pro (click for Free Only)");
                    if (rotationCapsule.currentMode === "free_only") return qsTr("Auto-rotation: Free Only (click to turn off)");
                    return qsTr("Auto-rotation: Off (click to enable Global Gemini)");
                }
                onClicked: {
                    if (backend) backend.toggleRotation();
                }
            }
        }
    }
}
