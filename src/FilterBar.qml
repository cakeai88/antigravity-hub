import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: filterBar
    height: 30

    // Modal guard & dismissal for Main.qml
    readonly property bool isModalOpen: (statusCombo.popup && statusCombo.popup.visible) ||
                                        (tierCombo.popup && tierCombo.popup.visible)
    function closeModals() {
        if (statusCombo.popup && statusCombo.popup.visible) statusCombo.popup.close();
        if (tierCombo.popup && tierCombo.popup.visible) tierCombo.popup.close();
    }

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

    function normalizeTierFilter(rawTier) {
        if (!rawTier) return "";
        if (rawTier === "ULTRA" || rawTier === "20x_ultra") return "20x_ultra";
        if (rawTier === "PAID_PRO" || rawTier === "STUDENT_PRO" || rawTier === "PRO") return "PRO";
        if (rawTier === "FREE_PRO" || rawTier === "FREE") return "FREE";
        return rawTier;
    }

    RowLayout {
        anchors.fill: parent
        spacing: 6

        // -------------------------------------------------------------
        // 1. Live Search Input (30px high, / hint & x clear button)
        // -------------------------------------------------------------
        Rectangle {
            id: searchBox
            Layout.fillWidth: true
            Layout.minimumWidth: 200
            Layout.preferredHeight: 30
            radius: 0
            color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"
            border.width: 1
            border.color: searchInput.activeFocus ?
                          ((theme && theme.focusRing) ? theme.focusRing : ((theme && theme.accent) ? theme.accent : "#34D399")) :
                          ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38ECF2EE")

            Behavior on border.color { ColorAnimation { duration: 150 } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 6
                spacing: 6

                AppIcon {
                    name: "search"
                    size: 14
                    tint: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                }

                TextInput {
                    id: searchInput
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    verticalAlignment: TextInput.AlignVCenter
                    font.family: theme.uiFont
                    font.pixelSize: 12
                    renderType: Text.NativeRendering
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
                    selectByMouse: true
                    clip: true

                    Text {
                        anchors.fill: parent
                        verticalAlignment: Text.AlignVCenter
                        text: qsTr("Search accounts...")
                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                        font.family: theme.uiFont
                        font.pixelSize: 12
                        renderType: Text.NativeRendering
                        visible: !searchInput.text && !searchInput.activeFocus
                    }

                    onTextChanged: {
                        if (proxyModel) proxyModel.filterText = text;
                    }
                }

                // Clear Search Button
                Rectangle {
                    id: btnClear
                    visible: searchInput.text.length > 0
                    width: 16
                    height: 16
                    radius: 0
                    color: clearMouse.containsMouse ?
                           ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") : "transparent"

                    AppIcon {
                        anchors.centerIn: parent
                        name: "close"
                        size: 11
                        tint: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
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

                // Shortcut Hint Badge '/'
                Rectangle {
                    visible: !searchInput.activeFocus && searchInput.text.length === 0
                    width: 16
                    height: 16
                    radius: 0
                    color: (theme && theme.surface3) ? theme.surface3 : "#1C2E27"
                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1aECF2EE"
                    border.width: 1

                    Text {
                        anchors.centerIn: parent
                        text: "/"
                        font.family: theme.monoFont
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        renderType: Text.NativeRendering
                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                    }
                }
            }
        }

        // -------------------------------------------------------------
        // 2. Status Filter Dropdown (138px x 30px)
        // -------------------------------------------------------------
        ComboBox {
            id: statusCombo
            objectName: "statusCombo"
            Layout.preferredWidth: 138
            Layout.preferredHeight: 30
            activeFocusOnTab: true
            textRole: "label"
            valueRole: "key"
            property string activeKey: proxyModel ? proxyModel.statusTab : "all"
            property bool isFiltered: activeKey !== "all"

            model: [
                { key: "all", label: qsTr("Status: All"), dot: (theme && theme.accent) ? theme.accent : "#34D399" },
                { key: "usable", label: qsTr("Status: Usable"), dot: (theme && theme.accent) ? theme.accent : "#34D399" },
                { key: "plentiful", label: qsTr("Status: Plentiful"), dot: (theme && theme.goodText) ? theme.goodText : "#6EE7B7" },
                { key: "warning", label: qsTr("Status: Warning"), dot: (theme && theme.warningText) ? theme.warningText : "#FCD34D" },
                { key: "exhausted", label: qsTr("Status: Exhausted"), dot: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5" },
                { key: "blocked", label: qsTr("Status: Blocked"), dot: (theme && theme.danger) ? theme.danger : "#F87171" }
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
                       ((theme && theme.accentText) ? theme.accentText : "#ECF2EE") :
                       ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4")
            }

            background: Rectangle {
                color: statusCombo.isFiltered ?
                       ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                       (statusCombo.hovered ?
                           ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                           ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"))
                radius: 0
                border.width: 1
                border.color: statusCombo.activeFocus ?
                              ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                              ((statusCombo.isFiltered || statusCombo.popup.visible || statusCombo.hovered) ?
                                  ((theme && theme.accent) ? theme.accent : "#34D399") :
                                  ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38ECF2EE"))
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
                       ((theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#ECF2EE")) :
                       ((theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1")
            }

            delegate: ItemDelegate {
                width: statusCombo.popup.width - 4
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
                y: statusCombo.height + 2
                width: Math.max(statusCombo.width, 144)
                implicitHeight: Math.min(220, contentItem.contentHeight + 4)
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
                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"
                    border.color: (theme && theme.accent) ? theme.accent : "#34D399"
                    border.width: 1
                    radius: 0
                }
            }
        }

        // -------------------------------------------------------------
        // 3. Simplified Tier Filter Dropdown (132px x 30px: ALL / 20x_ultra / PRO / FREE)
        // -------------------------------------------------------------
        ComboBox {
            id: tierCombo
            objectName: "tierCombo"
            Layout.preferredWidth: 132
            Layout.preferredHeight: 30
            activeFocusOnTab: true
            textRole: "label"
            valueRole: "key"
            property string activeTierKey: filterBar.normalizeTierFilter(proxyModel ? proxyModel.tierFilter : "")
            property bool isFiltered: activeTierKey.length > 0

            model: [
                { key: "", label: qsTr("Tier: All"), color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4", textCol: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1" },
                { key: "20x_ultra", label: qsTr("20x ULTRA"), color: (theme && theme.mode === "light") ? "#B45309" : "#FDE68A", textCol: (theme && theme.mode === "light") ? "#78350F" : "#FDE68A" },
                { key: "PRO", label: qsTr("PRO"), color: (theme && theme.mode === "light") ? "#D97706" : "#FCD34D", textCol: (theme && theme.mode === "light") ? "#92400E" : "#FCD34D" },
                { key: "FREE", label: qsTr("FREE"), color: (theme && theme.mode === "light") ? "#64748B" : "#CBD5E1", textCol: (theme && theme.mode === "light") ? "#334155" : "#CBD5E1" }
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
                       ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4")
            }

            background: Rectangle {
                color: tierCombo.isFiltered ?
                       Qt.alpha(tierCombo.curItem.color, 0.20) :
                       (tierCombo.hovered ?
                           ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                           ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"))
                radius: 0
                border.width: 1
                border.color: tierCombo.activeFocus ?
                              ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                              (tierCombo.isFiltered ?
                                  tierCombo.curItem.color :
                                  ((tierCombo.popup.visible || tierCombo.hovered) ?
                                      ((theme && theme.accent) ? theme.accent : "#34D399") :
                                      ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38ECF2EE")))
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
                       ((theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1")
            }

            delegate: ItemDelegate {
                width: tierCombo.popup.width - 4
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
                y: tierCombo.height + 2
                width: Math.max(tierCombo.width, 136)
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
                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"
                    border.color: (theme && theme.accent) ? theme.accent : "#34D399"
                    border.width: 1
                    radius: 0
                }
            }
        }

        // -------------------------------------------------------------
        // 4. Pool Readiness & Filtered Count Pill (G:X C:Y · shown/total)
        // -------------------------------------------------------------
        Rectangle {
            id: poolCountPill
            objectName: "poolCountPill"
            implicitWidth: counterText.implicitWidth + 14
            Layout.preferredHeight: 30
            radius: 0
            color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#162620"
            border.width: 1
            border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1aECF2EE"

            readonly property int gReady: (accountModel && typeof accountModel.geminiReadyCount !== "undefined") ? accountModel.geminiReadyCount : 0
            readonly property int cReady: (accountModel && typeof accountModel.claudeReadyCount !== "undefined") ? accountModel.claudeReadyCount : 0
            readonly property int shownCount: proxyModel ? proxyModel.filteredCount : 0
            readonly property int allCount: proxyModel ? proxyModel.totalCount : 0

            RowLayout {
                id: counterText
                anchors.centerIn: parent
                spacing: 4

                Text {
                    text: "G:" + poolCountPill.gReady
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.goodText) ? theme.goodText : "#6EE7B7"
                }
                Text {
                    text: "C:" + poolCountPill.cReady
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.accentText) ? theme.accentText : "#34D399"
                }
                Text {
                    text: "·"
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    renderType: Text.NativeRendering
                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                }
                Text {
                    text: poolCountPill.shownCount + "/" + poolCountPill.allCount
                    font.family: theme.monoFont
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#ECF2EE"
                }
            }

            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                ToolTip.visible: containsMouse
                ToolTip.text: qsTr("Gemini ready %1 / Claude ready %2 · Showing %3 of %4")
                              .arg(poolCountPill.gReady)
                              .arg(poolCountPill.cReady)
                              .arg(poolCountPill.shownCount)
                              .arg(poolCountPill.allCount)
            }
        }
    }
}
