import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.Material 2.15
import QtQuick.Layouts 1.15

Dialog {
    id: root
    modal: true
    focus: true
    dim: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(440, (Overlay.overlay ? Overlay.overlay.width : 560) - 32)
    height: Math.min(implicitHeight, (Overlay.overlay ? Overlay.overlay.height : 762) - 48)
    header: null
    footer: null
    padding: 20
    topPadding: 20
    bottomPadding: 20
    leftPadding: 20
    rightPadding: 20

    property bool isJsonInputExpanded: false
    property string jsonError: ""

    readonly property color focusColor: (theme && theme.focusRing) ? theme.focusRing :
                                        ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1")
    readonly property color dangerColor: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#D88D91"

    onAboutToShow: {
        isJsonInputExpanded = false;
        jsonArea.text = "";
        jsonError = "";
    }

    onClosed: {
        isJsonInputExpanded = false;
        jsonArea.text = "";
        jsonError = "";
    }

    function validateJsonText(raw) {
        var trimmed = raw.trim();
        if (trimmed.length === 0) {
            jsonError = "";
            return false;
        }
        try {
            var parsed = JSON.parse(trimmed);
            if (parsed === null || typeof parsed !== "object") {
                jsonError = qsTr("JSON must be an object or array of accounts");
                return false;
            }
            if (Array.isArray(parsed) && parsed.length === 0) {
                jsonError = qsTr("JSON array cannot be empty");
                return false;
            }
            if (!Array.isArray(parsed) && Object.keys(parsed).length === 0) {
                jsonError = qsTr("JSON object cannot be empty");
                return false;
            }
            jsonError = "";
            return true;
        } catch (e) {
            jsonError = qsTr("Invalid JSON format");
            return false;
        }
    }

    function submitImport() {
        var trimmed = jsonArea.text.trim();
        if (!validateJsonText(trimmed)) {
            return;
        }
        if (backend && typeof backend.importAccounts === "function") {
            backend.importAccounts(trimmed);
            root.close();
        }
    }

    background: Rectangle {
        color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162922"
        border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AE6F0EA"
        border.width: 1
        radius: 0

        Rectangle {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 1
            height: 1
            color: (theme && theme.mode === "light") ? "#FFFFFF" : "#0DFFFFFF"
        }
    }

    Overlay.modal: Rectangle {
        color: "#94060C0A"
        Behavior on opacity { NumberAnimation { duration: 150 } }
    }

    contentItem: ColumnLayout {
        spacing: 12

        // 1. Dialog Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                text: qsTr("Add New Account")
                font.pixelSize: 15
                font.weight: Font.DemiBold
                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                Layout.fillWidth: true
                elide: Text.ElideRight
            }

            Button {
                Layout.preferredWidth: 26
                Layout.preferredHeight: 26
                padding: 0
                flat: true
                focusPolicy: Qt.StrongFocus
                background: Rectangle {
                    color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A3129") : "transparent"
                    radius: 0
                    border.width: 1
                    border.color: parent.visualFocus ? root.focusColor :
                                  (parent.hovered ? ((theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA") : "transparent")
                }
                contentItem: Text {
                    text: "✕"
                    font.pixelSize: 13
                    renderType: Text.NativeRendering
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    color: parent.hovered ? ((theme && theme.text1) ? theme.text1 : "#E6F0EA") :
                                            ((theme && theme.text3) ? theme.text3 : "#A8BEB4")
                }
                onClicked: root.close()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AE6F0EA"
            radius: 0
        }

        // Scrollable body (prevents clipping at 780x508 minimum window height)
        ScrollView {
            id: bodyScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: bodyCol.implicitHeight
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical: ScrollBar {
                id: addAccountScrollBar
                policy: ScrollBar.AsNeeded
                visible: size < 0.999
                width: 5
                contentItem: Rectangle {
                    implicitWidth: 5
                    radius: 0
                    visible: addAccountScrollBar.size < 0.999
                    color: (theme && theme.trackBg && theme.trackBg.charAt(0) === '#') ? theme.trackBg : "#24E6F0EA"
                }
                background: Item {}
            }

            ColumnLayout {
                id: bodyCol
                width: Math.max(0, bodyScroll.availableWidth - (addAccountScrollBar.visible ? 8 : 0))
                spacing: 12

                // 2. Option 1: Ingest Active Credentials
                AbstractButton {
                    id: opt1Btn
                    Layout.fillWidth: true
                    padding: 12
                    implicitHeight: Math.max(58, opt1Row.implicitHeight + 24)
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: qsTr("Ingest Active Credentials")
                    Keys.onReturnPressed: clicked()
                    Keys.onSpacePressed: clicked()

                    background: Rectangle {
                        radius: 0
                        color: (opt1Btn.hovered || opt1Btn.visualFocus) ?
                               ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129") :
                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                        border.width: 1
                        border.color: opt1Btn.visualFocus ? root.focusColor :
                                      (opt1Btn.hovered ? ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                                         ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"))
                    }

                    contentItem: RowLayout {
                        id: opt1Row
                        spacing: 12

                        Rectangle {
                            Layout.preferredWidth: 32
                            Layout.preferredHeight: 32
                            Layout.alignment: Qt.AlignVCenter
                            radius: 0
                            color: Qt.alpha((theme && theme.accent) ? theme.accent : "#8BCBB1", 0.12)
                            border.width: 1
                            border.color: Qt.alpha((theme && theme.accent) ? theme.accent : "#8BCBB1", 0.32)
                            AppIcon {
                                anchors.centerIn: parent
                                name: "shield"
                                size: 16
                                tint: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: qsTr("Ingest Active Credentials")
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                            }
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: qsTr("Import active Google credentials directly from system keychain / IDE login cache")
                                font.pixelSize: 11
                                renderType: Text.NativeRendering
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                            }
                        }

                        Text {
                            text: "›"
                            font.pixelSize: 15
                            renderType: Text.NativeRendering
                            color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                        }
                    }

                    onClicked: {
                        if (backend && typeof backend.ingestActiveAccount === "function") {
                            backend.ingestActiveAccount();
                        }
                        root.close();
                    }
                }

                // 3. Option 2: Browser OAuth Login
                AbstractButton {
                    id: opt2Btn
                    Layout.fillWidth: true
                    padding: 12
                    implicitHeight: Math.max(58, opt2Row.implicitHeight + 24)
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: qsTr("Browser OAuth Login")
                    Keys.onReturnPressed: clicked()
                    Keys.onSpacePressed: clicked()

                    background: Rectangle {
                        radius: 0
                        color: (opt2Btn.hovered || opt2Btn.visualFocus) ?
                               ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129") :
                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                        border.width: 1
                        border.color: opt2Btn.visualFocus ? root.focusColor :
                                      (opt2Btn.hovered ? ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                                         ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"))
                    }

                    contentItem: RowLayout {
                        id: opt2Row
                        spacing: 12

                        Rectangle {
                            Layout.preferredWidth: 32
                            Layout.preferredHeight: 32
                            Layout.alignment: Qt.AlignVCenter
                            radius: 0
                            color: Qt.alpha((theme && theme.goodText) ? theme.goodText : "#8BCBB1", 0.12)
                            border.width: 1
                            border.color: Qt.alpha((theme && theme.goodText) ? theme.goodText : "#8BCBB1", 0.32)
                            AppIcon {
                                anchors.centerIn: parent
                                name: "bolt"
                                size: 16
                                tint: (theme && theme.goodText && theme.goodText.charAt(0) === '#') ? theme.goodText : "#8BCBB1"
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: qsTr("Browser OAuth Login")
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                            }
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: qsTr("Launch default browser for Google OAuth onboarding")
                                font.pixelSize: 11
                                renderType: Text.NativeRendering
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                            }
                        }

                        Text {
                            text: "›"
                            font.pixelSize: 15
                            renderType: Text.NativeRendering
                            color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                        }
                    }

                    onClicked: {
                        if (backend && typeof backend.startOAuthLogin === "function") {
                            backend.startOAuthLogin();
                        }
                        root.close();
                    }
                }

                // 4. Option 3: Import JSON Credentials Backup
                AbstractButton {
                    id: opt3Btn
                    Layout.fillWidth: true
                    padding: 12
                    implicitHeight: Math.max(58, opt3Row.implicitHeight + 24)
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: qsTr("Import JSON Credentials Backup")
                    Keys.onReturnPressed: clicked()
                    Keys.onSpacePressed: clicked()

                    background: Rectangle {
                        radius: 0
                        color: (opt3Btn.hovered || opt3Btn.visualFocus) ?
                               ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129") :
                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                        border.width: 1
                        border.color: opt3Btn.visualFocus ? root.focusColor :
                                      ((root.isJsonInputExpanded || opt3Btn.hovered) ?
                                       ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                       ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"))
                    }

                    contentItem: RowLayout {
                        id: opt3Row
                        spacing: 12

                        Rectangle {
                            Layout.preferredWidth: 32
                            Layout.preferredHeight: 32
                            Layout.alignment: Qt.AlignVCenter
                            radius: 0
                            color: Qt.alpha((theme && theme.warningText) ? theme.warningText : "#DBBC7F", 0.14)
                            border.width: 1
                            border.color: Qt.alpha((theme && theme.warningText) ? theme.warningText : "#DBBC7F", 0.34)
                            AppIcon {
                                anchors.centerIn: parent
                                name: "clipboard"
                                size: 16
                                tint: (theme && theme.warningText && theme.warningText.charAt(0) === '#') ? theme.warningText : "#DBBC7F"
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: qsTr("Import JSON Credentials Backup")
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                            }
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: qsTr("Paste JSON credential text from other Hub instances or backup files")
                                font.pixelSize: 11
                                renderType: Text.NativeRendering
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                            }
                        }

                        Text {
                            text: root.isJsonInputExpanded ? "▲" : "▼"
                            font.pixelSize: 9
                            renderType: Text.NativeRendering
                            color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                        }
                    }

                    onClicked: {
                        root.isJsonInputExpanded = !root.isJsonInputExpanded;
                        if (root.isJsonInputExpanded) {
                            jsonArea.forceActiveFocus();
                        }
                    }
                }

                // 5. Expanded JSON Paste & Validation Panel
                ColumnLayout {
                    visible: root.isJsonInputExpanded
                    Layout.fillWidth: true
                    spacing: 8

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 112
                        radius: 0
                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                        border.width: 1
                        border.color: root.jsonError.length > 0 ? root.dangerColor :
                                      (jsonArea.activeFocus ? root.focusColor :
                                       ((theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AE6F0EA"))

                        ScrollView {
                            anchors.fill: parent
                            anchors.margins: 6
                            clip: true
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                            TextArea {
                                id: jsonArea
                                font.family: (theme && theme.monoFont) ? theme.monoFont : "monospace"
                                font.pixelSize: 11
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                selectionColor: (theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B"
                                selectedTextColor: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                placeholderText: qsTr("Paste exported accounts_hub.json or accounts dictionary here...")
                                wrapMode: TextEdit.WrapAnywhere
                                selectByMouse: true
                                background: Rectangle {
                                    color: "transparent"
                                    radius: 0
                                }
                                onTextChanged: {
                                    if (text.trim().length === 0) {
                                        root.jsonError = "";
                                    } else if (root.jsonError.length > 0) {
                                        root.validateJsonText(text);
                                    }
                                }
                                Keys.onReturnPressed: function(event) {
                                    if (event.modifiers & Qt.ControlModifier) {
                                        event.accepted = true;
                                        root.submitImport();
                                    }
                                }
                            }
                        }
                    }

                    Text {
                        visible: root.jsonError.length > 0
                        Layout.fillWidth: true
                        text: root.jsonError
                        font.pixelSize: 11
                        color: root.dangerColor
                        wrapMode: Text.WordWrap
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Button {
                            text: qsTr("Clear")
                            visible: jsonArea.text.length > 0
                            Layout.preferredHeight: 28
                            Layout.minimumWidth: 64
                            flat: true
                            focusPolicy: Qt.StrongFocus
                            background: Rectangle {
                                color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A3129") : "transparent"
                                radius: 0
                                border.width: 1
                                border.color: parent.visualFocus ? root.focusColor :
                                              ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA")
                            }
                            contentItem: Text {
                                text: parent.text
                                font.pixelSize: 11
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                            onClicked: {
                                jsonArea.text = "";
                                root.jsonError = "";
                                jsonArea.forceActiveFocus();
                            }
                        }

                        Item { Layout.fillWidth: true }

                        Button {
                            id: confirmImportBtn
                            text: qsTr("Confirm Import")
                            Layout.preferredHeight: 28
                            Layout.minimumWidth: 92
                            enabled: jsonArea.text.trim().length > 0
                            focusPolicy: Qt.StrongFocus
                            Keys.onReturnPressed: root.submitImport()

                            background: Rectangle {
                                radius: 0
                                color: confirmImportBtn.enabled ?
                                       ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                       ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129")
                                border.width: confirmImportBtn.visualFocus ? 1 : 0
                                border.color: root.focusColor
                                opacity: confirmImportBtn.pressed ? 0.85 : (confirmImportBtn.hovered ? 0.92 : 1.0)
                            }
                            contentItem: Text {
                                text: confirmImportBtn.text
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                color: confirmImportBtn.enabled ?
                                       ((theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410") :
                                       ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4")
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                            onClicked: root.submitImport()
                        }
                    }
                }
            }
        }
    }
}
