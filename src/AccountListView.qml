import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: accountListView

    // =========================================================================
    // 0. 响应式共享列几何常数 (Strict Header-Data Row Synchronization)
    //    22px 固定开销 = 外框 2 + 左边距 8 + 右边距 8 + 4 条 1px 竖向分割线
    //    594px 最小列总宽 + 22px = 616px (640px 最小/默认窗口，手动拉伸全屏自适应)
    // =========================================================================
    readonly property int availColsWidth: Math.max(594, Math.floor(width) - 22)
    readonly property int extraColsWidth: Math.max(0, availColsWidth - 594)
    readonly property int extraAccWidth: Math.round(extraColsWidth * 0.24)
    readonly property int extraGeminiWidth: Math.round(extraColsWidth * 0.38)
    readonly property int extraClaudeWidth: Math.max(0, extraColsWidth - extraAccWidth - extraGeminiWidth)

    readonly property int colCheckWidth: 22
    readonly property int colIndexWidth: 22
    readonly property int colTierWidth: 66
    readonly property int colAccountWidth: 112 + extraAccWidth
    readonly property int colGeminiWidth: 159 + extraGeminiWidth
    readonly property int colClaudeWidth: 159 + extraClaudeWidth
    readonly property int colActionWidth: 54
    readonly property int rowHeight: 42
    readonly property int pageSize: 20
    readonly property int pageCount: Math.max(1, Math.ceil(listView.count / pageSize))
    readonly property int currentPage: Math.min(pageCount - 1, Math.floor((listView.contentY + 1) / (rowHeight * pageSize)))
    function gotoPage(p) {
        var pg = Math.max(0, Math.min(pageCount - 1, p));
        listView.positionViewAtIndex(pg * pageSize, ListView.Beginning);
    }

    // Modal guard & dismissal for Main.qml
    readonly property bool isModalOpen: deleteConfirmDialog.visible
    function closeModals() {
        if (deleteConfirmDialog.visible) deleteConfirmDialog.close();
    }

    property int dragFromIndex: -1
    property int dragTargetRow: -1
    property bool dragInsertBefore: true
    property string dragAccountName: ""
    property real dragCursorX: 0
    property real dragCursorY: 0

    function startRowDrag(idx, name, sourceItem, mouseX, mouseY) {
        if (proxyModel && proxyModel.sortField !== "default") {
            proxyModel.setSortRule("default", Qt.DescendingOrder);
        }
        dragFromIndex = idx;
        dragTargetRow = idx;
        dragInsertBefore = true;
        dragAccountName = name;
        listView.interactive = false;

        var posInList = sourceItem.mapToItem(listView, mouseX, mouseY);
        dragCursorX = posInList.x;
        dragCursorY = posInList.y;
    }

    function updateRowDrag(sourceItem, mouseX, mouseY) {
        if (dragFromIndex < 0) return;

        var posInList = sourceItem.mapToItem(listView, mouseX, mouseY);
        dragCursorX = posInList.x;
        dragCursorY = posInList.y;

        var posInContent = sourceItem.mapToItem(listView.contentItem, mouseX, mouseY);
        var clampedY = Math.max(0, Math.min(listView.contentHeight - 1, posInContent.y));

        var targetRow = Math.floor(clampedY / rowHeight);
        targetRow = Math.max(0, Math.min(listView.count - 1, targetRow));

        var yInRow = clampedY - (targetRow * rowHeight);
        var insertBefore = (yInRow < rowHeight / 2);

        dragTargetRow = targetRow;
        dragInsertBefore = insertBefore;
    }

    function finishRowDrag() {
        listView.interactive = true;
        var fromIdx = dragFromIndex;
        var targetRow = dragTargetRow;
        var insertBefore = dragInsertBefore;

        dragFromIndex = -1;
        dragTargetRow = -1;

        if (fromIdx >= 0 && targetRow >= 0) {
            executeReorder(fromIdx, targetRow, insertBefore);
        }
    }

    function cancelRowDrag() {
        listView.interactive = true;
        dragFromIndex = -1;
        dragTargetRow = -1;
    }

    function executeReorder(fromIdx, targetRow, insertBefore) {
        if (fromIdx < 0 || targetRow < 0 || !proxyModel) return;

        var visibleCount = proxyModel.rowCount();
        if (fromIdx >= visibleCount || targetRow >= visibleCount) return;

        var targetSlot = insertBefore ? targetRow : targetRow + 1;
        if (targetSlot === fromIdx || targetSlot === fromIdx + 1) return;

        var destIndex = (fromIdx < targetSlot) ? (targetSlot - 1) : targetSlot;
        reorderVisibleRow(fromIdx, destIndex);
    }

    function reorderVisibleRow(fromIdx, toIdx) {
        if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx || !proxyModel) return;
        var visibleCount = proxyModel.rowCount();
        if (fromIdx >= visibleCount || toIdx >= visibleCount) return;

        var visibleEmails = [];
        for (var i = 0; i < visibleCount; ++i) {
            var acc = proxyModel.getFilteredAccount(i);
            if (acc && acc.email) visibleEmails.push(acc.email);
        }
        if (fromIdx >= visibleEmails.length || toIdx >= visibleEmails.length) return;

        var movedEmail = visibleEmails.splice(fromIdx, 1)[0];
        visibleEmails.splice(toIdx, 0, movedEmail);

        var visibleSet = {};
        for (var j = 0; j < visibleEmails.length; ++j) visibleSet[visibleEmails[j]] = true;

        var fullOrder = [];
        var total = accountModel ? accountModel.rowCount() : 0;
        var visPtr = 0;
        for (var k = 0; k < total; ++k) {
            var fullAcc = accountModel.getAccount(k);
            var e = fullAcc ? fullAcc.email : "";
            if (!e) continue;
            if (visibleSet[e]) {
                fullOrder.push(visibleEmails[visPtr++]);
            } else {
                fullOrder.push(e);
            }
        }
        if (proxyModel.sortField !== "default") {
            proxyModel.setSortRule("default", Qt.DescendingOrder);
        }
        if (typeof backendController !== "undefined" && backendController) {
            backendController.reorderAccounts(fullOrder);
        } else if (typeof backend !== "undefined" && backend) {
            backend.reorderAccounts(fullOrder);
        }
    }

    // 账号配额统计计数 (供底部状态栏与筛选器消费)
    readonly property int availableCount: {
        if (!accountModel) return 0;
        var count = 0;
        var total = (typeof accountModel.rowCount === "function") ? accountModel.rowCount() : (accountModel.count || 0);
        for (var i = 0; i < total; ++i) {
            var acc = (typeof accountModel.getAccount === "function") ? accountModel.getAccount(i) : (accountModel.get ? accountModel.get(i) : null);
            if (acc && !acc.isBlocked && (acc.gemini38QuotaW >= 0.01 || acc.claudeQuotaW >= 0.01 || acc.gemini4Quota >= 0.01)) {
                count++;
            }
        }
        return count;
    }
    readonly property int displayedCount: proxyModel ? proxyModel.filteredCount : listView.count

    // 自定义账号排序: 一键置顶操作
    function moveAccountToTop(email) {
        if (!email) return;
        var emails = [];
        emails.push(email);
        var total = (accountModel && typeof accountModel.count !== "undefined") ? accountModel.count :
                    (accountModel ? (typeof accountModel.rowCount === "function" ? accountModel.rowCount() : accountModel.totalAccounts) : 0);
        for (var i = 0; i < total; ++i) {
            var acc = (typeof accountModel.getAccount === "function") ? accountModel.getAccount(i) :
                      (typeof accountModel.get === "function" ? accountModel.get(i) : null);
            var e = acc ? acc.email : "";
            if (e && e !== email) emails.push(e);
        }
        if (proxyModel && proxyModel.sortField !== "default") {
            proxyModel.setSortRule("default", Qt.DescendingOrder);
        }
        if (typeof backendController !== "undefined" && backendController) {
            backendController.reorderAccounts(emails);
        } else if (typeof backend !== "undefined" && backend) {
            backend.reorderAccounts(emails);
        }
    }

    // 选中的账号集合 (维护当前勾选账号列表)
    property var selectedEmails: ({})
    property int selectedCount: Object.keys(selectedEmails).length

    signal selectionChanged(int count)

    function selectAllVisible() {
        if (!proxyModel) return;
        var count = proxyModel.rowCount();
        var newSelected = {};
        for (var i = 0; i < count; ++i) {
            var acc = proxyModel.getFilteredAccount(i);
            if (acc && acc.email) {
                newSelected[acc.email] = true;
            }
        }
        selectedEmails = newSelected;
        selectionChanged(Object.keys(selectedEmails).length);
    }

    function clearSelection() {
        selectedEmails = ({});
        selectionChanged(0);
    }

    function toggleSelectRow(email) {
        var cur = Object.assign({}, selectedEmails);
        if (cur[email]) {
            delete cur[email];
        } else {
            cur[email] = true;
        }
        selectedEmails = cur;
        selectionChanged(Object.keys(selectedEmails).length);
    }

    // 快捷键列表导航方法 (供 Main.qml 全局快捷键调用)
    function selectNext() {
        if (listView.count === 0) return;
        var nextIdx = Math.min(listView.currentIndex + 1, listView.count - 1);
        listView.currentIndex = nextIdx;
        listView.positionViewAtIndex(nextIdx, ListView.Contain);
    }

    function selectPrevious() {
        if (listView.count === 0) return;
        var prevIdx = Math.max(listView.currentIndex - 1, 0);
        listView.currentIndex = prevIdx;
        listView.positionViewAtIndex(prevIdx, ListView.Contain);
    }

    function activateCurrent() {
        if (listView.currentIndex >= 0 && listView.currentIndex < listView.count) {
            var acc = proxyModel.getFilteredAccount(listView.currentIndex);
            if (acc && acc.email && !acc.isActive && backend) {
                if (acc.regionRestricted && typeof backend.openRegionChange === "function") {
                    backend.openRegionChange(acc.email, acc.regionChangeUrl || "");
                } else {
                    backend.switchAccount(acc.email);
                }
            }
        }
    }

    // Compatibility aliases
    function selectNextRow() { selectNext(); }
    function selectPrevRow() { selectPrevious(); }
    function switchSelectedRow() { activateCurrent(); }

    // 配额颜色判定阈值逻辑 (Omarchy High-Contrast WCAG 规范)
    function getQuotaColor(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#CBD5E1";
        if (ratio <= 0.0001) return (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a";
        if (ratio >= 0.50) return (theme && theme.goodText && theme.goodText.charAt(0) === '#') ? theme.goodText : "#5fc97f";
        if (ratio >= 0.15) return (theme && theme.warningText && theme.warningText.charAt(0) === '#') ? theme.warningText : "#ffc27a";
        return (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a";
    }

    // 配额百分比整数格式化 (对齐 agy 规则：低于 1% 即 < 0.01 默认显示 0%，其余标准取整)
    function formatQuotaPct(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return "0%";
        var clamped = Math.max(0.0, Math.min(1.0, Number(ratio)));
        if (clamped < 0.01) return "0%";
        return Math.round(clamped * 100.0 + 1e-9) + "%";
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        // =============================================================
        // 表格总容器：带四周完整边框 (完美闭环 12。边上应该有边框)
        // =============================================================
        Rectangle {
            id: tableWrap
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: 0
            color: "transparent"
            border.width: 1
            border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder :
                          ((theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline :
                          ((theme && theme.mode === "light") ? "#E5E7EB" : "#3dffffff"))
            clip: true

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0

                // =============================================================
                // 1. 固定表格表头行 (Table Header Row)
                // =============================================================
                Rectangle {
                    id: headerRow
                    Layout.fillWidth: true
                    Layout.preferredHeight: 30
                    radius: 0
                    color: (theme && theme.mode === "light") ?
                           ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#F8FAFC") :
                           ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26")
                    border.width: 0

                    Rectangle {
                        anchors.bottom: parent.bottom
                        anchors.left: parent.left
                        anchors.right: parent.right
                        height: 1
                        color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                    }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                spacing: 0

                // Col 1: 全选复选框
                Item {
                    Layout.preferredWidth: colCheckWidth
                    Layout.minimumWidth: colCheckWidth
                    Layout.maximumWidth: colCheckWidth
                    Layout.fillHeight: true
                    CheckBox {
                        anchors.centerIn: parent
                        implicitWidth: 20
                        implicitHeight: 20
                        padding: 0
                        checked: accountListView.selectedCount > 0 &&
                                 proxyModel && (accountListView.selectedCount === proxyModel.rowCount())
                        onToggled: {
                            if (checked) {
                                accountListView.selectAllVisible();
                            } else {
                                accountListView.clearSelection();
                            }
                        }
                    }
                }

                // Col 2: # 序号 (支持点击按序号排序)
                Rectangle {
                    Layout.preferredWidth: colIndexWidth
                    Layout.minimumWidth: colIndexWidth
                    Layout.maximumWidth: colIndexWidth
                    Layout.fillHeight: true
                    color: "transparent"

                    RowLayout {
                        anchors.centerIn: parent
                        spacing: 2

                        Text {
                            text: "#"
                            font.family: theme.monoFont
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: (proxyModel && proxyModel.sortField === "index") ?
                                   ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                   ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF")
                        }

                        Text {
                            visible: proxyModel ? (proxyModel.sortField === "index") : false
                            text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                            color: (theme && theme.accent) ? theme.accent : "#7daea3"
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!proxyModel) return;
                            if (proxyModel.sortField !== "index") {
                                proxyModel.setSortRule("index", Qt.AscendingOrder);
                            } else if (proxyModel.sortOrder === Qt.AscendingOrder) {
                                proxyModel.setSortRule("index", Qt.DescendingOrder);
                            } else {
                                proxyModel.setSortRule("default", Qt.DescendingOrder);
                            }
                        }
                    }
                }

                // Hairline between Col 2 (#) and Col 3 (Tier)
                Rectangle {
                    width: 1
                    Layout.preferredWidth: 1
                    Layout.minimumWidth: 1
                    Layout.maximumWidth: 1
                    Layout.fillHeight: true
                    Layout.topMargin: 6
                    Layout.bottomMargin: 6
                    color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                }

                // Col 3: 账号类别 (付费 PRO / 免费 PRO / FREE，支持点击按等级排序)
                Rectangle {
                    Layout.preferredWidth: colTierWidth
                    Layout.minimumWidth: colTierWidth
                    Layout.maximumWidth: colTierWidth
                    Layout.fillHeight: true
                    color: "transparent"

                    RowLayout {
                        anchors.centerIn: parent
                        spacing: 2

                        Text {
                            text: qsTr("Tier")
                            font.family: theme.uiFont
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: (proxyModel && proxyModel.sortField === "tier") ?
                                   ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                   ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF")
                        }

                        Text {
                            visible: proxyModel ? (proxyModel.sortField === "tier") : false
                            text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                            color: (theme && theme.accent) ? theme.accent : "#7daea3"
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!proxyModel) return;
                            if (proxyModel.sortField !== "tier") {
                                proxyModel.setSortRule("tier", Qt.AscendingOrder);
                            } else if (proxyModel.sortOrder === Qt.AscendingOrder) {
                                proxyModel.setSortRule("tier", Qt.DescendingOrder);
                            } else {
                                proxyModel.setSortRule("default", Qt.DescendingOrder);
                            }
                        }
                    }
                }

                // Col 5: 账号 (支持点击按账号字母序排序，与数据行用户名左边缘 16px 对齐)
                Rectangle {
                    Layout.preferredWidth: colAccountWidth
                    Layout.minimumWidth: colAccountWidth
                    Layout.maximumWidth: colAccountWidth
                    Layout.fillHeight: true
                    color: "transparent"

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 6
                        spacing: 2

                        Text {
                            text: qsTr("Account")
                            font.family: theme.uiFont
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            elide: Text.ElideRight
                            color: (proxyModel && (proxyModel.sortField === "account" || proxyModel.sortField === "username")) ?
                                   ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                   ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF")
                        }

                        Text {
                            visible: proxyModel ? (proxyModel.sortField === "account" || proxyModel.sortField === "username") : false
                            text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                            color: (theme && theme.accent) ? theme.accent : "#7daea3"
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!proxyModel) return;
                            if (proxyModel.sortField !== "account") {
                                proxyModel.setSortRule("account", Qt.AscendingOrder);
                            } else if (proxyModel.sortOrder === Qt.AscendingOrder) {
                                proxyModel.setSortRule("account", Qt.DescendingOrder);
                            } else {
                                proxyModel.setSortRule("default", Qt.DescendingOrder);
                            }
                        }
                    }
                }

                // Hairline between Col 5 (Account) and Col 6 (Gemini)
                Rectangle {
                    width: 1
                    Layout.preferredWidth: 1
                    Layout.minimumWidth: 1
                    Layout.maximumWidth: 1
                    Layout.fillHeight: true
                    Layout.topMargin: 6
                    Layout.bottomMargin: 6
                    color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                }

                // Col 6: Gemini 官方配额表头 (Pro 双轨 5H+W / FREE 单轨 W)
                Rectangle {
                    Layout.preferredWidth: colGeminiWidth
                    Layout.minimumWidth: colGeminiWidth
                    Layout.maximumWidth: colGeminiWidth
                    Layout.fillHeight: true
                    color: "transparent"

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 6
                        spacing: 4

                        Text {
                            text: qsTr("Gemini")
                            font.family: theme.uiFont
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            elide: Text.ElideRight
                            color: (proxyModel && (proxyModel.sortField === "gemini38_w" || proxyModel.sortField === "gemini_w")) ?
                                   ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                   ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF")
                        }

                        Text {
                            visible: proxyModel ? (proxyModel.sortField === "gemini38_w" || proxyModel.sortField === "gemini_w") : false
                            text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                            color: (theme && theme.accent) ? theme.accent : "#7daea3"
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!proxyModel) return;
                            if (proxyModel.sortField !== "gemini38_w") {
                                proxyModel.setSortRule("gemini38_w", Qt.DescendingOrder);
                            } else if (proxyModel.sortOrder === Qt.DescendingOrder) {
                                proxyModel.setSortRule("gemini38_w", Qt.AscendingOrder);
                            } else {
                                proxyModel.setSortRule("default", Qt.DescendingOrder);
                            }
                        }
                    }
                }

                // Hairline between Col 6 and Col 7
                Rectangle {
                    width: 1
                    Layout.preferredWidth: 1
                    Layout.minimumWidth: 1
                    Layout.maximumWidth: 1
                    Layout.fillHeight: true
                    Layout.topMargin: 6
                    Layout.bottomMargin: 6
                    color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                }

                // Col 7: Claude 双维配额表头
                Rectangle {
                    Layout.preferredWidth: colClaudeWidth
                    Layout.minimumWidth: colClaudeWidth
                    Layout.maximumWidth: colClaudeWidth
                    Layout.fillHeight: true
                    color: "transparent"

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 6
                        spacing: 4

                        Text {
                            text: qsTr("Claude")
                            font.family: theme.uiFont
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            elide: Text.ElideRight
                            color: (proxyModel && proxyModel.sortField === "claude_w") ?
                                   ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                   ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF")
                        }

                        Text {
                            visible: proxyModel ? (proxyModel.sortField === "claude_w") : false
                            text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                            color: (theme && theme.accent) ? theme.accent : "#7daea3"
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!proxyModel) return;
                            if (proxyModel.sortField !== "claude_w") {
                                proxyModel.setSortRule("claude_w", Qt.DescendingOrder);
                            } else if (proxyModel.sortOrder === Qt.DescendingOrder) {
                                proxyModel.setSortRule("claude_w", Qt.AscendingOrder);
                            } else {
                                proxyModel.setSortRule("default", Qt.DescendingOrder);
                            }
                        }
                    }
                }

                // Hairline between Col 7 and Col 8
                Rectangle {
                    width: 1
                    Layout.preferredWidth: 1
                    Layout.minimumWidth: 1
                    Layout.maximumWidth: 1
                    Layout.fillHeight: true
                    Layout.topMargin: 6
                    Layout.bottomMargin: 6
                    color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                }

                // Col 8: 操作
                Item {
                    Layout.preferredWidth: colActionWidth
                    Layout.minimumWidth: colActionWidth
                    Layout.maximumWidth: colActionWidth
                    Layout.fillHeight: true
                    Text {
                        anchors.centerIn: parent
                        text: qsTr("Actions")
                        font.family: theme.uiFont
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        renderType: Text.NativeRendering
                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                    }
                }
            }
        }

        // =============================================================
        // 1.5. 渐进式批量操作工具栏 (Batch Action Bar - selectedCount > 0 时显式展开)
        // =============================================================
        Rectangle {
            id: batchActionBar
            visible: accountListView.selectedCount > 0
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? 36 : 0
            radius: 0
            color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a2c26"
            border.width: 1
            border.color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#7daea3"
            clip: true

            Behavior on Layout.preferredHeight { NumberAnimation { duration: 120 } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: 10

                // 选计数量提示
                RowLayout {
                    spacing: 6
                    Rectangle {
                        width: 6
                        height: 6
                        radius: 0
                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#7daea3"
                    }
                    Text {
                        text: qsTr("%n account(s) selected", "", accountListView.selectedCount)
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                    }
                }

                Item { Layout.fillWidth: true }

                // [导出所选]
                Rectangle {
                    height: 26
                    implicitWidth: btnExportText.implicitWidth + 20
                    radius: 0
                    color: exportMouse.containsMouse ?
                           ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#243c34") :
                           ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#142620")
                    border.width: 1
                    border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#3dffffff"

                    Text {
                        id: btnExportText
                        anchors.centerIn: parent
                        text: qsTr("Export Selected")
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                    }
                    MouseArea {
                        id: exportMouse
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        hoverEnabled: true
                        onClicked: {
                            var emails = Object.keys(accountListView.selectedEmails);
                            if (backend && typeof backend.exportSelectedAccounts === "function") {
                                backend.exportSelectedAccounts(emails);
                            } else if (backend && typeof backend.exportSelected === "function") {
                                backend.exportSelected(emails);
                            }
                        }
                    }
                }

                // [删除账号] (Danger 赤陶警示色)
                Rectangle {
                    height: 26
                    implicitWidth: btnDeleteText.implicitWidth + 20
                    radius: 0
                    color: deleteMouse.containsMouse ?
                           Qt.alpha((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a", 0.25) :
                           Qt.alpha((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a", 0.15)
                    border.width: 1
                    border.color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"

                    Text {
                        id: btnDeleteText
                        anchors.centerIn: parent
                        text: qsTr("Delete Selected")
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"
                    }
                    MouseArea {
                        id: deleteMouse
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        hoverEnabled: true
                        onClicked: deleteConfirmDialog.open()
                    }
                }

                // [取消选择]
                Rectangle {
                    height: 26
                    implicitWidth: btnCancelText.implicitWidth + 18
                    radius: 0
                    color: cancelMouse.containsMouse ?
                           ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#243c34") : "transparent"
                    border.width: 1
                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"

                    Text {
                        id: btnCancelText
                        anchors.centerIn: parent
                        text: qsTr("Clear Selection")
                        font.pixelSize: 11
                        color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#CBD5E1"
                    }
                    MouseArea {
                        id: cancelMouse
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        hoverEnabled: true
                        onClicked: accountListView.clearSelection()
                    }
                }
            }
        }

        // =============================================================
        // 2. 账号列表数据视图 (ListView bound to proxyModel)
        // =============================================================
        ListView {
            id: listView
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: proxyModel
            boundsBehavior: Flickable.StopAtBounds
            snapMode: ListView.SnapToItem

            ScrollBar.vertical: ScrollBar {
                id: listScrollBar
                // 对齐 omarchy-control AppScrollBar 范式：严格按真实视口溢出自动显隐，平时极简细轨，悬停与拖拽平滑加粗
                readonly property bool shouldShowScrollBar: listView.contentHeight > listView.height + 1
                policy: shouldShowScrollBar ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                visible: shouldShowScrollBar
                active: shouldShowScrollBar
                minimumSize: 0.06
                width: (listScrollBar.hovered || listScrollBar.pressed) ? 9 : 7
                padding: 1
                hoverEnabled: true
                contentItem: Rectangle {
                    implicitWidth: (listScrollBar.hovered || listScrollBar.pressed) ? 7 : 5
                    radius: 0
                    visible: listScrollBar.shouldShowScrollBar
                    color: listScrollBar.pressed ?
                           ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#7daea3") :
                           (listScrollBar.hovered ?
                               Qt.alpha((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#7daea3", 0.85) :
                               ((theme && theme.mode === "light") ?
                                   Qt.alpha((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#64748B", 0.55) :
                                   Qt.alpha((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#94A3B8", 0.58)))
                    Behavior on implicitWidth { NumberAnimation { duration: 100 } }
                }
                background: Rectangle {
                    implicitWidth: (listScrollBar.hovered || listScrollBar.pressed) ? 9 : 7
                    radius: 0
                    visible: listScrollBar.shouldShowScrollBar
                    color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#142620"
                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: 1
                        radius: 0
                        color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                    }
                }
            }

            // 空列表状态提示
            Item {
                anchors.centerIn: parent
                visible: listView.count === 0
                width: 260
                height: 120

                ColumnLayout {
                    anchors.centerIn: parent
                    spacing: 8

                    AppIcon {
                        Layout.alignment: Qt.AlignHCenter
                        name: "help"
                        size: 32
                        tint: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#bed6c9"
                    }

                    Text {
                        Layout.alignment: Qt.AlignHCenter
                        text: qsTr("No matching accounts found")
                        font.pixelSize: 13
                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#bed6c9"
                    }
                }
            }

            // ---------------------------------------------------------
            // 3. 账号行委托 (Account Row Delegate)
            // ---------------------------------------------------------
            delegate: Rectangle {
                id: rowDelegate
                width: listView.width
                height: accountListView.rowHeight
                radius: 0
                opacity: (accountListView.dragFromIndex === index) ? 0.35 : 1.0

                // 25 项 QML Role 绑定的直接消费
                property bool isRowActive: model.isActive || false
                property bool isRowBlocked: model.isBlocked || false
                property bool isRowSelected: false
                property bool isRowChecked: accountListView.selectedEmails[model.email] === true
                readonly property bool isManualLockedRow: (model.isActive || false) && ((model.manualLockRemaining || 0) > 0)
                readonly property bool isRowHovered: rowMouse.containsMouse ||
                    tierBadgeMouse.containsMouse ||
                    dragMouse.containsMouse ||
                    nameMouse.containsMouse ||
                    regionFlagMouse.containsMouse ||
                    pinTopMouse.containsMouse ||
                    rowCheckBox.hovered ||
                    btnSwitchMouse.containsMouse ||
                    btnRegionUnlockMouse.containsMouse ||
                    btnUnblockMouse.containsMouse ||
                    btnInUseMouse.containsMouse

                readonly property bool isUltraRow: Boolean(model.isUltra)

                // Marker 7: 严格固定屏幕行交替斑马律，Google AI Ultra 行叠加黄金底色
                readonly property color rowBgColor: (index % 2 === 0) ?
                    ((theme && theme.rowEven) ? theme.rowEven : "#1c1c1c") :
                    ((theme && theme.rowOdd) ? theme.rowOdd : "#32302f")

                readonly property color ultraBaseBg: (theme && theme.mode === "light") ?
                    (isRowActive ? "#FEF08A" : "#FEF3C7") :
                    Qt.tint(rowBgColor, Qt.alpha("#F59E0B", isRowActive ? 0.36 : 0.28))

                // 点击某个账号不变色：保持屏幕纯净与交替斑马纹，AI Ultra 账号凸显黄金背景
                color: {
                    if (isUltraRow) {
                        if (rowDelegate.isRowHovered) {
                            return (theme && theme.mode === "light") ? "#FDE68A" : Qt.tint(rowBgColor, Qt.alpha("#F59E0B", 0.44));
                        }
                        return ultraBaseBg;
                    }
                    if (rowDelegate.isRowHovered) {
                        return (theme && theme.surface3) ? theme.surface3 : "#3c3836";
                    }
                    return isRowActive ? Qt.tint(rowBgColor, Qt.alpha((theme && theme.accent) ? theme.accent : "#7daea3", 0.10)) : rowBgColor;
                }

                border.width: isUltraRow ? 1 : 0
                border.color: isUltraRow ?
                    ((theme && theme.mode === "light") ? "#D97706" : Qt.alpha("#FACC15", 0.55)) :
                    "transparent"

                // 拖拽排序顶部插入指示线 (Cyan/Accent 3px 对齐 Mac 原版 .drag-over-top)
                Rectangle {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    height: 3
                    radius: 0
                    z: 100
                    color: (theme && theme.accent) ? theme.accent : "#00F0FF"
                    visible: accountListView.dragTargetRow === index && accountListView.dragInsertBefore &&
                             (accountListView.dragFromIndex !== index || !accountListView.dragInsertBefore)
                }

                // 拖拽排序底部插入指示线 (Cyan/Accent 3px 对齐 Mac 原版 .drag-over-bottom)
                Rectangle {
                    anchors.bottom: parent.bottom
                    anchors.left: parent.left
                    anchors.right: parent.right
                    height: 3
                    radius: 0
                    z: 100
                    color: (theme && theme.accent) ? theme.accent : "#00F0FF"
                    visible: accountListView.dragTargetRow === index && !accountListView.dragInsertBefore &&
                             (accountListView.dragFromIndex !== index || accountListView.dragInsertBefore)
                }

                // Marker 7: 激活行左侧 3px 主题色指示竖条，AI Ultra 行常驻 3px 亮金竖条
                Rectangle {
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: 3
                    radius: 0
                    visible: isRowActive || isUltraRow
                    color: isUltraRow ?
                           ((theme && theme.mode === "light") ? "#D97706" : "#FACC15") :
                           ((theme && theme.accent) ? theme.accent : "#7daea3")
                    z: 2
                }

                Rectangle {
                    anchors.bottom: parent.bottom
                    anchors.left: parent.left
                    anchors.right: parent.right
                    height: 1
                    radius: 0
                    color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                }

                MouseArea {
                    id: rowMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: (accountListView.dragFromIndex === index) ? Qt.ClosedHandCursor : Qt.ArrowCursor
                    property real pressX: 0
                    property real pressY: 0
                    property bool isDragging: false

                    onPressed: function(mouse) {
                        pressX = mouse.x;
                        pressY = mouse.y;
                        isDragging = false;
                    }
                    onPositionChanged: function(mouse) {
                        if (!isDragging && (mouse.buttons & Qt.LeftButton)) {
                            if (Math.abs(mouse.y - pressY) > 5 || Math.abs(mouse.x - pressX) > 5) {
                                isDragging = true;
                                accountListView.startRowDrag(index, model.displayUsername || "", rowMouse, mouse.x, mouse.y);
                            }
                        }
                        if (isDragging) {
                            accountListView.updateRowDrag(rowMouse, mouse.x, mouse.y);
                        }
                    }
                    onReleased: function(mouse) {
                        if (isDragging) {
                            isDragging = false;
                            accountListView.finishRowDrag();
                        } else {
                            listView.currentIndex = index;
                        }
                    }
                    onCanceled: {
                        if (isDragging) {
                            isDragging = false;
                            accountListView.cancelRowDrag();
                        }
                    }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    spacing: 0

                    // -------------------------------------------------
                    // Col 1: 行复选框
                    // -------------------------------------------------
                    Item {
                        Layout.preferredWidth: colCheckWidth
                        Layout.minimumWidth: colCheckWidth
                        Layout.maximumWidth: colCheckWidth
                        Layout.fillHeight: true
                        CheckBox {
                            id: rowCheckBox
                            anchors.centerIn: parent
                            implicitWidth: 20
                            implicitHeight: 20
                            padding: 0
                            hoverEnabled: true
                            checked: rowDelegate.isRowChecked
                            onToggled: accountListView.toggleSelectRow(model.email)
                        }
                    }

                    // -------------------------------------------------
                    // Col 2: # 序号 (1-based, 纯白高对比)
                    // -------------------------------------------------
                    Item {
                        Layout.preferredWidth: colIndexWidth
                        Layout.minimumWidth: colIndexWidth
                        Layout.maximumWidth: colIndexWidth
                        Layout.fillHeight: true
                        Text {
                            anchors.centerIn: parent
                            text: model.accountIndex || (index + 1)
                            font.family: theme.monoFont
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                        }
                    }

                    // Hairline between Col 2 (#) and Col 3 (Tier)
                    Rectangle {
                        width: 1
                        Layout.preferredWidth: 1
                        Layout.minimumWidth: 1
                        Layout.maximumWidth: 1
                        Layout.fillHeight: true
                        Layout.topMargin: 6
                        Layout.bottomMargin: 6
                        radius: 0
                        color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                    }

                    // -------------------------------------------------
                    // Col 3: 独立显著账号类别列 (付费 PRO / 学生 PRO / 免费 PRO / FREE；能用 Gemini 4 Neon 一律黄金背景)
                    // -------------------------------------------------
                    Item {
                        Layout.preferredWidth: colTierWidth
                        Layout.minimumWidth: colTierWidth
                        Layout.maximumWidth: colTierWidth
                        Layout.fillHeight: true
                        clip: true

                        Rectangle {
                            id: tierBadge
                            readonly property bool isUltraBadge: Boolean(model.isUltra)
                            readonly property bool isGoldNeon: Boolean(model.hasNeon || model.isUltra)
                            readonly property bool isProRow: model.tier === "PAID_PRO" || model.tier === "STUDENT_PRO" || model.tier === "FREE_PRO"
                            anchors.centerIn: parent
                            width: isUltraBadge ? 62 : 56
                            height: 20
                            radius: 0
                            color: (isUltraBadge && model.tier !== "FREE") ?
                                   ((theme && theme.mode === "light") ? "#FACC15" : "#F59E0B") :
                                   ((isGoldNeon && model.tier !== "FREE") ?
                                       ((theme && theme.mode === "light") ? "#FEF3C7" : Qt.alpha("#F59E0B", 0.22)) :
                                       (isProRow ?
                                           ((theme && theme.mode === "light") ? "#E0F2FE" : Qt.alpha("#06B6D4", 0.18)) :
                                           ((theme && theme.mode === "light") ? "#F3F4F6" : Qt.alpha("#9CA3AF", 0.10))))
                            border.width: 1
                            border.color: (isUltraBadge && model.tier !== "FREE") ?
                                          ((theme && theme.mode === "light") ? "#92400E" : "#FEF08A") :
                                          ((isGoldNeon && model.tier !== "FREE") ?
                                              ((theme && theme.mode === "light") ? "#D97706" : "#F59E0B") :
                                              (isProRow ?
                                                  ((theme && theme.mode === "light") ? "#0284C7" : "#22D3EE") :
                                                  ((theme && theme.mode === "light") ? "#D1D5DB" : "#4B5563")))

                            Text {
                                anchors.centerIn: parent
                                text: (tierBadge.isUltraBadge && model.tier !== "FREE") ? qsTr("20x ULTRA") :
                                      (model.tier === "PAID_PRO" ? qsTr("Paid Pro") :
                                      (model.tier === "STUDENT_PRO" ? qsTr("Student Pro") :
                                      (model.tier === "FREE_PRO" ? ((model.hdyOnly || model.tierDisplay === "仅 HDY") ? qsTr("仅 HDY") : qsTr("Free Pro")) : qsTr("Free"))))
                                font.family: theme.monoFont
                                font.pixelSize: 10
                                font.weight: (model.tier === "FREE") ? Font.DemiBold : Font.Bold
                                renderType: Text.NativeRendering
                                color: (tierBadge.isUltraBadge && model.tier !== "FREE") ?
                                       "#1C1003" :
                                       ((tierBadge.isGoldNeon && model.tier !== "FREE") ?
                                           ((theme && theme.mode === "light") ? "#B45309" : "#FBBF24") :
                                           (tierBadge.isProRow ?
                                               ((theme && theme.mode === "light") ? "#0369A1" : "#67E8F9") :
                                               ((theme && theme.mode === "light") ? "#6B7280" : "#9CA3AF")))
                            }

                            MouseArea {
                                id: tierBadgeMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: tierBadge.isProRow ? Qt.PointingHandCursor : Qt.ArrowCursor
                                ToolTip.visible: containsMouse
                                ToolTip.text: {
                                    if (model.tier === "FREE") {
                                        return qsTr("Free account: Weekly quota only (no 5H limit)");
                                    }
                                    if (tierBadge.isUltraBadge) {
                                        return qsTr("Google AI Ultra (Gemini 4 Neon + Claude 5.5, click to cycle tier)");
                                    }
                                    var baseLbl = model.tier === "PAID_PRO" ? qsTr("Paid Pro") :
                                                  (model.tier === "STUDENT_PRO" ? qsTr("Student Pro") : qsTr("Free Pro"));
                                    if (tierBadge.isGoldNeon) {
                                        return qsTr("%1 (Gemini 4 Neon + Claude 5.5, click to cycle tier)").arg(baseLbl);
                                    }
                                    return qsTr("%1 (Gemini 3.8 + Claude 4.6, click to cycle tier)").arg(baseLbl);
                                }
                                onClicked: {
                                    listView.currentIndex = index;
                                    if (tierBadge.isProRow && backend && typeof backend.setAccountTier === "function") {
                                        var nextTier = (model.tier === "PAID_PRO") ? "STUDENT_PRO" :
                                                       ((model.tier === "STUDENT_PRO") ? "FREE_PRO" : "PAID_PRO");
                                        backend.setAccountTier(model.email, nextTier);
                                    }
                                }
                            }
                        }
                    }

                    // -------------------------------------------------
                    // Col 5: 账号名称 (纯净用户名，拖拽手柄 ⠿ + 悬浮[置顶]按钮 + 点击复制邮箱)
                    // -------------------------------------------------
                    Item {
                        id: col5AccountItem
                        Layout.preferredWidth: colAccountWidth
                        Layout.minimumWidth: colAccountWidth
                        Layout.maximumWidth: colAccountWidth
                        Layout.fillHeight: true
                        clip: true

                        // 1. 拖拽手柄图标 (⠿) - 支持真实纵向拖拽排序
                        Item {
                            id: dragHandle
                            width: 18
                            height: parent.height
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter

                            Text {
                                anchors.centerIn: parent
                                text: "⠿"
                                font.family: theme.monoFont
                                font.pixelSize: 13
                                renderType: Text.NativeRendering
                                color: (dragMouse.containsMouse || accountListView.dragFromIndex === index) ?
                                       ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#7daea3") :
                                       ((theme && theme.text4 && theme.text4.charAt(0) === '#') ? theme.text4 : "#64887b")
                            }

                            MouseArea {
                                id: dragMouse
                                anchors.fill: parent
                                cursorShape: accountListView.dragFromIndex === index ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                hoverEnabled: true
                                preventStealing: true
                                onPressed: function(mouse) {
                                    accountListView.startRowDrag(index, model.displayUsername || "", dragMouse, mouse.x, mouse.y);
                                    mouse.accepted = true;
                                }
                                onPositionChanged: function(mouse) {
                                    if (accountListView.dragFromIndex === index) {
                                        accountListView.updateRowDrag(dragMouse, mouse.x, mouse.y);
                                    }
                                }
                                onReleased: function(mouse) {
                                    if (accountListView.dragFromIndex === index) {
                                        accountListView.finishRowDrag();
                                    }
                                }
                                onCanceled: {
                                    if (accountListView.dragFromIndex === index) {
                                        accountListView.cancelRowDrag();
                                    }
                                }
                            }
                        }

                        // 2. 账号纯净用户名 + 地区受限红色国旗标识 (仅底层地区受限时显示，解除后自动消失)
                        Row {
                            id: accountNameRow
                            z: 2
                            anchors.left: dragHandle.right
                            anchors.leftMargin: 2
                            anchors.right: (pinTopBtn.visible ? pinTopBtn.left : parent.right)
                            anchors.rightMargin: 4
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 4
                            clip: true

                            Text {
                                id: accountNameText
                                width: Math.min(implicitWidth, Math.max(24, parent.width - (regionFlagBadge.visible ? (regionFlagBadge.width + parent.spacing) : 0)))
                                anchors.verticalCenter: parent.verticalCenter
                                text: model.displayUsername || ""
                                font.family: theme.uiFont
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                elide: Text.ElideRight
                                color: model.isActive ?
                                       ((theme && theme.mode === "light") ? theme.accent : ((theme && theme.accentText) ? theme.accentText : "#93C5FD")) :
                                       ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF")

                                ToolTip.visible: nameMouse.containsMouse && !pinTopMouse.containsMouse && !dragMouse.containsMouse && !regionFlagMouse.containsMouse
                                ToolTip.text: (model.email || "") + " (" + qsTr("Click to copy") + ")"
                            }

                            Rectangle {
                                id: regionFlagBadge
                                visible: Boolean(model.regionRestricted) && !pinTopBtn.visible
                                width: 18
                                height: 13
                                anchors.verticalCenter: parent.verticalCenter
                                radius: 0
                                color: "#DE2910"
                                border.width: 1
                                border.color: "#B91C1C"

                                Image {
                                    anchors.fill: parent
                                    anchors.margins: 1
                                    source: "qrc:/assets/icons/flag-cn.svg"
                                    sourceSize: Qt.size(32, 22)
                                    smooth: true
                                    fillMode: Image.PreserveAspectCrop
                                }

                                MouseArea {
                                    id: regionFlagMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    ToolTip.visible: containsMouse
                                    ToolTip.text: qsTr("Associated region restricted (CN). Click Unlock to open Google country association form.")
                                    onClicked: {
                                        if (backend && typeof backend.openRegionChange === "function") {
                                            backend.openRegionChange(model.email, model.regionChangeUrl || "");
                                        }
                                    }
                                }
                            }
                        }

                        MouseArea {
                            id: nameMouse
                            z: 1
                            anchors.left: dragHandle.right
                            anchors.right: (pinTopBtn.visible ? pinTopBtn.left : parent.right)
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            hoverEnabled: true
                            cursorShape: isDragging ? Qt.ClosedHandCursor : Qt.PointingHandCursor
                            property real pressX: 0
                            property real pressY: 0
                            property bool isDragging: false

                            onPressed: function(mouse) {
                                pressX = mouse.x;
                                pressY = mouse.y;
                                isDragging = false;
                            }
                            onPositionChanged: function(mouse) {
                                if (!isDragging && (mouse.buttons & Qt.LeftButton)) {
                                    if (Math.abs(mouse.y - pressY) > 5 || Math.abs(mouse.x - pressX) > 5) {
                                        isDragging = true;
                                        accountListView.startRowDrag(index, model.displayUsername || "", nameMouse, mouse.x, mouse.y);
                                    }
                                }
                                if (isDragging) {
                                    accountListView.updateRowDrag(nameMouse, mouse.x, mouse.y);
                                }
                            }
                            onReleased: function(mouse) {
                                if (isDragging) {
                                    isDragging = false;
                                    accountListView.finishRowDrag();
                                } else {
                                    listView.currentIndex = index;
                                    if (backend && typeof backend.copyToClipboard === "function") {
                                        backend.copyToClipboard(model.email);
                                    }
                                }
                            }
                            onCanceled: {
                                if (isDragging) {
                                    isDragging = false;
                                    accountListView.cancelRowDrag();
                                }
                            }
                        }

                        // 3. 悬浮 [置顶] 按钮 (非在用且非首行悬浮显现；由行联合悬停判定保障移入按钮不闪烁)
                        Rectangle {
                            id: pinTopBtn
                            anchors.right: parent.right
                            anchors.rightMargin: 4
                            anchors.verticalCenter: parent.verticalCenter
                            implicitWidth: Math.max(28, pinTopText.implicitWidth + 10)
                            width: implicitWidth
                            height: 18
                            radius: 0
                            visible: rowDelegate.isRowHovered && !model.isActive && index > 0 && accountListView.dragFromIndex === -1
                            color: pinTopMouse.containsMouse ?
                                   ((theme && theme.surface3) ? theme.surface3 : "#3c3836") :
                                   ((theme && theme.surface2) ? theme.surface2 : "#1c1c1c")
                            border.width: 1
                            border.color: pinTopMouse.containsMouse ?
                                          ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                          ((theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#3c3836")

                            Text {
                                id: pinTopText
                                anchors.centerIn: parent
                                text: qsTr("置顶")
                                font.family: theme.uiFont
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: pinTopMouse.containsMouse ?
                                       ((theme && theme.accentText) ? theme.accentText : ((theme && theme.accent) ? theme.accent : "#7daea3")) :
                                       ((theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#F3F4F6")
                            }

                            MouseArea {
                                id: pinTopMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                ToolTip.visible: containsMouse
                                ToolTip.text: qsTr("Pin to top")
                                onClicked: {
                                    accountListView.moveAccountToTop(model.email);
                                }
                            }
                        }
                    }

                    // Hairline between Col 5 (Account) and Col 6 (Gemini)
                    Rectangle {
                        width: 1
                        Layout.preferredWidth: 1
                        Layout.minimumWidth: 1
                        Layout.maximumWidth: 1
                        Layout.fillHeight: true
                        Layout.topMargin: 6
                        Layout.bottomMargin: 6
                        radius: 0
                        color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                    }

                    // -------------------------------------------------
                    // Col 6: Gemini 官方配额单元格 (方案 A：Pro 双轨 5H+W，FREE 单轨 W 居中)
                    // -------------------------------------------------
                    Item {
                        Layout.preferredWidth: colGeminiWidth
                        Layout.minimumWidth: colGeminiWidth
                        Layout.maximumWidth: colGeminiWidth
                        Layout.fillHeight: true
                        clip: true

                        ColumnLayout {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 6
                            anchors.rightMargin: 5
                            anchors.topMargin: 2
                            anchors.bottomMargin: 2
                            spacing: 3

                            // 上轨: 5小时滑动窗口 (仅 Pro 账号显示；FREE 账号彻底隐藏，单轨 W 居中)
                            RowLayout {
                                visible: model.has5h
                                Layout.fillWidth: true
                                spacing: 3

                                Rectangle {
                                    width: 20
                                    height: 14
                                    Layout.preferredWidth: 20
                                    Layout.preferredHeight: 14
                                    radius: 0
                                    color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : "#12ffffff"
                                    border.width: 1
                                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                                    Text {
                                        anchors.centerIn: parent
                                        text: "5H"
                                        font.family: theme.monoFont
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : ((theme && theme.mode === "light") ? "#212121" : "#F3F4F6")
                                    }
                                }

                                Rectangle {
                                    Layout.fillWidth: true
                                    implicitWidth: 48
                                    Layout.minimumWidth: 24
                                    Layout.preferredHeight: 5
                                    height: 5
                                    radius: 0
                                    color: (theme && theme.trackBg && theme.trackBg.charAt(0) === '#') ? theme.trackBg : "#29ffffff"

                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.top: parent.top
                                        anchors.bottom: parent.bottom
                                        radius: 0
                                        width: (model.gemini38QuotaW < 0.01 || model.gemini38Quota5h < 0.01) ? 0 :
                                               Math.min(parent.width, Math.max(4, parent.width * (model.gemini38Quota5h || 0.0)))
                                        color: (model.gemini38QuotaW < 0.01) ? ((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a") :
                                               accountListView.getQuotaColor(model.gemini38Quota5h)
                                    }
                                }

                                Text {
                                    Layout.preferredWidth: 28
                                    text: (model.gemini38QuotaW < 0.01) ? "0%" :
                                          accountListView.formatQuotaPct(model.gemini38Quota5h)
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    horizontalAlignment: Text.AlignRight
                                    color: (model.gemini38QuotaW < 0.01) ? ((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a") :
                                           accountListView.getQuotaColor(model.gemini38Quota5h)
                                }

                                Text {
                                    Layout.preferredWidth: 46
                                    text: (model.gemini38QuotaW < 0.01) ? qsTr("用尽") :
                                          ((model.gemini38Reset5h === "待预热" || model.gemini38Reset5h === "满额" || model.gemini38Reset5h === "--" || !model.gemini38Reset5h) ? "4h 59m" :
                                              ((model.gemini38Reset5h === "即将恢复") ? "0s" : model.gemini38Reset5h))
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: (model.gemini38QuotaW < 0.01) ? Font.Bold : Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (model.gemini38QuotaW < 0.01) ? ((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a") :
                                           ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : ((theme && theme.mode === "light") ? "#0F172A" : "#FFFFFF"))
                                    horizontalAlignment: Text.AlignRight
                                    elide: Text.ElideRight
                                }
                            }

                            // 下轨: 周度总配额
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 3

                                Rectangle {
                                    width: 20
                                    height: 14
                                    Layout.preferredWidth: 20
                                    Layout.preferredHeight: 14
                                    radius: 0
                                    color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : "#12ffffff"
                                    border.width: 1
                                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                                    Text {
                                        anchors.centerIn: parent
                                        text: "W"
                                        font.family: theme.monoFont
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : ((theme && theme.mode === "light") ? "#212121" : "#F3F4F6")
                                    }
                                }

                                Rectangle {
                                    Layout.fillWidth: true
                                    implicitWidth: 48
                                    Layout.minimumWidth: 24
                                    Layout.preferredHeight: 5
                                    height: 5
                                    radius: 0
                                    color: (theme && theme.trackBg && theme.trackBg.charAt(0) === '#') ? theme.trackBg : "#29ffffff"

                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.top: parent.top
                                        anchors.bottom: parent.bottom
                                        radius: 0
                                        width: (model.gemini38QuotaW < 0.01) ? 0 :
                                               Math.min(parent.width, Math.max(4, parent.width * (model.gemini38QuotaW || 0.0)))
                                        color: accountListView.getQuotaColor(model.gemini38QuotaW)
                                    }
                                }

                                Text {
                                    Layout.preferredWidth: 28
                                    text: accountListView.formatQuotaPct(model.gemini38QuotaW)
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    horizontalAlignment: Text.AlignRight
                                    color: accountListView.getQuotaColor(model.gemini38QuotaW)
                                }

                                Text {
                                    Layout.preferredWidth: 46
                                    text: (model.gemini38ResetW === "即将恢复") ? "0s" :
                                          ((model.gemini38ResetW === "--" || !model.gemini38ResetW) ? "—" : model.gemini38ResetW)
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : ((theme && theme.mode === "light") ? "#0F172A" : "#FFFFFF")
                                    horizontalAlignment: Text.AlignRight
                                    elide: Text.ElideRight
                                }
                            }
                        }
                    }

                    // Hairline between Col 6 and Col 7
                    Rectangle {
                        width: 1
                        Layout.preferredWidth: 1
                        Layout.minimumWidth: 1
                        Layout.maximumWidth: 1
                        Layout.fillHeight: true
                        Layout.topMargin: 6
                        Layout.bottomMargin: 6
                        radius: 0
                        color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                    }

                    // -------------------------------------------------
                    // Col 7: Claude 双维配额单元格 (Claude 禁用/仅 HDY 账号显示统一提示，不渲染虚假进度条)
                    // -------------------------------------------------
                    Item {
                        Layout.preferredWidth: colClaudeWidth
                        Layout.minimumWidth: colClaudeWidth
                        Layout.maximumWidth: colClaudeWidth
                        Layout.fillHeight: true
                        clip: true

                        Text {
                            visible: Boolean(model.claudeDisabled)
                            anchors.centerIn: parent
                            text: qsTr("禁用 (仅HDY)")
                            font.family: theme.monoFont
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                            color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? Qt.alpha(theme.text2, 0.72) : "#94A3B8"
                        }

                        ColumnLayout {
                            visible: !Boolean(model.claudeDisabled)
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 6
                            anchors.rightMargin: 5
                            anchors.topMargin: 2
                            anchors.bottomMargin: 2
                            spacing: 3

                            // 上轨: 5小时滑动窗口 (仅 Pro 账号显示；FREE 账号彻底隐藏，单轨 W 居中)
                            RowLayout {
                                visible: model.has5h
                                Layout.fillWidth: true
                                spacing: 3

                                Rectangle {
                                    width: 20
                                    height: 14
                                    Layout.preferredWidth: 20
                                    Layout.preferredHeight: 14
                                    radius: 0
                                    color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : "#12ffffff"
                                    border.width: 1
                                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                                    Text {
                                        anchors.centerIn: parent
                                        text: "5H"
                                        font.family: theme.monoFont
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : ((theme && theme.mode === "light") ? "#212121" : "#F3F4F6")
                                    }
                                }

                                Rectangle {
                                    Layout.fillWidth: true
                                    implicitWidth: 48
                                    Layout.minimumWidth: 24
                                    Layout.preferredHeight: 5
                                    height: 5
                                    radius: 0
                                    color: (theme && theme.trackBg && theme.trackBg.charAt(0) === '#') ? theme.trackBg : "#29ffffff"

                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.top: parent.top
                                        anchors.bottom: parent.bottom
                                        radius: 0
                                        width: (model.claudeQuotaW < 0.01 || model.claudeQuota5h < 0.01) ? 0 :
                                               Math.min(parent.width, Math.max(4, parent.width * (model.claudeQuota5h || 0.0)))
                                        color: (model.claudeQuotaW < 0.01) ? ((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a") :
                                               accountListView.getQuotaColor(model.claudeQuota5h)
                                    }
                                }

                                Text {
                                    Layout.preferredWidth: 28
                                    text: (model.claudeQuotaW < 0.01) ? "0%" :
                                          accountListView.formatQuotaPct(model.claudeQuota5h)
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    horizontalAlignment: Text.AlignRight
                                    color: (model.claudeQuotaW < 0.01) ? ((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a") :
                                           accountListView.getQuotaColor(model.claudeQuota5h)
                                }

                                Text {
                                    Layout.preferredWidth: 46
                                    text: (model.claudeQuotaW < 0.01) ? qsTr("用尽") :
                                          ((model.claudeReset5h === "待预热" || model.claudeReset5h === "满额" || model.claudeReset5h === "--" || !model.claudeReset5h) ? "4h 59m" :
                                              ((model.claudeReset5h === "即将恢复") ? "0s" : model.claudeReset5h))
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: (model.claudeQuotaW < 0.01) ? Font.Bold : Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (model.claudeQuotaW < 0.01) ? ((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a") :
                                           ((theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : ((theme && theme.mode === "light") ? "#0F172A" : "#FFFFFF"))
                                    horizontalAlignment: Text.AlignRight
                                    elide: Text.ElideRight
                                }
                            }

                            // 下轨: 周度总配额
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 3

                                Rectangle {
                                    width: 20
                                    height: 14
                                    Layout.preferredWidth: 20
                                    Layout.preferredHeight: 14
                                    radius: 0
                                    color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : "#12ffffff"
                                    border.width: 1
                                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                                    Text {
                                        anchors.centerIn: parent
                                        text: "W"
                                        font.family: theme.monoFont
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : ((theme && theme.mode === "light") ? "#212121" : "#F3F4F6")
                                    }
                                }

                                Rectangle {
                                    Layout.fillWidth: true
                                    implicitWidth: 48
                                    Layout.minimumWidth: 24
                                    Layout.preferredHeight: 5
                                    height: 5
                                    radius: 0
                                    color: (theme && theme.trackBg && theme.trackBg.charAt(0) === '#') ? theme.trackBg : "#29ffffff"

                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.top: parent.top
                                        anchors.bottom: parent.bottom
                                        radius: 0
                                        width: (model.claudeQuotaW < 0.01) ? 0 :
                                               Math.min(parent.width, Math.max(4, parent.width * (model.claudeQuotaW || 0.0)))
                                        color: accountListView.getQuotaColor(model.claudeQuotaW)
                                    }
                                }

                                Text {
                                    Layout.preferredWidth: 28
                                    text: accountListView.formatQuotaPct(model.claudeQuotaW)
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    horizontalAlignment: Text.AlignRight
                                    color: accountListView.getQuotaColor(model.claudeQuotaW)
                                }

                                Text {
                                    Layout.preferredWidth: 46
                                    text: (model.claudeResetW === "即将恢复") ? "0s" :
                                          ((model.claudeResetW === "--" || !model.claudeResetW) ? "—" : model.claudeResetW)
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : ((theme && theme.mode === "light") ? "#0F172A" : "#FFFFFF")
                                    horizontalAlignment: Text.AlignRight
                                    elide: Text.ElideRight
                                }
                            }
                        }
                    }

                    // Hairline between Col 7 and Col 8
                    Rectangle {
                        width: 1
                        Layout.preferredWidth: 1
                        Layout.minimumWidth: 1
                        Layout.maximumWidth: 1
                        Layout.fillHeight: true
                        Layout.topMargin: 6
                        Layout.bottomMargin: 6
                        radius: 0
                        color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                    }

                    // -------------------------------------------------
                    // Col 8: 快速操作按钮组
                    // -------------------------------------------------
                    Item {
                        Layout.preferredWidth: colActionWidth
                        Layout.minimumWidth: colActionWidth
                        Layout.maximumWidth: colActionWidth
                        Layout.fillHeight: true

                        // 1. 在用徽章 (ACTIVE 状态) - Marker 6: 响应当前系统 Omarchy 主题色 theme.accent，纯色直角实体高对比按钮
                        Rectangle {
                            id: btnInUse
                            anchors.centerIn: parent
                            visible: model.isActive
                            width: 48
                            height: 24
                            radius: 0
                            color: (theme && theme.accent) ? theme.accent : "#7daea3"
                            border.width: 1
                            border.color: (theme && theme.accent) ? theme.accent : "#7daea3"

                            Text {
                                anchors.centerIn: parent
                                text: qsTr("In Use")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.Bold
                                renderType: Text.NativeRendering
                                color: (theme && theme.accentForeground) ? theme.accentForeground : "#0a1713"
                            }

                            MouseArea {
                                id: btnInUseMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                acceptedButtons: Qt.NoButton
                            }
                        }

                        // 1.5 地区受限解锁按钮 (CN / UNSUPPORTED_LOCATION 状态，点击直达 Google 地区修改申请页)
                        Rectangle {
                            id: btnRegionUnlock
                            anchors.centerIn: parent
                            visible: !model.isActive && Boolean(model.regionRestricted)
                            width: 48
                            height: 24
                            radius: 0
                            color: btnRegionUnlockMouse.containsMouse ?
                                   Qt.alpha((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a", 0.25) :
                                   Qt.alpha((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a", 0.14)
                            border.width: 1
                            border.color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"

                            Text {
                                anchors.centerIn: parent
                                text: qsTr("Unlock")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.Bold
                                renderType: Text.NativeRendering
                                color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"
                            }

                            MouseArea {
                                id: btnRegionUnlockMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                ToolTip.visible: containsMouse
                                ToolTip.text: qsTr("Open Google country association change form")
                                onClicked: {
                                    if (backend && typeof backend.openRegionChange === "function") {
                                        backend.openRegionChange(model.email, model.regionChangeUrl || "");
                                    }
                                }
                            }
                        }

                        // 2. 解封按钮 (BLOCKED 状态)
                        Rectangle {
                            anchors.centerIn: parent
                            visible: !model.isActive && !Boolean(model.regionRestricted) && model.isBlocked
                            width: 48
                            height: 24
                            radius: 0
                            color: btnUnblockMouse.containsMouse ?
                                   Qt.alpha((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a", 0.25) :
                                   Qt.alpha((theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a", 0.15)
                            border.width: 1
                            border.color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"

                            Text {
                                anchors.centerIn: parent
                                text: qsTr("Unblock")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"
                            }

                            MouseArea {
                                id: btnUnblockMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (backend && typeof backend.unblockAccount === "function") {
                                        backend.unblockAccount(model.email);
                                    }
                                }
                            }
                        }

                        // 3. 切换按钮 (STANDBY 状态)
                        Rectangle {
                            id: btnSwitch
                            anchors.centerIn: parent
                            visible: !model.isActive && !Boolean(model.regionRestricted) && !model.isBlocked
                            width: 48
                            height: 24
                            radius: 0
                            color: btnSwitchMouse.containsMouse ?
                                   ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#24283b") :
                                   ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a1b26")
                            border.width: 1
                            border.color: btnSwitchMouse.containsMouse ?
                                          ((theme && theme.accent) ? theme.accent : "#7daea3") :
                                          ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#3dffffff")

                            Text {
                                anchors.centerIn: parent
                                text: qsTr("Switch")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                            }

                            MouseArea {
                                id: btnSwitchMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (backend && typeof backend.switchAccount === "function") {
                                        backend.switchAccount(model.email);
                                    }
                                }
                            }
                        }
                    }
                }
            }
            }
            }
        }

        // =============================================================
        // 4. 底部极简状态与按键键帽导航栏 (Omarchy Full Chinese Footer Bar)
        // =============================================================
        Rectangle {
            id: bottomBar
            Layout.fillWidth: true
            Layout.preferredHeight: 24
            radius: 0
            color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#13141c"
            border.width: 1
            border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                spacing: 8

                // 左侧: 全池四档统计信息（付费 / 学生 / 免费PRO / FREE）
                Text {
                    Layout.fillWidth: true
                    text: {
                        var totalN = (accountModel && typeof accountModel.count !== "undefined") ? accountModel.count : (accountModel ? accountModel.rowCount() : 0);
                        var paidN = accountModel ? (accountModel.paidProCount || 0) : 0;
                        var stuN = accountModel ? (accountModel.studentProCount || 0) : 0;
                        var freeProN = accountModel ? (accountModel.freeProCount || 0) : 0;
                        var freeN = accountModel ? (accountModel.freeCount || 0) : 0;
                        if (stuN > 0) {
                            return qsTr("共 %1 个 · 付费 %2 · 学生 %3 · 免费PRO %4 · FREE %5 · 显示 %6")
                                   .arg(totalN).arg(paidN).arg(stuN).arg(freeProN).arg(freeN).arg(accountListView.displayedCount);
                        }
                        return qsTr("共 %1 个账号 · 付费PRO %2 · 免费PRO %3 · FREE %4 · 显示 %5")
                               .arg(totalN).arg(paidN).arg(freeProN).arg(freeN).arg(accountListView.displayedCount);
                    }
                    font.family: theme.uiFont
                    font.pixelSize: 11
                    elide: Text.ElideRight
                    renderType: Text.NativeRendering
                    color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#F3F4F6"
                }

                // 右侧: 直角按键键帽组 ([J/K] 移动选择  [Enter] 快速切换  [/] 搜索账号  [?] 快捷键帮助)
                RowLayout {
                    spacing: 6

                    Repeater {
                        model: [
                            { key: "J/K", label: qsTr("移动选择") },
                            { key: "Enter", label: qsTr("快速切换") },
                            { key: "/", label: qsTr("搜索账号") },
                            { key: "?", label: qsTr("快捷键帮助") }
                        ]

                        delegate: RowLayout {
                            spacing: 4

                            // 矩形直角键帽 (border: theme.hairline, background: theme.surface2, radius: 0)
                            Rectangle {
                                height: 16
                                implicitWidth: keycapText.implicitWidth + 6
                                radius: 0
                                color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#1a2c26"
                                border.width: 1
                                border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#3c3836"

                                Text {
                                    id: keycapText
                                    anchors.centerIn: parent
                                    text: modelData.key
                                    font.family: theme.monoFont
                                    font.pixelSize: 10
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                                }
                            }

                            // 快捷操作描述文本 (theme.uiFont, theme.text2)
                            Text {
                                text: modelData.label
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#F3F4F6"
                            }
                        }
                    }
                }
            }
        }
    }

    // -------------------------------------------------------------------------
    // 拖拽悬浮预览徽章 (跟随光标移动，提供清晰视觉反馈)
    // -------------------------------------------------------------------------
    Rectangle {
        id: dragGhostBadge
        visible: accountListView.dragFromIndex >= 0
        x: Math.max(8, Math.min(accountListView.width - width - 8, accountListView.dragCursorX + 16))
        y: Math.max(8, Math.min(accountListView.height - height - 8, accountListView.dragCursorY + 12))
        width: dragGhostRow.implicitWidth + 24
        height: 28
        radius: 0
        z: 999
        color: (theme && theme.mode === "light") ? "#FFFFFF" : ((theme && theme.surface2) ? theme.surface2 : "#1e1e2e")
        border.width: 1
        border.color: (theme && theme.accent) ? theme.accent : "#00F0FF"

        RowLayout {
            id: dragGhostRow
            anchors.centerIn: parent
            spacing: 6

            Text {
                text: "⠿"
                font.family: theme.monoFont
                font.pixelSize: 13
                color: (theme && theme.accent) ? theme.accent : "#00F0FF"
            }

            Text {
                text: accountListView.dragAccountName
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                color: (theme && theme.text1) ? theme.text1 : "#FFFFFF"
            }
        }
    }

    // =========================================================================
    // 彻底删除账号二次确认弹窗 (Omarchy ConfirmDialog)
    // =========================================================================
    Dialog {
        id: deleteConfirmDialog
        modal: true
        focus: true
        dim: true
        closePolicy: Popup.CloseOnEscape
        anchors.centerIn: Overlay.overlay
        width: 400
        header: null
        footer: null
        padding: 20
        topPadding: 20
        bottomPadding: 20
        leftPadding: 20
        rightPadding: 20

        background: Rectangle {
            color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#142620"
            border.color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"
            border.width: 1
            radius: 0
        }

        Overlay.modal: Rectangle {
            color: "#a6000000"
        }

        contentItem: ColumnLayout {
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                AppIcon {
                    name: "warning"
                    size: 18
                    tint: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"
                }
                Text {
                    text: qsTr("Operation Confirmation")
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#FFFFFF"
                    Layout.fillWidth: true
                }
            }

            Text {
                Layout.fillWidth: true
                text: qsTr("Are you sure you want to delete %n account(s)?", "", accountListView.selectedCount)
                font.pixelSize: 12
                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#CBD5E1"
                wrapMode: Text.WordWrap
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"
                radius: 0
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Item { Layout.fillWidth: true }

                Rectangle {
                    height: 30
                    implicitWidth: 80
                    radius: 0
                    color: cancelDlgMouse.containsMouse ?
                           ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#243c34") : "transparent"
                    border.width: 1
                    border.color: (theme && theme.hairline && theme.hairline.charAt(0) === '#') ? theme.hairline : "#1fffffff"

                    Text {
                        anchors.centerIn: parent
                        text: qsTr("Cancel")
                        font.pixelSize: 12
                        color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#CBD5E1"
                    }
                    MouseArea {
                        id: cancelDlgMouse
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        hoverEnabled: true
                        onClicked: deleteConfirmDialog.close()
                    }
                }

                Rectangle {
                    height: 30
                    implicitWidth: 90
                    radius: 0
                    color: (theme && theme.dangerText && theme.dangerText.charAt(0) === '#') ? theme.dangerText : "#ff5f4a"

                    Text {
                        anchors.centerIn: parent
                        text: qsTr("Delete")
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        color: "#FFFFFF"
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        hoverEnabled: true
                        onClicked: {
                            var emails = Object.keys(accountListView.selectedEmails);
                            if (backend && typeof backend.deleteAccounts === "function") {
                                backend.deleteAccounts(emails);
                            }
                            accountListView.clearSelection();
                            deleteConfirmDialog.close();
                        }
                    }
                }
            }
        }
    }
}
