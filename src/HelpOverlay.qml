import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.Material 2.15
import QtQuick.Layouts 1.15

Popup {
    id: root

    modal: true
    focus: true
    dim: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(480, (Overlay.overlay ? Overlay.overlay.width : 560) - 32)
    height: Math.min(implicitHeight, (Overlay.overlay ? Overlay.overlay.height : 762) - 48)
    padding: 24
    topPadding: 24
    bottomPadding: 24
    leftPadding: 24
    rightPadding: 24

    function toggle() {
        if (visible) close();
        else open();
    }

    readonly property color focusColor: (theme && theme.focusRing) ? theme.focusRing :
                                        ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1")

    background: Rectangle {
        color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162922"
        radius: 0
        border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AE6F0EA"
        border.width: 1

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
        spacing: 14

        // Header
        RowLayout {
            Layout.fillWidth: true

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                Text {
                    text: qsTr("Keyboard Shortcuts")
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                }

                Text {
                    text: qsTr("Quick reference for keyboard navigation and actions")
                    font.pixelSize: 11
                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                }
            }

            Button {
                Layout.preferredWidth: 26
                Layout.preferredHeight: 26
                padding: 0
                flat: true
                background: Rectangle {
                    color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A3129") : "transparent"
                    radius: 0
                    border.color: parent.visualFocus ? root.focusColor :
                                  (parent.hovered ? ((theme && theme.controlBorder) ? theme.controlBorder : "#38E6F0EA") : "transparent")
                    border.width: 1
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

        // Horizontal Separator
        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
            radius: 0
        }

        // Scrollable Two-Column Cheatsheet Body (safe on 508px minimum height)
        ScrollView {
            id: cheatScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: cheatRow.implicitHeight
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical: ScrollBar {
                id: helpScrollBar
                policy: ScrollBar.AsNeeded
                visible: size < 0.999
                minimumSize: 0.06
                width: 6
                padding: 1
                hoverEnabled: true
                contentItem: Rectangle {
                    implicitWidth: 4
                    radius: 0
                    visible: helpScrollBar.size < 0.999
                    color: helpScrollBar.pressed ?
                           ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                           (helpScrollBar.hovered ?
                               Qt.alpha((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1", 0.85) :
                               ((theme && theme.mode === "light") ? "#885C6660" : "#94A8BEB4"))
                }
                background: Rectangle {
                    implicitWidth: 6
                    radius: 0
                    visible: helpScrollBar.size < 0.999
                    color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#13221D")
                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: 1
                        radius: 0
                        color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                    }
                }
            }

            RowLayout {
                id: cheatRow
                width: Math.max(0, cheatScroll.availableWidth - (helpScrollBar.visible ? 10 : 0))
                spacing: 20

                // Left Column: Navigation
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    spacing: 10

                    Text {
                        text: qsTr("Navigation")
                        font.pixelSize: 11
                        font.weight: Font.Bold
                        font.capitalization: Font.AllUppercase
                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                        Layout.bottomMargin: 2
                    }

                    Repeater {
                        model: [
                            { keys: ["j", "↓"], desc: qsTr("Next account") },
                            { keys: ["k", "↑"], desc: qsTr("Previous account") },
                            { keys: ["PgUp", "PgDn"], desc: qsTr("Previous / Next page") },
                            { keys: ["Enter"], desc: qsTr("Switch to account") },
                            { keys: ["/", "Ctrl+F"], desc: qsTr("Focus search") },
                            { keys: ["Esc"], desc: qsTr("Close / Cancel") }
                        ]
                        delegate: RowLayout {
                            Layout.fillWidth: true
                            spacing: 10

                            Row {
                                spacing: 4
                                Repeater {
                                    model: modelData.keys
                                    delegate: Rectangle {
                                        width: Math.max(kTxt.implicitWidth + 12, 26)
                                        height: 24
                                        radius: 0
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                        border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AE6F0EA"
                                        border.width: 1

                                        Text {
                                            id: kTxt
                                            anchors.centerIn: parent
                                            text: modelData
                                            font.pixelSize: 11
                                            font.family: (theme && theme.monoFont) ? theme.monoFont : "Monospace"
                                            font.weight: Font.DemiBold
                                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        }
                                    }
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: modelData.desc
                                font.pixelSize: 12
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                                wrapMode: Text.WordWrap
                            }
                        }
                    }
                }

                // Vertical Divider
                Rectangle {
                    Layout.fillHeight: true
                    Layout.minimumHeight: 180
                    width: 1
                    color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                    radius: 0
                }

                // Right Column: Actions
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    spacing: 10

                    Text {
                        text: qsTr("Actions")
                        font.pixelSize: 11
                        font.weight: Font.Bold
                        font.capitalization: Font.AllUppercase
                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                        Layout.bottomMargin: 2
                    }

                    Repeater {
                        model: [
                            { keys: ["m"], desc: qsTr("Toggle masking") },
                            { keys: ["r", "Ctrl+R"], desc: qsTr("Refresh quotas") },
                            { keys: ["s", "Ctrl+,"], desc: qsTr("Open settings") },
                            { keys: [qsTr("Drag"), qsTr("Pin")], desc: qsTr("Reorder accounts") },
                            { keys: ["?", "F1"], desc: qsTr("Help overlay") },
                            { keys: ["q"], desc: qsTr("Quit") }
                        ]
                        delegate: RowLayout {
                            Layout.fillWidth: true
                            spacing: 10

                            Row {
                                spacing: 4
                                Repeater {
                                    model: modelData.keys
                                    delegate: Rectangle {
                                        width: Math.max(kTxt2.implicitWidth + 12, 26)
                                        height: 24
                                        radius: 0
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                        border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AE6F0EA"
                                        border.width: 1

                                        Text {
                                            id: kTxt2
                                            anchors.centerIn: parent
                                            text: modelData
                                            font.pixelSize: 11
                                            font.family: (theme && theme.monoFont) ? theme.monoFont : "Monospace"
                                            font.weight: Font.DemiBold
                                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        }
                                    }
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: modelData.desc
                                font.pixelSize: 12
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                                wrapMode: Text.WordWrap
                            }
                        }
                    }
                }
            }
        }

        // Bottom Hint
        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
            radius: 0
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: qsTr("Press Esc or ? to close")
            font.pixelSize: 11
            color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
        }
    }
}
