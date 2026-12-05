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

    x: Math.round(((parent ? parent.width : 640) - width) / 2)
    y: Math.round(((parent ? parent.height : 496) - height) / 2)
    width: Math.min(540, (parent ? parent.width : 640) - 32)
    height: Math.min(implicitHeight, (parent ? parent.height : 496) - 40)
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
                                        ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#34D399")

    background: Rectangle {
        color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162620"
        radius: 0
        border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AECF2EE"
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
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
                }

                Text {
                    text: qsTr("Quick reference for keyboard navigation and actions")
                    font.pixelSize: 11
                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                }
            }

            Button {
                Layout.preferredWidth: 28
                Layout.preferredHeight: 28
                flat: true
                background: Rectangle {
                    color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") : "transparent"
                    radius: 0
                    border.color: parent.visualFocus ? root.focusColor : "transparent"
                    border.width: 1
                }
                contentItem: AppIcon {
                    name: "close"
                    size: 13
                    tint: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                }
                onClicked: root.close()
            }
        }

        // Horizontal Separator
        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AECF2EE"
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

            RowLayout {
                id: cheatRow
                width: cheatScroll.availableWidth
                spacing: 20

                // Left Column: Navigation
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    spacing: 10

                    Text {
                        text: qsTr("Navigation")
                        font.pixelSize: 11
                        font.weight: Font.Bold
                        font.capitalization: Font.AllUppercase
                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#34D399"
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
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#111C18"
                                        border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AECF2EE"
                                        border.width: 1

                                        Text {
                                            id: kTxt
                                            anchors.centerIn: parent
                                            text: modelData
                                            font.pixelSize: 11
                                            font.family: (theme && theme.monoFont) ? theme.monoFont : "Monospace"
                                            font.weight: Font.DemiBold
                                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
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
                    color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AECF2EE"
                    radius: 0
                }

                // Right Column: Actions
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    spacing: 10

                    Text {
                        text: qsTr("Actions")
                        font.pixelSize: 11
                        font.weight: Font.Bold
                        font.capitalization: Font.AllUppercase
                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#34D399"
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
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#111C18"
                                        border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1AECF2EE"
                                        border.width: 1

                                        Text {
                                            id: kTxt2
                                            anchors.centerIn: parent
                                            text: modelData
                                            font.pixelSize: 11
                                            font.family: (theme && theme.monoFont) ? theme.monoFont : "Monospace"
                                            font.weight: Font.DemiBold
                                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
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
            color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AECF2EE"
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
