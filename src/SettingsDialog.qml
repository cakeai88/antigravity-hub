import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Controls.Material 2.15
import QtQuick.Layouts 1.15

Dialog {
    id: root

    title: ""
    header: null
    footer: null
    modal: true
    focus: true
    dim: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(468, (Overlay.overlay ? Overlay.overlay.width : 560) - 32)
    height: Math.min(implicitHeight, (Overlay.overlay ? Overlay.overlay.height : 762) - 24)
    padding: 0
    topPadding: 0
    bottomPadding: 0
    leftPadding: 0
    rightPadding: 0

    signal settingsSaved(var settings)
    signal addAccountRequested()
    signal riskAckRequiredToast(string title, string message)

    property string initialThemeMode: "system"
    property string initialLang: "system"
    property bool initialMasked: false
    property string initialRotMode: "off"
    property bool settingsLoaded: false
    property bool userChangedRotMode: false
    property bool savedApplied: false
    property bool _syncingCombos: false
    property bool tosRiskAcknowledged: false
    property bool tosRiskBannerExpanded: false
    property bool riskAckHighlighted: false

    // Source-of-truth combo values so QQmlEngine::retranslate() model rebuilds
    // NEVER reset languageCombo or any other ComboBox back to index 0.
    property string selectedRotMode: "off"
    property string selectedStrategy: "highest-quota"
    property string selectedThemeMode: "system"
    property string selectedLang: "system"
    property int selectedPageSize: 20
    property int selectedAutoRefresh: 0
    property string selectedFleetSlot: "auto"

    readonly property bool hasRiskyAutomation: (selectedRotMode !== "off") || Boolean(prewarmSwitch && prewarmSwitch.checked) || (selectedAutoRefresh > 0)
    readonly property bool requiresRiskAck: hasRiskyAutomation && !(tosRiskAckCheck && tosRiskAckCheck.checked)

    function normalizeLanguagePref(rawLang) {
        var s = String(rawLang || "system").trim();
        if (s === "zh-CN" || s === "en" || s === "system") return s;
        var low = s.toLowerCase();
        if (low.indexOf("zh") === 0) return "zh-CN";
        if (low.indexOf("en") === 0) return "en";
        return "system";
    }

    function normalizePageSize(rawVal) {
        var n = Number(rawVal);
        return (n === 10 || n === 15 || n === 20) ? n : 20;
    }

    function cycleFleetSlot() {
        var order = ["auto", "1", "2", "3", "4"];
        var idx = order.indexOf(selectedFleetSlot);
        selectedFleetSlot = order[(idx + 1) % order.length];
    }

    function syncComboToValue(combo, targetVal, fallbackIdx) {
        if (!combo || !combo.model) return;
        var prevSync = _syncingCombos;
        _syncingCombos = true;
        try {
            for (var i = 0; i < combo.model.length; ++i) {
                if (combo.model[i].value === targetVal) {
                    combo.currentIndex = i;
                    return;
                }
            }
            combo.currentIndex = (fallbackIdx !== undefined) ? fallbackIdx : 0;
        } finally {
            _syncingCombos = prevSync;
        }
    }

    function restoreAllComboSelections() {
        syncComboToValue(rotationModeCombo, selectedRotMode, 5);
        syncComboToValue(strategyCombo, selectedStrategy, 0);
        syncComboToValue(themeModeCombo, selectedThemeMode, 0);
        syncComboToValue(languageCombo, selectedLang, 0);
        syncComboToValue(pageSizeCombo, selectedPageSize, 2);
        syncComboToValue(autoRefreshCombo, selectedAutoRefresh, 0);
    }

    readonly property bool isLight: Boolean(theme && theme.mode === "light")
    readonly property string uiFontFamily: (theme && theme.uiFont) ? theme.uiFont : "sans-serif"
    readonly property string monoFontFamily: theme.monoFont
    readonly property color focusColor: (theme && theme.focusRing) ? theme.focusRing :
                                        ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1")
    readonly property color accentCol: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : (isLight ? "#1B4D3E" : "#8BCBB1")
    readonly property color accentTextCol: (theme && theme.accentText && theme.accentText.charAt(0) === '#') ? theme.accentText : (isLight ? "#164436" : "#A7DFC5")
    readonly property color canvasCol: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : (isLight ? "#F7F6F1" : "#0F1E19")
    readonly property color cardCol: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : (isLight ? "#FFFFFF" : "#142620")
    readonly property color fieldCol: isLight ? "#F7F6F1" : ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#0D1A15")
    readonly property color popupCol: isLight ? "#FFFFFF" : ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#0D1A15")
    readonly property color hoverCol: (theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : (isLight ? "#F1EFE8" : "#203B31")
    readonly property color selectionCol: (theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : (isLight ? "#E3ECE7" : "#233F35")
    readonly property color borderCol: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : (isLight ? "#18000000" : "#16E6F0EA")
    readonly property color controlBorderCol: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : (isLight ? "#2E1A1E1C" : "#2EE6F0EA")
    readonly property color text1Col: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : (isLight ? "#0F172A" : "#ECF2EE")
    readonly property color text2Col: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : (isLight ? "#262B28" : "#DCE7E1")
    readonly property color text3Col: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : (isLight ? "#5A625D" : "#98B2A6")

    function normalizeRotationMode(rawMode) {
        var m = String(rawMode || "").trim().toLowerCase();
        if (!m || m === "off") {
            return "off";
        }
        if (m === "gemini" || m === "ultra_only" || m === "pro_only" || m === "opus_55" || m === "free_only") {
            return m;
        }
        if (m === "paid_pro" || m === "paid_pro_only" || m === "all_pro" || m === "all_pro_only" || m === "pro") {
            return "pro_only";
        }
        if (m === "claude" || m === "claude_only" || m === "opus_55_only") {
            return "opus_55";
        }
        if (m === "ultra" || m === "20x_ultra") {
            return "ultra_only";
        }
        if (m === "free") {
            return "free_only";
        }
        return "off";
    }

    function anyComboPopupOpen() {
        return (rotationModeCombo.popup && rotationModeCombo.popup.visible) ||
               (strategyCombo.popup && strategyCombo.popup.visible) ||
               (themeModeCombo.popup && themeModeCombo.popup.visible) ||
               (languageCombo.popup && languageCombo.popup.visible) ||
               (pageSizeCombo.popup && pageSizeCombo.popup.visible) ||
               (autoRefreshCombo.popup && autoRefreshCombo.popup.visible);
    }

    function closeOpenComboPopup() {
        if (rotationModeCombo.popup && rotationModeCombo.popup.visible) { rotationModeCombo.popup.close(); return true; }
        if (strategyCombo.popup && strategyCombo.popup.visible) { strategyCombo.popup.close(); return true; }
        if (themeModeCombo.popup && themeModeCombo.popup.visible) { themeModeCombo.popup.close(); return true; }
        if (languageCombo.popup && languageCombo.popup.visible) { languageCombo.popup.close(); return true; }
        if (pageSizeCombo.popup && pageSizeCombo.popup.visible) { pageSizeCombo.popup.close(); return true; }
        if (autoRefreshCombo.popup && autoRefreshCombo.popup.visible) { autoRefreshCombo.popup.close(); return true; }
        return false;
    }

    // Inline Omarchy Section Eyebrow Component
    component SectionEyebrow: RowLayout {
        property string label: ""
        Layout.fillWidth: true
        spacing: 6

        Rectangle {
            width: 2
            height: 9
            radius: 0
            color: root.accentCol
            Layout.alignment: Qt.AlignVCenter
        }

        Text {
            text: label
            font.family: root.uiFontFamily
            font.pixelSize: 10
            font.weight: Font.DemiBold
            font.letterSpacing: 0.7
            renderType: Text.NativeRendering
            color: root.text3Col
            Layout.alignment: Qt.AlignVCenter
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: root.borderCol
            Layout.alignment: Qt.AlignVCenter
        }
    }

    // Inline Omarchy 0px Precision ComboBox Component
    component OmarchyComboBox: ComboBox {
        id: ctrl
        property bool openUpward: false
        Layout.preferredHeight: 28
        textRole: "text"
        valueRole: "value"
        hoverEnabled: true

        indicator: Text {
            x: ctrl.width - width - 9
            y: ctrl.topPadding + (ctrl.availableHeight - height) / 2
            text: ctrl.popup.visible ? "▲" : "▼"
            font.pixelSize: 7
            renderType: Text.NativeRendering
            color: (ctrl.hovered || ctrl.popup.visible) ? root.accentTextCol : root.text3Col
        }

        background: Rectangle {
            color: (ctrl.hovered || ctrl.popup.visible) ? root.hoverCol : root.fieldCol
            radius: 0
            border.color: (ctrl.activeFocus || ctrl.visualFocus || ctrl.popup.visible) ? root.focusColor :
                          (ctrl.hovered ? Qt.alpha(root.accentCol, 0.65) : root.controlBorderCol)
            border.width: 1
        }

        contentItem: Text {
            leftPadding: 9
            rightPadding: 22
            text: ctrl.displayText
            font.family: root.uiFontFamily
            font.pixelSize: 11
            font.weight: Font.Medium
            renderType: Text.NativeRendering
            color: root.text1Col
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        delegate: ItemDelegate {
            id: itemDel
            readonly property bool isSelected: ctrl.currentIndex === index
            width: ctrl.width - 6
            height: 28
            padding: 0
            highlighted: ctrl.highlightedIndex === index

            contentItem: RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 9
                spacing: 6

                Text {
                    Layout.fillWidth: true
                    text: modelData.text
                    color: itemDel.isSelected ? root.accentTextCol : root.text1Col
                    font.family: root.uiFontFamily
                    font.pixelSize: 11
                    font.weight: itemDel.isSelected ? Font.DemiBold : Font.Normal
                    renderType: Text.NativeRendering
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }

                Text {
                    visible: itemDel.isSelected
                    text: "✓"
                    font.family: root.uiFontFamily
                    font.pixelSize: 10
                    font.weight: Font.Bold
                    renderType: Text.NativeRendering
                    color: root.accentTextCol
                    Layout.alignment: Qt.AlignVCenter
                }
            }

            background: Rectangle {
                color: itemDel.highlighted ? root.selectionCol :
                       (itemDel.isSelected ? Qt.alpha(root.accentCol, root.isLight ? 0.08 : 0.11) : "transparent")
                radius: 0

                Rectangle {
                    visible: itemDel.isSelected
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: 2
                    radius: 0
                    color: root.accentCol
                }
            }
        }

        popup: Popup {
            y: ctrl.openUpward ? (-implicitHeight - 2) : (ctrl.height + 2)
            width: ctrl.width
            implicitHeight: Math.min(184, contentItem.contentHeight + 6)
            padding: 3
            contentItem: ListView {
                clip: true
                implicitHeight: contentHeight
                model: ctrl.delegateModel
                currentIndex: ctrl.highlightedIndex
                highlightMoveDuration: 0
                boundsBehavior: Flickable.StopAtBounds
            }
            background: Rectangle {
                color: root.popupCol
                border.color: root.isLight ? "#AEC5B9" : "#355E4F"
                border.width: 1
                radius: 0
            }
        }
    }

    // Inline Omarchy Compact 32x18 Mineral Switch Component
    component OmarchySwitch: Switch {
        id: sw
        Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
        padding: 0
        implicitWidth: 32
        implicitHeight: 18
        hoverEnabled: true

        indicator: Rectangle {
            width: 32
            height: 18
            y: Math.round((parent.height - height) / 2)
            radius: 0
            color: sw.checked ? root.accentCol : (root.isLight ? "#DCD9CE" : "#1D3028")
            border.color: (sw.activeFocus || sw.visualFocus) ? root.focusColor :
                          (sw.checked ? root.accentCol :
                              (sw.hovered ? Qt.alpha(root.accentCol, 0.7) : (root.isLight ? "#A7ABA3" : "#385449")))
            border.width: 1

            Rectangle {
                x: sw.checked ? parent.width - width - 3 : 3
                y: 3
                width: 12
                height: 12
                radius: 0
                color: sw.checked ? (root.isLight ? "#FFFFFF" : "#0D1A15") :
                       (root.isLight ? "#FFFFFF" : "#8FA99E")
                Behavior on x { NumberAnimation { duration: 110; easing.type: Easing.OutCubic } }
            }
        }
    }

    // Inline Omarchy Precision Threshold Slider Component
    component OmarchyThresholdSlider: Slider {
        id: sl
        Layout.fillWidth: true
        implicitHeight: 18
        padding: 0
        from: 0.00
        to: 0.50
        stepSize: 0.01
        value: 0.00
        hoverEnabled: true

        background: Rectangle {
            x: 0
            y: Math.round((sl.height - height) / 2)
            width: sl.width
            height: 3
            radius: 0
            color: root.isLight ? "#DDD9CC" : "#22362E"

            Rectangle {
                width: Math.round(sl.visualPosition * parent.width)
                height: parent.height
                radius: 0
                color: root.accentCol
            }
        }

        handle: Rectangle {
            x: Math.round(sl.visualPosition * (sl.width - width))
            y: Math.round((sl.height - height) / 2)
            width: 10
            height: 14
            radius: 0
            color: (sl.pressed || sl.hovered) ? root.accentTextCol : root.accentCol
            border.color: (sl.activeFocus || sl.visualFocus) ? root.focusColor :
                          (root.isLight ? "#FFFFFF" : "#0A1410")
            border.width: 1
        }
    }

    background: Rectangle {
        color: root.canvasCol
        radius: 0
        border.color: root.isLight ? "#C5C8BF" : "#2D4B40"
        border.width: 1

        Rectangle {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 1
            height: 1
            color: root.isLight ? "#FFFFFF" : "#14FFFFFF"
        }
    }

    Overlay.modal: Rectangle {
        color: "#98060C0A"
        Behavior on opacity { NumberAnimation { duration: 140 } }
    }

    onAboutToShow: {
        savedApplied = false;
        loadCurrentSettings();
    }

    onClosed: {
        closeOpenComboPopup();
        if (!savedApplied) {
            if (theme) theme.setThemeMode(initialThemeMode);
            if (translator) translator.setLanguage(initialLang);
            if (backend) {
                backend.setThemeMode(initialThemeMode);
                backend.setMasked(initialMasked);
            }
        }
    }

    Connections {
        target: backend
        enabled: Boolean(backend)
        function onSettingsChanged() {
            if (!root.visible) {
                loadCurrentSettings();
            }
        }
    }

    Connections {
        target: translator
        enabled: Boolean(translator)
        function onChanged() {
            if (root.visible) {
                Qt.callLater(root.restoreAllComboSelections);
            }
        }
    }

    Shortcut {
        sequence: "Ctrl+S"
        enabled: root.visible
        context: Qt.ApplicationShortcut
        onActivated: root.saveAndApply()
    }

    function loadCurrentSettings() {
        settingsLoaded = false;
        userChangedRotMode = false;
        var s = (backend && backend.settings) ? backend.settings : {};

        // 1. Auto-Rotation Mode (6 canonical modes, safe default "off")
        var rawMode = s.rotation_mode || s.mode || (backend ? backend.rotationMode : "off");
        selectedRotMode = normalizeRotationMode(rawMode);
        initialRotMode = selectedRotMode;

        // 2. Rotation Strategy (never fall back to backend.rotationMode)
        selectedStrategy = s.rotation_strategy || "highest-quota";

        // 3. Thresholds (0.00 minimum floor invariant)
        geminiSlider.value = (s.gemini_threshold !== undefined) ? Number(s.gemini_threshold) : 0.00;
        claudeSlider.value = (s.claude_threshold !== undefined) ? Number(s.claude_threshold) : 0.00;

        // 4. Switches (safe manual-only defaults: prewarm OFF)
        prewarmSwitch.checked = (s.hourly_warmup !== undefined) ? Boolean(s.hourly_warmup) : false;
        notificationSwitch.checked = (s.notifications_enabled !== undefined) ? s.notifications_enabled : true;

        // 5. Language (prefer persisted backend setting over transient Cancel override)
        var rawLang = (s.language && s.language !== "") ? s.language :
                      ((backend && backend.language && backend.language !== "") ? backend.language :
                      ((translator && translator.overrideLanguage && translator.overrideLanguage !== "") ?
                       translator.overrideLanguage : "system"));
        var curLang = normalizeLanguagePref(rawLang);
        initialLang = curLang;
        selectedLang = curLang;

        // 6. Theme Mode
        var thMode = (theme && theme.themeMode && theme.themeMode !== "") ?
                     theme.themeMode :
                     (backend ? backend.themeMode : (s.theme_mode || "system"));
        if (thMode === "auto") thMode = "system";
        initialThemeMode = thMode;
        selectedThemeMode = thMode;

        // 7. Account Mask
        initialMasked = (backend ? Boolean(backend.masked) : Boolean(s.account_mask || false));
        maskSwitch.checked = initialMasked;

        // 8. Auto Refresh Policy & Rows Per Page (safe defaults: 0 = Manual only, 20/page)
        selectedAutoRefresh = (s.quota_stale_refresh_sec !== undefined) ? Number(s.quota_stale_refresh_sec) : 0;
        selectedPageSize = normalizePageSize(s.page_size !== undefined ? s.page_size : 20);

        // 9. LAN Device Badges (default ON) & LAN Anti-Collision (default OFF)
        fleetShowBadgesSwitch.checked = (s.fleet_show_badges_enabled !== undefined) ? Boolean(s.fleet_show_badges_enabled) : true;
        fleetSyncSwitch.checked = (s.fleet_anti_collision_enabled !== undefined) ? Boolean(s.fleet_anti_collision_enabled) : false;
        var rawSlot = String(s.fleet_node_slot || "auto").toLowerCase();
        selectedFleetSlot = (rawSlot === "1" || rawSlot === "2" || rawSlot === "3" || rawSlot === "4") ? rawSlot : "auto";

        // 10. ToS Risk Acknowledgment (only true if previously acknowledged while opting into automation)
        tosRiskAcknowledged = Boolean(s.tos_risk_acknowledged || false);
        tosRiskAckCheck.checked = tosRiskAcknowledged;
        tosRiskBannerExpanded = false;
        riskAckHighlighted = false;

        // 11. Software Update Preferences (default notify ON, silent auto-update OFF)
        updateNotifySwitch.checked = (s.update_notify_enabled !== undefined) ? Boolean(s.update_notify_enabled) : true;
        autoUpdateSwitch.checked = (s.auto_update_enabled !== undefined) ? Boolean(s.auto_update_enabled) : false;

        // Sync all 5 ComboBoxes from canonical state properties
        restoreAllComboSelections();
        settingsLoaded = true;
        if (backend && typeof backend.checkForUpdates === "function") {
            backend.checkForUpdates(false);
        }
    }

    function saveAndApply() {
        if (!root.settingsLoaded) {
            return;
        }
        closeOpenComboPopup();
        if (root.requiresRiskAck) {
            riskAckHighlighted = true;
            if (formScrollView && formScrollView.ScrollBar && formScrollView.ScrollBar.vertical) {
                formScrollView.ScrollBar.vertical.position = 0;
            }
            riskAckRequiredToast(
                qsTr("ToS Risk Acknowledgment Required"),
                qsTr("Please check the Terms of Service risk notice above before saving.")
            );
            return;
        }
        savedApplied = true;
        var chosenRotMode = selectedRotMode || "off";
        var chosenStrat = selectedStrategy || "highest-quota";
        var chosenTheme = selectedThemeMode || "system";
        var chosenLang = selectedLang || "system";
        var isMasked = maskSwitch.checked;
        var isPrewarm = prewarmSwitch.checked;
        var isNotify = notificationSwitch.checked;
        var gemThresh = Number(geminiSlider.value.toFixed(2));
        var claudeThresh = Number(claudeSlider.value.toFixed(2));
        var chosenAutoRefresh = selectedAutoRefresh;
        var isFleetShowBadges = Boolean(fleetShowBadgesSwitch.checked);
        var isFleetAntiCollision = Boolean(fleetSyncSwitch.checked);
        var chosenFleetSlot = selectedFleetSlot || "auto";
        var ackedRisk = Boolean(root.hasRiskyAutomation && tosRiskAckCheck.checked);
        tosRiskAcknowledged = ackedRisk;

        var payload = {
            "rotation_strategy": chosenStrat,
            "gemini_threshold": gemThresh,
            "claude_threshold": claudeThresh,
            "hourly_warmup": isPrewarm,
            "notifications_enabled": isNotify,
            "account_mask": isMasked,
            "theme_mode": chosenTheme,
            "language": chosenLang,
            "page_size": normalizePageSize(selectedPageSize),
            "quota_stale_refresh_sec": chosenAutoRefresh,
            "fleet_show_badges_enabled": isFleetShowBadges,
            "fleet_anti_collision_enabled": isFleetAntiCollision,
            "fleet_sync_enabled": isFleetAntiCollision,
            "fleet_node_slot": chosenFleetSlot,
            "tos_risk_acknowledged": ackedRisk,
            "update_notify_enabled": Boolean(updateNotifySwitch.checked),
            "auto_update_enabled": Boolean(autoUpdateSwitch.checked)
        };
        if (root.userChangedRotMode) {
            payload["mode"] = chosenRotMode;
            payload["source"] = "qt_settings";
        }

        // 1. Immediately apply Theme Mode live
        if (theme) {
            theme.setThemeMode(chosenTheme);
        }

        // 2. Immediately apply Language live
        if (translator) {
            translator.setLanguage(chosenLang);
        }

        // 3. Immediately apply Mask, Theme & Persist atomically via single POST /api/settings
        if (backend) {
            backend.setMasked(isMasked);
            backend.setThemeMode(chosenTheme);
            backend.saveSettings(payload);
        }

        settingsSaved(payload);
        root.close();
    }

    contentItem: ColumnLayout {
        spacing: 0

        Keys.onEscapePressed: function(event) {
            if (root.closeOpenComboPopup()) {
                event.accepted = true;
            }
        }
        Keys.onReturnPressed: function(event) {
            if (!root.anyComboPopupOpen()) {
                event.accepted = true;
                root.saveAndApply();
            }
        }
        Keys.onEnterPressed: function(event) {
            if (!root.anyComboPopupOpen()) {
                event.accepted = true;
                root.saveAndApply();
            }
        }

        // Dialog Header
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 42
            radius: 0
            color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop : root.cardCol

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 12
                spacing: 8

                Text {
                    text: qsTr("Preferences")
                    font.family: root.uiFontFamily
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: root.text1Col
                }

                Rectangle {
                    id: settingsVersionBadge
                    objectName: "settingsVersionBadge"
                    height: 18
                    implicitWidth: settingsVerRow.implicitWidth + 10
                    radius: 0
                    color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : root.cardCol
                    border.color: root.borderCol
                    border.width: 1
                    Layout.alignment: Qt.AlignVCenter

                    RowLayout {
                        id: settingsVerRow
                        anchors.centerIn: parent
                        spacing: 5

                        Rectangle {
                            id: settingsSyncDot
                            width: 5
                            height: 5
                            radius: 0
                            Layout.alignment: Qt.AlignVCenter
                            color: (backend && !backend.isDaemonActive) ?
                                   ((theme && theme.danger) ? theme.danger : "#D88D91") :
                                   ((theme && theme.good) ? theme.good : root.accentCol)

                            SequentialAnimation on opacity {
                                running: Boolean(backend && backend.busy)
                                loops: Animation.Infinite
                                NumberAnimation { from: 1.0; to: 0.25; duration: 600; easing.type: Easing.InOutSine }
                                NumberAnimation { from: 0.25; to: 1.0; duration: 600; easing.type: Easing.InOutSine }
                                onRunningChanged: {
                                    if (!running) settingsSyncDot.opacity = 1.0;
                                }
                            }
                        }

                        Text {
                            id: settingsVerText
                            text: qsTr("v%1").arg(Qt.application.version || "6.3.4")
                            font.family: root.monoFontFamily
                            font.pixelSize: 10
                            renderType: Text.NativeRendering
                            color: root.text3Col
                        }
                    }
                }

                Rectangle {
                    id: tosAckCompactBanner
                    objectName: "tosAckCompactBanner"
                    visible: root.hasRiskyAutomation && tosRiskAckCheck.checked && !root.tosRiskBannerExpanded
                    height: 18
                    implicitWidth: tosAckHeaderText.implicitWidth + 12
                    radius: 0
                    color: tosAckHeaderMouse.containsMouse ?
                           root.hoverCol :
                           ((theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : root.cardCol)
                    border.color: tosAckHeaderMouse.containsMouse ? root.controlBorderCol : root.borderCol
                    border.width: 1
                    Layout.alignment: Qt.AlignVCenter

                    Text {
                        id: tosAckHeaderText
                        anchors.centerIn: parent
                        text: qsTr("Risk Accepted")
                        font.family: root.uiFontFamily
                        font.pixelSize: 10
                        font.weight: Font.Medium
                        renderType: Text.NativeRendering
                        color: tosAckHeaderMouse.containsMouse ? root.text2Col : root.text3Col
                    }

                    MouseArea {
                        id: tosAckHeaderMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        ToolTip.visible: containsMouse
                        ToolTip.delay: 350
                        ToolTip.text: qsTr("Opt-in automation active (ToS risk acknowledged; at your own risk)")
                        onClicked: root.tosRiskBannerExpanded = !root.tosRiskBannerExpanded
                    }
                }

                Item { Layout.fillWidth: true }

                Button {
                    Layout.preferredWidth: 26
                    Layout.preferredHeight: 26
                    padding: 0
                    flat: true
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: parent.hovered ? root.hoverCol : "transparent"
                        radius: 0
                        border.width: 1
                        border.color: parent.visualFocus ? root.focusColor :
                                      (parent.hovered ? root.controlBorderCol : "transparent")
                    }
                    contentItem: Text {
                        text: "✕"
                        font.family: root.uiFontFamily
                        font.pixelSize: 12
                        renderType: Text.NativeRendering
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        color: parent.hovered ? root.text1Col : root.text3Col
                    }
                    onClicked: root.close()
                }
            }

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: root.borderCol
                radius: 0
            }
        }

        // Form Body
        ScrollView {
            id: formScrollView
            objectName: "formScrollView"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.min(660, formLayout.implicitHeight)
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical: ScrollBar {
                id: settingsScrollBar
                policy: ScrollBar.AsNeeded
                visible: size < 0.999
                width: 5
                contentItem: Rectangle {
                    implicitWidth: 5
                    radius: 0
                    visible: settingsScrollBar.size < 0.999
                    color: (theme && theme.trackBg && theme.trackBg.charAt(0) === '#') ? theme.trackBg : "#24E6F0EA"
                }
                background: Item {}
            }

            Item {
                width: formScrollView.availableWidth
                implicitHeight: formLayout.implicitHeight

                ColumnLayout {
                    id: formLayout
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    spacing: 5

                    Item { Layout.preferredHeight: 1 }

                    // ========================================================
                    // SAFE MANUAL MODE / PROMINENT TOS RISK WARNING BANNER
                    // ========================================================
                    Rectangle {
                        id: safeManualBanner
                        objectName: "safeManualBanner"
                        visible: !root.hasRiskyAutomation
                        Layout.fillWidth: true
                        implicitHeight: safeBannerRow.implicitHeight + 12
                        radius: 0
                        color: root.cardCol
                        border.color: root.borderCol
                        border.width: 1

                        Rectangle {
                            width: 3
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            color: root.accentCol
                        }

                        RowLayout {
                            id: safeBannerRow
                            anchors.fill: parent
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            anchors.topMargin: 6
                            anchors.bottomMargin: 6
                            spacing: 7

                            Rectangle {
                                width: 5
                                height: 5
                                radius: 0
                                color: root.accentCol
                                Layout.alignment: Qt.AlignVCenter
                            }

                            Text {
                                Layout.fillWidth: true
                                text: qsTr("Safe Manual Mode (Default): Auto-rotation, 1-token prewarm, and scheduled cloud refresh are OFF.")
                                font.family: root.uiFontFamily
                                font.pixelSize: 10
                                renderType: Text.NativeRendering
                                wrapMode: Text.WordWrap
                                lineHeight: 1.3
                                color: root.text3Col
                            }
                        }
                    }

                    Rectangle {
                        id: tosRiskWarningBanner
                        objectName: "tosRiskWarningBanner"
                        visible: root.hasRiskyAutomation && (!tosRiskAckCheck.checked || root.tosRiskBannerExpanded)
                        Layout.fillWidth: true
                        implicitHeight: tosWarnCol.implicitHeight + 14
                        radius: 0
                        color: root.isLight ? "#FFF6E8" : "#281B11"
                        border.color: root.riskAckHighlighted ?
                                      (root.isLight ? "#B91C1C" : "#F87171") :
                                      (root.isLight ? "#D97706" : "#C87A2B")
                        border.width: root.riskAckHighlighted ? 2 : 1

                        Rectangle {
                            width: 3
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            color: root.isLight ? "#B45309" : "#F0A143"
                        }

                        ColumnLayout {
                            id: tosWarnCol
                            anchors.fill: parent
                            anchors.leftMargin: 11
                            anchors.rightMargin: 10
                            anchors.topMargin: 7
                            anchors.bottomMargin: 7
                            spacing: 4

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 7

                                Rectangle {
                                    width: 15
                                    height: 15
                                    radius: 0
                                    color: root.isLight ? "#B45309" : "#D9822B"
                                    Layout.alignment: Qt.AlignVCenter

                                    Text {
                                        anchors.centerIn: parent
                                        text: "!"
                                        font.family: root.monoFontFamily
                                        font.pixelSize: 10
                                        font.weight: Font.Bold
                                        renderType: Text.NativeRendering
                                        color: root.isLight ? "#FFFFFF" : "#120B05"
                                    }
                                }

                                Text {
                                    Layout.fillWidth: true
                                    text: qsTr("TERMS OF SERVICE & ACCOUNT RISK WARNING")
                                    font.family: root.uiFontFamily
                                    font.pixelSize: 11
                                    font.weight: Font.Bold
                                    renderType: Text.NativeRendering
                                    color: root.isLight ? "#9A4808" : "#F6C277"
                                }

                                Rectangle {
                                    id: tosCollapseBtn
                                    objectName: "tosCollapseBtn"
                                    visible: tosRiskAckCheck.checked
                                    Layout.preferredHeight: 18
                                    Layout.preferredWidth: tosCollapseLbl.implicitWidth + 10
                                    radius: 0
                                    color: tosCollapseMouse.containsMouse ? (root.isLight ? "#FDE7C7" : "#3A2717") : "transparent"
                                    border.width: 1
                                    border.color: root.isLight ? "#C87A2B" : "#7A4D1F"

                                    Text {
                                        id: tosCollapseLbl
                                        anchors.centerIn: parent
                                        text: qsTr("Hide")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: root.isLight ? "#9A4808" : "#F6C277"
                                    }

                                    MouseArea {
                                        id: tosCollapseMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.tosRiskBannerExpanded = false
                                    }
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: qsTr("Auto-rotation, external 1-token prewarm, and scheduled cloud OAuth refresh may violate the Google Antigravity Additional Terms of Service (quota circumvention or OAuth use outside the official runtime) and can cause Antigravity access restriction or suspension. All such features are disabled by default; enabling them means you accept full responsibility and all associated risks.")
                                font.family: root.uiFontFamily
                                font.pixelSize: 10
                                renderType: Text.NativeRendering
                                wrapMode: Text.WordWrap
                                lineHeight: 1.28
                                color: root.isLight ? "#6B3410" : "#F2D8B8"
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.isLight ? "#38B45309" : "#44F0A143"
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 7

                                CheckBox {
                                    id: tosRiskAckCheck
                                    objectName: "tosRiskAckCheck"
                                    implicitWidth: 16
                                    implicitHeight: 16
                                    padding: 0
                                    spacing: 0
                                    checked: false
                                    Layout.alignment: Qt.AlignVCenter
                                    onCheckedChanged: {
                                        if (checked) {
                                            root.riskAckHighlighted = false;
                                            root.tosRiskBannerExpanded = false;
                                        }
                                    }
                                    indicator: Rectangle {
                                        implicitWidth: 14
                                        implicitHeight: 14
                                        x: 1
                                        y: 1
                                        radius: 0
                                        color: tosRiskAckCheck.checked ? (root.isLight ? "#B45309" : "#D9822B") : "transparent"
                                        border.width: 1
                                        border.color: root.isLight ? "#B45309" : "#F0A143"

                                        Text {
                                            anchors.centerIn: parent
                                            visible: tosRiskAckCheck.checked
                                            text: "✓"
                                            font.family: root.monoFontFamily
                                            font.pixelSize: 10
                                            font.weight: Font.Bold
                                            renderType: Text.NativeRendering
                                            color: root.isLight ? "#FFFFFF" : "#120B05"
                                        }
                                    }
                                }

                                Text {
                                    Layout.fillWidth: true
                                    text: qsTr("I understand these features may violate Google Antigravity ToS and assume full responsibility.")
                                    font.family: root.uiFontFamily
                                    font.pixelSize: 10
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    wrapMode: Text.WordWrap
                                    lineHeight: 1.3
                                    color: root.isLight ? "#4D240A" : "#FFE8C8"

                                    MouseArea {
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: tosRiskAckCheck.toggle()
                                    }
                                }
                            }
                        }
                    }

                    // ========================================================
                    // SECTION 1: ROTATION & QUOTA
                    // ========================================================
                    SectionEyebrow {
                        objectName: "sectionRotationEyebrow"
                        label: qsTr("ROTATION & QUOTA")
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: rotationCardCol.implicitHeight + 14
                        radius: 0
                        color: root.cardCol
                        border.color: root.borderCol
                        border.width: 1

                        ColumnLayout {
                            id: rotationCardCol
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            anchors.topMargin: 7
                            anchors.bottomMargin: 7
                            spacing: 7

                            // 1a. Mode & Strategy (2-Column Grid)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 4

                                    Text {
                                        text: qsTr("Rotation Mode")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: root.text2Col
                                    }

                                    OmarchyComboBox {
                                        id: rotationModeCombo
                                        objectName: "rotationModeCombo"
                                        Layout.fillWidth: true
                                        model: [
                                            { text: qsTr("All · Gemini"), value: "gemini" },
                                            { text: qsTr("Ultra Only"), value: "ultra_only" },
                                            { text: qsTr("PRO Only"), value: "pro_only" },
                                            { text: qsTr("Claude Only"), value: "opus_55" },
                                            { text: qsTr("FREE Only"), value: "free_only" },
                                            { text: qsTr("Rotation Off"), value: "off" }
                                        ]
                                        onModelChanged: root.syncComboToValue(rotationModeCombo, root.selectedRotMode, 5)
                                        onActivated: function(idx) {
                                            if (root._syncingCombos || !root.settingsLoaded) return;
                                            var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                            if (tIdx >= 0 && tIdx < model.length) {
                                                root.selectedRotMode = model[tIdx].value;
                                                root.userChangedRotMode = (root.selectedRotMode !== root.initialRotMode);
                                            }
                                        }
                                    }
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 4

                                    Text {
                                        text: qsTr("Auto-Rotation Strategy")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: root.text2Col
                                    }

                                    OmarchyComboBox {
                                        id: strategyCombo
                                        objectName: "strategyCombo"
                                        Layout.fillWidth: true
                                        model: [
                                            { text: qsTr("Highest Quota First"), value: "highest-quota" },
                                            { text: qsTr("Round-Robin"), value: "round-robin" },
                                            { text: qsTr("Least-Used"), value: "least-used" },
                                            { text: qsTr("Sticky Current"), value: "sticky" },
                                            { text: qsTr("Drain-First (Lowest W + Full 5H)"), value: "drain-first" },
                                            { text: qsTr("5H Soonest Reset (W Rescue + 5H>5%)"), value: "5h-soonest" }
                                        ]
                                        onModelChanged: root.syncComboToValue(strategyCombo, root.selectedStrategy, 0)
                                        onActivated: function(idx) {
                                            var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                            if (tIdx >= 0 && tIdx < model.length) {
                                                root.selectedStrategy = model[tIdx].value;
                                            }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.borderCol
                            }

                            // 1b. Depletion Thresholds (2-Column Strip)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 5

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 6
                                        Text {
                                            text: qsTr("Gemini Depletion Threshold")
                                            font.family: root.uiFontFamily
                                            font.pixelSize: 11
                                            font.weight: Font.Medium
                                            renderType: Text.NativeRendering
                                            elide: Text.ElideRight
                                            color: root.text2Col
                                            Layout.fillWidth: true
                                        }
                                        Rectangle {
                                            Layout.preferredWidth: 36
                                            Layout.preferredHeight: 18
                                            radius: 0
                                            color: root.fieldCol
                                            border.color: root.controlBorderCol
                                            border.width: 1
                                            Text {
                                                anchors.centerIn: parent
                                                text: Math.round(geminiSlider.value * 100) + "%"
                                                font.pixelSize: 10
                                                font.family: root.monoFontFamily
                                                font.weight: Font.DemiBold
                                                renderType: Text.NativeRendering
                                                color: root.accentTextCol
                                            }
                                        }
                                    }

                                    OmarchyThresholdSlider {
                                        id: geminiSlider
                                        objectName: "geminiSlider"
                                    }
                                }

                                Rectangle {
                                    Layout.fillHeight: true
                                    width: 1
                                    color: root.borderCol
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 5

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 6
                                        Text {
                                            text: qsTr("Claude Depletion Threshold")
                                            font.family: root.uiFontFamily
                                            font.pixelSize: 11
                                            font.weight: Font.Medium
                                            renderType: Text.NativeRendering
                                            elide: Text.ElideRight
                                            color: root.text2Col
                                            Layout.fillWidth: true
                                        }
                                        Rectangle {
                                            Layout.preferredWidth: 36
                                            Layout.preferredHeight: 18
                                            radius: 0
                                            color: root.fieldCol
                                            border.color: root.controlBorderCol
                                            border.width: 1
                                            Text {
                                                anchors.centerIn: parent
                                                text: Math.round(claudeSlider.value * 100) + "%"
                                                font.pixelSize: 10
                                                font.family: root.monoFontFamily
                                                font.weight: Font.DemiBold
                                                renderType: Text.NativeRendering
                                                color: root.accentTextCol
                                            }
                                        }
                                    }

                                    OmarchyThresholdSlider {
                                        id: claudeSlider
                                        objectName: "claudeSlider"
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.borderCol
                            }

                            // 1c. Auto Refresh Policy (Integrated with Quota, aligned to 2-column grid)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10

                                Text {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    text: qsTr("Auto Refresh Policy")
                                    font.family: root.uiFontFamily
                                    font.pixelSize: 11
                                    font.weight: Font.Medium
                                    renderType: Text.NativeRendering
                                    color: root.text1Col
                                }

                                OmarchyComboBox {
                                    id: autoRefreshCombo
                                    objectName: "autoRefreshCombo"
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    model: [
                                        { text: qsTr("Manual only (Recommended)"), value: 0 },
                                        { text: qsTr("Every 30 min"), value: 1800 },
                                        { text: qsTr("Every 1 hour"), value: 3600 },
                                        { text: qsTr("Every 2 hours"), value: 7200 },
                                        { text: qsTr("Every 4 hours"), value: 14400 }
                                    ]
                                    onModelChanged: root.syncComboToValue(autoRefreshCombo, root.selectedAutoRefresh, 0)
                                    onActivated: function(idx) {
                                        var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                        if (tIdx >= 0 && tIdx < model.length) {
                                            root.selectedAutoRefresh = Number(model[tIdx].value);
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // ========================================================
                    // SECTION 2: AUTOMATION & DISPLAY
                    // ========================================================
                    SectionEyebrow {
                        objectName: "sectionBehaviorEyebrow"
                        label: qsTr("AUTOMATION & DISPLAY")
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: switchGroupCol.implicitHeight + 14
                        radius: 0
                        color: root.cardCol
                        border.color: root.borderCol
                        border.width: 1

                        ColumnLayout {
                            id: switchGroupCol
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            anchors.topMargin: 5
                            anchors.bottomMargin: 5
                            spacing: 4

                            // 2a. Auto Random Prewarm
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        text: qsTr("Auto Random Prewarm")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: root.text1Col
                                    }
                                    Text {
                                        text: qsTr("Staggered 1-token warmup for idle PRO accounts")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: root.text3Col
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }

                                OmarchySwitch {
                                    id: prewarmSwitch
                                    objectName: "prewarmSwitch"
                                    checked: false
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.borderCol
                            }

                            // 2b. Desktop Notifications
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        text: qsTr("Desktop Notifications")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: root.text1Col
                                    }
                                    Text {
                                        text: qsTr("Show system toast on account switch and quota depletion")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: root.text3Col
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }

                                OmarchySwitch {
                                    id: notificationSwitch
                                    checked: true
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.borderCol
                            }

                            // 2c. Mask Account Identifiers
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        text: qsTr("Mask Account Identifiers")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: root.text1Col
                                    }
                                    Text {
                                        text: qsTr("Mask account usernames as ****** in table view")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: root.text3Col
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }

                                OmarchySwitch {
                                    id: maskSwitch
                                    checked: backend ? Boolean(backend.masked) : false
                                    onToggled: {
                                        if (backend) backend.setMasked(checked);
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.borderCol
                            }

                            // 2d. Show LAN Device Badges (LAN / Virtual-LAN only, default ON)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        text: qsTr("Show LAN Device Badges")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: root.text1Col
                                    }
                                    Text {
                                        text: qsTr("Display device number badges across LAN/VLAN (allows sharing accounts)")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: root.text3Col
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }

                                RowLayout {
                                    Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                                    spacing: 6

                                    Rectangle {
                                        id: fleetSlotPill
                                        objectName: "fleetSlotPill"
                                        visible: fleetShowBadgesSwitch.checked || fleetSyncSwitch.checked
                                        Layout.preferredWidth: 36
                                        Layout.preferredHeight: 18
                                        radius: 0
                                        color: fleetSlotMouse.containsMouse ? root.hoverCol : root.fieldCol
                                        border.width: 1
                                        border.color: fleetSlotMouse.containsMouse ? root.accentCol : root.controlBorderCol

                                        Text {
                                            anchors.centerIn: parent
                                            text: root.selectedFleetSlot === "auto" ? qsTr("Auto") : ("#" + root.selectedFleetSlot)
                                            font.family: root.monoFontFamily
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            color: root.accentTextCol
                                        }

                                        MouseArea {
                                            id: fleetSlotMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            ToolTip.visible: containsMouse
                                            ToolTip.delay: 350
                                            ToolTip.text: qsTr("Device Slot") + "\tAuto / #1-#4"
                                            onClicked: root.cycleFleetSlot()
                                        }
                                    }

                                    OmarchySwitch {
                                        id: fleetShowBadgesSwitch
                                        objectName: "fleetShowBadgesSwitch"
                                        checked: true
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.borderCol
                            }

                            // 2e. LAN Anti-Collision (LAN / Virtual-LAN only, default OFF)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        text: qsTr("LAN Anti-Collision")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: root.text1Col
                                    }
                                    Text {
                                        text: qsTr("Avoid rotating onto accounts used by peer devices on LAN/VLAN")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: root.text3Col
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }

                                OmarchySwitch {
                                    id: fleetSyncSwitch
                                    objectName: "fleetSyncSwitch"
                                    checked: false
                                }
                            }
                        }
                    }

                    // ========================================================
                    // SECTION 3: APPEARANCE (Popups open upward above footer)
                    // ========================================================
                    SectionEyebrow {
                        objectName: "sectionAppearanceEyebrow"
                        label: qsTr("APPEARANCE")
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: appearanceCardCol.implicitHeight + 14
                        radius: 0
                        color: root.cardCol
                        border.color: root.borderCol
                        border.width: 1

                        ColumnLayout {
                            id: appearanceCardCol
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            anchors.topMargin: 6
                            anchors.bottomMargin: 6
                            spacing: 5

                            RowLayout {
                                id: appearanceRow
                                Layout.fillWidth: true
                                spacing: 10

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 4

                                    Text {
                                        text: qsTr("Theme")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: root.text2Col
                                    }

                                    OmarchyComboBox {
                                        id: themeModeCombo
                                        objectName: "themeModeCombo"
                                        openUpward: true
                                        Layout.fillWidth: true
                                        model: [
                                            { text: qsTr("Follow System"), value: "system" },
                                            { text: qsTr("Dark"), value: "dark" },
                                            { text: qsTr("Light"), value: "light" }
                                        ]
                                        onModelChanged: root.syncComboToValue(themeModeCombo, root.selectedThemeMode, 0)
                                        onActivated: function(idx) {
                                            var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                            if (tIdx >= 0 && tIdx < model.length) {
                                                var val = model[tIdx].value;
                                                root.selectedThemeMode = val;
                                                if (theme) theme.setThemeMode(val);
                                                if (backend) backend.setThemeMode(val);
                                            }
                                        }
                                    }
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 4

                                    Text {
                                        text: qsTr("Language")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: root.text2Col
                                    }

                                    OmarchyComboBox {
                                        id: languageCombo
                                        objectName: "languageCombo"
                                        openUpward: true
                                        Layout.fillWidth: true
                                        model: [
                                            { text: qsTr("Follow System"), value: "system" },
                                            { text: "English", value: "en" },
                                            { text: "简体中文", value: "zh-CN" }
                                        ]
                                        onModelChanged: root.syncComboToValue(languageCombo, root.selectedLang, 0)
                                        onActivated: function(idx) {
                                            var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                            if (tIdx >= 0 && tIdx < model.length) {
                                                var val = model[tIdx].value;
                                                root.selectedLang = val;
                                                // Defer live retranslate past ComboBox popup close so QQmlEngine::retranslate()
                                                // never destroys the active popup delegate mid-click.
                                                Qt.callLater(function() {
                                                    if (translator && root.selectedLang === val) {
                                                        translator.setLanguage(val);
                                                    }
                                                });
                                            }
                                        }
                                    }
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 4

                                    Text {
                                        text: qsTr("Accounts / Page")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                        color: root.text2Col
                                    }

                                    OmarchyComboBox {
                                        id: pageSizeCombo
                                        objectName: "pageSizeCombo"
                                        openUpward: true
                                        Layout.fillWidth: true
                                        model: [
                                            { text: qsTr("10 / page"), value: 10 },
                                            { text: qsTr("15 / page"), value: 15 },
                                            { text: qsTr("20 / page (Default)"), value: 20 }
                                        ]
                                        onModelChanged: root.syncComboToValue(pageSizeCombo, root.selectedPageSize, 2)
                                        onActivated: function(idx) {
                                            var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                            if (tIdx >= 0 && tIdx < model.length) {
                                                root.selectedPageSize = root.normalizePageSize(model[tIdx].value);
                                            }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: root.borderCol
                            }

                            RowLayout {
                                id: updateControlRow
                                readonly property var uInfo: (backend && backend.updateInfo) ? backend.updateInfo : ({})
                                readonly property var uApply: (uInfo && uInfo.apply) ? uInfo.apply : ({})
                                readonly property bool isUpdating: Boolean(backend && backend.updateApplying)
                                readonly property bool isChecking: Boolean(backend && backend.updateChecking)
                                readonly property bool avail: Boolean(uInfo && uInfo.update_available)
                                readonly property bool canSelf: Boolean(uInfo && uInfo.can_self_update)
                                readonly property string latestVer: String((uInfo && uInfo.latest_version) || "")
                                readonly property string applyState: String((uApply && uApply.state) || "idle")
                                readonly property int applyPct: Number((uApply && uApply.progress_pct) || 0)

                                Layout.fillWidth: true
                                spacing: 8

                                Text {
                                    text: qsTr("Updates")
                                    font.family: root.uiFontFamily
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                    color: root.text2Col
                                }

                                Text {
                                    id: settingsUpdateStatusText
                                    objectName: "settingsUpdateStatusText"
                                    Layout.fillWidth: true
                                    font.family: root.uiFontFamily
                                    font.pixelSize: 11
                                    renderType: Text.NativeRendering
                                    elide: Text.ElideRight
                                    text: {
                                        if (updateControlRow.isUpdating) {
                                            return qsTr("Updating (%1%)...").arg(updateControlRow.applyPct);
                                        }
                                        if (updateControlRow.isChecking) {
                                            return qsTr("Checking...");
                                        }
                                        if (updateControlRow.applyState === "error") {
                                            return qsTr("Update failed");
                                        }
                                        if (updateControlRow.uInfo && updateControlRow.uInfo.ok === false && updateControlRow.uInfo.error) {
                                            return qsTr("Update Check Failed");
                                        }
                                        if (updateControlRow.avail && updateControlRow.latestVer.length > 0) {
                                            return qsTr("New v%1").arg(updateControlRow.latestVer);
                                        }
                                        if (updateControlRow.uInfo && Number(updateControlRow.uInfo.checked_at || 0) > 0) {
                                            return qsTr("Up to date");
                                        }
                                        return qsTr("Ready");
                                    }
                                    color: updateControlRow.avail ? root.accentTextCol :
                                           ((updateControlRow.applyState === "error" || (updateControlRow.uInfo && updateControlRow.uInfo.ok === false)) ?
                                            ((theme && theme.dangerText) ? theme.dangerText : "#F87171") :
                                            root.text3Col)
                                }

                                Rectangle {
                                    id: checkUpdateBtnRect
                                    objectName: "checkUpdateButton"
                                    readonly property bool btnEnabled: !updateControlRow.isUpdating && !updateControlRow.isChecking
                                    Layout.preferredHeight: 20
                                    Layout.preferredWidth: checkUpdBtnText.implicitWidth + 14
                                    radius: 0
                                    opacity: btnEnabled ? 1.0 : 0.55
                                    color: (btnEnabled && checkUpdMouse.containsMouse) ? root.hoverCol : root.fieldCol
                                    border.color: (btnEnabled && checkUpdMouse.containsMouse) ? root.accentCol : root.controlBorderCol
                                    border.width: 1

                                    Text {
                                        id: checkUpdBtnText
                                        anchors.centerIn: parent
                                        text: qsTr("Check")
                                        color: (checkUpdateBtnRect.btnEnabled && checkUpdMouse.containsMouse) ? root.text1Col : root.text2Col
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                    }

                                    MouseArea {
                                        id: checkUpdMouse
                                        anchors.fill: parent
                                        enabled: checkUpdateBtnRect.btnEnabled
                                        hoverEnabled: true
                                        cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                        onClicked: {
                                            if (backend && typeof backend.checkForUpdates === "function") {
                                                backend.checkForUpdates(true);
                                            }
                                        }
                                    }
                                }

                                Rectangle {
                                    id: applyUpdateBtnRect
                                    objectName: "applyUpdateSettingsButton"
                                    visible: updateControlRow.avail && !updateControlRow.isUpdating
                                    Layout.preferredHeight: 20
                                    Layout.preferredWidth: applyUpdBtnText.implicitWidth + 14
                                    radius: 0
                                    color: applyUpdMouse.containsMouse ?
                                           Qt.alpha(root.accentCol, 0.28) :
                                           Qt.alpha(root.accentCol, 0.16)
                                    border.color: root.accentCol
                                    border.width: 1

                                    Text {
                                        id: applyUpdBtnText
                                        anchors.centerIn: parent
                                        text: updateControlRow.canSelf ? qsTr("Update Now") : qsTr("Download")
                                        color: root.accentTextCol
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 10
                                        font.weight: Font.DemiBold
                                        renderType: Text.NativeRendering
                                    }

                                    MouseArea {
                                        id: applyUpdMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            if (backend && typeof backend.applyUpdate === "function") {
                                                backend.applyUpdate();
                                            }
                                        }
                                    }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                RowLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 6

                                    Text {
                                        Layout.fillWidth: true
                                        text: qsTr("Update Alerts")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 11
                                        renderType: Text.NativeRendering
                                        elide: Text.ElideRight
                                        color: root.text2Col
                                    }

                                    OmarchySwitch {
                                        id: updateNotifySwitch
                                        objectName: "updateNotifySwitch"
                                        checked: true
                                    }
                                }

                                Rectangle {
                                    width: 1
                                    Layout.preferredHeight: 16
                                    color: root.borderCol
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    spacing: 6

                                    Text {
                                        Layout.fillWidth: true
                                        text: qsTr("Auto-Update")
                                        font.family: root.uiFontFamily
                                        font.pixelSize: 11
                                        renderType: Text.NativeRendering
                                        elide: Text.ElideRight
                                        color: root.text2Col
                                    }

                                    OmarchySwitch {
                                        id: autoUpdateSwitch
                                        objectName: "autoUpdateSwitch"
                                        checked: false
                                    }
                                }
                            }
                        }
                    }

                    Item { Layout.preferredHeight: 2 }
                }
            }
        }

        // Dialog Footer
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 46
            radius: 0
            color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop : root.cardCol

            Rectangle {
                anchors.top: parent.top
                width: parent.width
                height: 1
                color: root.borderCol
                radius: 0
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                spacing: 8

                Button {
                    text: qsTr("+ Add Account")
                    Layout.preferredHeight: 28
                    Layout.minimumWidth: 90
                    padding: 0
                    leftPadding: 10
                    rightPadding: 10
                    flat: true
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: parent.hovered ? root.hoverCol : root.fieldCol
                        radius: 0
                        border.color: parent.visualFocus ? root.focusColor :
                                      (parent.hovered ? root.accentCol : root.controlBorderCol)
                        border.width: 1
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.hovered ? root.accentTextCol : root.text2Col
                        font.family: root.uiFontFamily
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        renderType: Text.NativeRendering
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.addAccountRequested()
                }

                Item { Layout.fillWidth: true }

                Button {
                    text: qsTr("Cancel")
                    Layout.preferredHeight: 28
                    Layout.preferredWidth: 72
                    padding: 0
                    flat: true
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: parent.hovered ? root.hoverCol : "transparent"
                        radius: 0
                        border.color: parent.visualFocus ? root.focusColor : root.controlBorderCol
                        border.width: 1
                    }
                    contentItem: Text {
                        text: parent.text
                        color: root.text2Col
                        font.family: root.uiFontFamily
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        renderType: Text.NativeRendering
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.close()
                }

                Button {
                    text: qsTr("Save & Apply")
                    Layout.preferredHeight: 28
                    Layout.minimumWidth: 92
                    padding: 0
                    leftPadding: 12
                    rightPadding: 12
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: root.accentCol
                        radius: 0
                        border.width: parent.visualFocus ? 1 : 0
                        border.color: root.focusColor
                        opacity: root.requiresRiskAck ? 0.58 : (parent.pressed ? 0.86 : (parent.hovered ? 0.94 : 1.0))
                    }
                    contentItem: Text {
                        text: parent.text
                        color: (theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410"
                        font.family: root.uiFontFamily
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        renderType: Text.NativeRendering
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.saveAndApply()
                }
            }
        }
    }
}
