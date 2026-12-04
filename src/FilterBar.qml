import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: filterBar
    height: 40

    // Public API for external shortcut focus & clearing
    function focusSearch() {
        searchInput.forceActiveFocus();
        searchInput.selectAll();
    }

    function clearSearch() {
        searchInput.text = "";
        if (proxyModel) proxyModel.filterText = "";
    }

    function clearOrUnfocus() {
        if (searchInput.activeFocus || searchInput.text.length > 0) {
            clearSearch();
            searchInput.focus = false;
        }
    }

    property int selectionCount: 0
    signal batchExportRequested()
    signal batchDeleteRequested()
    signal clearSelectionRequested()

    RowLayout {
        anchors.fill: parent
        spacing: 5

        // -------------------------------------------------------------
        // 1. 实时搜索输入框 (支持快捷键 / 聚焦，紧凑自适应宽度)
        // -------------------------------------------------------------
        Rectangle {
            id: searchBox
            Layout.fillWidth: true
            Layout.minimumWidth: 120
            Layout.preferredWidth: 180
            Layout.maximumWidth: 260
            Layout.preferredHeight: 30
            radius: 0
            color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26"
            border.width: searchInput.activeFocus ? 1.5 : 1
            border.color: searchInput.activeFocus ?
                          ((theme && theme.accent) ? theme.accent : "#7daea3") :
                          ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#3dffffff")

            Behavior on border.color { ColorAnimation { duration: 150 } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 6
                spacing: 6

                // 搜索矢量图标
                AppIcon {
                    name: "search"
                    size: 14
                    tint: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#CBD5E1"
                }

                TextInput {
                    id: searchInput
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    verticalAlignment: TextInput.AlignVCenter
                    font.family: theme.uiFont
                    font.pixelSize: 12
                    renderType: Text.NativeRendering
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                    selectByMouse: true
                    clip: true

                    // Placeholder Text
                    Text {
                        anchors.fill: parent
                        verticalAlignment: Text.AlignVCenter
                        text: qsTr("Search accounts...")
                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#CBD5E1"
                        font.family: theme.uiFont
                        font.pixelSize: 12
                        renderType: Text.NativeRendering
                        visible: !searchInput.text && !searchInput.activeFocus
                    }

                    onTextChanged: {
                        if (proxyModel) proxyModel.filterText = text;
                    }

                    Keys.onEscapePressed: {
                        searchInput.text = "";
                        if (proxyModel) proxyModel.filterText = "";
                        searchInput.focus = false;
                    }
                }

                // 清空搜索按钮
                Rectangle {
                    id: btnClear
                    visible: searchInput.text.length > 0
                    width: 16
                    height: 16
                    radius: 0
                    color: clearMouse.containsMouse ?
                           ((theme && theme.surface3) ? theme.surface3 : "#3c3836") : "transparent"

                    AppIcon {
                        anchors.centerIn: parent
                        name: "close"
                        size: 11
                        tint: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#CBD5E1"
                    }

                    MouseArea {
                        id: clearMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            filterBar.clearSearch();
                            searchInput.forceActiveFocus();
                        }
                    }
                }

                // 快捷键提示徽章 '/'
                Rectangle {
                    visible: !searchInput.activeFocus && searchInput.text.length === 0
                    width: 16
                    height: 16
                    radius: 0
                    color: (theme && theme.surface3) ? theme.surface3 : "#3c3836"
                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                    border.width: 1

                    Text {
                        anchors.centerIn: parent
                        text: "/"
                        font.family: theme.monoFont
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        renderType: Text.NativeRendering
                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#CBD5E1"
                    }
                }
            }
        }

        // -------------------------------------------------------------
        // 2. 状态筛选下拉菜单 (全部 / 可用 / 充足 / 告急 / 枯竭)
        // -------------------------------------------------------------
        ComboBox {
            id: statusCombo
            Layout.preferredWidth: 112
            Layout.preferredHeight: 28
            textRole: "label"
            valueRole: "key"
            property string activeKey: proxyModel ? proxyModel.statusTab : "all"
            property bool isFiltered: activeKey !== "all"

            model: [
                { key: "all", label: qsTr("Status: All"), dot: (theme && theme.accent) ? theme.accent : "#7daea3" },
                { key: "usable", label: qsTr("Status: Usable"), dot: (theme && theme.accent) ? theme.accent : "#7daea3" },
                { key: "plentiful", label: qsTr("Status: Plentiful"), dot: (theme && theme.goodText) ? theme.goodText : "#5fc97f" },
                { key: "warning", label: qsTr("Status: Warning"), dot: (theme && theme.warningText) ? theme.warningText : "#ffc27a" },
                { key: "exhausted", label: qsTr("Status: Exhausted"), dot: (theme && theme.dangerText) ? theme.dangerText : "#ff5f4a" }
            ]

            currentIndex: {
                for (var i = 0; i < model.length; ++i) {
                    if (model[i].key === activeKey) return i;
                }
                return 0;
            }

            onActivated: function(idx) {
                if (proxyModel && idx >= 0 && idx < model.length) {
                    proxyModel.statusTab = model[idx].key;
                }
            }

            indicator: Text {
                x: statusCombo.width - width - 8
                y: statusCombo.topPadding + (statusCombo.availableHeight - height) / 2
                text: "▼"
                font.pixelSize: 8
                color: statusCombo.isFiltered ?
                       ((theme && theme.accentText) ? theme.accentText : "#FFFFFF") :
                       ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF")
            }

            background: Rectangle {
                color: statusCombo.isFiltered ?
                       ((theme && theme.surface3) ? theme.surface3 : "#3c3836") :
                       (statusCombo.hovered ?
                           ((theme && theme.surface3) ? theme.surface3 : "#2a2b36") :
                           ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26"))
                radius: 0
                border.width: 1
                border.color: (statusCombo.isFiltered || statusCombo.popup.visible || statusCombo.hovered) ?
                              ((theme && theme.accent) ? theme.accent : "#7daea3") :
                              ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#3dffffff")
            }

            contentItem: Text {
                leftPadding: 8
                rightPadding: 20
                text: statusCombo.displayText
                font.family: theme.uiFont
                font.pixelSize: 11
                font.bold: statusCombo.isFiltered
                renderType: Text.NativeRendering
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
                color: statusCombo.isFiltered ?
                       ((theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#FFFFFF")) :
                       ((theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#CBD5E1")
            }

            delegate: ItemDelegate {
                width: statusCombo.width
                height: 28
                highlighted: statusCombo.highlightedIndex === index
                contentItem: RowLayout {
                    spacing: 6
                    Rectangle {
                        width: 5
                        height: 5
                        radius: 0
                        color: modelData.dot
                    }
                    Text {
                        Layout.fillWidth: true
                        text: modelData.label
                        font.family: theme.uiFont
                        font.pixelSize: 11
                        font.bold: statusCombo.currentIndex === index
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
                    statusCombo.currentIndex = index;
                    statusCombo.activated(index);
                    statusCombo.popup.close();
                }
            }

            popup: Popup {
                y: statusCombo.height + 2
                width: statusCombo.width
                implicitHeight: Math.min(200, contentItem.contentHeight + 4)
                padding: 2
                contentItem: ListView {
                    clip: true
                    implicitHeight: contentHeight
                    model: statusCombo.delegateModel
                    currentIndex: statusCombo.highlightedIndex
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

        // -------------------------------------------------------------
        // 2.5. 账号类别筛选下拉菜单 (全部 / 付费 PRO / 学生 PRO / 免费 PRO / FREE)
        // -------------------------------------------------------------
        ComboBox {
            id: tierCombo
            Layout.preferredWidth: 116
            Layout.preferredHeight: 28
            textRole: "label"
            valueRole: "key"
            property string activeTierKey: proxyModel ? proxyModel.tierFilter : ""
            property bool isFiltered: activeTierKey.length > 0

            model: [
                { key: "", label: qsTr("Tier: All"), color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF", textCol: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#CBD5E1" },
                { key: "PAID_PRO", label: qsTr("Tier: Paid Pro"), color: (theme && theme.mode === "light") ? "#D97706" : "#F59E0B", textCol: (theme && theme.mode === "light") ? "#B45309" : "#FBBF24" },
                { key: "STUDENT_PRO", label: qsTr("Tier: Student Pro"), color: (theme && theme.mode === "light") ? "#D97706" : "#F59E0B", textCol: (theme && theme.mode === "light") ? "#B45309" : "#FBBF24" },
                { key: "FREE_PRO", label: qsTr("Tier: Free Pro"), color: (theme && theme.mode === "light") ? "#0284C7" : "#22D3EE", textCol: (theme && theme.mode === "light") ? "#0369A1" : "#67E8F9" },
                { key: "FREE", label: qsTr("Tier: Free"), color: (theme && theme.mode === "light") ? "#6B7280" : "#9CA3AF", textCol: (theme && theme.mode === "light") ? "#4B5563" : "#D1D5DB" }
            ]

            currentIndex: {
                for (var i = 0; i < model.length; ++i) {
                    if (model[i].key === activeTierKey) return i;
                }
                return 0;
            }

            readonly property var curItem: (currentIndex >= 0 && currentIndex < model.length) ? model[currentIndex] : model[0]

            onActivated: function(idx) {
                if (proxyModel && idx >= 0 && idx < model.length) {
                    proxyModel.tierFilter = model[idx].key;
                }
            }

            indicator: Text {
                x: tierCombo.width - width - 8
                y: tierCombo.topPadding + (tierCombo.availableHeight - height) / 2
                text: "▼"
                font.pixelSize: 8
                color: tierCombo.isFiltered ? tierCombo.curItem.textCol :
                       ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF")
            }

            background: Rectangle {
                color: tierCombo.isFiltered ?
                       Qt.alpha(tierCombo.curItem.color, 0.20) :
                       (tierCombo.hovered ?
                           ((theme && theme.surface3) ? theme.surface3 : "#2a2b36") :
                           ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26"))
                radius: 0
                border.width: 1
                border.color: tierCombo.isFiltered ?
                              tierCombo.curItem.color :
                              ((tierCombo.popup.visible || tierCombo.hovered) ?
                                  ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                  ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#3dffffff"))
            }

            contentItem: Text {
                leftPadding: 8
                rightPadding: 20
                text: tierCombo.displayText
                font.family: theme.monoFont
                font.pixelSize: 11
                font.weight: tierCombo.isFiltered ? Font.Bold : Font.DemiBold
                renderType: Text.NativeRendering
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
                color: tierCombo.isFiltered ? tierCombo.curItem.textCol :
                       ((theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#CBD5E1")
            }

            delegate: ItemDelegate {
                width: tierCombo.width
                height: 28
                highlighted: tierCombo.highlightedIndex === index
                contentItem: RowLayout {
                    spacing: 6
                    Rectangle {
                        width: 5
                        height: 5
                        radius: 0
                        color: modelData.color
                    }
                    Text {
                        Layout.fillWidth: true
                        text: modelData.label
                        font.family: theme.monoFont
                        font.pixelSize: 11
                        font.weight: tierCombo.currentIndex === index ? Font.Bold : Font.DemiBold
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
                    tierCombo.currentIndex = index;
                    tierCombo.activated(index);
                    tierCombo.popup.close();
                }
            }

            popup: Popup {
                y: tierCombo.height + 2
                width: tierCombo.width
                implicitHeight: Math.min(200, contentItem.contentHeight + 4)
                padding: 2
                contentItem: ListView {
                    clip: true
                    implicitHeight: contentHeight
                    model: tierCombo.delegateModel
                    currentIndex: tierCombo.highlightedIndex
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

        // 弹性占位空间
        Item {
            Layout.fillWidth: true
        }

        // -------------------------------------------------------------
        // 3. 动态过滤数量徽章 (filteredCount / totalCount)
        // -------------------------------------------------------------
        Rectangle {
            implicitWidth: counterText.implicitWidth + 10
            Layout.preferredHeight: 28
            radius: 0
            color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26"
            border.width: 1
            border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#14ffffff"

            RowLayout {
                id: counterText
                anchors.centerIn: parent
                spacing: 2

                Text {
                    text: proxyModel ? proxyModel.filteredCount : 0
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.accent) ? theme.accent : "#7daea3"
                }
                Text {
                    text: " / " + (proxyModel ? proxyModel.totalCount : 0)
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    renderType: Text.NativeRendering
                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#9CA3AF"
                }
            }
        }
    }
}
