import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: accountListView

    // =========================================================================
    // 0. 响应式共享列几何常数 (Strict Header-Data Row Synchronization)
    //    10px 固定开销 = 外框 2px (左右各 1px) + 右侧独立滚动条槽位 8px
    //    最小窗宽 780px -> innerTableWidth = 746px
    //    默认窗宽 880px -> innerTableWidth = 846px
    // =========================================================================
    readonly property int innerTableWidth: Math.max(746, Math.floor(width) - 10)
    readonly property int fixedColsWidth: 28 + 28 + 78 + 72
    readonly property int flexColsWidth: Math.max(540, innerTableWidth - fixedColsWidth)

    readonly property int availColsWidth: innerTableWidth
    readonly property int extraColsWidth: Math.max(0, flexColsWidth - 540)
    readonly property int extraAccWidth: Math.round(extraColsWidth * 0.25)
    readonly property int extraGeminiWidth: Math.round(extraColsWidth * 0.375)
    readonly property int extraClaudeWidth: Math.max(0, extraColsWidth - extraAccWidth - extraGeminiWidth)

    readonly property int colCheckWidth: 28
    readonly property int colIndexWidth: 28
    readonly property int colTierWidth: 78
    readonly property int colAccountWidth: Math.round(flexColsWidth * 0.25)
    readonly property int colGeminiWidth: Math.floor((flexColsWidth - colAccountWidth) * 0.5)
    readonly property int colClaudeWidth: Math.max(203, flexColsWidth - colAccountWidth - colGeminiWidth)
    readonly property int colActionWidth: 72
    readonly property int rowHeight: 38
    readonly property int pageSize: 20
    readonly property int pageCount: Math.max(1, Math.ceil(listView.count / pageSize))
    readonly property int currentPage: Math.min(pageCount - 1, Math.floor((listView.contentY + 1) / (rowHeight * pageSize)))
    function gotoPage(p) {
        var pg = Math.max(0, Math.min(pageCount - 1, p));
        listView.positionViewAtIndex(pg * pageSize, ListView.Beginning);
    }

    // Modal guard & dismissal for Main.qml
    readonly property bool isModalOpen: deleteConfirmDialog.visible || rowContextMenu.visible
    function closeModals() {
        if (rowContextMenu.visible) rowContextMenu.close();
        if (deleteConfirmDialog.visible) deleteConfirmDialog.close();
    }

    // Pending single-row or batch delete target list
    property var pendingDeleteEmails: []

    function openDeleteConfirm(emails) {
        pendingDeleteEmails = emails || [];
        if (pendingDeleteEmails.length > 0) {
            deleteConfirmDialog.open();
        }
    }

    // =========================================================================
    // 拖拽排序状态与坐标映射 (统一使用 accountListView 坐标系，修复偏移)
    // =========================================================================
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

        var posInRoot = sourceItem.mapToItem(accountListView, mouseX, mouseY);
        dragCursorX = posInRoot.x;
        dragCursorY = posInRoot.y;
    }

    function updateRowDrag(sourceItem, mouseX, mouseY) {
        if (dragFromIndex < 0) return;

        var posInRoot = sourceItem.mapToItem(accountListView, mouseX, mouseY);
        dragCursorX = posInRoot.x;
        dragCursorY = posInRoot.y;

        // 边缘自动滚屏，支持跨视口拖拽排序
        var posInList = sourceItem.mapToItem(listView, mouseX, mouseY);
        if (listView.contentHeight > listView.height) {
            if (posInList.y < 24 && listView.contentY > 0) {
                listView.contentY = Math.max(0, listView.contentY - 12);
            } else if (posInList.y > listView.height - 24 && listView.contentY < listView.contentHeight - listView.height) {
                listView.contentY = Math.min(listView.contentHeight - listView.height, listView.contentY + 12);
            }
        }

        var posInContent = sourceItem.mapToItem(listView.contentItem, mouseX, mouseY);
        var clampedY = Math.max(0, Math.min(Math.max(0, listView.contentHeight - 1), posInContent.y));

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

    // 账号配额统计计数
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
    readonly property bool isPrivacyMasked: (accountModel && accountModel.isMasked) || (backend && backend.masked) || false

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

    // 选中的账号集合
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

    // 配额颜色判定阈值逻辑 (WCAG AA+ 语义色)
    function getQuotaColor(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return (theme && theme.text3) ? theme.text3 : "#A8BEB4";
        if (ratio <= 0.0001) return (theme && theme.dangerText) ? theme.dangerText : ((theme && theme.mode === "light") ? "#991B1B" : "#FCA5A5");
        if (ratio >= 0.50) return (theme && theme.goodText) ? theme.goodText : ((theme && theme.mode === "light") ? "#166534" : "#6EE7B7");
        if (ratio >= 0.20) return (theme && theme.warningText) ? theme.warningText : ((theme && theme.mode === "light") ? "#92400E" : "#FCD34D");
        return (theme && theme.mode === "light") ? "#9A3412" : "#FDBA74";
    }

    function getQuotaBarColor(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return (theme && theme.text3) ? theme.text3 : "#A8BEB4";
        if (ratio <= 0.0001) return (theme && theme.mode === "light") ? "#DC2626" : "#F87171";
        if (ratio >= 0.50) return (theme && theme.mode === "light") ? "#16A34A" : "#34D399";
        if (ratio >= 0.20) return (theme && theme.mode === "light") ? "#D97706" : "#FBBF24";
        return (theme && theme.mode === "light") ? "#EA580C" : "#FB923C";
    }

    // 配额百分比整数格式化
    function formatQuotaPct(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return "0%";
        var clamped = Math.max(0.0, Math.min(1.0, Number(ratio)));
        if (clamped < 0.01) return "0%";
        return Math.round(clamped * 100.0 + 1e-9) + "%";
    }

    function formatCountdownText(rawVal, quotaW, is5h) {
        if (is5h && quotaW < 0.01) return qsTr("Depleted");
        if (!rawVal || rawVal === "--" || rawVal === "—") return is5h ? "4h 59m" : qsTr("Full");
        if (rawVal === "待预热" || rawVal === "满额") return is5h ? "4h 59m" : qsTr("Full");
        if (rawVal === "用尽") return qsTr("Depleted");
        if (rawVal === "即将恢复" || rawVal === "即将重置") return qsTr("Soon");
        return rawVal;
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 6

        // =============================================================
        // 表格总容器：0px 直角 + 1px 发丝外框
        // =============================================================
        Rectangle {
            id: tableWrap
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: 0
            color: "transparent"
            border.width: 1
            border.color: (theme && theme.controlBorder) ? theme.controlBorder :
                          ((theme && theme.hairline) ? theme.hairline :
                          ((theme && theme.mode === "light") ? "#380F172A" : "#38ECF2EE"))
            clip: true

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0

                // =============================================================
                // 1. 固定表格表头行 (28px 高)
                // =============================================================
                Rectangle {
                    id: headerRow
                    Layout.fillWidth: true
                    Layout.preferredHeight: 28
                    radius: 0
                    color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#13221D")
                    border.width: 0

                    Rectangle {
                        anchors.bottom: parent.bottom
                        anchors.left: parent.left
                        anchors.right: parent.right
                        height: 1
                        color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 0
                        anchors.rightMargin: 8
                        spacing: 0

                        // Col 1: 全选复选框 (28px)
                        Item {
                            Layout.preferredWidth: colCheckWidth
                            Layout.minimumWidth: colCheckWidth
                            Layout.maximumWidth: colCheckWidth
                            Layout.fillHeight: true
                            CheckBox {
                                anchors.centerIn: parent
                                implicitWidth: 18
                                implicitHeight: 18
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

                        // Col 2: # 序号 (28px)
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
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (proxyModel && proxyModel.sortField === "index") ?
                                           ((theme && theme.accentText) ? theme.accentText : "#34D399") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "index") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 10
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#34D399"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 6
                                anchors.bottomMargin: 6
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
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

                        // Col 3: 类别 (78px)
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
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (proxyModel && proxyModel.sortField === "tier") ?
                                           ((theme && theme.accentText) ? theme.accentText : "#34D399") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "tier") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 10
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#34D399"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 6
                                anchors.bottomMargin: 6
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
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

                        // Col 4: 账号 (25% flex)
                        Rectangle {
                            Layout.preferredWidth: colAccountWidth
                            Layout.minimumWidth: colAccountWidth
                            Layout.maximumWidth: colAccountWidth
                            Layout.fillHeight: true
                            color: "transparent"

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 16
                                anchors.rightMargin: 6
                                spacing: 2

                                Text {
                                    text: qsTr("Account")
                                    font.family: theme.uiFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    elide: Text.ElideRight
                                    color: (proxyModel && (proxyModel.sortField === "account" || proxyModel.sortField === "username")) ?
                                           ((theme && theme.accentText) ? theme.accentText : "#34D399") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "account" || proxyModel.sortField === "username") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 10
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#34D399"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 6
                                anchors.bottomMargin: 6
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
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

                        // Col 5: Gemini 配额 (37.5% flex)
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
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    elide: Text.ElideRight
                                    color: (proxyModel && (proxyModel.sortField === "gemini38_w" || proxyModel.sortField === "gemini_w")) ?
                                           ((theme && theme.accentText) ? theme.accentText : "#34D399") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "gemini38_w" || proxyModel.sortField === "gemini_w") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 10
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#34D399"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 6
                                anchors.bottomMargin: 6
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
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

                        // Col 6: Claude 配额 (37.5% flex)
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
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    elide: Text.ElideRight
                                    color: (proxyModel && proxyModel.sortField === "claude_w") ?
                                           ((theme && theme.accentText) ? theme.accentText : "#34D399") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "claude_w") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 10
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#34D399"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 6
                                anchors.bottomMargin: 6
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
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

                        // Col 7: 操作 (72px)
                        Item {
                            Layout.preferredWidth: colActionWidth
                            Layout.minimumWidth: colActionWidth
                            Layout.maximumWidth: colActionWidth
                            Layout.fillHeight: true
                            Text {
                                anchors.centerIn: parent
                                text: qsTr("Actions")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                            }
                        }
                    }
                }

                // =============================================================
                // 1.5. 渐进式批量操作工具栏 (32px 高，加 6px 间距共 38px = 1 行高)
                // =============================================================
                Rectangle {
                    id: batchActionBar
                    visible: accountListView.selectedCount > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: visible ? 32 : 0
                    Layout.topMargin: visible ? 6 : 0
                    radius: 0
                    color: (theme && theme.surface2) ? theme.surface2 : "#15231E"
                    border.width: 1
                    border.color: (theme && theme.accent) ? theme.accent : "#34D399"
                    clip: true

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        spacing: 8

                        RowLayout {
                            spacing: 6
                            Rectangle {
                                width: 6
                                height: 6
                                radius: 0
                                color: (theme && theme.accent) ? theme.accent : "#34D399"
                            }
                            Text {
                                text: qsTr("%n account(s) selected", "", accountListView.selectedCount)
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                            }
                        }

                        Item { Layout.fillWidth: true }

                        // [导出所选]
                        Rectangle {
                            height: 22
                            implicitWidth: btnExportText.implicitWidth + 18
                            radius: 0
                            color: exportMouse.containsMouse ?
                                   ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                                   ((theme && theme.surface1) ? theme.surface1 : "#13221D")
                            border.width: 1
                            border.color: (theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"

                            Text {
                                id: btnExportText
                                anchors.centerIn: parent
                                text: qsTr("Export Selected")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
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

                        // [删除所选]
                        Rectangle {
                            height: 22
                            implicitWidth: btnDeleteText.implicitWidth + 18
                            radius: 0
                            color: deleteMouse.containsMouse ?
                                   Qt.alpha((theme && theme.dangerText) ? theme.dangerText : "#FCA5A5", 0.25) :
                                   Qt.alpha((theme && theme.dangerText) ? theme.dangerText : "#FCA5A5", 0.14)
                            border.width: 1
                            border.color: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5"

                            Text {
                                id: btnDeleteText
                                anchors.centerIn: parent
                                text: qsTr("Delete Selected")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5"
                            }
                            MouseArea {
                                id: deleteMouse
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                hoverEnabled: true
                                onClicked: accountListView.openDeleteConfirm(Object.keys(accountListView.selectedEmails))
                            }
                        }

                        // [取消选择]
                        Rectangle {
                            height: 22
                            implicitWidth: btnCancelText.implicitWidth + 16
                            radius: 0
                            color: cancelMouse.containsMouse ?
                                   ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") : "transparent"
                            border.width: 1
                            border.color: (theme && theme.hairline) ? theme.hairline : "#1AECF2EE"

                            Text {
                                id: btnCancelText
                                anchors.centerIn: parent
                                text: qsTr("Clear Selection")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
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
                // 2. 账号列表数据视图 (关闭生硬 SnapToItem，使用专属 8px 滚动条槽位)
                // =============================================================
                ListView {
                    id: listView
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: proxyModel
                    boundsBehavior: Flickable.StopAtBounds
                    snapMode: ListView.NoSnap
                    flickDeceleration: 3000
                    maximumFlickVelocity: 2400

                    ScrollBar.vertical: ScrollBar {
                        id: listScrollBar
                        readonly property bool shouldShowScrollBar: listView.contentHeight > listView.height + 1
                        policy: shouldShowScrollBar ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                        visible: shouldShowScrollBar
                        active: shouldShowScrollBar
                        minimumSize: 0.06
                        width: 8
                        padding: 1
                        hoverEnabled: true
                        contentItem: Rectangle {
                            implicitWidth: 6
                            radius: 0
                            visible: listScrollBar.shouldShowScrollBar
                            color: listScrollBar.pressed ?
                                   ((theme && theme.accent) ? theme.accent : "#34D399") :
                                   (listScrollBar.hovered ?
                                       Qt.alpha((theme && theme.accent) ? theme.accent : "#34D399", 0.85) :
                                       ((theme && theme.mode === "light") ? "#88475569" : "#94A8BEB4"))
                        }
                        background: Rectangle {
                            implicitWidth: 8
                            radius: 0
                            visible: listScrollBar.shouldShowScrollBar
                            color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#13221D")
                            Rectangle {
                                anchors.left: parent.left
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                width: 1
                                radius: 0
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                            }
                        }
                    }

                    // 加载骨架态 (首次拉取尚无数据且 busy 时显示 8 行微光条)
                    Column {
                        anchors.fill: parent
                        visible: listView.count === 0 && Boolean(backend && backend.busy)
                        spacing: 0

                        Repeater {
                            model: 8
                            delegate: Rectangle {
                                width: listView.width
                                height: accountListView.rowHeight
                                radius: 0
                                color: (index % 2 === 0) ?
                                       ((theme && theme.rowEven) ? theme.rowEven : "#111C18") :
                                       ((theme && theme.rowOdd) ? theme.rowOdd : "#15231E")

                                Rectangle {
                                    anchors.bottom: parent.bottom
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    height: 1
                                    color: (theme && theme.hairline) ? theme.hairline : "#1AECF2EE"
                                }

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 36
                                    anchors.rightMargin: 16
                                    spacing: 12

                                    Rectangle {
                                        Layout.preferredWidth: 58
                                        Layout.preferredHeight: 16
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.preferredWidth: 110
                                        Layout.preferredHeight: 12
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 6
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 6
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.preferredWidth: 54
                                        Layout.preferredHeight: 20
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                }
                            }
                        }
                    }

                    // 友好空状态 / 筛选无结果态
                    Item {
                        anchors.centerIn: parent
                        visible: listView.count === 0 && !Boolean(backend && backend.busy)
                        width: 320
                        height: 150

                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 10

                            AppIcon {
                                Layout.alignment: Qt.AlignHCenter
                                name: "search"
                                size: 28
                                tint: (theme && theme.text3) ? theme.text3 : "#A8BEB4"
                            }

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                text: (accountModel && accountModel.totalAccounts === 0) ?
                                      qsTr("No accounts yet. Click + Add to import.") :
                                      qsTr("No matching accounts found")
                                font.family: theme.uiFont
                                font.pixelSize: 13
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                            }

                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                visible: accountModel && accountModel.totalAccounts > 0
                                height: 26
                                implicitWidth: resetFilterText.implicitWidth + 20
                                radius: 0
                                color: resetFilterMouse.containsMouse ?
                                       ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                                       ((theme && theme.surface1) ? theme.surface1 : "#13221D")
                                border.width: 1
                                border.color: (theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"

                                Text {
                                    id: resetFilterText
                                    anchors.centerIn: parent
                                    text: qsTr("Reset Filters")
                                    font.family: theme.uiFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                                }

                                MouseArea {
                                    id: resetFilterMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (proxyModel) {
                                            if (typeof proxyModel.setFilterText === "function") proxyModel.setFilterText("");
                                            if (typeof proxyModel.setStatusTab === "function") proxyModel.setStatusTab("all");
                                            if (typeof proxyModel.setTierFilter === "function") proxyModel.setTierFilter("ALL");
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // ---------------------------------------------------------
                    // 3. 账号行委托 (38px 等高，6 级视觉优先级 + J/K 焦点内框)
                    // ---------------------------------------------------------
                    delegate: Rectangle {
                        id: rowDelegate
                        width: listView.width
                        height: accountListView.rowHeight
                        radius: 0
                        opacity: (accountListView.dragFromIndex === index) ? 0.35 : 1.0

                        property bool isRowActive: model.isActive || false
                        property bool isRowBlocked: model.isBlocked || false
                        property bool isRowRegionRestricted: Boolean(model.regionRestricted)
                        property bool isRowSelected: accountListView.selectedEmails[model.email] === true
                        property bool isRowChecked: isRowSelected
                        readonly property bool isManualLockedRow: (model.isActive || false) && ((model.manualLockRemaining || 0) > 0)
                        readonly property bool isKeyboardCurrent: listView.currentIndex === index
                        readonly property bool isUltraRow: Boolean(model.isUltra)

                        readonly property bool isRowHovered: rowMouse.containsMouse ||
                            tierBadgeMouse.containsMouse ||
                            dragMouse.containsMouse ||
                            nameMouse.containsMouse ||
                            regionFlagMouse.containsMouse ||
                            pinTopMouse.containsMouse ||
                            copyQuickMouse.containsMouse ||
                            rowCheckBox.hovered ||
                            btnSwitchMouse.containsMouse ||
                            btnRegionUnlockMouse.containsMouse ||
                            btnUnblockMouse.containsMouse ||
                            btnInUseMouse.containsMouse

                        property bool justCopied: false

                        Timer {
                            id: copyFlashTimer
                            interval: 900
                            repeat: false
                            onTriggered: rowDelegate.justCopied = false
                        }

                        function triggerCopyEmail() {
                            if (backend && typeof backend.copyToClipboard === "function") {
                                backend.copyToClipboard(model.email);
                            }
                            rowDelegate.justCopied = true;
                            copyFlashTimer.restart();
                        }

                        readonly property color rowBgColor: (index % 2 === 0) ?
                            ((theme && theme.rowEven) ? theme.rowEven : ((theme && theme.mode === "light") ? "#FFFFFF" : "#111C18")) :
                            ((theme && theme.rowOdd) ? theme.rowOdd : ((theme && theme.mode === "light") ? "#F8FAFC" : "#15231E"))

                        // 6 级视觉优先级：Active > Selected > Hover > Blocked > Ultra > Even/Odd
                        color: {
                            if (isRowActive) {
                                if (isUltraRow) {
                                    return (theme && theme.ultraActiveRowBg) ? theme.ultraActiveRowBg :
                                           ((theme && theme.mode === "light") ? "#FEF3C7" : "#2B2415");
                                }
                                return (theme && theme.activeRowBg) ? theme.activeRowBg :
                                       ((theme && theme.mode === "light") ? "#ECFDF5" : "#18382D");
                            }
                            if (isRowChecked) {
                                return (theme && theme.selectedRowBg) ? theme.selectedRowBg :
                                       ((theme && theme.mode === "light") ? "#E6F4FE" : "#1A332B");
                            }
                            if (isRowHovered) {
                                return (theme && theme.surface3) ? theme.surface3 :
                                       ((theme && theme.mode === "light") ? "#F1F5F9" : "#1C2E27");
                            }
                            if (isRowBlocked || isRowRegionRestricted) {
                                return (theme && theme.blockedRowBg) ? theme.blockedRowBg :
                                       ((theme && theme.mode === "light") ? "#FFF1F2" : "#261417");
                            }
                            if (isUltraRow) {
                                return (theme && theme.ultraRowBg) ? theme.ultraRowBg :
                                       ((theme && theme.mode === "light") ? "#FFFBEB" : "#231E14");
                            }
                            return rowBgColor;
                        }

                        Behavior on color { ColorAnimation { duration: 90 } }

                        // 拖拽排序顶部插入指示线
                        Rectangle {
                            anchors.top: parent.top
                            anchors.left: parent.left
                            anchors.right: parent.right
                            height: 3
                            radius: 0
                            z: 100
                            color: (theme && theme.focusRing) ? theme.focusRing : ((theme && theme.accent) ? theme.accent : "#34D399")
                            visible: accountListView.dragTargetRow === index && accountListView.dragInsertBefore &&
                                     accountListView.dragFromIndex !== index
                        }

                        // 拖拽排序底部插入指示线
                        Rectangle {
                            anchors.bottom: parent.bottom
                            anchors.left: parent.left
                            anchors.right: parent.right
                            height: 3
                            radius: 0
                            z: 100
                            color: (theme && theme.focusRing) ? theme.focusRing : ((theme && theme.accent) ? theme.accent : "#34D399")
                            visible: accountListView.dragTargetRow === index && !accountListView.dragInsertBefore &&
                                     accountListView.dragFromIndex !== index
                        }

                        // 左侧 3px 语义指示竖条 (在用翡翠绿 / Ultra 琥珀金 / 受限红)
                        Rectangle {
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            width: 3
                            radius: 0
                            visible: isRowActive || isUltraRow || isRowBlocked || isRowRegionRestricted
                            color: isRowActive ?
                                   ((theme && theme.mode === "light") ? "#059669" : "#10B981") :
                                   ((isRowBlocked || isRowRegionRestricted) ?
                                       ((theme && theme.dangerText) ? theme.dangerText : "#F87171") :
                                       ((theme && theme.mode === "light") ? "#D97706" : "#F59E0B"))
                            z: 2
                        }

                        // 键盘 J/K 当前焦点行 1px 锐利内描边
                        Rectangle {
                            anchors.fill: parent
                            anchors.bottomMargin: 1
                            color: "transparent"
                            radius: 0
                            border.width: 1
                            border.color: (theme && theme.focusRing) ? theme.focusRing : ((theme && theme.mode === "light") ? "#0284C7" : "#34D399")
                            visible: rowDelegate.isKeyboardCurrent
                            z: 10
                        }

                        // 底部 1px 行间发丝分割线
                        Rectangle {
                            anchors.bottom: parent.bottom
                            anchors.left: parent.left
                            anchors.right: parent.right
                            height: 1
                            radius: 0
                            color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                        }

                        // 行点击选中与右键上下文菜单触发 (不再拦截全行拖拽)
                        MouseArea {
                            id: rowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            cursorShape: Qt.ArrowCursor
                            onClicked: function(mouse) {
                                listView.currentIndex = index;
                                if (mouse.button === Qt.RightButton) {
                                    rowContextMenu.openForRow(index, model, rowMouse, mouse.x, mouse.y);
                                }
                            }
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 0
                            anchors.rightMargin: 8
                            spacing: 0

                            // -------------------------------------------------
                            // Col 1: 行复选框 (28px)
                            // -------------------------------------------------
                            Item {
                                Layout.preferredWidth: colCheckWidth
                                Layout.minimumWidth: colCheckWidth
                                Layout.maximumWidth: colCheckWidth
                                Layout.fillHeight: true
                                CheckBox {
                                    id: rowCheckBox
                                    anchors.centerIn: parent
                                    implicitWidth: 18
                                    implicitHeight: 18
                                    padding: 0
                                    hoverEnabled: true
                                    checked: rowDelegate.isRowChecked
                                    onToggled: accountListView.toggleSelectRow(model.email)
                                }
                            }

                            // -------------------------------------------------
                            // Col 2: # 序号 (28px)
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
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                           ((theme && theme.ultraText) ? theme.ultraText : ((theme && theme.mode === "light") ? "#1C1917" : "#F8F3E6")) :
                                           ((theme && theme.text1) ? theme.text1 : "#ECF2EE")
                                }
                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 6
                                    anchors.bottomMargin: 6
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 3: 类别徽章 (78px: 20x ULTRA / PRO / FREE)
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
                                    readonly property bool isProBadge: !Boolean(model.claudeDisabled) && (model.tier !== "FREE")
                                    anchors.centerIn: parent
                                    width: isUltraBadge ? 68 : 54
                                    height: 20
                                    radius: 0
                                    color: isUltraBadge ?
                                           ((theme && theme.badgeUltraBg) ? theme.badgeUltraBg : ((theme && theme.mode === "light") ? "#FDE68A" : "#3B2A0E")) :
                                           (isProBadge ?
                                               ((theme && theme.badgeProBg) ? theme.badgeProBg : ((theme && theme.mode === "light") ? "#FEF3C7" : "#2E2312")) :
                                               ((theme && theme.badgeFreeBg) ? theme.badgeFreeBg : ((theme && theme.mode === "light") ? "#F1F5F9" : "#1E293B")))
                                    border.width: 1
                                    border.color: isUltraBadge ?
                                                  ((theme && theme.badgeUltraBorder) ? theme.badgeUltraBorder : "#D97706") :
                                                  (isProBadge ?
                                                      ((theme && theme.badgeProBorder) ? theme.badgeProBorder : ((theme && theme.mode === "light") ? "#D97706" : "#B45309")) :
                                                      ((theme && theme.badgeFreeBorder) ? theme.badgeFreeBorder : ((theme && theme.mode === "light") ? "#CBD5E1" : "#475569")))

                                    Text {
                                        anchors.centerIn: parent
                                        text: tierBadge.isUltraBadge ? "20x ULTRA" : (tierBadge.isProBadge ? "PRO" : "FREE")
                                        font.family: theme.monoFont
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: tierBadge.isUltraBadge ?
                                               ((theme && theme.badgeUltraFg) ? theme.badgeUltraFg : ((theme && theme.mode === "light") ? "#78350F" : "#FDE68A")) :
                                               (tierBadge.isProBadge ?
                                                   ((theme && theme.badgeProFg) ? theme.badgeProFg : ((theme && theme.mode === "light") ? "#92400E" : "#FCD34D")) :
                                                   ((theme && theme.badgeFreeFg) ? theme.badgeFreeFg : ((theme && theme.mode === "light") ? "#334155" : "#CBD5E1")))
                                    }

                                    MouseArea {
                                        id: tierBadgeMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: tierBadge.isUltraBadge ? Qt.ArrowCursor : Qt.PointingHandCursor
                                        ToolTip.visible: containsMouse
                                        ToolTip.delay: 450
                                        ToolTip.text: {
                                            if (tierBadge.isUltraBadge) {
                                                return qsTr("Google AI Ultra (Gemini 4 Neon + Claude 5.5)");
                                            }
                                            if (tierBadge.isProBadge) {
                                                return qsTr("PRO (Claude capable, click to switch to FREE)");
                                            }
                                            return qsTr("FREE (Weekly quota / no Claude, click to switch to PRO)");
                                        }
                                        onClicked: {
                                            listView.currentIndex = index;
                                            if (!tierBadge.isUltraBadge && backend && typeof backend.setAccountTier === "function") {
                                                var nextTier = tierBadge.isProBadge ? "FREE" : "PRO";
                                                backend.setAccountTier(model.email, nextTier);
                                            }
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 6
                                    anchors.bottomMargin: 6
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 4: 账号名称 (25% flex: 14px 专属拖拽手柄 + 用户名/脱敏名 + 地区角标 + 悬停快捷图标)
                            // -------------------------------------------------
                            Item {
                                id: col5AccountItem
                                Layout.preferredWidth: colAccountWidth
                                Layout.minimumWidth: colAccountWidth
                                Layout.maximumWidth: colAccountWidth
                                Layout.fillHeight: true
                                clip: true

                                // 1. 专属 14px 拖拽手柄图标 (⠿)
                                Item {
                                    id: dragHandle
                                    width: 14
                                    height: parent.height
                                    anchors.left: parent.left
                                    anchors.leftMargin: 4
                                    anchors.verticalCenter: parent.verticalCenter

                                    Text {
                                        anchors.centerIn: parent
                                        text: "⠿"
                                        font.family: theme.monoFont
                                        font.pixelSize: 12
                                        renderType: Text.NativeRendering
                                        opacity: (dragMouse.containsMouse || rowDelegate.isRowHovered || accountListView.dragFromIndex === index) ? 1.0 : 0.45
                                        color: (dragMouse.containsMouse || accountListView.dragFromIndex === index) ?
                                               ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                                               ((theme && theme.text3) ? theme.text3 : "#A8BEB4")
                                    }

                                    MouseArea {
                                        id: dragMouse
                                        anchors.fill: parent
                                        cursorShape: accountListView.dragFromIndex === index ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                        hoverEnabled: true
                                        preventStealing: true
                                        ToolTip.visible: containsMouse && accountListView.dragFromIndex < 0
                                        ToolTip.delay: 450
                                        ToolTip.text: qsTr("Drag to reorder")
                                        onPressed: function(mouse) {
                                            var dispName = accountListView.isPrivacyMasked ?
                                                (model.maskedDisplayName || model.displayUsername || "") :
                                                (model.displayUsername || "");
                                            accountListView.startRowDrag(index, dispName, dragMouse, mouse.x, mouse.y);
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

                                // 2. 用户名 / 碰撞安全脱敏名 + 地区受限标识
                                Row {
                                    id: accountNameRow
                                    z: 2
                                    anchors.left: dragHandle.right
                                    anchors.leftMargin: 3
                                    anchors.right: quickActionsRow.visible ? quickActionsRow.left : parent.right
                                    anchors.rightMargin: 4
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 4
                                    clip: true

                                    Text {
                                        id: accountNameText
                                        width: Math.min(implicitWidth, Math.max(24, parent.width - (regionFlagBadge.visible ? (regionFlagBadge.width + parent.spacing) : 0)))
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: accountListView.isPrivacyMasked ?
                                              (model.maskedDisplayName || model.displayUsername || "") :
                                              (model.displayUsername || "")
                                        font.family: theme.uiFont
                                        font.pixelSize: 12
                                        font.weight: rowDelegate.isRowActive ? Font.Bold : Font.DemiBold
                                        renderType: Text.NativeRendering
                                        elide: Text.ElideRight
                                        color: {
                                            if (rowDelegate.isRowActive) {
                                                if (rowDelegate.isUltraRow) {
                                                    return (theme && theme.ultraActiveText) ? theme.ultraActiveText :
                                                           ((theme && theme.mode === "light") ? "#065F46" : "#FCD34D");
                                                }
                                                return (theme && theme.accentText) ? theme.accentText :
                                                       ((theme && theme.mode === "light") ? "#047857" : "#6EE7B7");
                                            }
                                            if (rowDelegate.isUltraRow) {
                                                return (theme && theme.ultraText) ? theme.ultraText :
                                                       ((theme && theme.mode === "light") ? "#1C1917" : "#F8F3E6");
                                            }
                                            return (theme && theme.text1) ? theme.text1 : "#ECF2EE";
                                        }

                                        ToolTip.visible: nameMouse.containsMouse && !pinTopMouse.containsMouse && !copyQuickMouse.containsMouse && !dragMouse.containsMouse && !regionFlagMouse.containsMouse
                                        ToolTip.delay: 450
                                        ToolTip.text: (accountListView.isPrivacyMasked ?
                                                       (model.maskedDisplayName || model.displayUsername || "") :
                                                       (model.email || "")) + " (" + qsTr("Click to copy") + ")"
                                    }

                                    Rectangle {
                                        id: regionFlagBadge
                                        visible: Boolean(model.regionRestricted) && !quickActionsRow.visible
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
                                            ToolTip.delay: 450
                                            ToolTip.text: qsTr("Associated region restricted (CN). Click Unlock to open Google country association form.")
                                            onClicked: {
                                                if (backend && typeof backend.openRegionChange === "function") {
                                                    backend.openRegionChange(model.email, model.regionChangeUrl || "");
                                                }
                                            }
                                        }
                                    }
                                }

                                // 用户名点击复制 / 右键菜单
                                MouseArea {
                                    id: nameMouse
                                    z: 1
                                    anchors.left: dragHandle.right
                                    anchors.right: quickActionsRow.visible ? quickActionsRow.left : parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    hoverEnabled: true
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: function(mouse) {
                                        listView.currentIndex = index;
                                        if (mouse.button === Qt.RightButton) {
                                            rowContextMenu.openForRow(index, model, nameMouse, mouse.x, mouse.y);
                                        } else {
                                            rowDelegate.triggerCopyEmail();
                                        }
                                    }
                                }

                                // 3. 悬停快捷图标组 ([↑ 置顶] + [⧉ 复制邮箱 / ✓])
                                Row {
                                    id: quickActionsRow
                                    anchors.right: parent.right
                                    anchors.rightMargin: 6
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 3
                                    visible: (rowDelegate.isRowHovered || rowDelegate.justCopied) && accountListView.dragFromIndex === -1
                                    z: 3

                                    Rectangle {
                                        id: pinTopBtn
                                        visible: !model.isActive && index > 0
                                        width: 18
                                        height: 18
                                        radius: 0
                                        color: pinTopMouse.containsMouse ?
                                               ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                                               ((theme && theme.surface1) ? theme.surface1 : "#13221D")
                                        border.width: 1
                                        border.color: pinTopMouse.containsMouse ?
                                                      ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                                                      ((theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE")

                                        Text {
                                            id: pinTopText
                                            anchors.centerIn: parent
                                            text: "↑"
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: Font.Bold
                                            renderType: Text.NativeRendering
                                            color: pinTopMouse.containsMouse ?
                                                   ((theme && theme.accentText) ? theme.accentText : "#6EE7B7") :
                                                   ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                        }

                                        MouseArea {
                                            id: pinTopMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            ToolTip.visible: containsMouse
                                            ToolTip.delay: 450
                                            ToolTip.text: qsTr("Pin to top")
                                            onClicked: accountListView.moveAccountToTop(model.email)
                                        }
                                    }

                                    Rectangle {
                                        id: copyQuickBtn
                                        width: 18
                                        height: 18
                                        radius: 0
                                        color: rowDelegate.justCopied ?
                                               Qt.alpha((theme && theme.goodText) ? theme.goodText : "#34D399", 0.20) :
                                               (copyQuickMouse.containsMouse ?
                                                   ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                                                   ((theme && theme.surface1) ? theme.surface1 : "#13221D"))
                                        border.width: 1
                                        border.color: rowDelegate.justCopied ?
                                                      ((theme && theme.goodText) ? theme.goodText : "#34D399") :
                                                      (copyQuickMouse.containsMouse ?
                                                          ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                                                          ((theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"))

                                        Text {
                                            anchors.centerIn: parent
                                            text: rowDelegate.justCopied ? "✓" : "⧉"
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: Font.Bold
                                            renderType: Text.NativeRendering
                                            color: rowDelegate.justCopied ?
                                                   ((theme && theme.goodText) ? theme.goodText : "#34D399") :
                                                   (copyQuickMouse.containsMouse ?
                                                       ((theme && theme.accentText) ? theme.accentText : "#6EE7B7") :
                                                       ((theme && theme.text2) ? theme.text2 : "#DCE7E1"))
                                        }

                                        MouseArea {
                                            id: copyQuickMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            ToolTip.visible: containsMouse
                                            ToolTip.delay: 450
                                            ToolTip.text: rowDelegate.justCopied ? qsTr("Copied") : qsTr("Copy email")
                                            onClicked: rowDelegate.triggerCopyEmail()
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 6
                                    anchors.bottomMargin: 6
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 5: Gemini 配额单元格 (37.5% flex, 62px 倒计时无裁切)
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
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    spacing: 2

                                    // 上轨: 5H 滑动窗口
                                    RowLayout {
                                        visible: model.has5h
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 14
                                        spacing: 6

                                        Rectangle {
                                            width: 20
                                            height: 14
                                            Layout.preferredWidth: 20
                                            Layout.preferredHeight: 14
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D0F172A" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "5H"
                                                font.family: theme.monoFont
                                                font.pixelSize: 10
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 32
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C0F172A" : "#24ECF2EE")

                                            Rectangle {
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (model.gemini38QuotaW < 0.01 || model.gemini38Quota5h < 0.01) ? 0 :
                                                       Math.min(parent.width, Math.max(4, parent.width * (model.gemini38Quota5h || 0.0)))
                                                color: (model.gemini38QuotaW < 0.01) ?
                                                       accountListView.getQuotaBarColor(0) :
                                                       accountListView.getQuotaBarColor(model.gemini38Quota5h)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 32
                                            Layout.minimumWidth: 32
                                            text: (model.gemini38QuotaW < 0.01) ? "0%" :
                                                  accountListView.formatQuotaPct(model.gemini38Quota5h)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: (model.gemini38QuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   accountListView.getQuotaColor(model.gemini38Quota5h)
                                        }

                                        Text {
                                            Layout.preferredWidth: 62
                                            Layout.minimumWidth: 62
                                            text: accountListView.formatCountdownText(model.gemini38Reset5h, model.gemini38QuotaW, true)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: (model.gemini38QuotaW < 0.01) ? Font.Bold : Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: (model.gemini38QuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   ((rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                       ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                       ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#475569" : "#A8BEB4")))
                                        }
                                    }

                                    // 下轨: 周度总配额
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 14
                                        spacing: 6

                                        Rectangle {
                                            width: 20
                                            height: 14
                                            Layout.preferredWidth: 20
                                            Layout.preferredHeight: 14
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D0F172A" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "W"
                                                font.family: theme.monoFont
                                                font.pixelSize: 10
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 32
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C0F172A" : "#24ECF2EE")

                                            Rectangle {
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (model.gemini38QuotaW < 0.01) ? 0 :
                                                       Math.min(parent.width, Math.max(4, parent.width * (model.gemini38QuotaW || 0.0)))
                                                color: accountListView.getQuotaBarColor(model.gemini38QuotaW)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 32
                                            Layout.minimumWidth: 32
                                            text: accountListView.formatQuotaPct(model.gemini38QuotaW)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: accountListView.getQuotaColor(model.gemini38QuotaW)
                                        }

                                        Text {
                                            Layout.preferredWidth: 62
                                            Layout.minimumWidth: 62
                                            text: accountListView.formatCountdownText(model.gemini38ResetW, model.gemini38QuotaW, false)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: (rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                   ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                   ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#475569" : "#A8BEB4"))
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 6
                                    anchors.bottomMargin: 6
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 6: Claude 配额单元格 (37.5% flex, 无 Claude 显示 muted 提示)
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
                                    text: qsTr("No Claude")
                                    font.family: theme.uiFont
                                    font.pixelSize: 11
                                    font.weight: Font.Medium
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#475569" : "#A8BEB4")
                                }

                                ColumnLayout {
                                    visible: !Boolean(model.claudeDisabled)
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    spacing: 2

                                    // 上轨: 5H 滑动窗口
                                    RowLayout {
                                        visible: model.has5h
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 14
                                        spacing: 6

                                        Rectangle {
                                            width: 20
                                            height: 14
                                            Layout.preferredWidth: 20
                                            Layout.preferredHeight: 14
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D0F172A" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "5H"
                                                font.family: theme.monoFont
                                                font.pixelSize: 10
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 32
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C0F172A" : "#24ECF2EE")

                                            Rectangle {
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (model.claudeQuotaW < 0.01 || model.claudeQuota5h < 0.01) ? 0 :
                                                       Math.min(parent.width, Math.max(4, parent.width * (model.claudeQuota5h || 0.0)))
                                                color: (model.claudeQuotaW < 0.01) ?
                                                       accountListView.getQuotaBarColor(0) :
                                                       accountListView.getQuotaBarColor(model.claudeQuota5h)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 32
                                            Layout.minimumWidth: 32
                                            text: (model.claudeQuotaW < 0.01) ? "0%" :
                                                  accountListView.formatQuotaPct(model.claudeQuota5h)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: (model.claudeQuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   accountListView.getQuotaColor(model.claudeQuota5h)
                                        }

                                        Text {
                                            Layout.preferredWidth: 62
                                            Layout.minimumWidth: 62
                                            text: accountListView.formatCountdownText(model.claudeReset5h, model.claudeQuotaW, true)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: (model.claudeQuotaW < 0.01) ? Font.Bold : Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: (model.claudeQuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   ((rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                       ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                       ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#475569" : "#A8BEB4")))
                                        }
                                    }

                                    // 下轨: 周度总配额
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 14
                                        spacing: 6

                                        Rectangle {
                                            width: 20
                                            height: 14
                                            Layout.preferredWidth: 20
                                            Layout.preferredHeight: 14
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D0F172A" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "W"
                                                font.family: theme.monoFont
                                                font.pixelSize: 10
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 32
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C0F172A" : "#24ECF2EE")

                                            Rectangle {
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (model.claudeQuotaW < 0.01) ? 0 :
                                                       Math.min(parent.width, Math.max(4, parent.width * (model.claudeQuotaW || 0.0)))
                                                color: accountListView.getQuotaBarColor(model.claudeQuotaW)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 32
                                            Layout.minimumWidth: 32
                                            text: accountListView.formatQuotaPct(model.claudeQuotaW)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: accountListView.getQuotaColor(model.claudeQuotaW)
                                        }

                                        Text {
                                            Layout.preferredWidth: 62
                                            Layout.minimumWidth: 62
                                            text: accountListView.formatCountdownText(model.claudeResetW, model.claudeQuotaW, false)
                                            font.family: theme.monoFont
                                            font.pixelSize: 11
                                            font.weight: Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: (rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                   ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                   ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#475569" : "#A8BEB4"))
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 6
                                    anchors.bottomMargin: 6
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 7: 快速操作按钮组 (72px, 56x24px 主按钮)
                            // -------------------------------------------------
                            Item {
                                Layout.preferredWidth: colActionWidth
                                Layout.minimumWidth: colActionWidth
                                Layout.maximumWidth: colActionWidth
                                Layout.fillHeight: true

                                // 1. 在用徽章 (ACTIVE 状态)
                                Rectangle {
                                    id: btnInUse
                                    anchors.centerIn: parent
                                    visible: model.isActive
                                    width: 56
                                    height: 24
                                    radius: 0
                                    color: (theme && theme.mode === "light") ? "#047857" : "#6EE7B7"
                                    border.width: 1
                                    border.color: (theme && theme.mode === "light") ? "#047857" : "#6EE7B7"

                                    Text {
                                        anchors.centerIn: parent
                                        text: qsTr("In Use")
                                        font.family: theme.uiFont
                                        font.pixelSize: 11
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.mode === "light") ? "#FFFFFF" : "#0B1F17"
                                    }

                                    MouseArea {
                                        id: btnInUseMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        acceptedButtons: Qt.NoButton
                                        ToolTip.visible: containsMouse
                                        ToolTip.delay: 450
                                        ToolTip.text: qsTr("Currently active account")
                                    }
                                }

                                // 2. 地区受限解锁按钮
                                Rectangle {
                                    id: btnRegionUnlock
                                    anchors.centerIn: parent
                                    visible: !model.isActive && Boolean(model.regionRestricted)
                                    width: 56
                                    height: 24
                                    radius: 0
                                    color: (theme && theme.mode === "light") ?
                                           (btnRegionUnlockMouse.containsMouse ? "#9F1239" : "#BE123C") :
                                           (btnRegionUnlockMouse.containsMouse ? "#6B1D28" : "#4C161D")
                                    border.width: 1
                                    border.color: "#BE123C"

                                    Text {
                                        anchors.centerIn: parent
                                        text: qsTr("Unlock")
                                        font.family: theme.uiFont
                                        font.pixelSize: 11
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.mode === "light") ? "#FFFFFF" : "#FFE4E6"
                                    }

                                    MouseArea {
                                        id: btnRegionUnlockMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        ToolTip.visible: containsMouse
                                        ToolTip.delay: 450
                                        ToolTip.text: qsTr("Open Google country association change form")
                                        onClicked: {
                                            if (backend && typeof backend.openRegionChange === "function") {
                                                backend.openRegionChange(model.email, model.regionChangeUrl || "");
                                            }
                                        }
                                    }
                                }

                                // 3. 解封按钮 (BLOCKED 状态)
                                Rectangle {
                                    anchors.centerIn: parent
                                    visible: !model.isActive && !Boolean(model.regionRestricted) && model.isBlocked
                                    width: 56
                                    height: 24
                                    radius: 0
                                    color: (theme && theme.mode === "light") ?
                                           (btnUnblockMouse.containsMouse ? "#9F1239" : "#BE123C") :
                                           (btnUnblockMouse.containsMouse ? "#6B1D28" : "#4C161D")
                                    border.width: 1
                                    border.color: "#BE123C"

                                    Text {
                                        anchors.centerIn: parent
                                        text: qsTr("Unblock")
                                        font.family: theme.uiFont
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.mode === "light") ? "#FFFFFF" : "#FFE4E6"
                                    }

                                    MouseArea {
                                        id: btnUnblockMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        ToolTip.visible: containsMouse
                                        ToolTip.delay: 450
                                        ToolTip.text: qsTr("Unblock account")
                                        onClicked: {
                                            if (backend && typeof backend.unblockAccount === "function") {
                                                backend.unblockAccount(model.email);
                                            }
                                        }
                                    }
                                }

                                // 4. 切换按钮 (STANDBY 状态)
                                Rectangle {
                                    id: btnSwitch
                                    anchors.centerIn: parent
                                    visible: !model.isActive && !Boolean(model.regionRestricted) && !model.isBlocked
                                    width: 56
                                    height: 24
                                    radius: 0
                                    color: btnSwitchMouse.containsMouse ?
                                           ((theme && theme.surface3) ? theme.surface3 : ((theme && theme.mode === "light") ? "#F1F5F9" : "#1C2E27")) :
                                           ((theme && theme.mode === "light") ? "#FFFFFF" : "#1A2923")
                                    border.width: 1
                                    border.color: btnSwitchMouse.containsMouse ?
                                                  ((theme && theme.focusRing) ? theme.focusRing : "#34D399") :
                                                  ((theme && theme.controlBorder) ? theme.controlBorder : ((theme && theme.mode === "light") ? "#380F172A" : "#38ECF2EE"))

                                    Text {
                                        anchors.centerIn: parent
                                        text: qsTr("Switch")
                                        font.family: theme.uiFont
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.mode === "light") ? "#1E293B" : "#E2ECE7"
                                    }

                                    MouseArea {
                                        id: btnSwitchMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        ToolTip.visible: containsMouse
                                        ToolTip.delay: 450
                                        ToolTip.text: qsTr("Switch to this account")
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
        // 4. 底部极简状态与按键键帽导航栏 (26px 高)
        // =============================================================
        Rectangle {
            id: bottomBar
            Layout.fillWidth: true
            Layout.preferredHeight: 26
            radius: 0
            color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#13221D")
            border.width: 1
            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                spacing: 8

                // 左侧: 互斥总账统计 (PRO + FREE == Total, ULTRA <= PRO)
                Text {
                    Layout.fillWidth: true
                    text: {
                        var totalN = accountModel ? (accountModel.totalAccounts || accountModel.rowCount()) : 0;
                        var proN = accountModel ? (typeof accountModel.proCount !== "undefined" ? accountModel.proCount : (accountModel.paidProCount || 0)) : 0;
                        var ultraN = accountModel ? (accountModel.ultraCount || 0) : 0;
                        var freeN = accountModel ? (accountModel.freeCount || 0) : 0;
                        if (ultraN > 0) {
                            return qsTr("%1 Total · PRO %2 (%3 ULTRA) · FREE %4")
                                   .arg(totalN).arg(proN).arg(ultraN).arg(freeN);
                        }
                        return qsTr("%1 Total · PRO %2 · FREE %3")
                               .arg(totalN).arg(proN).arg(freeN);
                    }
                    font.family: theme.uiFont
                    font.pixelSize: 11
                    elide: Text.ElideRight
                    renderType: Text.NativeRendering
                    color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                }

                // 右侧: 直角按键键帽组
                RowLayout {
                    spacing: 6

                    Repeater {
                        model: [
                            { key: "J/K", label: qsTr("Select") },
                            { key: "Enter", label: qsTr("Switch") },
                            { key: "/", label: qsTr("Search") },
                            { key: "?", label: qsTr("Help") }
                        ]

                        delegate: RowLayout {
                            spacing: 4

                            Rectangle {
                                height: 16
                                implicitWidth: keycapText.implicitWidth + 8
                                radius: 0
                                color: (theme && theme.surface2) ? theme.surface2 : ((theme && theme.mode === "light") ? "#F8FAFC" : "#15231E")
                                border.width: 1
                                border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")

                                Text {
                                    id: keycapText
                                    anchors.centerIn: parent
                                    text: modelData.key
                                    font.family: theme.monoFont
                                    font.pixelSize: 10
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                                }
                            }

                            Text {
                                text: modelData.label
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                renderType: Text.NativeRendering
                                color: (theme && theme.text3) ? theme.text3 : "#A8BEB4"
                            }
                        }
                    }
                }
            }
        }
    }

    // -------------------------------------------------------------------------
    // 右键上下文菜单 (0px 直角, 1px 发丝边框)
    // -------------------------------------------------------------------------
    Menu {
        id: rowContextMenu
        padding: 4

        property int targetIndex: -1
        property string targetEmail: ""
        property bool targetActive: false
        property bool targetBlocked: false
        property bool targetRegionRestricted: false
        property string targetRegionUrl: ""
        property bool targetIsUltra: false
        property bool targetIsPro: false

        function openForRow(idx, modelData, sourceItem, mouseX, mouseY) {
            targetIndex = idx;
            targetEmail = modelData.email || "";
            targetActive = Boolean(modelData.isActive);
            targetBlocked = Boolean(modelData.isBlocked);
            targetRegionRestricted = Boolean(modelData.regionRestricted);
            targetRegionUrl = modelData.regionChangeUrl || "";
            targetIsUltra = Boolean(modelData.isUltra);
            targetIsPro = !Boolean(modelData.claudeDisabled) && (modelData.tier !== "FREE");
            var pt = sourceItem.mapToItem(accountListView, mouseX, mouseY);
            x = Math.min(pt.x, accountListView.width - width - 8);
            y = Math.min(pt.y, accountListView.height - height - 8);
            open();
        }

        background: Rectangle {
            implicitWidth: 168
            radius: 0
            color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#162620")
            border.width: 1
            border.color: (theme && theme.controlBorder) ? theme.controlBorder : ((theme && theme.mode === "light") ? "#380F172A" : "#38ECF2EE")
        }

        delegate: MenuItem {
            id: ctxItem
            implicitHeight: visible ? 28 : 0
            visible: enabled || true
            contentItem: Text {
                text: ctxItem.text
                font.family: theme.uiFont
                font.pixelSize: 11
                font.weight: Font.Medium
                renderType: Text.NativeRendering
                verticalAlignment: Text.AlignVCenter
                color: ctxItem.highlighted ?
                       ((theme && theme.accentText) ? theme.accentText : "#6EE7B7") :
                       ((theme && theme.text1) ? theme.text1 : "#ECF2EE")
            }
            background: Rectangle {
                radius: 0
                color: ctxItem.highlighted ?
                       ((theme && theme.surface3) ? theme.surface3 : ((theme && theme.mode === "light") ? "#F1F5F9" : "#1C2E27")) :
                       "transparent"
            }
        }

        MenuItem {
            text: qsTr("Switch Account")
            visible: !rowContextMenu.targetActive
            height: visible ? 28 : 0
            onTriggered: {
                if (backend && typeof backend.switchAccount === "function") {
                    backend.switchAccount(rowContextMenu.targetEmail);
                }
            }
        }

        MenuItem {
            text: qsTr("Pin to Top")
            visible: rowContextMenu.targetIndex > 0
            height: visible ? 28 : 0
            onTriggered: accountListView.moveAccountToTop(rowContextMenu.targetEmail)
        }

        MenuItem {
            text: qsTr("Refresh Quotas")
            onTriggered: {
                if (backend && typeof backend.refreshQuota === "function") {
                    backend.refreshQuota(true);
                }
            }
        }

        MenuItem {
            text: qsTr("Copy Email")
            onTriggered: {
                if (backend && typeof backend.copyToClipboard === "function") {
                    backend.copyToClipboard(rowContextMenu.targetEmail);
                }
            }
        }

        MenuItem {
            text: rowContextMenu.targetRegionRestricted ? qsTr("Unlock Region") : qsTr("Unblock Account")
            visible: rowContextMenu.targetBlocked || rowContextMenu.targetRegionRestricted
            height: visible ? 28 : 0
            onTriggered: {
                if (rowContextMenu.targetRegionRestricted && backend && typeof backend.openRegionChange === "function") {
                    backend.openRegionChange(rowContextMenu.targetEmail, rowContextMenu.targetRegionUrl);
                } else if (backend && typeof backend.unblockAccount === "function") {
                    backend.unblockAccount(rowContextMenu.targetEmail);
                }
            }
        }

        MenuItem {
            text: rowContextMenu.targetIsPro ? qsTr("Set Tier: FREE") : qsTr("Set Tier: PRO")
            visible: !rowContextMenu.targetIsUltra
            height: visible ? 28 : 0
            onTriggered: {
                if (backend && typeof backend.setAccountTier === "function") {
                    backend.setAccountTier(rowContextMenu.targetEmail, rowContextMenu.targetIsPro ? "FREE" : "PRO");
                }
            }
        }

        MenuItem {
            text: qsTr("Delete Account")
            onTriggered: accountListView.openDeleteConfirm([rowContextMenu.targetEmail])
        }
    }

    // -------------------------------------------------------------------------
    // 拖拽悬浮预览徽章 (精确跟随光标)
    // -------------------------------------------------------------------------
    Rectangle {
        id: dragGhostBadge
        visible: accountListView.dragFromIndex >= 0
        x: Math.max(8, Math.min(accountListView.width - width - 8, accountListView.dragCursorX + 16))
        y: Math.max(8, Math.min(accountListView.height - height - 8, accountListView.dragCursorY - height / 2))
        width: dragGhostRow.implicitWidth + 24
        height: 26
        radius: 0
        z: 999
        color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#162620")
        border.width: 1
        border.color: (theme && theme.focusRing) ? theme.focusRing : "#34D399"

        RowLayout {
            id: dragGhostRow
            anchors.centerIn: parent
            spacing: 6

            Text {
                text: "⠿"
                font.family: theme.monoFont
                font.pixelSize: 12
                color: (theme && theme.focusRing) ? theme.focusRing : "#34D399"
            }

            Text {
                text: accountListView.dragAccountName
                font.family: theme.uiFont
                font.pixelSize: 12
                font.weight: Font.DemiBold
                color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
            }
        }
    }

    // =========================================================================
    // 彻底删除账号二次确认弹窗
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
            color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#162620")
            border.color: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5"
            border.width: 1
            radius: 0
        }

        Overlay.modal: Rectangle {
            color: "#94060C0A"
        }

        contentItem: ColumnLayout {
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                AppIcon {
                    name: "warning"
                    size: 18
                    tint: (theme && theme.dangerText) ? theme.dangerText : "#FCA5A5"
                }
                Text {
                    text: qsTr("Operation Confirmation")
                    font.family: theme.uiFont
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                    color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                    Layout.fillWidth: true
                }
            }

            Text {
                Layout.fillWidth: true
                text: qsTr("Are you sure you want to delete %n account(s)?", "", accountListView.pendingDeleteEmails.length)
                font.family: theme.uiFont
                font.pixelSize: 12
                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                wrapMode: Text.WordWrap
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A0F172A" : "#1AECF2EE")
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
                           ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") : "transparent"
                    border.width: 1
                    border.color: (theme && theme.hairline) ? theme.hairline : "#1AECF2EE"

                    Text {
                        anchors.centerIn: parent
                        text: qsTr("Cancel")
                        font.family: theme.uiFont
                        font.pixelSize: 12
                        color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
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
                    color: (theme && theme.mode === "light") ? "#BE123C" : "#4C161D"
                    border.width: 1
                    border.color: "#BE123C"

                    Text {
                        anchors.centerIn: parent
                        text: qsTr("Delete")
                        font.family: theme.uiFont
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        color: (theme && theme.mode === "light") ? "#FFFFFF" : "#FFE4E6"
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        hoverEnabled: true
                        onClicked: {
                            var emails = accountListView.pendingDeleteEmails;
                            if (backend && typeof backend.deleteAccounts === "function") {
                                backend.deleteAccounts(emails);
                            }
                            accountListView.clearSelection();
                            accountListView.pendingDeleteEmails = [];
                            deleteConfirmDialog.close();
                        }
                    }
                }
            }
        }
    }
}
