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
    width: Math.min(460, (Overlay.overlay ? Overlay.overlay.width : 560) - 32)
    height: Math.min(implicitHeight, (Overlay.overlay ? Overlay.overlay.height : 762) - 48)
    padding: 0
    topPadding: 0
    bottomPadding: 0
    leftPadding: 0
    rightPadding: 0

    signal settingsSaved(var settings)
    signal addAccountRequested()

    property string initialThemeMode: "system"
    property string initialLang: "system"
    property bool initialMasked: false
    property bool savedApplied: false

    // Source-of-truth combo values so QQmlEngine::retranslate() model rebuilds
    // NEVER reset languageCombo or any other ComboBox back to index 0.
    property string selectedRotMode: "gemini"
    property string selectedStrategy: "highest-quota"
    property string selectedThemeMode: "system"
    property string selectedLang: "system"
    property int selectedAutoRefresh: 7200

    function syncComboToValue(combo, targetVal, fallbackIdx) {
        if (!combo || !combo.model) return;
        for (var i = 0; i < combo.model.length; ++i) {
            if (combo.model[i].value === targetVal) {
                combo.currentIndex = i;
                return;
            }
        }
        combo.currentIndex = (fallbackIdx !== undefined) ? fallbackIdx : 0;
    }

    function restoreAllComboSelections() {
        syncComboToValue(rotationModeCombo, selectedRotMode, 0);
        syncComboToValue(strategyCombo, selectedStrategy, 0);
        syncComboToValue(themeModeCombo, selectedThemeMode, 0);
        syncComboToValue(languageCombo, selectedLang, 0);
        syncComboToValue(autoRefreshCombo, selectedAutoRefresh, 3);
    }

    readonly property color focusColor: (theme && theme.focusRing) ? theme.focusRing :
                                        ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1")

    function normalizeRotationMode(rawMode) {
        var m = (rawMode || "gemini").toLowerCase();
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
        return m;
    }

    function anyComboPopupOpen() {
        return (rotationModeCombo.popup && rotationModeCombo.popup.visible) ||
               (strategyCombo.popup && strategyCombo.popup.visible) ||
               (themeModeCombo.popup && themeModeCombo.popup.visible) ||
               (languageCombo.popup && languageCombo.popup.visible) ||
               (autoRefreshCombo.popup && autoRefreshCombo.popup.visible);
    }

    function closeOpenComboPopup() {
        if (rotationModeCombo.popup && rotationModeCombo.popup.visible) { rotationModeCombo.popup.close(); return true; }
        if (strategyCombo.popup && strategyCombo.popup.visible) { strategyCombo.popup.close(); return true; }
        if (themeModeCombo.popup && themeModeCombo.popup.visible) { themeModeCombo.popup.close(); return true; }
        if (languageCombo.popup && languageCombo.popup.visible) { languageCombo.popup.close(); return true; }
        if (autoRefreshCombo.popup && autoRefreshCombo.popup.visible) { autoRefreshCombo.popup.close(); return true; }
        return false;
    }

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
        var s = (backend && backend.settings) ? backend.settings : {};

        // 1. Auto-Rotation Mode (6 canonical modes)
        var rawMode = s.rotation_mode || (backend ? backend.rotationMode : "gemini");
        selectedRotMode = normalizeRotationMode(rawMode);

        // 2. Rotation Strategy (never fall back to backend.rotationMode)
        selectedStrategy = s.rotation_strategy || "highest-quota";

        // 3. Thresholds (0.00 minimum floor invariant)
        geminiSlider.value = (s.gemini_threshold !== undefined) ? Number(s.gemini_threshold) : 0.00;
        claudeSlider.value = (s.claude_threshold !== undefined) ? Number(s.claude_threshold) : 0.00;

        // 4. Switches
        prewarmSwitch.checked = (s.hourly_warmup !== undefined) ? s.hourly_warmup : true;
        notificationSwitch.checked = (s.notifications_enabled !== undefined) ? s.notifications_enabled : true;

        // 5. Language (prefer persisted backend setting over transient Cancel override)
        var curLang = (s.language && s.language !== "") ? s.language :
                      ((translator && translator.overrideLanguage && translator.overrideLanguage !== "") ?
                       translator.overrideLanguage : "system");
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

        // 8. Auto Refresh Policy (quota_stale_refresh_sec)
        selectedAutoRefresh = (s.quota_stale_refresh_sec !== undefined) ? Number(s.quota_stale_refresh_sec) : 7200;

        // Sync all 5 ComboBoxes from canonical state properties
        restoreAllComboSelections();
    }

    function saveAndApply() {
        closeOpenComboPopup();
        savedApplied = true;
        var chosenRotMode = selectedRotMode || "gemini";
        var chosenStrat = selectedStrategy || "highest-quota";
        var chosenTheme = selectedThemeMode || "system";
        var chosenLang = selectedLang || "system";
        var isMasked = maskSwitch.checked;
        var isPrewarm = prewarmSwitch.checked;
        var isNotify = notificationSwitch.checked;
        var gemThresh = Number(geminiSlider.value.toFixed(2));
        var claudeThresh = Number(claudeSlider.value.toFixed(2));
        var chosenAutoRefresh = selectedAutoRefresh;

        var payload = {
            "mode": chosenRotMode,
            "rotation_strategy": chosenStrat,
            "gemini_threshold": gemThresh,
            "claude_threshold": claudeThresh,
            "hourly_warmup": isPrewarm,
            "notifications_enabled": isNotify,
            "account_mask": isMasked,
            "theme_mode": chosenTheme,
            "language": chosenLang,
            "quota_stale_refresh_sec": chosenAutoRefresh
        };

        // 1. Immediately apply Theme Mode live
        if (theme) {
            theme.setThemeMode(chosenTheme);
        }

        // 2. Immediately apply Language live
        if (translator) {
            translator.setLanguage(chosenLang);
        }

        // 3. Immediately apply Mask, Rotation Mode & Persist
        if (backend) {
            backend.setMasked(isMasked);
            backend.setThemeMode(chosenTheme);
            if (typeof backend.setRotationMode === "function") {
                backend.setRotationMode(chosenRotMode);
            }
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
            Layout.preferredHeight: 44
            radius: 0
            color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop :
                   ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#0F1D18")

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 12
                spacing: 8

                Text {
                    text: qsTr("Preferences")
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                }

                Rectangle {
                    id: settingsVersionBadge
                    objectName: "settingsVersionBadge"
                    height: 19
                    implicitWidth: settingsVerRow.implicitWidth + 10
                    radius: 0
                    color: (theme && theme.pillBg && theme.pillBg.charAt(0) === '#') ? theme.pillBg : ((theme && theme.surface2) ? theme.surface2 : "#162922")
                    border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                    border.width: 1
                    Layout.alignment: Qt.AlignVCenter

                    RowLayout {
                        id: settingsVerRow
                        anchors.centerIn: parent
                        spacing: 4

                        Rectangle {
                            id: settingsSyncDot
                            width: 5
                            height: 5
                            radius: 0
                            Layout.alignment: Qt.AlignVCenter
                            color: (backend && !backend.isDaemonActive) ?
                                   ((theme && theme.danger) ? theme.danger : "#D88D91") :
                                   ((theme && theme.good) ? theme.good : ((theme && theme.mode === "light") ? "#1B4D3E" : "#8BCBB1"))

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
                            text: qsTr("v%1").arg(Qt.application.version || "5.5.9")
                            font.family: theme.monoFont
                            font.pixelSize: 10
                            renderType: Text.NativeRendering
                            color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                        }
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
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                radius: 0
            }
        }

        // Form Body
        ScrollView {
            id: formScrollView
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.min(540, formLayout.implicitHeight)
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
                    spacing: 12

                    Item { Layout.preferredHeight: 2 }

                    // 1 & 2. Paired Auto-Rotation Mode + Strategy (2-Column Grid)
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            spacing: 4

                            Text {
                                text: qsTr("Rotation Mode")
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                            }

                            ComboBox {
                                id: rotationModeCombo
                                objectName: "rotationModeCombo"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 30
                                textRole: "text"
                                valueRole: "value"
                                model: [
                                    { text: qsTr("All · Gemini"), value: "gemini" },
                                    { text: qsTr("Ultra Only"), value: "ultra_only" },
                                    { text: qsTr("PRO Only"), value: "pro_only" },
                                    { text: qsTr("Claude Only"), value: "opus_55" },
                                    { text: qsTr("FREE Only"), value: "free_only" },
                                    { text: qsTr("Rotation Off"), value: "off" }
                                ]

                                onModelChanged: root.syncComboToValue(rotationModeCombo, root.selectedRotMode, 0)
                                onActivated: function(idx) {
                                    var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                    if (tIdx >= 0 && tIdx < model.length) {
                                        root.selectedRotMode = model[tIdx].value;
                                    }
                                }

                                indicator: Text {
                                    x: rotationModeCombo.width - width - 9
                                    y: rotationModeCombo.topPadding + (rotationModeCombo.availableHeight - height) / 2
                                    text: "▼"
                                    font.pixelSize: 8
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                }

                                background: Rectangle {
                                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                    radius: 0
                                    border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                                  ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA")
                                    border.width: 1
                                }

                                contentItem: Text {
                                    leftPadding: 9
                                    rightPadding: 22
                                    text: rotationModeCombo.displayText
                                    font.pixelSize: 11
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    verticalAlignment: Text.AlignVCenter
                                    elide: Text.ElideRight
                                }

                                delegate: ItemDelegate {
                                    width: rotationModeCombo.width - 4
                                    height: 28
                                    padding: 0
                                    highlighted: rotationModeCombo.highlightedIndex === index
                                    contentItem: Text {
                                        text: modelData.text
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        font.pixelSize: 11
                                        font.weight: rotationModeCombo.currentIndex === index ? Font.DemiBold : Font.Normal
                                        renderType: Text.NativeRendering
                                        verticalAlignment: Text.AlignVCenter
                                        leftPadding: 9
                                        elide: Text.ElideRight
                                    }
                                    background: Rectangle {
                                        color: highlighted ? ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                                        radius: 0
                                    }
                                    onClicked: {
                                        rotationModeCombo.currentIndex = index;
                                        rotationModeCombo.activated(index);
                                        rotationModeCombo.popup.close();
                                    }
                                }

                                popup: Popup {
                                    y: rotationModeCombo.height + 2
                                    width: rotationModeCombo.width
                                    implicitHeight: Math.min(200, contentItem.contentHeight + 4)
                                    padding: 2
                                    contentItem: ListView {
                                        clip: true
                                        implicitHeight: contentHeight
                                        model: rotationModeCombo.delegateModel
                                        currentIndex: rotationModeCombo.highlightedIndex
                                        highlightMoveDuration: 0
                                        boundsBehavior: Flickable.StopAtBounds
                                    }
                                    background: Rectangle {
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                        border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                                        border.width: 1
                                        radius: 0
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
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                            }

                            ComboBox {
                                id: strategyCombo
                                objectName: "strategyCombo"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 30
                                textRole: "text"
                                valueRole: "value"
                                model: [
                                    { text: qsTr("Highest Quota First"), value: "highest-quota" },
                                    { text: qsTr("Round-Robin"), value: "round-robin" },
                                    { text: qsTr("Least-Used"), value: "least-used" },
                                    { text: qsTr("Sticky Current"), value: "sticky" }
                                ]

                                onModelChanged: root.syncComboToValue(strategyCombo, root.selectedStrategy, 0)
                                onActivated: function(idx) {
                                    var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                    if (tIdx >= 0 && tIdx < model.length) {
                                        root.selectedStrategy = model[tIdx].value;
                                    }
                                }

                                indicator: Text {
                                    x: strategyCombo.width - width - 9
                                    y: strategyCombo.topPadding + (strategyCombo.availableHeight - height) / 2
                                    text: "▼"
                                    font.pixelSize: 8
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                }

                                background: Rectangle {
                                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                    radius: 0
                                    border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                                  ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA")
                                    border.width: 1
                                }

                                contentItem: Text {
                                    leftPadding: 9
                                    rightPadding: 22
                                    text: strategyCombo.displayText
                                    font.pixelSize: 11
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    verticalAlignment: Text.AlignVCenter
                                    elide: Text.ElideRight
                                }

                                delegate: ItemDelegate {
                                    width: strategyCombo.width - 4
                                    height: 28
                                    padding: 0
                                    highlighted: strategyCombo.highlightedIndex === index
                                    contentItem: Text {
                                        text: modelData.text
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        font.pixelSize: 11
                                        font.weight: strategyCombo.currentIndex === index ? Font.DemiBold : Font.Normal
                                        renderType: Text.NativeRendering
                                        verticalAlignment: Text.AlignVCenter
                                        leftPadding: 9
                                        elide: Text.ElideRight
                                    }
                                    background: Rectangle {
                                        color: highlighted ? ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                                        radius: 0
                                    }
                                    onClicked: {
                                        strategyCombo.currentIndex = index;
                                        strategyCombo.activated(index);
                                        strategyCombo.popup.close();
                                    }
                                }

                                popup: Popup {
                                    y: strategyCombo.height + 2
                                    width: strategyCombo.width
                                    implicitHeight: Math.min(180, contentItem.contentHeight + 4)
                                    padding: 2
                                    contentItem: ListView {
                                        clip: true
                                        implicitHeight: contentHeight
                                        model: strategyCombo.delegateModel
                                        currentIndex: strategyCombo.highlightedIndex
                                        highlightMoveDuration: 0
                                        boundsBehavior: Flickable.StopAtBounds
                                    }
                                    background: Rectangle {
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                        border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                                        border.width: 1
                                        radius: 0
                                    }
                                }
                            }
                        }
                    }

                    // 3 & 4. Paired Threshold Sliders in Mineral Card
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: thresholdRow.implicitHeight + 20
                        radius: 0
                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                        border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                        border.width: 1

                        RowLayout {
                            id: thresholdRow
                            anchors.fill: parent
                            anchors.margins: 10
                            spacing: 14

                            // Gemini Threshold
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                spacing: 6

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Text {
                                        text: qsTr("Gemini Depletion Threshold")
                                        font.pixelSize: 11
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        elide: Text.ElideRight
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        Layout.fillWidth: true
                                    }
                                    Rectangle {
                                        Layout.preferredWidth: 38
                                        Layout.preferredHeight: 19
                                        radius: 0
                                        color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162922"
                                        border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                                        border.width: 1
                                        Text {
                                            anchors.centerIn: parent
                                            text: Math.round(geminiSlider.value * 100) + "%"
                                            font.pixelSize: 10
                                            font.family: (theme && theme.monoFont) ? theme.monoFont : "monospace"
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                        }
                                    }
                                }

                                Slider {
                                    id: geminiSlider
                                    objectName: "geminiSlider"
                                    Layout.fillWidth: true
                                    implicitHeight: 18
                                    padding: 0
                                    from: 0.00
                                    to: 0.50
                                    stepSize: 0.01
                                    value: 0.00

                                    background: Rectangle {
                                        x: 0
                                        y: Math.round((geminiSlider.height - height) / 2)
                                        width: geminiSlider.width
                                        height: 4
                                        radius: 0
                                        color: (theme && theme.mode === "light") ? "#DDD9CC" : "#22362E"

                                        Rectangle {
                                            width: Math.round(geminiSlider.visualPosition * parent.width)
                                            height: parent.height
                                            radius: 0
                                            color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                        }
                                    }

                                    handle: Rectangle {
                                        x: Math.round(geminiSlider.visualPosition * (geminiSlider.width - width))
                                        y: Math.round((geminiSlider.height - height) / 2)
                                        width: 12
                                        height: 12
                                        radius: 0
                                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                        border.color: (geminiSlider.activeFocus || geminiSlider.visualFocus) ? root.focusColor :
                                                      ((theme && theme.mode === "light") ? "#FFFFFF" : "#0A1410")
                                        border.width: 1
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillHeight: true
                                width: 1
                                color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                            }

                            // Claude Threshold
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                spacing: 6

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Text {
                                        text: qsTr("Claude Depletion Threshold")
                                        font.pixelSize: 11
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        elide: Text.ElideRight
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        Layout.fillWidth: true
                                    }
                                    Rectangle {
                                        Layout.preferredWidth: 38
                                        Layout.preferredHeight: 19
                                        radius: 0
                                        color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162922"
                                        border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                                        border.width: 1
                                        Text {
                                            anchors.centerIn: parent
                                            text: Math.round(claudeSlider.value * 100) + "%"
                                            font.pixelSize: 10
                                            font.family: (theme && theme.monoFont) ? theme.monoFont : "monospace"
                                            font.weight: Font.DemiBold
                                            renderType: Text.NativeRendering
                                            color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                        }
                                    }
                                }

                                Slider {
                                    id: claudeSlider
                                    objectName: "claudeSlider"
                                    Layout.fillWidth: true
                                    implicitHeight: 18
                                    padding: 0
                                    from: 0.00
                                    to: 0.50
                                    stepSize: 0.01
                                    value: 0.00

                                    background: Rectangle {
                                        x: 0
                                        y: Math.round((claudeSlider.height - height) / 2)
                                        width: claudeSlider.width
                                        height: 4
                                        radius: 0
                                        color: (theme && theme.mode === "light") ? "#DDD9CC" : "#22362E"

                                        Rectangle {
                                            width: Math.round(claudeSlider.visualPosition * parent.width)
                                            height: parent.height
                                            radius: 0
                                            color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                        }
                                    }

                                    handle: Rectangle {
                                        x: Math.round(claudeSlider.visualPosition * (claudeSlider.width - width))
                                        y: Math.round((claudeSlider.height - height) / 2)
                                        width: 12
                                        height: 12
                                        radius: 0
                                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                        border.color: (claudeSlider.activeFocus || claudeSlider.visualFocus) ? root.focusColor :
                                                      ((theme && theme.mode === "light") ? "#FFFFFF" : "#0A1410")
                                        border.width: 1
                                    }
                                }
                            }
                        }
                    }

                    // 5, 6, 7. Switches Grouped in Cohesive Mineral Card
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: switchGroupCol.implicitHeight + 16
                        radius: 0
                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                        border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                        border.width: 1

                        ColumnLayout {
                            id: switchGroupCol
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            anchors.topMargin: 8
                            anchors.bottomMargin: 8
                            spacing: 8

                            // 5. Auto Random Prewarm Switch
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: qsTr("Auto Random Prewarm")
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    }
                                    Text {
                                        text: qsTr("Automatically send 1-token staggered warmup to idle PRO accounts to lock 5H countdowns")
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }

                                Switch {
                                    id: prewarmSwitch
                                    objectName: "prewarmSwitch"
                                    Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                                    padding: 0
                                    implicitWidth: 38
                                    implicitHeight: 22
                                    checked: true

                                    indicator: Rectangle {
                                        width: 38
                                        height: 22
                                        y: Math.round((parent.height - height) / 2)
                                        radius: 0
                                        color: prewarmSwitch.checked ?
                                               ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                               ((theme && theme.mode === "light") ? "#D5D2C6" : "#22362E")
                                        border.color: (prewarmSwitch.activeFocus || prewarmSwitch.visualFocus) ? root.focusColor :
                                                      (prewarmSwitch.checked ?
                                                          ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                                          ((theme && theme.mode === "light") ? "#9A9E96" : "#3B584C"))
                                        border.width: 1

                                        Rectangle {
                                            x: prewarmSwitch.checked ? parent.width - width - 3 : 3
                                            y: 3
                                            width: 14
                                            height: 14
                                            radius: 0
                                            color: prewarmSwitch.checked ?
                                                   ((theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410") :
                                                   ((theme && theme.mode === "light") ? "#FFFFFF" : "#83968C")
                                            Behavior on x { NumberAnimation { duration: 120 } }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                            }

                            // 6. Desktop Notifications Switch
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: qsTr("Desktop Notifications")
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    }
                                    Text {
                                        text: qsTr("Show system toast on account switch and quota depletion")
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }

                                Switch {
                                    id: notificationSwitch
                                    Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                                    padding: 0
                                    implicitWidth: 38
                                    implicitHeight: 22
                                    checked: true

                                    indicator: Rectangle {
                                        width: 38
                                        height: 22
                                        y: Math.round((parent.height - height) / 2)
                                        radius: 0
                                        color: notificationSwitch.checked ?
                                               ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                               ((theme && theme.mode === "light") ? "#D5D2C6" : "#22362E")
                                        border.color: (notificationSwitch.activeFocus || notificationSwitch.visualFocus) ? root.focusColor :
                                                      (notificationSwitch.checked ?
                                                          ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                                          ((theme && theme.mode === "light") ? "#9A9E96" : "#3B584C"))
                                        border.width: 1

                                        Rectangle {
                                            x: notificationSwitch.checked ? parent.width - width - 3 : 3
                                            y: 3
                                            width: 14
                                            height: 14
                                            radius: 0
                                            color: notificationSwitch.checked ?
                                                   ((theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410") :
                                                   ((theme && theme.mode === "light") ? "#FFFFFF" : "#83968C")
                                            Behavior on x { NumberAnimation { duration: 120 } }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                            }

                            // 7. Mask Account Identifiers Switch
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: qsTr("Mask Account Identifiers")
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    }
                                    Text {
                                        text: qsTr("Mask account usernames as ****** in table view")
                                        font.pixelSize: 10
                                        renderType: Text.NativeRendering
                                        color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }

                                Switch {
                                    id: maskSwitch
                                    Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                                    padding: 0
                                    implicitWidth: 38
                                    implicitHeight: 22
                                    checked: backend ? Boolean(backend.masked) : false
                                    onToggled: {
                                        if (backend) backend.setMasked(checked);
                                    }

                                    indicator: Rectangle {
                                        width: 38
                                        height: 22
                                        y: Math.round((parent.height - height) / 2)
                                        radius: 0
                                        color: maskSwitch.checked ?
                                               ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                               ((theme && theme.mode === "light") ? "#D5D2C6" : "#22362E")
                                        border.color: (maskSwitch.activeFocus || maskSwitch.visualFocus) ? root.focusColor :
                                                      (maskSwitch.checked ?
                                                          ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                                          ((theme && theme.mode === "light") ? "#9A9E96" : "#3B584C"))
                                        border.width: 1

                                        Rectangle {
                                            x: maskSwitch.checked ? parent.width - width - 3 : 3
                                            y: 3
                                            width: 14
                                            height: 14
                                            radius: 0
                                            color: maskSwitch.checked ?
                                                   ((theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410") :
                                                   ((theme && theme.mode === "light") ? "#FFFFFF" : "#83968C")
                                            Behavior on x { NumberAnimation { duration: 120 } }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // 8 & 9. Paired Theme + Language (2-Column Grid)
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            spacing: 4

                            Text {
                                text: qsTr("Theme")
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                            }

                            ComboBox {
                                id: themeModeCombo
                                objectName: "themeModeCombo"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 30
                                textRole: "text"
                                valueRole: "value"
                                model: [
                                    { text: qsTr("Follow System"), value: "system" },
                                    { text: qsTr("Dark Mode"), value: "dark" },
                                    { text: qsTr("Light Mode (White Theme)"), value: "light" }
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

                                indicator: Text {
                                    x: themeModeCombo.width - width - 9
                                    y: themeModeCombo.topPadding + (themeModeCombo.availableHeight - height) / 2
                                    text: "▼"
                                    font.pixelSize: 8
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                }

                                background: Rectangle {
                                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                    radius: 0
                                    border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                                  ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA")
                                    border.width: 1
                                }

                                contentItem: Text {
                                    leftPadding: 9
                                    rightPadding: 22
                                    text: themeModeCombo.displayText
                                    font.pixelSize: 11
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    verticalAlignment: Text.AlignVCenter
                                    elide: Text.ElideRight
                                }

                                delegate: ItemDelegate {
                                    width: themeModeCombo.width - 4
                                    height: 28
                                    padding: 0
                                    highlighted: themeModeCombo.highlightedIndex === index
                                    contentItem: Text {
                                        text: modelData.text
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        font.pixelSize: 11
                                        font.weight: themeModeCombo.currentIndex === index ? Font.DemiBold : Font.Normal
                                        renderType: Text.NativeRendering
                                        verticalAlignment: Text.AlignVCenter
                                        leftPadding: 9
                                        elide: Text.ElideRight
                                    }
                                    background: Rectangle {
                                        color: highlighted ? ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                                        radius: 0
                                    }
                                    onClicked: {
                                        themeModeCombo.currentIndex = index;
                                        themeModeCombo.activated(index);
                                        themeModeCombo.popup.close();
                                    }
                                }

                                popup: Popup {
                                    y: themeModeCombo.height + 2
                                    width: themeModeCombo.width
                                    implicitHeight: Math.min(180, contentItem.contentHeight + 4)
                                    padding: 2
                                    contentItem: ListView {
                                        clip: true
                                        implicitHeight: contentHeight
                                        model: themeModeCombo.delegateModel
                                        currentIndex: themeModeCombo.highlightedIndex
                                        highlightMoveDuration: 0
                                        boundsBehavior: Flickable.StopAtBounds
                                    }
                                    background: Rectangle {
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                        border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                                        border.width: 1
                                        radius: 0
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
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                            }

                            ComboBox {
                                id: languageCombo
                                objectName: "languageCombo"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 30
                                textRole: "text"
                                valueRole: "value"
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
                                        if (translator) translator.setLanguage(val);
                                        root.restoreAllComboSelections();
                                    }
                                }

                                indicator: Text {
                                    x: languageCombo.width - width - 9
                                    y: languageCombo.topPadding + (languageCombo.availableHeight - height) / 2
                                    text: "▼"
                                    font.pixelSize: 8
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                }

                                background: Rectangle {
                                    color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                    radius: 0
                                    border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                                  ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA")
                                    border.width: 1
                                }

                                contentItem: Text {
                                    leftPadding: 9
                                    rightPadding: 22
                                    text: languageCombo.displayText
                                    font.pixelSize: 11
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    verticalAlignment: Text.AlignVCenter
                                    elide: Text.ElideRight
                                }

                                delegate: ItemDelegate {
                                    width: languageCombo.width - 4
                                    height: 28
                                    padding: 0
                                    highlighted: languageCombo.highlightedIndex === index
                                    contentItem: Text {
                                        text: modelData.text
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        font.pixelSize: 11
                                        font.weight: languageCombo.currentIndex === index ? Font.DemiBold : Font.Normal
                                        renderType: Text.NativeRendering
                                        verticalAlignment: Text.AlignVCenter
                                        leftPadding: 9
                                        elide: Text.ElideRight
                                    }
                                    background: Rectangle {
                                        color: highlighted ? ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                                        radius: 0
                                    }
                                    onClicked: {
                                        languageCombo.currentIndex = index;
                                        languageCombo.activated(index);
                                        languageCombo.popup.close();
                                    }
                                }

                                popup: Popup {
                                    y: languageCombo.height + 2
                                    width: languageCombo.width
                                    implicitHeight: Math.min(180, contentItem.contentHeight + 4)
                                    padding: 2
                                    contentItem: ListView {
                                        clip: true
                                        implicitHeight: contentHeight
                                        model: languageCombo.delegateModel
                                        currentIndex: languageCombo.highlightedIndex
                                        highlightMoveDuration: 0
                                        boundsBehavior: Flickable.StopAtBounds
                                    }
                                    background: Rectangle {
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                        border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                                        border.width: 1
                                        radius: 0
                                    }
                                }
                            }
                        }
                    }

                    // 9. Auto Refresh Policy Card
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: autoRefreshRow.implicitHeight + 16
                        radius: 0
                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                        border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                        border.width: 1

                        RowLayout {
                            id: autoRefreshRow
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            anchors.topMargin: 8
                            anchors.bottomMargin: 8
                            spacing: 12

                            Text {
                                Layout.fillWidth: true
                                text: qsTr("Auto Refresh Policy")
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                renderType: Text.NativeRendering
                                color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                            }

                            ComboBox {
                                id: autoRefreshCombo
                                objectName: "autoRefreshCombo"
                                Layout.preferredWidth: 230
                                Layout.preferredHeight: 30
                                textRole: "text"
                                valueRole: "value"
                                model: [
                                    { text: qsTr("Manual only"), value: 0 },
                                    { text: qsTr("Every 30 min"), value: 1800 },
                                    { text: qsTr("Every 1 hour"), value: 3600 },
                                    { text: qsTr("Every 2 hours (Recommended)"), value: 7200 },
                                    { text: qsTr("Every 4 hours"), value: 14400 }
                                ]

                                onModelChanged: root.syncComboToValue(autoRefreshCombo, root.selectedAutoRefresh, 3)
                                onActivated: function(idx) {
                                    var tIdx = (idx !== undefined && idx >= 0 && idx < model.length) ? idx : currentIndex;
                                    if (tIdx >= 0 && tIdx < model.length) {
                                        root.selectedAutoRefresh = Number(model[tIdx].value);
                                    }
                                }

                                indicator: Text {
                                    x: autoRefreshCombo.width - width - 9
                                    y: autoRefreshCombo.topPadding + (autoRefreshCombo.availableHeight - height) / 2
                                    text: "▼"
                                    font.pixelSize: 8
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                }

                                background: Rectangle {
                                    color: (theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162922"
                                    radius: 0
                                    border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                                  ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA")
                                    border.width: 1
                                }

                                contentItem: Text {
                                    leftPadding: 9
                                    rightPadding: 22
                                    text: autoRefreshCombo.displayText
                                    font.pixelSize: 11
                                    renderType: Text.NativeRendering
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    verticalAlignment: Text.AlignVCenter
                                    elide: Text.ElideRight
                                }

                                delegate: ItemDelegate {
                                    width: autoRefreshCombo.width - 4
                                    height: 28
                                    padding: 0
                                    highlighted: autoRefreshCombo.highlightedIndex === index
                                    contentItem: Text {
                                        text: modelData.text
                                        color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                        font.pixelSize: 11
                                        font.weight: autoRefreshCombo.currentIndex === index ? Font.DemiBold : Font.Normal
                                        renderType: Text.NativeRendering
                                        verticalAlignment: Text.AlignVCenter
                                        leftPadding: 9
                                        elide: Text.ElideRight
                                    }
                                    background: Rectangle {
                                        color: highlighted ? ((theme && theme.selection && theme.selection.charAt(0) === '#') ? theme.selection : "#1A332B") :
                                               ((theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18")
                                        radius: 0
                                    }
                                    onClicked: {
                                        autoRefreshCombo.currentIndex = index;
                                        autoRefreshCombo.activated(index);
                                        autoRefreshCombo.popup.close();
                                    }
                                }

                                popup: Popup {
                                    y: autoRefreshCombo.height + 2
                                    width: autoRefreshCombo.width
                                    implicitHeight: Math.min(180, contentItem.contentHeight + 4)
                                    padding: 2
                                    contentItem: ListView {
                                        clip: true
                                        implicitHeight: contentHeight
                                        model: autoRefreshCombo.delegateModel
                                        currentIndex: autoRefreshCombo.highlightedIndex
                                        highlightMoveDuration: 0
                                        boundsBehavior: Flickable.StopAtBounds
                                    }
                                    background: Rectangle {
                                        color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                        border.color: (theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA"
                                        border.width: 1
                                        radius: 0
                                    }
                                }
                            }
                        }
                    }

                    Item { Layout.preferredHeight: 6 }
                }
            }
        }

        // Dialog Footer
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 48
            radius: 0
            color: (theme && theme.surfaceTop && theme.surfaceTop.charAt(0) === '#') ? theme.surfaceTop :
                   ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#0F1D18")

            Rectangle {
                anchors.top: parent.top
                width: parent.width
                height: 1
                color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                radius: 0
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                spacing: 10

                Button {
                    text: qsTr("+ Add Account")
                    Layout.preferredHeight: 30
                    Layout.minimumWidth: 92
                    padding: 0
                    leftPadding: 10
                    rightPadding: 10
                    flat: true
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A3129") :
                               Qt.alpha((theme && theme.accent) ? theme.accent : "#8BCBB1", 0.12)
                        radius: 0
                        border.color: parent.visualFocus ? root.focusColor : ((theme && theme.accent) ? theme.accent : "#8BCBB1")
                        border.width: 1
                    }
                    contentItem: Text {
                        text: parent.text
                        color: (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#E6F0EA")
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        renderType: Text.NativeRendering
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.addAccountRequested()
                }

                Item { Layout.fillWidth: true }

                Button {
                    text: qsTr("Cancel")
                    Layout.preferredHeight: 30
                    Layout.preferredWidth: 74
                    padding: 0
                    flat: true
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A3129") : "transparent"
                        radius: 0
                        border.color: parent.visualFocus ? root.focusColor :
                                      ((theme && theme.controlBorder && theme.controlBorder.charAt(0) === '#') ? theme.controlBorder : "#38E6F0EA")
                        border.width: 1
                    }
                    contentItem: Text {
                        text: parent.text
                        color: (theme && theme.text2 && theme.text2.charAt(0) === '#') ? theme.text2 : "#DCE7E1"
                        font.pixelSize: 11
                        renderType: Text.NativeRendering
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.close()
                }

                Button {
                    text: qsTr("Save & Apply")
                    Layout.preferredHeight: 30
                    Layout.minimumWidth: 90
                    padding: 0
                    leftPadding: 12
                    rightPadding: 12
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                        radius: 0
                        border.width: parent.visualFocus ? 1 : 0
                        border.color: root.focusColor
                        opacity: parent.pressed ? 0.85 : (parent.hovered ? 0.94 : 1.0)
                    }
                    contentItem: Text {
                        text: parent.text
                        color: (theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410"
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
