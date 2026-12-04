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
        spacing: 5

        // =====================================================================
        // LEFT GROUP: Logo + Title + ACTIVE Account Badge + Version Tag
        // =====================================================================

        // 1. Omarchy Monochrome Silhouette Logo (High-contrast, zero blue, zero gradients)
        IconImage {
            id: logoIcon
            source: "qrc:/assets/logo.svg"
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#0F172A"
            width: 20
            height: 20
            sourceSize: Qt.size(20, 20)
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
            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#dfede5"
            Layout.alignment: Qt.AlignVCenter
        }

        // 3. Semantic Version Tag
        Rectangle {
            id: versionBadge
            objectName: "versionBadge"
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
                text: qsTr("v%1").arg(Qt.application.version || "4.7.0")
                font.family: theme.monoFont
                font.pixelSize: 11
                renderType: Text.NativeRendering
                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#64887b"
            }
        }

        // 仅在人工保护锁定时显示极简解锁胶囊，日常完全隐藏不占空间
        Rectangle {
            id: manualLockPill
            visible: Boolean(backend && backend.isManualLocked)
            height: 22
            implicitWidth: lockPillText.implicitWidth + 10
            radius: 0
            Layout.alignment: Qt.AlignVCenter
            color: Qt.alpha((theme && theme.mode === "light") ? "#D97706" : "#F59E0B", 0.16)
            border.color: (theme && theme.mode === "light") ? "#D97706" : "#F59E0B"
            border.width: 1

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

        // Elastic Spacer pushing action capsules to the right
        Item {
            Layout.fillWidth: true
        }

        // =====================================================================
        // RIGHT GROUP: Compact Action Controls (Add, Refresh, Mask, Settings, Rotation Dropdown)
        // =====================================================================

        // 0. Add Account Capsule (添加)
        Rectangle {
            id: addAccountCapsule
            objectName: "addAccountCapsule"
            height: 28
            implicitWidth: addAccountLabel.implicitWidth + 10
            radius: 0
            Layout.alignment: Qt.AlignVCenter

            color: addAccountMouse.containsMouse ?
                   ((theme && theme.surface3) ? theme.surface3 : "#3c3836") :
                   Qt.alpha((theme && theme.accent) ? theme.accent : "#7daea3", 0.16)
            border.color: (theme && theme.accent) ? theme.accent : "#7daea3"
            border.width: 1

            Text {
                id: addAccountLabel
                objectName: "addAccountLabel"
                anchors.centerIn: parent
                text: qsTr("Add")
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                renderType: Text.NativeRendering
                color: (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#FFFFFF")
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

        // 0.5. Manual Refresh Capsule (手动刷新，按需查询避免后台轮询风控)
        Rectangle {
            id: refreshCapsule
            property bool pendingRefresh: false
            readonly property bool isRefreshing: pendingRefresh && backend && backend.busy
            height: 28
            implicitWidth: refreshText.implicitWidth + 10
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
            implicitWidth: maskText.implicitWidth + 10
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
            implicitWidth: settText.implicitWidth + 10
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

        // 3. Auto-Rotation Mode Dropdown Selector (Global Gemini / Paid Pro Only / Opus 5.5 / All Pro / Free Only / Off)
        ComboBox {
            id: rotationCombo
            objectName: "rotationCombo"
            Layout.preferredHeight: 28
            Layout.preferredWidth: 124
            Layout.alignment: Qt.AlignVCenter
            textRole: "label"
            valueRole: "key"

            property string currentMode: backend ? backend.rotationMode : "gemini"

            model: [
                { key: "gemini", label: qsTr("Global Gemini"), accentCol: (theme && theme.accent) ? theme.accent : "#7daea3" },
                { key: "ultra_only", label: qsTr("Ultra Only"), accentCol: (theme && theme.mode === "light") ? "#B45309" : "#FDE047" },
                { key: "paid_pro", label: qsTr("Paid Pro Only"), accentCol: (theme && theme.mode === "light") ? "#D97706" : "#F59E0B" },
                { key: "opus_55", label: qsTr("Opus 5.5"), accentCol: (theme && theme.mode === "light") ? "#E11D48" : "#FB7185" },
                { key: "all_pro", label: qsTr("All Pro"), accentCol: (theme && theme.mode === "light") ? "#7C3AED" : "#A78BFA" },
                { key: "free_only", label: qsTr("Free Only"), accentCol: (theme && theme.mode === "light") ? "#0284C7" : "#38BDF8" },
                { key: "off", label: qsTr("Off"), accentCol: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF" }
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
                    if (rotationCombo.currentMode === "paid_pro") return (theme && theme.mode === "light") ? "#B45309" : "#FBBF24";
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#BE123C" : "#FDA4AF";
                    if (rotationCombo.currentMode === "all_pro") return (theme && theme.mode === "light") ? "#6D28D9" : "#C4B5FD";
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#0369A1" : "#7DD3FC";
                    if (rotationCombo.currentMode === "gemini") return (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#FFFFFF");
                    return (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF";
                }
            }

            background: Rectangle {
                radius: 0
                border.width: 1
                color: {
                    if (rotationCombo.hovered) return (theme && theme.surface3) ? theme.surface3 : "#3c3836";
                    if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#FEF08A" : Qt.alpha("#FACC15", 0.22);
                    if (rotationCombo.currentMode === "paid_pro") return (theme && theme.mode === "light") ? "#FEF3C7" : Qt.alpha("#F59E0B", 0.15);
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#FFE4E6" : Qt.alpha("#FB7185", 0.16);
                    if (rotationCombo.currentMode === "all_pro") return (theme && theme.mode === "light") ? "#EDE9FE" : Qt.alpha("#A78BFA", 0.16);
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#E0F2FE" : Qt.alpha("#38BDF8", 0.16);
                    return (theme && theme.surface2) ? theme.surface2 : "#1c1c1c";
                }
                border.color: {
                    if (rotationCombo.currentMode === "gemini") return (theme && theme.accent) ? theme.accent : "#7daea3";
                    if (rotationCombo.currentMode === "ultra_only") return (theme && theme.mode === "light") ? "#B45309" : "#FDE047";
                    if (rotationCombo.currentMode === "paid_pro") return (theme && theme.mode === "light") ? "#D97706" : "#F59E0B";
                    if (rotationCombo.currentMode === "opus_55") return (theme && theme.mode === "light") ? "#E11D48" : "#FB7185";
                    if (rotationCombo.currentMode === "all_pro") return (theme && theme.mode === "light") ? "#7C3AED" : "#A78BFA";
                    if (rotationCombo.currentMode === "free_only") return (theme && theme.mode === "light") ? "#0284C7" : "#38BDF8";
                    return (theme && theme.controlBorder) ? theme.controlBorder : "#3dffffff";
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
                        return (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#FFFFFF");
                    }
                    if (rotationCombo.currentMode === "ultra_only") {
                        return (theme && theme.mode === "light") ? "#78350F" : "#FDE047";
                    }
                    if (rotationCombo.currentMode === "paid_pro") {
                        return (theme && theme.mode === "light") ? "#B45309" : "#FBBF24";
                    }
                    if (rotationCombo.currentMode === "opus_55") {
                        return (theme && theme.mode === "light") ? "#BE123C" : "#FDA4AF";
                    }
                    if (rotationCombo.currentMode === "all_pro") {
                        return (theme && theme.mode === "light") ? "#6D28D9" : "#C4B5FD";
                    }
                    if (rotationCombo.currentMode === "free_only") {
                        return (theme && theme.mode === "light") ? "#0369A1" : "#7DD3FC";
                    }
                    return (theme && theme.text1) ? theme.text1 : "#FFFFFF";
                }
            }

            delegate: ItemDelegate {
                width: rotationCombo.width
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
                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                    }
                }
                background: Rectangle {
                    color: highlighted ?
                           ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#264f78") :
                           ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26")
                    radius: 0
                }
                onClicked: {
                    rotationCombo.currentIndex = index;
                    rotationCombo.activated(index);
                    rotationCombo.popup.close();
                }
            }

            popup: Popup {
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
                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26"
                    border.color: (theme && theme.accent) ? theme.accent : "#7daea3"
                    border.width: 1
                    radius: 0
                }
            }
        }
    }
}
