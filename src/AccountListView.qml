import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.impl 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15

Item {
    id: accountListView

    // =========================================================================
    // 0. 544px 超瘦锁定宽度的精密列几何常数 (Strict Header-Data Row Synchronization)
    //    innerChromeWidth = 528px (Main 8px L/R margin)
    //    8px 固定开销 = 外框 2px (左右各 1px) + 右侧独立滚动条槽位 6px
    //    innerTableWidth = 520px = 24 + 20 + 70 + 86 + 135 + 135 + 50
    // =========================================================================
    readonly property int innerTableWidth: 520
    readonly property int availColsWidth: innerTableWidth
    readonly property int extraColsWidth: 0
    readonly property int extraAccWidth: 0
    readonly property int extraGeminiWidth: 0
    readonly property int extraClaudeWidth: 0

    readonly property int colCheckWidth: 24
    readonly property int colIndexWidth: 20
    readonly property int colTierWidth: 70
    readonly property int colAccountWidth: 86
    readonly property int colGeminiWidth: 135
    readonly property int colClaudeWidth: 135
    readonly property int colActionWidth: 50
    readonly property int rowHeight: 38
    readonly property int defaultPageSize: 20
    readonly property int pageSize: {
        var raw = (backend && backend.settings && backend.settings.page_size !== undefined)
                  ? Number(backend.settings.page_size)
                  : defaultPageSize;
        return (raw === 10 || raw === 15 || raw === 20) ? raw : defaultPageSize;
    }
    property int currentPageIndex: 0
    readonly property int pageCount: Math.max(1, Math.ceil(listView.count / pageSize))
    readonly property int currentPage: Math.max(0, Math.min(pageCount - 1, currentPageIndex))

    function gotoPage(p) {
        currentPageIndex = Math.max(0, Math.min(pageCount - 1, p));
        listView.contentY = 0;
        clearKeyboardFocus();
    }

    onPageSizeChanged: {
        if (currentPageIndex >= pageCount) {
            currentPageIndex = Math.max(0, pageCount - 1);
        }
        listView.contentY = 0;
    }

    onPageCountChanged: {
        if (currentPageIndex >= pageCount) {
            currentPageIndex = Math.max(0, pageCount - 1);
        }
    }

    // Modal guard & dismissal for Main.qml
    readonly property bool isModalOpen: deleteConfirmDialog.visible || rowContextMenu.visible || dragFromIndex >= 0
    function closeModals() {
        if (dragFromIndex >= 0) cancelRowDrag();
        if (rowContextMenu.visible) rowContextMenu.close();
        if (deleteConfirmDialog.visible) deleteConfirmDialog.close();
    }

    property var pendingDeleteEmails: []

    function openDeleteConfirm(emails) {
        pendingDeleteEmails = emails || [];
        if (pendingDeleteEmails.length > 0) {
            deleteConfirmDialog.open();
        }
    }

    // =========================================================================
    // 拖拽排序状态与坐标映射
    // =========================================================================
    property int dragFromIndex: -1
    property int dragTargetRow: -1
    property bool dragInsertBefore: true
    property string dragAccountName: ""
    property string dragAccountEmail: ""
    property real dragCursorX: 0
    property real dragCursorY: 0
    property double dragLastMoveMs: 0

    function findFilteredIndexByEmail(email) {
        if (!proxyModel || !email) return -1;
        var cnt = proxyModel.rowCount();
        for (var i = 0; i < cnt; ++i) {
            var acc = proxyModel.getFilteredAccount(i);
            if (acc && acc.email === email) return i;
        }
        return -1;
    }

    function startRowDrag(idx, name, sourceItem, mouseX, mouseY, email) {
        if (dragFromIndex >= 0) {
            cancelRowDrag();
        }
        var targetEmail = email || "";
        if (!targetEmail && proxyModel) {
            var a0 = proxyModel.getFilteredAccount(idx);
            if (a0 && a0.email) targetEmail = a0.email;
        }
        if (proxyModel && proxyModel.sortField !== "default") {
            proxyModel.setSortRule("default", Qt.DescendingOrder);
            var resolved = findFilteredIndexByEmail(targetEmail);
            if (resolved >= 0) idx = resolved;
        }
        if (idx < 0 || (proxyModel && idx >= proxyModel.rowCount())) {
            cancelRowDrag();
            return;
        }
        dragFromIndex = idx;
        dragTargetRow = idx;
        dragInsertBefore = true;
        dragAccountName = name;
        dragAccountEmail = targetEmail;
        dragLastMoveMs = Date.now();
        listView.interactive = false;

        var posInRoot = sourceItem.mapToItem(accountListView, mouseX, mouseY);
        dragCursorX = posInRoot.x;
        dragCursorY = posInRoot.y;
    }

    function updateRowDrag(sourceItem, mouseX, mouseY) {
        if (dragFromIndex < 0) return;
        dragLastMoveMs = Date.now();

        var posInRoot = sourceItem.mapToItem(accountListView, mouseX, mouseY);
        dragCursorX = posInRoot.x;
        dragCursorY = posInRoot.y;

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

        var pageStart = accountListView.currentPage * accountListView.pageSize;
        var pageEnd = Math.min(listView.count - 1, pageStart + accountListView.pageSize - 1);
        var targetRow = pageStart + Math.floor(clampedY / rowHeight);
        targetRow = Math.max(pageStart, Math.min(pageEnd, targetRow));

        var yInRow = clampedY - ((targetRow - pageStart) * rowHeight);
        var insertBefore = (yInRow < rowHeight / 2);

        dragTargetRow = targetRow;
        dragInsertBefore = insertBefore;
    }

    function finishRowDrag() {
        listView.interactive = true;
        var fromIdx = dragFromIndex;
        var draggedEmail = dragAccountEmail;
        var targetRow = dragTargetRow;
        var insertBefore = dragInsertBefore;

        dragFromIndex = -1;
        dragTargetRow = -1;
        dragAccountName = "";
        dragAccountEmail = "";

        if (draggedEmail) {
            var liveIdx = findFilteredIndexByEmail(draggedEmail);
            if (liveIdx >= 0) fromIdx = liveIdx;
        }
        if (fromIdx >= 0 && targetRow >= 0) {
            executeReorder(fromIdx, targetRow, insertBefore);
        }
    }

    function cancelRowDrag() {
        listView.interactive = true;
        dragFromIndex = -1;
        dragTargetRow = -1;
        dragAccountName = "";
        dragAccountEmail = "";
    }

    // 防止后台刷新、模型重置或窗口失焦导致拖拽状态卡死
    Connections {
        target: accountModel
        function onModelAboutToBeReset() { if (accountListView.dragFromIndex >= 0) accountListView.cancelRowDrag(); }
    }
    Connections {
        target: proxyModel
        function onModelAboutToBeReset() { if (accountListView.dragFromIndex >= 0) accountListView.cancelRowDrag(); }
        function onRowsRemoved() { if (accountListView.dragFromIndex >= 0) accountListView.cancelRowDrag(); }
    }
    Connections {
        target: accountListView.Window.window
        ignoreUnknownSignals: true
        function onActiveChanged() {
            if (accountListView.Window.window && !accountListView.Window.window.active && accountListView.dragFromIndex >= 0) {
                accountListView.cancelRowDrag();
            }
        }
    }
    Timer {
        id: dragSafetyWatchdog
        interval: 200
        repeat: true
        running: accountListView.dragFromIndex >= 0
        onTriggered: {
            if (accountListView.Window.window && !accountListView.Window.window.active) {
                accountListView.cancelRowDrag();
                return;
            }
            if (accountListView.dragLastMoveMs > 0 && (Date.now() - accountListView.dragLastMoveMs) > 15000) {
                accountListView.cancelRowDrag();
            }
        }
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

    property var selectedEmails: ({})
    property int selectedCount: Object.keys(selectedEmails).length

    signal selectionChanged(int count)
    signal addAccountRequested()
    signal resetFiltersRequested()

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

    // 主流 :focus-visible 键盘焦点态：默认与鼠标点击均不显示外框，仅 J/K/方向键临时浮现，点击/Esc/切换即消失
    property bool keyboardFocusVisible: false

    function clearKeyboardFocus() {
        keyboardFocusVisible = false;
        listView.currentIndex = -1;
    }

    // 快捷键列表导航方法 (严格限定在当前页 20 条范围内)
    function selectNext() {
        if (listView.count === 0) return;
        var pageStart = currentPage * pageSize;
        var pageEnd = Math.min(listView.count - 1, pageStart + pageSize - 1);
        var nextIdx = (!keyboardFocusVisible || listView.currentIndex < pageStart || listView.currentIndex > pageEnd)
            ? pageStart
            : Math.min(pageEnd, listView.currentIndex + 1);
        keyboardFocusVisible = true;
        listView.currentIndex = nextIdx;
        listView.positionViewAtIndex(nextIdx, ListView.Contain);
    }

    function selectPrevious() {
        if (listView.count === 0) return;
        var pageStart = currentPage * pageSize;
        var pageEnd = Math.min(listView.count - 1, pageStart + pageSize - 1);
        var prevIdx = (!keyboardFocusVisible || listView.currentIndex < pageStart || listView.currentIndex > pageEnd)
            ? pageEnd
            : Math.max(pageStart, listView.currentIndex - 1);
        keyboardFocusVisible = true;
        listView.currentIndex = prevIdx;
        listView.positionViewAtIndex(prevIdx, ListView.Contain);
    }

    function activateCurrent() {
        if (!keyboardFocusVisible) return;
        if (listView.currentIndex >= 0 && listView.currentIndex < listView.count) {
            var acc = proxyModel.getFilteredAccount(listView.currentIndex);
            clearKeyboardFocus();
            if (acc && acc.email && !acc.isActive && backend) {
                if (acc.regionRestricted && typeof backend.openRegionChange === "function") {
                    backend.openRegionChange(acc.email, acc.regionChangeUrl || "");
                } else {
                    backend.switchAccount(acc.email);
                }
            }
        }
    }

    function selectNextRow() { selectNext(); }
    function selectPrevRow() { selectPrevious(); }
    function switchSelectedRow() { activateCurrent(); }

    // 配额颜色判定阈值逻辑 (WCAG AA+ 语义色)
    function getQuotaColor(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return (theme && theme.text3) ? theme.text3 : "#A8BEB4";
        if (ratio < 0.01) return (theme && theme.dangerText) ? theme.dangerText : ((theme && theme.mode === "light") ? "#9E2133" : "#E08E96");
        if (ratio >= 0.50) return (theme && theme.goodText) ? theme.goodText : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1");
        if (ratio >= 0.20) return (theme && theme.warningText) ? theme.warningText : ((theme && theme.mode === "light") ? "#8F5E10" : "#DEC17A");
        return (theme && theme.mode === "light") ? "#9A3F14" : "#DEA179";
    }

    function getQuotaBarColor(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return (theme && theme.text3) ? theme.text3 : "#A8BEB4";
        if (ratio < 0.01) return (theme && theme.mode === "light") ? "#AD2B3E" : "#A83A49";
        if (ratio >= 0.50) return (theme && theme.mode === "light") ? "#235D4B" : "#3F826A";
        if (ratio >= 0.20) return (theme && theme.mode === "light") ? "#B37A1E" : "#B89339";
        return (theme && theme.mode === "light") ? "#B45222" : "#BD6B3B";
    }

    function formatQuotaPct(ratio) {
        if (ratio === undefined || ratio === null || isNaN(ratio)) return "0%";
        var clamped = Math.max(0.0, Math.min(1.0, Number(ratio)));
        if (clamped < 0.01) return "0%";
        return Math.round(clamped * 100.0 + 1e-9) + "%";
    }

    function formatCountdownText(rawVal, quotaW, is5h) {
        if (is5h && quotaW < 0.01) return "Capped";
        if (!rawVal || rawVal === "--" || rawVal === "—") return is5h ? "4h 59m" : "6d 23h";
        if (rawVal === "待预热" || rawVal === "满额" || rawVal === "Full") return is5h ? "4h 59m" : "6d 23h";
        if (rawVal === "用尽" || rawVal === "Depleted" || rawVal === "Capped") return "Capped";
        if (rawVal === "即将恢复" || rawVal === "即将重置") return qsTr("Soon");
        return rawVal;
    }

    function parseCountdownSeconds(rawVal) {
        if (!rawVal) return -1;
        var s = String(rawVal).trim();
        var m = s.match(/^(\d+)d\s+(\d+)h$/);
        if (m) return (parseInt(m[1], 10) * 86400) + (parseInt(m[2], 10) * 3600);
        m = s.match(/^(\d+)h\s+(\d+)m$/);
        if (m) return (parseInt(m[1], 10) * 3600) + (parseInt(m[2], 10) * 60);
        return -1;
    }

    function isImminentReset(rawVal, quotaW, is5h, resetTs) {
        if (is5h && quotaW < 0.01) return false;
        if (resetTs && resetTs > 0) {
            var rem = resetTs - Math.floor(Date.now() / 1000);
            return rem > 0 && rem < 600;
        }
        var sec = parseCountdownSeconds(rawVal);
        return sec >= 0 && sec < 600;
    }

    function formatWallClockFromEpoch(epochSec) {
        if (accountModel && typeof accountModel.formatWallClock === "function") {
            return accountModel.formatWallClock(epochSec);
        }
        var d = new Date(epochSec * 1000);
        var now = new Date();
        var hh = ("0" + d.getHours()).slice(-2);
        var mm = ("0" + d.getMinutes()).slice(-2);
        if (d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate()) {
            return hh + ":" + mm;
        }
        var mo = ("0" + (d.getMonth() + 1)).slice(-2);
        var dd = ("0" + d.getDate()).slice(-2);
        return mo + "-" + dd + " " + hh + ":" + mm;
    }

    function formatSyncAgeText(ts, syncAgeStr) {
        if (syncAgeStr && String(syncAgeStr).length > 0) return String(syncAgeStr);
        if (!ts || ts <= 0) return qsTr("Never synced");
        var diff = Math.max(0, Math.floor(Date.now() / 1000) - ts);
        if (diff < 60) return qsTr("Synced just now");
        if (diff < 3600) return qsTr("Synced %1m ago").arg(Math.floor(diff / 60));
        return qsTr("Synced %1h ago").arg(Math.floor(diff / 3600));
    }

    function formatSyncShort(ts) {
        if (!ts || ts <= 0) return qsTr("Never");
        var diff = Math.max(0, Math.floor(Date.now() / 1000) - ts);
        if (diff < 60) return qsTr("Just now");
        if (diff < 3600) return qsTr("%1m ago").arg(Math.floor(diff / 60));
        if (diff < 86400) return qsTr("%1h ago").arg(Math.floor(diff / 3600));
        return qsTr("%1d ago").arg(Math.floor(diff / 86400));
    }

    function buildQuotaTooltip(label, rawVal, quotaVal, quotaW, is5h, resetTs, syncShortStr, isOptimistic, scopeMissing, isWeeklyEst) {
        var headerBadge = "";
        var lines = [];
        if (is5h && quotaW < 0.01) {
            headerBadge = "!Capped";
        } else if (!is5h && isOptimistic) {
            headerBadge = qsTr("Pending");
        } else {
            var pctVal = Math.round(Math.max(0, Math.min(1, Number(quotaVal || 0))) * 100);
            headerBadge = pctVal + "%";
            var epoch = (resetTs && resetTs > 0) ? resetTs : 0;
            if (epoch <= 0) {
                var sec = parseCountdownSeconds(rawVal);
                if (sec > 0) {
                    epoch = Math.floor(Date.now() / 1000) + sec;
                }
            }
            if (epoch > 0) {
                lines.push(qsTr("Resets") + "\t" + formatWallClockFromEpoch(epoch));
            }
        }
        if (syncShortStr && String(syncShortStr).length > 0) {
            lines.push(qsTr("Synced") + "\t" + syncShortStr);
        }
        if (!is5h && scopeMissing && isWeeklyEst) {
            lines.push("!" + qsTr("Re-login via + Add for cloud W"));
        }
        return label + "\t" + headerBadge + (lines.length > 0 ? ("\n" + lines.join("\n")) : "");
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 6

        // =============================================================
        // 表格总容器：0px 直角 + 1px 发丝外框 + 顶部精工高光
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
                          ((theme && theme.mode === "light") ? "#381C1F1D" : "#38ECF2EE"))
            clip: true

            Rectangle {
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: 1
                height: 1
                z: 20
                color: (theme && theme.mode === "light") ? "#FFFFFF" : "#0DFFFFFF"
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0

                // =============================================================
                // 1. 固定表格表头行 (26px 高)
                // =============================================================
                Rectangle {
                    id: headerRow
                    Layout.fillWidth: true
                    Layout.preferredHeight: 26
                    radius: 0
                    color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#13221D")
                    border.width: 0

                    Rectangle {
                        anchors.bottom: parent.bottom
                        anchors.left: parent.left
                        anchors.right: parent.right
                        height: 1
                        color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 0
                        anchors.rightMargin: 6
                        spacing: 0

                        // Col 1: 全选复选框 (24px)
                        Item {
                            Layout.preferredWidth: colCheckWidth
                            Layout.minimumWidth: colCheckWidth
                            Layout.maximumWidth: colCheckWidth
                            Layout.fillHeight: true
                            CheckBox {
                                id: headerCheckBox
                                anchors.centerIn: parent
                                anchors.horizontalCenterOffset: 2
                                implicitWidth: 16
                                implicitHeight: 16
                                padding: 0
                                checked: accountListView.selectedCount > 0 &&
                                         proxyModel && (accountListView.selectedCount === proxyModel.rowCount())
                                indicator: Rectangle {
                                    anchors.centerIn: parent
                                    width: 13
                                    height: 13
                                    radius: 0
                                    color: headerCheckBox.checked ?
                                           ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1") :
                                           "transparent"
                                    border.width: 1
                                    border.color: headerCheckBox.checked ?
                                                  ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1") :
                                                  ((theme && theme.controlBorder) ? theme.controlBorder : ((theme && theme.mode === "light") ? "#381C1F1D" : "#38ECF2EE"))
                                    Text {
                                        anchors.centerIn: parent
                                        visible: headerCheckBox.checked
                                        text: "✓"
                                        font.family: theme.monoFont
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        color: (theme && theme.mode === "light") ? "#FFFFFF" : "#0A1410"
                                    }
                                }
                                onToggled: {
                                    if (checked) {
                                        accountListView.selectAllVisible();
                                    } else {
                                        accountListView.clearSelection();
                                    }
                                }
                            }
                        }

                        // Col 2: # 序号 (22px)
                        Rectangle {
                            Layout.preferredWidth: colIndexWidth
                            Layout.minimumWidth: colIndexWidth
                            Layout.maximumWidth: colIndexWidth
                            Layout.fillHeight: true
                            color: "transparent"

                            RowLayout {
                                anchors.centerIn: parent
                                spacing: 1

                                Text {
                                    text: "#"
                                    font.family: theme.monoFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (proxyModel && proxyModel.sortField === "index") ?
                                           ((theme && theme.accentText) ? theme.accentText : "#8BCBB1") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "index") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 9
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#8BCBB1"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 5
                                anchors.bottomMargin: 5
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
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

                        // Col 3: 类别 (68px)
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
                                           ((theme && theme.accentText) ? theme.accentText : "#8BCBB1") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "tier") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 9
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#8BCBB1"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 5
                                anchors.bottomMargin: 5
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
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

                        // Col 4: 账号 (86px)
                        Rectangle {
                            Layout.preferredWidth: colAccountWidth
                            Layout.minimumWidth: colAccountWidth
                            Layout.maximumWidth: colAccountWidth
                            Layout.fillHeight: true
                            color: "transparent"

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 11
                                anchors.rightMargin: 2
                                spacing: 2

                                Text {
                                    text: qsTr("Account")
                                    font.family: theme.uiFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    elide: Text.ElideRight
                                    color: (proxyModel && (proxyModel.sortField === "account" || proxyModel.sortField === "username")) ?
                                           ((theme && theme.accentText) ? theme.accentText : "#8BCBB1") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "account" || proxyModel.sortField === "username") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 9
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#8BCBB1"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 5
                                anchors.bottomMargin: 5
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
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

                        // Col 5: Gemini 配额 (166px)
                        Rectangle {
                            Layout.preferredWidth: colGeminiWidth
                            Layout.minimumWidth: colGeminiWidth
                            Layout.maximumWidth: colGeminiWidth
                            Layout.fillHeight: true
                            color: "transparent"

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 6
                                anchors.rightMargin: 5
                                spacing: 3

                                Text {
                                    text: qsTr("Gemini")
                                    font.family: theme.uiFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    elide: Text.ElideRight
                                    color: (proxyModel && (proxyModel.sortField === "gemini38_w" || proxyModel.sortField === "gemini_w")) ?
                                           ((theme && theme.accentText) ? theme.accentText : "#8BCBB1") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "gemini38_w" || proxyModel.sortField === "gemini_w") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 9
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#8BCBB1"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 5
                                anchors.bottomMargin: 5
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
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

                        // Col 6: Claude 配额 (166px)
                        Rectangle {
                            Layout.preferredWidth: colClaudeWidth
                            Layout.minimumWidth: colClaudeWidth
                            Layout.maximumWidth: colClaudeWidth
                            Layout.fillHeight: true
                            color: "transparent"

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 6
                                anchors.rightMargin: 5
                                spacing: 3

                                Text {
                                    text: qsTr("Claude")
                                    font.family: theme.uiFont
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    elide: Text.ElideRight
                                    color: (proxyModel && proxyModel.sortField === "claude_w") ?
                                           ((theme && theme.accentText) ? theme.accentText : "#8BCBB1") :
                                           ((theme && theme.text2) ? theme.text2 : "#DCE7E1")
                                }

                                Text {
                                    visible: proxyModel ? (proxyModel.sortField === "claude_w") : false
                                    text: (proxyModel && proxyModel.sortOrder === Qt.DescendingOrder) ? "↓" : "↑"
                                    font.pixelSize: 9
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.accentText) ? theme.accentText : "#8BCBB1"
                                }
                            }

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                anchors.topMargin: 5
                                anchors.bottomMargin: 5
                                width: 1
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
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

                        // Col 7: 操作 (52px)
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
                // 1.5. 渐进式批量操作工具栏 (32px 高，加 6px 间距共 38px)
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
                    border.color: (theme && theme.accent) ? theme.accent : "#8BCBB1"
                    clip: true

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 8

                        RowLayout {
                            spacing: 6
                            Rectangle {
                                width: 6
                                height: 6
                                radius: 0
                                color: (theme && theme.accent) ? theme.accent : "#8BCBB1"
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

                        Rectangle {
                            height: 22
                            implicitWidth: btnExportText.implicitWidth + 16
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

                        Rectangle {
                            height: 22
                            implicitWidth: btnDeleteText.implicitWidth + 16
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

                        Rectangle {
                            height: 22
                            implicitWidth: btnCancelText.implicitWidth + 14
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
                // 2. 账号列表数据视图 (6px 专属滚动条槽位, 4px 滑块, 严格 20/页分页)
                // =============================================================
                Item {
                    id: listViewport
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true

                ListView {
                    id: listView
                    anchors.fill: parent
                    clip: true
                    model: proxyModel
                    currentIndex: -1
                    highlightFollowsCurrentItem: false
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
                        width: 6
                        padding: 1
                        hoverEnabled: true
                        contentItem: Rectangle {
                            implicitWidth: 4
                            radius: 0
                            visible: listScrollBar.shouldShowScrollBar
                            color: listScrollBar.pressed ?
                                   ((theme && theme.accent) ? theme.accent : "#8BCBB1") :
                                   (listScrollBar.hovered ?
                                       Qt.alpha((theme && theme.accent) ? theme.accent : "#8BCBB1", 0.85) :
                                       ((theme && theme.mode === "light") ? "#885C6660" : "#94A8BEB4"))
                        }
                        background: Rectangle {
                            implicitWidth: 6
                            radius: 0
                            visible: listScrollBar.shouldShowScrollBar
                            color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#13221D")
                            Rectangle {
                                anchors.left: parent.left
                                anchors.top: parent.top
                                anchors.bottom: parent.bottom
                                width: 1
                                radius: 0
                                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                            }
                        }
                    }

                    // 加载骨架态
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
                                    anchors.leftMargin: 32
                                    anchors.rightMargin: 14
                                    spacing: 10

                                    Rectangle {
                                        Layout.preferredWidth: 54
                                        Layout.preferredHeight: 16
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.preferredWidth: 96
                                        Layout.preferredHeight: 12
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 5
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 5
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                    Rectangle {
                                        Layout.preferredWidth: 44
                                        Layout.preferredHeight: 20
                                        radius: 0
                                        color: (theme && theme.trackBg) ? theme.trackBg : "#24ECF2EE"
                                    }
                                }
                            }
                        }
                    }

                    // ---------------------------------------------------------
                    // 3. 账号行委托 (38px 等高, 严格 20/页 视口切片, 6 级优先级)
                    // ---------------------------------------------------------
                    delegate: Rectangle {
                        id: rowDelegate
                        readonly property int pageStart: accountListView.currentPage * accountListView.pageSize
                        readonly property int pageEnd: pageStart + accountListView.pageSize
                        readonly property bool isOnCurrentPage: (index >= pageStart && index < pageEnd)

                        width: listView.width
                        height: isOnCurrentPage ? accountListView.rowHeight : 0
                        visible: isOnCurrentPage
                        radius: 0
                        opacity: (accountListView.dragFromIndex === index) ? 0.35 : 1.0

                        property bool isRowActive: model.isActive || false
                        property bool isRowBlocked: model.isBlocked || false
                        property bool isRowRegionRestricted: Boolean(model.regionRestricted)
                        property bool isRowSelected: accountListView.selectedEmails[model.email] === true
                        property bool isRowChecked: isRowSelected
                        readonly property bool isManualLockedRow: (model.isActive || false) && ((model.manualLockRemaining || 0) > 0)
                        readonly property bool isKeyboardCurrent: accountListView.keyboardFocusVisible && listView.currentIndex === index
                        readonly property bool isUltraRow: Boolean(model.isUltra)
                        readonly property bool isRowRefreshing: Boolean(backend && backend.isRefreshing && backend.refreshingEmail === model.email)

                        readonly property bool isRowHovered: rowMouse.containsMouse ||
                            tierBadgeMouse.containsMouse ||
                            dragMouse.containsMouse ||
                            nameMouse.containsMouse ||
                            regionFlagMouse.containsMouse ||
                            aicodeScopeMouse.containsMouse ||
                            refreshQuickMouse.containsMouse ||
                            rowCheckBox.hovered ||
                            btnSwitchMouse.containsMouse ||
                            btnRegionUnlockMouse.containsMouse ||
                            btnUnblockMouse.containsMouse ||
                            btnInUseMouse.containsMouse

                        readonly property color rowBgColor: (index % 2 === 0) ?
                            ((theme && theme.rowEven) ? theme.rowEven : ((theme && theme.mode === "light") ? "#FFFFFF" : "#111C18")) :
                            ((theme && theme.rowOdd) ? theme.rowOdd : ((theme && theme.mode === "light") ? "#F7F6F1" : "#15231E"))

                        readonly property color effectiveRowBg: {
                            if (isRowActive) {
                                if (isUltraRow) {
                                    return (theme && theme.ultraActiveRowBg) ? theme.ultraActiveRowBg :
                                           ((theme && theme.mode === "light") ? "#FEF3C7" : "#2B2415");
                                }
                                return (theme && theme.activeRowBg) ? theme.activeRowBg :
                                       ((theme && theme.mode === "light") ? "#E9F1ED" : "#18382D");
                            }
                            if (isRowChecked) {
                                return (theme && theme.selectedRowBg) ? theme.selectedRowBg :
                                       ((theme && theme.mode === "light") ? "#E9F1ED" : "#1A332B");
                            }
                            if (isRowHovered) {
                                return (theme && theme.surface3) ? theme.surface3 :
                                       ((theme && theme.mode === "light") ? "#F2F0E8" : "#1C2E27");
                            }
                            if (isRowBlocked || isRowRegionRestricted) {
                                if (index % 2 === 1) {
                                    return (theme && theme.mode === "light") ? "#F0D8D6" : "#321B20";
                                }
                                return (theme && theme.blockedRowBg) ? theme.blockedRowBg :
                                       ((theme && theme.mode === "light") ? "#F7E6E5" : "#271519");
                            }
                            if (isUltraRow) {
                                if (index % 2 === 1) {
                                    return (theme && theme.mode === "light") ? "#F1E5C2" : "#2B2616";
                                }
                                return (theme && theme.ultraRowBg) ? theme.ultraRowBg :
                                       ((theme && theme.mode === "light") ? "#FBF4DE" : "#1F1C10");
                            }
                            return rowBgColor;
                        }

                        color: effectiveRowBg
                        Behavior on color { ColorAnimation { duration: 90 } }

                        // 在用行完整 1px 翡翠绿四边内高亮框（唯一默认视觉主角，0px 直角）
                        Rectangle {
                            objectName: "activeRowFrame"
                            anchors.fill: parent
                            anchors.rightMargin: 6
                            color: "transparent"
                            radius: 0
                            border.width: 1
                            border.color: (theme && theme.mode === "light") ? "#1B5E4A" : "#55B38F"
                            visible: rowDelegate.isRowActive
                            z: 8
                        }

                        // 拖拽排序顶部插入指示线
                        Rectangle {
                            anchors.top: parent.top
                            anchors.left: parent.left
                            anchors.right: parent.right
                            height: 3
                            radius: 0
                            z: 100
                            color: (theme && theme.focusRing) ? theme.focusRing : ((theme && theme.accent) ? theme.accent : "#8BCBB1")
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
                            color: (theme && theme.focusRing) ? theme.focusRing : ((theme && theme.accent) ? theme.accent : "#8BCBB1")
                            visible: accountListView.dragTargetRow === index && !accountListView.dragInsertBefore &&
                                     accountListView.dragFromIndex !== index
                        }

                        // 左侧语义指示竖条 (在用行加粗至 4px 亮翡翠主条，其余 3px，单行刷新时亮墨绿)
                        Rectangle {
                            objectName: "rowLeftAccentBar"
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            width: isRowActive ? 4 : 3
                            radius: 0
                            visible: isRowActive || isUltraRow || isRowBlocked || isRowRegionRestricted || rowDelegate.isRowRefreshing
                            color: rowDelegate.isRowRefreshing ?
                                   ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1") :
                                   (isRowActive ?
                                       ((theme && theme.mode === "light") ? "#1B5E4A" : "#58B894") :
                                       ((isRowBlocked || isRowRegionRestricted) ?
                                           ((theme && theme.dangerText) ? theme.dangerText : "#F87171") :
                                           ((theme && theme.mode === "light") ? "#D97706" : "#F59E0B")))
                            z: 9
                        }

                        // 键盘 J/K 临时焦点行柔化内描边 (仅键盘导航可见，视觉层次低于在用行，点击/Esc/切换自动消失)
                        Rectangle {
                            objectName: "keyboardFocusFrame"
                            anchors.fill: parent
                            anchors.rightMargin: 6
                            anchors.bottomMargin: 1
                            color: "transparent"
                            radius: 0
                            border.width: 1
                            border.color: Qt.alpha((theme && theme.focusRing) ? theme.focusRing : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1"), 0.52)
                            visible: rowDelegate.isKeyboardCurrent && !rowDelegate.isRowActive
                            z: 7
                        }

                        // 底部 1px 行间发丝分割线
                        Rectangle {
                            anchors.bottom: parent.bottom
                            anchors.left: parent.left
                            anchors.right: parent.right
                            height: 1
                            radius: 0
                            visible: !rowDelegate.isRowActive
                            color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                        }

                        // 行点击清除键盘焦点与右键上下文菜单
                        MouseArea {
                            id: rowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            cursorShape: Qt.ArrowCursor
                            onClicked: function(mouse) {
                                accountListView.clearKeyboardFocus();
                                if (mouse.button === Qt.RightButton) {
                                    rowContextMenu.openForRow(index, model, rowMouse, mouse.x, mouse.y);
                                }
                            }
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 0
                            anchors.rightMargin: 6
                            spacing: 0

                            // -------------------------------------------------
                            // Col 1: 行复选框 (24px)
                            // -------------------------------------------------
                            Item {
                                Layout.preferredWidth: colCheckWidth
                                Layout.minimumWidth: colCheckWidth
                                Layout.maximumWidth: colCheckWidth
                                Layout.fillHeight: true
                                CheckBox {
                                    id: rowCheckBox
                                    anchors.centerIn: parent
                                    anchors.horizontalCenterOffset: 2
                                    implicitWidth: 16
                                    implicitHeight: 16
                                    padding: 0
                                    hoverEnabled: true
                                    checked: rowDelegate.isRowChecked
                                    indicator: Rectangle {
                                        anchors.centerIn: parent
                                        width: 13
                                        height: 13
                                        radius: 0
                                        color: rowCheckBox.checked ?
                                               ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1") :
                                               "transparent"
                                        border.width: 1
                                        border.color: rowCheckBox.checked ?
                                                      ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1") :
                                                      ((theme && theme.controlBorder) ? theme.controlBorder : ((theme && theme.mode === "light") ? "#381C1F1D" : "#38ECF2EE"))
                                        Text {
                                            anchors.centerIn: parent
                                            visible: rowCheckBox.checked
                                            text: "✓"
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: Font.Bold
                                            color: (theme && theme.mode === "light") ? "#FFFFFF" : "#0A1410"
                                        }
                                    }
                                    onToggled: accountListView.toggleSelectRow(model.email)
                                }
                            }

                            // -------------------------------------------------
                            // Col 2: # 序号 (22px)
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
                                    font.pixelSize: 10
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
                                    anchors.topMargin: 5
                                    anchors.bottomMargin: 5
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 3: 类别徽章 (70px: 56px 统一徽章居中，两侧 7px 舒适留白)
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
                                    width: 56
                                    height: 19
                                    radius: 0
                                    color: isUltraBadge ?
                                           ((theme && theme.badgeUltraBg) ? theme.badgeUltraBg : ((theme && theme.mode === "light") ? "#FDE68A" : "#3B2A0E")) :
                                           (isProBadge ?
                                               ((theme && theme.badgeProBg) ? theme.badgeProBg : ((theme && theme.mode === "light") ? "#FEF3C7" : "#2E2312")) :
                                               ((theme && theme.badgeFreeBg) ? theme.badgeFreeBg : ((theme && theme.mode === "light") ? "#F2F0E8" : "#262B28")))
                                    border.width: 1
                                    border.color: isUltraBadge ?
                                                  ((theme && theme.badgeUltraBorder) ? theme.badgeUltraBorder : "#D97706") :
                                                  (isProBadge ?
                                                      ((theme && theme.badgeProBorder) ? theme.badgeProBorder : ((theme && theme.mode === "light") ? "#D97706" : "#B45309")) :
                                                      ((theme && theme.badgeFreeBorder) ? theme.badgeFreeBorder : ((theme && theme.mode === "light") ? "#C2CCC6" : "#56615B")))

                                    Text {
                                        anchors.centerIn: parent
                                        text: tierBadge.isUltraBadge ? "20x ULTRA" : (tierBadge.isProBadge ? "PRO" : "FREE")
                                        font.family: theme.monoFont
                                        font.pixelSize: 9
                                        font.weight: Font.Bold
                                        font.letterSpacing: 0.1
                                        renderType: Text.NativeRendering
                                        color: tierBadge.isUltraBadge ?
                                               ((theme && theme.badgeUltraFg) ? theme.badgeUltraFg : ((theme && theme.mode === "light") ? "#78350F" : "#FDE68A")) :
                                               (tierBadge.isProBadge ?
                                                   ((theme && theme.badgeProFg) ? theme.badgeProFg : ((theme && theme.mode === "light") ? "#92400E" : "#FCD34D")) :
                                                   ((theme && theme.badgeFreeFg) ? theme.badgeFreeFg : ((theme && theme.mode === "light") ? "#3A433E" : "#C2CCC6")))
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
                                                return "20x ULTRA\tULTRA\n" + qsTr("Models") + "\tGemini 4 · Claude 5.5";
                                            }
                                            if (tierBadge.isProBadge) {
                                                return "PRO\tPRO\n" + qsTr("Models") + "\tGemini 4 · Claude 5.5\n" + qsTr("Click") + "\t" + qsTr("Switch to FREE");
                                            }
                                            return "FREE\tFREE\n" + qsTr("Models") + "\tGemini 4\n" + qsTr("Click") + "\t" + qsTr("Switch to PRO");
                                        }
                                        onClicked: {
                                            accountListView.clearKeyboardFocus();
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
                                    anchors.topMargin: 5
                                    anchors.bottomMargin: 5
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 4: 账号名称 (114px: 12px 手柄 + 4px + 用户名, 悬浮渐隐快捷浮层零抖动)
                            // -------------------------------------------------
                            Item {
                                id: col5AccountItem
                                Layout.preferredWidth: colAccountWidth
                                Layout.minimumWidth: colAccountWidth
                                Layout.maximumWidth: colAccountWidth
                                Layout.fillHeight: true
                                clip: true

                                Item {
                                    id: dragHandle
                                    width: 10
                                    height: parent.height
                                    anchors.left: parent.left
                                    anchors.leftMargin: 1
                                    anchors.verticalCenter: parent.verticalCenter

                                    property string rowEmailRef: model.email || ""
                                    Component.onDestruction: {
                                        if (accountListView.dragFromIndex >= 0 && accountListView.dragAccountEmail === rowEmailRef) {
                                            accountListView.cancelRowDrag();
                                        }
                                    }

                                    Text {
                                        anchors.centerIn: parent
                                        text: "⠿"
                                        font.family: theme.monoFont
                                        font.pixelSize: 11
                                        renderType: Text.NativeRendering
                                        opacity: (dragMouse.containsMouse || rowDelegate.isRowHovered || accountListView.dragFromIndex === index) ? 1.0 : 0.40
                                        color: (dragMouse.containsMouse || accountListView.dragFromIndex === index) ?
                                               ((theme && theme.focusRing) ? theme.focusRing : "#72B499") :
                                               ((theme && theme.text3) ? theme.text3 : "#8E9F96")
                                    }

                                    MouseArea {
                                        id: dragMouse
                                        anchors.fill: parent
                                        acceptedButtons: Qt.LeftButton
                                        cursorShape: accountListView.dragFromIndex >= 0 ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                        hoverEnabled: true
                                        preventStealing: true
                                        ToolTip.visible: containsMouse && accountListView.dragFromIndex < 0
                                        ToolTip.delay: 450
                                        ToolTip.text: qsTr("Drag to reorder")
                                        onPressed: function(mouse) {
                                            var dispName = accountListView.isPrivacyMasked ?
                                                (model.maskedDisplayName || model.displayUsername || "") :
                                                (model.displayUsername || "");
                                            accountListView.startRowDrag(index, dispName, dragMouse, mouse.x, mouse.y, model.email || "");
                                            mouse.accepted = true;
                                        }
                                        onPositionChanged: function(mouse) {
                                            if (accountListView.dragFromIndex >= 0) {
                                                if (!(mouse.buttons & Qt.LeftButton)) {
                                                    accountListView.finishRowDrag();
                                                    return;
                                                }
                                                accountListView.updateRowDrag(dragMouse, mouse.x, mouse.y);
                                            }
                                        }
                                        onReleased: function(mouse) {
                                            if (accountListView.dragFromIndex >= 0) {
                                                accountListView.finishRowDrag();
                                            }
                                        }
                                        onCanceled: {
                                            if (accountListView.dragFromIndex >= 0) {
                                                accountListView.cancelRowDrag();
                                            }
                                        }
                                    }
                                }

                                // 用户名保持 100% 原始宽度绝不截断，多机角标独立锚定于单元格右上角
                                Row {
                                    id: accountNameRow
                                    objectName: "accountNameRow"
                                    z: 2
                                    anchors.left: dragHandle.right
                                    anchors.leftMargin: 2
                                    anchors.right: parent.right
                                    anchors.rightMargin: 2
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    spacing: 2
                                    clip: false

                                    Text {
                                        id: accountNameText
                                        width: Math.min(implicitWidth, Math.max(24, parent.width - (regionFlagBadge.visible ? (regionFlagBadge.width + parent.spacing) : 0) - (aicodeScopeBadge.visible ? (aicodeScopeBadge.width + parent.spacing) : 0)))
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: accountListView.isPrivacyMasked ?
                                              (model.maskedDisplayName || model.displayUsername || "") :
                                              (model.displayUsername || "")
                                        font.family: theme.uiFont
                                        font.pixelSize: 11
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
                                                       ((theme && theme.mode === "light") ? "#154235" : "#8BCBB1");
                                            }
                                            if (rowDelegate.isUltraRow) {
                                                return (theme && theme.ultraText) ? theme.ultraText :
                                                       ((theme && theme.mode === "light") ? "#1C1917" : "#F8F3E6");
                                            }
                                            return (theme && theme.text1) ? theme.text1 : "#ECF2EE";
                                        }

                                        ToolTip.visible: nameMouse.containsMouse && !refreshQuickMouse.containsMouse && !dragMouse.containsMouse && !regionFlagMouse.containsMouse && !aicodeScopeMouse.containsMouse
                                        ToolTip.delay: 450
                                        ToolTip.text: {
                                            var baseName = accountListView.isPrivacyMasked ?
                                                (model.maskedDisplayName || model.displayUsername || "") :
                                                (model.email || "");
                                            var tierTag = rowDelegate.isUltraRow ? "ULTRA" :
                                                          (String(model.tier || "").toUpperCase() === "FREE" ? "FREE" : "PRO");
                                            var tip = baseName + "\t" + tierTag + "\n" +
                                                      qsTr("Synced") + "\t" + accountListView.formatSyncShort(model.lastRefreshedTs || 0);
                                            var fnodes = model.fleetNodes || [];
                                            if (fnodes.length > 0) {
                                                tip += "\n" + qsTr("Host") + "\t#" + fnodes.join(" · #");
                                            }
                                            if (model.aicodeScopeMissing) {
                                                tip += "\n!" + qsTr("Missing aicode scope, re-auth required");
                                                if (model.weeklyEstimated) {
                                                    tip += "\n!" + qsTr("Re-login via + Add for cloud W");
                                                }
                                            }
                                            return tip;
                                        }
                                    }

                                    Rectangle {
                                        id: regionFlagBadge
                                        visible: Boolean(model.regionRestricted)
                                        width: 16
                                        height: 12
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
                                            ToolTip.text: qsTr("Region Restricted") + "\t!CN\n!" + qsTr("Click Unlock to open Google region form")
                                            onClicked: {
                                                if (backend && typeof backend.openRegionChange === "function") {
                                                    backend.openRegionChange(model.email, model.regionChangeUrl || "");
                                                }
                                            }
                                        }
                                    }

                                    Rectangle {
                                        id: aicodeScopeBadge
                                        objectName: "aicodeScopeBadge"
                                        readonly property bool isLightTheme: Boolean(theme && theme.mode === "light")
                                        visible: Boolean(model.aicodeScopeMissing)
                                        width: aicodeScopeLabel.implicitWidth + 8
                                        height: 14
                                        anchors.verticalCenter: parent.verticalCenter
                                        radius: 0
                                        color: isLightTheme ? "#FEF3C7" : "#382106"
                                        border.width: 1
                                        border.color: "#D97706"

                                        Text {
                                            id: aicodeScopeLabel
                                            anchors.centerIn: parent
                                            text: qsTr("Re-auth")
                                            font.family: theme.uiFont
                                            font.pixelSize: 9
                                            font.weight: Font.Bold
                                            renderType: Text.NativeRendering
                                            color: aicodeScopeBadge.isLightTheme ? "#92400E" : "#FCD34D"
                                        }

                                        MouseArea {
                                            id: aicodeScopeMouse
                                            anchors.fill: parent
                                            z: 2
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            ToolTip.visible: containsMouse
                                            ToolTip.delay: 350
                                            ToolTip.text: qsTr("Missing aicode scope, re-auth required")
                                            onClicked: {
                                                if (backend && typeof backend.startOAuthLogin === "function") {
                                                    backend.startOAuthLogin();
                                                }
                                            }
                                        }
                                    }
                                }

                                // 多机防撞号右上角角标 (12x11, 仅开启且 >=2 台机器在线时显示，零截断零边框裁切)
                                Row {
                                    id: fleetBadgesRow
                                    objectName: "fleetBadgesRow"
                                    z: 3
                                    readonly property var nodesList: model.fleetNodes || []
                                    visible: nodesList.length > 0
                                    anchors.top: parent.top
                                    anchors.topMargin: 2
                                    anchors.right: parent.right
                                    anchors.rightMargin: 3
                                    spacing: 2

                                    Repeater {
                                        model: fleetBadgesRow.nodesList
                                        delegate: Rectangle {
                                            readonly property bool isSelfNode: Boolean(accountModel && accountModel.selfFleetNode && String(modelData) === String(accountModel.selfFleetNode))
                                            readonly property bool isLightTheme: Boolean(theme && theme.mode === "light")
                                            objectName: "fleetNodeBadge_" + String(modelData)
                                            width: 12
                                            height: 11
                                            radius: 0
                                            color: isSelfNode ?
                                                   (isLightTheme ? "#1B5E4A" : "#225442") :
                                                   (isLightTheme ? "#EBE8DF" : "#1B2B25")
                                            border.width: 1
                                            border.color: isSelfNode ?
                                                          (isLightTheme ? "#1B5E4A" : "#63C29D") :
                                                          (isLightTheme ? "#7C8680" : "#7C9C8E")

                                            Text {
                                                anchors.centerIn: parent
                                                text: String(modelData)
                                                font.family: theme.monoFont
                                                font.pixelSize: 8
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: parent.isSelfNode ?
                                                       (parent.isLightTheme ? "#FFFFFF" : "#EDF8F3") :
                                                       (parent.isLightTheme ? "#242E2A" : "#E1EFE8")
                                            }
                                        }
                                    }
                                }

                                MouseArea {
                                    id: nameMouse
                                    z: 1
                                    anchors.left: dragHandle.right
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    hoverEnabled: true
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                                    cursorShape: Qt.ArrowCursor
                                    onClicked: function(mouse) {
                                        accountListView.clearKeyboardFocus();
                                        if (mouse.button === Qt.RightButton) {
                                            rowContextMenu.openForRow(index, model, nameMouse, mouse.x, mouse.y);
                                        }
                                    }
                                }

                                // 悬浮快捷动作浮层 (仅保留单行刷新微按钮，平滑渐变遮罩覆盖右边缘)
                                Item {
                                    id: quickActionsOverlay
                                    anchors.right: parent.right
                                    anchors.rightMargin: 1
                                    anchors.top: parent.top
                                    anchors.topMargin: 1
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: 1
                                    width: quickActionsRow.implicitWidth + 8
                                    visible: (rowDelegate.isRowHovered || rowDelegate.isRowRefreshing) && accountListView.dragFromIndex === -1
                                    z: 5

                                    Rectangle {
                                        anchors.fill: parent
                                        gradient: Gradient {
                                            orientation: Gradient.Horizontal
                                            GradientStop { position: 0.0; color: "transparent" }
                                            GradientStop { position: 0.45; color: rowDelegate.effectiveRowBg }
                                            GradientStop { position: 1.0; color: rowDelegate.effectiveRowBg }
                                        }
                                    }

                                    Row {
                                        id: quickActionsRow
                                        anchors.right: parent.right
                                        anchors.rightMargin: 1
                                        anchors.verticalCenter: parent.verticalCenter
                                        spacing: 2

                                        Rectangle {
                                            id: refreshQuickBtn
                                            width: 14
                                            height: 14
                                            radius: 0
                                            color: rowDelegate.isRowRefreshing ?
                                                   Qt.alpha((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1", 0.18) :
                                                   (refreshQuickMouse.containsMouse ?
                                                       ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                                                       ((theme && theme.surface1) ? theme.surface1 : "#13221D"))
                                            border.width: 1
                                            border.color: (rowDelegate.isRowRefreshing || refreshQuickMouse.containsMouse) ?
                                                          ((theme && theme.focusRing) ? theme.focusRing : "#8BCBB1") :
                                                          ((theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE")

                                            Text {
                                                id: refreshQuickText
                                                anchors.centerIn: parent
                                                text: "↻"
                                                font.family: theme.monoFont
                                                font.pixelSize: 10
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (rowDelegate.isRowRefreshing || refreshQuickMouse.containsMouse) ?
                                                       ((theme && theme.accentText) ? theme.accentText : "#8BCBB1") :
                                                       ((theme && theme.text2) ? theme.text2 : "#DCE7E1")

                                                RotationAnimation on rotation {
                                                    running: rowDelegate.isRowRefreshing
                                                    from: 0
                                                    to: 360
                                                    duration: 800
                                                    loops: Animation.Infinite
                                                    onStopped: rotation = 0
                                                }
                                            }

                                            MouseArea {
                                                id: refreshQuickMouse
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                cursorShape: rowDelegate.isRowRefreshing ? Qt.BusyCursor : Qt.PointingHandCursor
                                                ToolTip.visible: containsMouse
                                                ToolTip.delay: 450
                                                ToolTip.text: qsTr("Refresh Account")
                                                onClicked: {
                                                    if (backend && typeof backend.refreshAccount === "function") {
                                                        backend.refreshAccount(model.email);
                                                    } else if (backend && typeof backend.refreshQuota === "function") {
                                                        backend.refreshQuota(true);
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 5
                                    anchors.bottomMargin: 5
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 5: Gemini 配额单元格 (166px = 5 + 18 + 4 + 42 + 4 + 28 + 4 + 56 + 5)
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
                                    anchors.leftMargin: 3
                                    anchors.rightMargin: 3
                                    spacing: 2
                                    opacity: Boolean(model.quotaStale) ? 0.72 : 1.0

                                    // 上轨: 5H 滑动窗口
                                    RowLayout {
                                        visible: model.has5h
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 13
                                        spacing: 3

                                        Rectangle {
                                            width: 16
                                            height: 13
                                            Layout.preferredWidth: 16
                                            Layout.preferredHeight: 13
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D1C1F1D" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "5H"
                                                font.family: theme.monoFont
                                                font.pixelSize: 9
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 28
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C1C1F1D" : "#24ECF2EE")

                                            Rectangle {
                                                id: g5hFill
                                                readonly property real pctVal: (model.gemini38QuotaW < 0.01) ? 0.0 : (model.gemini38Quota5h || 0.0)
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (pctVal < 0.01) ? 0 : Math.min(parent.width, Math.max(4, parent.width * pctVal))
                                                color: accountListView.getQuotaBarColor(pctVal)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

                                                Rectangle {
                                                    anchors.right: parent.right
                                                    anchors.top: parent.top
                                                    anchors.bottom: parent.bottom
                                                    width: 2
                                                    visible: g5hFill.width >= 4 && g5hFill.pctVal > 0.01 && g5hFill.pctVal < 0.995
                                                    color: (theme && theme.mode === "light") ? "#66FFFFFF" : "#80FFFFFF"
                                                }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 27
                                            Layout.minimumWidth: 27
                                            text: (model.gemini38QuotaW < 0.01) ? "0%" :
                                                  accountListView.formatQuotaPct(model.gemini38Quota5h)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: (model.gemini38QuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   accountListView.getQuotaColor(model.gemini38Quota5h)
                                        }

                                        Text {
                                            readonly property bool soon: accountListView.isImminentReset(model.gemini38Reset5h, model.gemini38QuotaW, true, model.gemini38Reset5hTs || 0)
                                            Layout.preferredWidth: 45
                                            Layout.minimumWidth: 45
                                            text: accountListView.formatCountdownText(model.gemini38Reset5h, model.gemini38QuotaW, true)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: (model.gemini38QuotaW < 0.01 || soon) ? Font.Bold : Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: (model.gemini38QuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   (soon ?
                                                       ((theme && theme.mode === "light") ? "#164A3B" : "#A3D6BF") :
                                                       ((rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                           ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                           ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#56615B" : "#A8BEB4"))))

                                            MouseArea {
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                acceptedButtons: Qt.NoButton
                                                property string tip: accountListView.buildQuotaTooltip(
                                                    "Gemini 5H",
                                                    model.gemini38Reset5h,
                                                    model.gemini38Quota5h,
                                                    model.gemini38QuotaW,
                                                    true,
                                                    model.gemini38Reset5hTs || 0,
                                                    accountListView.formatSyncShort(model.lastRefreshedTs || 0),
                                                    false,
                                                    Boolean(model.aicodeScopeMissing),
                                                    Boolean(model.weeklyEstimated)
                                                )
                                                ToolTip.visible: containsMouse && tip !== ""
                                                ToolTip.delay: 350
                                                ToolTip.text: tip
                                            }
                                        }
                                    }

                                    // 下轨: 周度总配额
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 13
                                        spacing: 3

                                        Rectangle {
                                            width: 16
                                            height: 13
                                            Layout.preferredWidth: 16
                                            Layout.preferredHeight: 13
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D1C1F1D" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "W"
                                                font.family: theme.monoFont
                                                font.pixelSize: 9
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 28
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C1C1F1D" : "#24ECF2EE")

                                            Rectangle {
                                                id: gWFill
                                                readonly property real pctVal: model.gemini38QuotaW || 0.0
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (pctVal < 0.01) ? 0 : Math.min(parent.width, Math.max(4, parent.width * pctVal))
                                                color: accountListView.getQuotaBarColor(pctVal)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

                                                Rectangle {
                                                    anchors.right: parent.right
                                                    anchors.top: parent.top
                                                    anchors.bottom: parent.bottom
                                                    width: 2
                                                    visible: gWFill.width >= 4 && gWFill.pctVal > 0.01 && gWFill.pctVal < 0.995
                                                    color: (theme && theme.mode === "light") ? "#66FFFFFF" : "#80FFFFFF"
                                                }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 27
                                            Layout.minimumWidth: 27
                                            text: accountListView.formatQuotaPct(model.gemini38QuotaW)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: accountListView.getQuotaColor(model.gemini38QuotaW)
                                        }

                                        Text {
                                            readonly property bool isOptimistic: Boolean(model.quotaOptimistic)
                                            readonly property bool soon: !isOptimistic && accountListView.isImminentReset(model.gemini38ResetW, model.gemini38QuotaW, false, model.gemini38ResetWTs || 0)
                                            Layout.preferredWidth: 45
                                            Layout.minimumWidth: 45
                                            text: isOptimistic ? qsTr("Pending") : accountListView.formatCountdownText(model.gemini38ResetW, model.gemini38QuotaW, false)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: (soon || isOptimistic) ? Font.Bold : Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: isOptimistic ?
                                                   ((theme && theme.mode === "light") ? "#8F5E10" : "#DBBC7F") :
                                                   (soon ?
                                                       ((theme && theme.mode === "light") ? "#164A3B" : "#A3D6BF") :
                                                       ((rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                           ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                           ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#56615B" : "#A8BEB4"))))

                                            MouseArea {
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                acceptedButtons: Qt.NoButton
                                                property string tip: accountListView.buildQuotaTooltip(
                                                    "Gemini W",
                                                    model.gemini38ResetW,
                                                    model.gemini38QuotaW,
                                                    model.gemini38QuotaW,
                                                    false,
                                                    model.gemini38ResetWTs || 0,
                                                    accountListView.formatSyncShort(model.lastRefreshedTs || 0),
                                                    Boolean(model.quotaOptimistic),
                                                    Boolean(model.aicodeScopeMissing),
                                                    Boolean(model.weeklyEstimated)
                                                )
                                                ToolTip.visible: containsMouse && tip !== ""
                                                ToolTip.delay: 350
                                                ToolTip.text: tip
                                            }
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 5
                                    anchors.bottomMargin: 5
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 6: Claude 配额单元格 (166px, 无 Claude 显示 muted 提示)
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
                                    font.pixelSize: 10
                                    font.weight: Font.Medium
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#56615B" : "#A8BEB4")
                                }

                                ColumnLayout {
                                    visible: !Boolean(model.claudeDisabled)
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.leftMargin: 3
                                    anchors.rightMargin: 3
                                    spacing: 2
                                    opacity: Boolean(model.quotaStale) ? 0.72 : 1.0

                                    // 上轨: 5H 滑动窗口
                                    RowLayout {
                                        visible: model.has5h
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 13
                                        spacing: 3

                                        Rectangle {
                                            width: 16
                                            height: 13
                                            Layout.preferredWidth: 16
                                            Layout.preferredHeight: 13
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D1C1F1D" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "5H"
                                                font.family: theme.monoFont
                                                font.pixelSize: 9
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 28
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C1C1F1D" : "#24ECF2EE")

                                            Rectangle {
                                                id: c5hFill
                                                readonly property real pctVal: (model.claudeQuotaW < 0.01) ? 0.0 : (model.claudeQuota5h || 0.0)
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (pctVal < 0.01) ? 0 : Math.min(parent.width, Math.max(4, parent.width * pctVal))
                                                color: accountListView.getQuotaBarColor(pctVal)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

                                                Rectangle {
                                                    anchors.right: parent.right
                                                    anchors.top: parent.top
                                                    anchors.bottom: parent.bottom
                                                    width: 2
                                                    visible: c5hFill.width >= 4 && c5hFill.pctVal > 0.01 && c5hFill.pctVal < 0.995
                                                    color: (theme && theme.mode === "light") ? "#66FFFFFF" : "#80FFFFFF"
                                                }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 27
                                            Layout.minimumWidth: 27
                                            text: (model.claudeQuotaW < 0.01) ? "0%" :
                                                  accountListView.formatQuotaPct(model.claudeQuota5h)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: (model.claudeQuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   accountListView.getQuotaColor(model.claudeQuota5h)
                                        }

                                        Text {
                                            readonly property bool soon: accountListView.isImminentReset(model.claudeReset5h, model.claudeQuotaW, true, model.claudeReset5hTs || 0)
                                            Layout.preferredWidth: 45
                                            Layout.minimumWidth: 45
                                            text: accountListView.formatCountdownText(model.claudeReset5h, model.claudeQuotaW, true)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: (model.claudeQuotaW < 0.01 || soon) ? Font.Bold : Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: (model.claudeQuotaW < 0.01) ?
                                                   accountListView.getQuotaColor(0) :
                                                   (soon ?
                                                       ((theme && theme.mode === "light") ? "#164A3B" : "#A3D6BF") :
                                                       ((rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                           ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                           ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#56615B" : "#A8BEB4"))))

                                            MouseArea {
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                acceptedButtons: Qt.NoButton
                                                property string tip: accountListView.buildQuotaTooltip(
                                                    "Claude 5H",
                                                    model.claudeReset5h,
                                                    model.claudeQuota5h,
                                                    model.claudeQuotaW,
                                                    true,
                                                    model.claudeReset5hTs || 0,
                                                    accountListView.formatSyncShort(model.lastRefreshedTs || 0),
                                                    false,
                                                    Boolean(model.aicodeScopeMissing),
                                                    Boolean(model.weeklyEstimated)
                                                )
                                                ToolTip.visible: containsMouse && tip !== ""
                                                ToolTip.delay: 350
                                                ToolTip.text: tip
                                            }
                                        }
                                    }

                                    // 下轨: 周度总配额
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 13
                                        spacing: 3

                                        Rectangle {
                                            width: 16
                                            height: 13
                                            Layout.preferredWidth: 16
                                            Layout.preferredHeight: 13
                                            radius: 0
                                            color: (theme && theme.pillBg) ? theme.pillBg : ((theme && theme.mode === "light") ? "#0D1C1F1D" : "#14ECF2EE")
                                            border.width: 1
                                            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                            Text {
                                                anchors.centerIn: parent
                                                text: "W"
                                                font.family: theme.monoFont
                                                font.pixelSize: 9
                                                font.weight: Font.Bold
                                                renderType: Text.NativeRendering
                                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 28
                                            Layout.preferredHeight: 4
                                            height: 4
                                            radius: 0
                                            color: (theme && theme.trackBg) ? theme.trackBg : ((theme && theme.mode === "light") ? "#1C1C1F1D" : "#24ECF2EE")

                                            Rectangle {
                                                id: cWFill
                                                readonly property real pctVal: model.claudeQuotaW || 0.0
                                                anchors.left: parent.left
                                                anchors.top: parent.top
                                                anchors.bottom: parent.bottom
                                                radius: 0
                                                width: (pctVal < 0.01) ? 0 : Math.min(parent.width, Math.max(4, parent.width * pctVal))
                                                color: accountListView.getQuotaBarColor(pctVal)
                                                Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

                                                Rectangle {
                                                    anchors.right: parent.right
                                                    anchors.top: parent.top
                                                    anchors.bottom: parent.bottom
                                                    width: 2
                                                    visible: cWFill.width >= 4 && cWFill.pctVal > 0.01 && cWFill.pctVal < 0.995
                                                    color: (theme && theme.mode === "light") ? "#66FFFFFF" : "#80FFFFFF"
                                                }
                                            }
                                        }

                                        Text {
                                            Layout.preferredWidth: 27
                                            Layout.minimumWidth: 27
                                            text: accountListView.formatQuotaPct(model.claudeQuotaW)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            color: accountListView.getQuotaColor(model.claudeQuotaW)
                                        }

                                        Text {
                                            readonly property bool isOptimistic: Boolean(model.quotaOptimistic)
                                            readonly property bool soon: !isOptimistic && accountListView.isImminentReset(model.claudeResetW, model.claudeQuotaW, false, model.claudeResetWTs || 0)
                                            Layout.preferredWidth: 45
                                            Layout.minimumWidth: 45
                                            text: isOptimistic ? qsTr("Pending") : accountListView.formatCountdownText(model.claudeResetW, model.claudeQuotaW, false)
                                            font.family: theme.monoFont
                                            font.pixelSize: 10
                                            font.weight: (soon || isOptimistic) ? Font.Bold : Font.Medium
                                            renderType: Text.NativeRendering
                                            horizontalAlignment: Text.AlignRight
                                            wrapMode: Text.NoWrap
                                            color: isOptimistic ?
                                                   ((theme && theme.mode === "light") ? "#8F5E10" : "#DBBC7F") :
                                                   (soon ?
                                                       ((theme && theme.mode === "light") ? "#164A3B" : "#A3D6BF") :
                                                       ((rowDelegate.isUltraRow && !rowDelegate.isRowActive) ?
                                                           ((theme && theme.ultraSubText) ? theme.ultraSubText : ((theme && theme.mode === "light") ? "#57534E" : "#D6C7A9")) :
                                                           ((theme && theme.text3) ? theme.text3 : ((theme && theme.mode === "light") ? "#56615B" : "#A8BEB4"))))

                                            MouseArea {
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                acceptedButtons: Qt.NoButton
                                                property string tip: accountListView.buildQuotaTooltip(
                                                    "Claude W",
                                                    model.claudeResetW,
                                                    model.claudeQuotaW,
                                                    model.claudeQuotaW,
                                                    false,
                                                    model.claudeResetWTs || 0,
                                                    accountListView.formatSyncShort(model.lastRefreshedTs || 0),
                                                    Boolean(model.quotaOptimistic),
                                                    Boolean(model.aicodeScopeMissing),
                                                    Boolean(model.weeklyEstimated)
                                                )
                                                ToolTip.visible: containsMouse && tip !== ""
                                                ToolTip.delay: 350
                                                ToolTip.text: tip
                                            }
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.topMargin: 5
                                    anchors.bottomMargin: 5
                                    width: 1
                                    color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
                                }
                            }

                            // -------------------------------------------------
                            // Col 7: 快速操作按钮组 (52px, 44x22px 主按钮)
                            // -------------------------------------------------
                            Item {
                                Layout.preferredWidth: colActionWidth
                                Layout.minimumWidth: colActionWidth
                                Layout.maximumWidth: colActionWidth
                                Layout.fillHeight: true

                                Rectangle {
                                    id: btnInUse
                                    anchors.centerIn: parent
                                    visible: model.isActive
                                    width: 44
                                    height: 22
                                    radius: 0
                                    color: (theme && theme.mode === "light") ? "#1B4D3E" : "#225D4A"
                                    border.width: 1
                                    border.color: (theme && theme.mode === "light") ? "#1B4D3E" : "#4A8770"

                                    Text {
                                        anchors.centerIn: parent
                                        text: qsTr("In Use")
                                        font.family: theme.uiFont
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.mode === "light") ? "#FFFFFF" : "#ECF5F0"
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

                                Rectangle {
                                    id: btnRegionUnlock
                                    anchors.centerIn: parent
                                    visible: !model.isActive && Boolean(model.regionRestricted)
                                    width: 44
                                    height: 22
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
                                        font.pixelSize: 10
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

                                Rectangle {
                                    anchors.centerIn: parent
                                    visible: !model.isActive && !Boolean(model.regionRestricted) && model.isBlocked
                                    width: 44
                                    height: 22
                                    radius: 0
                                    color: (theme && theme.mode === "light") ?
                                           (btnUnblockMouse.containsMouse ? "#7F1927" : "#9E2133") :
                                           (btnUnblockMouse.containsMouse ? "#4D1D24" : "#36161B")
                                    border.width: 1
                                    border.color: (theme && theme.mode === "light") ? "#7F1927" : "#9E2A3B"

                                    Text {
                                        anchors.centerIn: parent
                                        text: qsTr("Unblock")
                                        font.family: theme.uiFont
                                        font.pixelSize: 10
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

                                Rectangle {
                                    id: btnSwitch
                                    anchors.centerIn: parent
                                    visible: !model.isActive && !Boolean(model.regionRestricted) && !model.isBlocked
                                    width: 44
                                    height: 22
                                    radius: 0
                                    color: btnSwitchMouse.containsMouse ?
                                           ((theme && theme.surface3) ? theme.surface3 : ((theme && theme.mode === "light") ? "#F2F0E8" : "#1C2E27")) :
                                           ((theme && theme.mode === "light") ? "#FFFFFF" : "#1A2923")
                                    border.width: 1
                                    border.color: btnSwitchMouse.containsMouse ?
                                                  ((theme && theme.focusRing) ? theme.focusRing : "#8BCBB1") :
                                                  ((theme && theme.controlBorder) ? theme.controlBorder : ((theme && theme.mode === "light") ? "#381C1F1D" : "#38ECF2EE"))

                                    Text {
                                        anchors.centerIn: parent
                                        text: qsTr("Switch")
                                        font.family: theme.uiFont
                                        font.pixelSize: 10
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.mode === "light") ? "#262B28" : "#E2ECE7"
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

                    // 0 账号首启引导卡片 (置于 listViewport 内，精确居中且与筛选 0 命中严格隔离)
                    Rectangle {
                        id: onboardingEmptyCard
                        objectName: "onboardingEmptyCard"
                        anchors.centerIn: parent
                        visible: Boolean(accountModel && accountModel.totalAccounts === 0 && !(backend && backend.busy))
                        width: Math.min(372, Math.max(260, parent.width - 32))
                        height: onboardingContent.implicitHeight + 36
                        radius: 0
                        color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#F7F6F1" : "#12221D")
                        border.width: 1
                        border.color: (theme && theme.border) ? theme.border : ((theme && theme.mode === "light") ? "#261C1F1D" : "#26E6F0EA")

                        ColumnLayout {
                            id: onboardingContent
                            anchors.centerIn: parent
                            width: parent.width - 36
                            spacing: 10

                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                width: 34
                                height: 34
                                radius: 0
                                color: (theme && theme.surface2) ? theme.surface2 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#0F1D18")
                                border.width: 1
                                border.color: (theme && theme.border) ? theme.border : ((theme && theme.mode === "light") ? "#261C1F1D" : "#26E6F0EA")

                                IconImage {
                                    anchors.centerIn: parent
                                    source: "qrc:/assets/logo.svg"
                                    width: 18
                                    height: 18
                                    sourceSize: Qt.size(18, 18)
                                    color: (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#ECF2EE")
                                }
                            }

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignHCenter
                                text: qsTr("No accounts connected yet")
                                font.family: theme.uiFont
                                font.pixelSize: 13
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                            }

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.WordWrap
                                text: qsTr("Sync your active IDE login or add a Google account to start managing quotas.")
                                font.family: theme.uiFont
                                font.pixelSize: 11
                                renderType: Text.NativeRendering
                                color: (theme && theme.text3) ? theme.text3 : "#91AD9F"
                            }

                            RowLayout {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.topMargin: 4
                                spacing: 8

                                Button {
                                    id: emptySyncActiveBtn
                                    objectName: "emptySyncActiveBtn"
                                    implicitHeight: 28
                                    leftPadding: 12
                                    rightPadding: 12
                                    topPadding: 0
                                    bottomPadding: 0
                                    flat: true
                                    focusPolicy: Qt.StrongFocus
                                    text: qsTr("Sync Active Account")
                                    hoverEnabled: true
                                    background: Rectangle {
                                        radius: 0
                                        color: (theme && theme.accent) ? theme.accent : "#1B4D3E"
                                        opacity: emptySyncActiveBtn.down ? 0.82 : (emptySyncActiveBtn.hovered ? 0.92 : 1.0)
                                        border.width: 1
                                        border.color: (theme && theme.accent) ? theme.accent : "#1B4D3E"
                                    }
                                    contentItem: Text {
                                        text: emptySyncActiveBtn.text
                                        font.family: theme.uiFont
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        color: (theme && theme.accentForeground) ? theme.accentForeground : "#0A1410"
                                    }
                                    onClicked: {
                                        if (backend && typeof backend.ingestActiveAccount === "function") {
                                            backend.ingestActiveAccount();
                                        }
                                    }
                                }

                                Button {
                                    id: emptyAddAccountBtn
                                    objectName: "emptyAddAccountBtn"
                                    implicitHeight: 28
                                    leftPadding: 12
                                    rightPadding: 12
                                    topPadding: 0
                                    bottomPadding: 0
                                    flat: true
                                    focusPolicy: Qt.StrongFocus
                                    text: qsTr("+ Add Account")
                                    hoverEnabled: true
                                    background: Rectangle {
                                        radius: 0
                                        color: emptyAddAccountBtn.hovered ?
                                               ((theme && theme.surface2) ? theme.surface2 : "#1B3028") :
                                               ((theme && theme.surface1) ? theme.surface1 : "#12221D")
                                        border.width: 1
                                        border.color: (theme && theme.controlBorder) ? theme.controlBorder :
                                                      ((theme && theme.border) ? theme.border : "#38E6F0EA")
                                    }
                                    contentItem: Text {
                                        text: emptyAddAccountBtn.text
                                        font.family: theme.uiFont
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                                    }
                                    onClicked: accountListView.addAccountRequested()
                                }
                            }
                        }
                    }

                    // 筛选无结果态 (仅在总账号 > 0 且当前筛选结果为空时显示)
                    Item {
                        id: filterEmptyState
                        objectName: "filterEmptyState"
                        anchors.centerIn: parent
                        visible: Boolean(accountModel && accountModel.totalAccounts > 0 && listView.count === 0 && !(backend && backend.busy))
                        width: 300
                        height: 140

                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 10

                            AppIcon {
                                Layout.alignment: Qt.AlignHCenter
                                name: "search"
                                size: 26
                                tint: (theme && theme.text3) ? theme.text3 : "#A8BEB4"
                            }

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                text: qsTr("No matching accounts found")
                                font.family: theme.uiFont
                                font.pixelSize: 12
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                            }

                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                height: 24
                                implicitWidth: resetFilterText.implicitWidth + 18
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
                                            proxyModel.filterText = "";
                                            proxyModel.statusTab = "all";
                                            proxyModel.tierFilter = "";
                                        }
                                        accountListView.resetFiltersRequested();
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // =============================================================
        // 4. 底部极简状态与按键键帽 / 20每页分页导航栏 (24px 高)
        // =============================================================
        Rectangle {
            id: bottomBar
            Layout.fillWidth: true
            Layout.preferredHeight: 24
            radius: 0
            color: (theme && theme.surface1) ? theme.surface1 : ((theme && theme.mode === "light") ? "#FFFFFF" : "#13221D")
            border.width: 1
            border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                spacing: 6

                // 左侧: 精简互斥总账统计
                Text {
                    Layout.fillWidth: true
                    text: {
                        var totalN = accountModel ? (accountModel.totalAccounts || accountModel.rowCount()) : 0;
                        var proN = accountModel ? (typeof accountModel.proCount !== "undefined" ? accountModel.proCount : (accountModel.paidProCount || 0)) : 0;
                        var ultraN = accountModel ? (accountModel.ultraCount || 0) : 0;
                        var freeN = accountModel ? (accountModel.freeCount || 0) : 0;
                        if (ultraN > 0) {
                            return qsTr("%1 · PRO %2 (ULTRA %3) · FREE %4")
                                   .arg(totalN).arg(proN).arg(ultraN).arg(freeN);
                        }
                        return qsTr("%1 · PRO %2 · FREE %3")
                               .arg(totalN).arg(proN).arg(freeN);
                    }
                    font.family: theme.uiFont
                    font.pixelSize: 10
                    elide: Text.ElideRight
                    renderType: Text.NativeRendering
                    color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                }

                // 右侧 A: <= 20 条时显示快捷键键帽
                RowLayout {
                    visible: listView.count <= accountListView.pageSize
                    spacing: 5

                    Repeater {
                        model: [
                            { key: "J/K", label: qsTr("Select") },
                            { key: "Enter", label: qsTr("Switch") },
                            { key: "/", label: qsTr("Search") },
                            { key: "?", label: qsTr("Help") }
                        ]

                        delegate: RowLayout {
                            spacing: 3

                            Rectangle {
                                height: 15
                                implicitWidth: keycapText.implicitWidth + 6
                                radius: 0
                                color: (theme && theme.surface2) ? theme.surface2 : ((theme && theme.mode === "light") ? "#F7F6F1" : "#15231E")
                                border.width: 1
                                border.color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")

                                Text {
                                    id: keycapText
                                    anchors.centerIn: parent
                                    text: modelData.key
                                    font.family: theme.monoFont
                                    font.pixelSize: 9
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                                }
                            }

                            Text {
                                text: modelData.label
                                font.family: theme.uiFont
                                font.pixelSize: 10
                                renderType: Text.NativeRendering
                                color: (theme && theme.text3) ? theme.text3 : "#A8BEB4"
                            }
                        }
                    }
                }

                // 右侧 B: > pageSize 条时显示紧凑内联分页器 (N/page · X/Y [‹] [›])
                RowLayout {
                    visible: listView.count > accountListView.pageSize
                    spacing: 5

                    Text {
                        text: qsTr("%1/page").arg(accountListView.pageSize) + " · " + (accountListView.currentPage + 1) + "/" + accountListView.pageCount
                        font.family: theme.monoFont
                        font.pixelSize: 10
                        renderType: Text.NativeRendering
                        color: (theme && theme.text2) ? theme.text2 : "#DCE7E1"
                    }

                    Rectangle {
                        width: 18
                        height: 16
                        radius: 0
                        opacity: accountListView.currentPage > 0 ? 1.0 : 0.4
                        color: prevPageMouse.containsMouse && accountListView.currentPage > 0 ?
                               ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                               ((theme && theme.surface2) ? theme.surface2 : "#15231E")
                        border.width: 1
                        border.color: (theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"

                        Text {
                            anchors.centerIn: parent
                            text: "‹"
                            font.family: theme.monoFont
                            font.pixelSize: 11
                            font.weight: Font.Bold
                            renderType: Text.NativeRendering
                            color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                        }

                        MouseArea {
                            id: prevPageMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: accountListView.currentPage > 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: {
                                if (accountListView.currentPage > 0) {
                                    accountListView.gotoPage(accountListView.currentPage - 1);
                                }
                            }
                        }
                    }

                    Rectangle {
                        width: 18
                        height: 16
                        radius: 0
                        opacity: accountListView.currentPage < accountListView.pageCount - 1 ? 1.0 : 0.4
                        color: nextPageMouse.containsMouse && accountListView.currentPage < accountListView.pageCount - 1 ?
                               ((theme && theme.surface3) ? theme.surface3 : "#1C2E27") :
                               ((theme && theme.surface2) ? theme.surface2 : "#15231E")
                        border.width: 1
                        border.color: (theme && theme.controlBorder) ? theme.controlBorder : "#38ECF2EE"

                        Text {
                            anchors.centerIn: parent
                            text: "›"
                            font.family: theme.monoFont
                            font.pixelSize: 11
                            font.weight: Font.Bold
                            renderType: Text.NativeRendering
                            color: (theme && theme.text1) ? theme.text1 : "#ECF2EE"
                        }

                        MouseArea {
                            id: nextPageMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: accountListView.currentPage < accountListView.pageCount - 1 ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: {
                                if (accountListView.currentPage < accountListView.pageCount - 1) {
                                    accountListView.gotoPage(accountListView.currentPage + 1);
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // -------------------------------------------------------------------------
    // 右键上下文菜单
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
            border.color: (theme && theme.controlBorder) ? theme.controlBorder : ((theme && theme.mode === "light") ? "#381C1F1D" : "#38ECF2EE")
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
                       ((theme && theme.accentText) ? theme.accentText : "#8BCBB1") :
                       ((theme && theme.text1) ? theme.text1 : "#ECF2EE")
            }
            background: Rectangle {
                radius: 0
                color: ctxItem.highlighted ?
                       ((theme && theme.surface3) ? theme.surface3 : ((theme && theme.mode === "light") ? "#F2F0E8" : "#1C2E27")) :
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
            text: qsTr("Refresh Account")
            onTriggered: {
                if (backend && typeof backend.refreshAccount === "function") {
                    backend.refreshAccount(rowContextMenu.targetEmail);
                } else if (backend && typeof backend.refreshQuota === "function") {
                    backend.refreshQuota(true);
                }
            }
        }

        MenuItem {
            text: qsTr("Refresh All")
            onTriggered: {
                if (backend && typeof backend.refreshQuota === "function") {
                    backend.refreshQuota(true);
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
            text: qsTr("Recheck Unblock")
            visible: rowContextMenu.targetBlocked && !rowContextMenu.targetRegionRestricted
            height: visible ? 28 : 0
            onTriggered: {
                if (backend && typeof backend.checkUnblockStatus === "function") {
                    backend.checkUnblockStatus(rowContextMenu.targetEmail);
                }
            }
        }

        MenuItem {
            text: qsTr("Copy Unblock URL")
            visible: rowContextMenu.targetBlocked && !rowContextMenu.targetRegionRestricted
            height: visible ? 28 : 0
            onTriggered: {
                if (backend && typeof backend.copyUnblockUrl === "function") {
                    backend.copyUnblockUrl(rowContextMenu.targetEmail);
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
    // Wayland/X11 丢抓自愈兜底遮罩与拖拽悬浮预览徽章
    // -------------------------------------------------------------------------
    MouseArea {
        id: dragRecoveryOverlay
        anchors.fill: parent
        z: 998
        visible: accountListView.dragFromIndex >= 0
        hoverEnabled: true
        cursorShape: Qt.ClosedHandCursor
        onPositionChanged: function(mouse) {
            if (accountListView.dragFromIndex >= 0) {
                if (!(mouse.buttons & Qt.LeftButton)) {
                    accountListView.finishRowDrag();
                } else {
                    accountListView.updateRowDrag(dragRecoveryOverlay, mouse.x, mouse.y);
                }
            }
        }
        onPressed: function(mouse) {
            if (accountListView.dragFromIndex >= 0) {
                accountListView.cancelRowDrag();
                mouse.accepted = true;
            }
        }
        onReleased: {
            if (accountListView.dragFromIndex >= 0) {
                accountListView.finishRowDrag();
            }
        }
        onCanceled: {
            if (accountListView.dragFromIndex >= 0) {
                accountListView.cancelRowDrag();
            }
        }
    }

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
        border.color: (theme && theme.focusRing) ? theme.focusRing : "#8BCBB1"

        RowLayout {
            id: dragGhostRow
            anchors.centerIn: parent
            spacing: 6

            Text {
                text: "⠿"
                font.family: theme.monoFont
                font.pixelSize: 12
                color: (theme && theme.focusRing) ? theme.focusRing : "#8BCBB1"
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
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(380, (Overlay.overlay ? Overlay.overlay.width : 544) - 32)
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
                color: (theme && theme.hairline) ? theme.hairline : ((theme && theme.mode === "light") ? "#1A1C1F1D" : "#1AECF2EE")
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
