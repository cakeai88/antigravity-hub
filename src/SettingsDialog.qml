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
    anchors.centerIn: Overlay.overlay
    width: Math.min(460, (Overlay.overlay ? Overlay.overlay.width : 560) - 32)
    height: Math.min(implicitHeight, (Overlay.overlay ? Overlay.overlay.height : 496) - 40)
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
               (languageCombo.popup && languageCombo.popup.visible);
    }

    function closeOpenComboPopup() {
        if (rotationModeCombo.popup && rotationModeCombo.popup.visible) { rotationModeCombo.popup.close(); return true; }
        if (strategyCombo.popup && strategyCombo.popup.visible) { strategyCombo.popup.close(); return true; }
        if (themeModeCombo.popup && themeModeCombo.popup.visible) { themeModeCombo.popup.close(); return true; }
        if (languageCombo.popup && languageCombo.popup.visible) { languageCombo.popup.close(); return true; }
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
        var normMode = normalizeRotationMode(rawMode);
        var modeMatched = false;
        for (var m = 0; m < rotationModeCombo.model.length; ++m) {
            if (rotationModeCombo.model[m].value === normMode) {
                rotationModeCombo.currentIndex = m;
                modeMatched = true;
                break;
            }
        }
        if (!modeMatched) rotationModeCombo.currentIndex = 0;

        // 2. Rotation Strategy (never fall back to backend.rotationMode)
        var strat = s.rotation_strategy || "highest-quota";
        var stratMatched = false;
        for (var i = 0; i < strategyCombo.model.length; ++i) {
            if (strategyCombo.model[i].value === strat) {
                strategyCombo.currentIndex = i;
                stratMatched = true;
                break;
            }
        }
        if (!stratMatched) strategyCombo.currentIndex = 0;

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
        var langMatched = false;
        for (var j = 0; j < languageCombo.model.length; ++j) {
            if (languageCombo.model[j].value === curLang) {
                languageCombo.currentIndex = j;
                langMatched = true;
                break;
            }
        }
        if (!langMatched) languageCombo.currentIndex = 0;

        // 6. Theme Mode
        var thMode = (theme && theme.themeMode && theme.themeMode !== "") ?
                     theme.themeMode :
                     (backend ? backend.themeMode : (s.theme_mode || "system"));
        initialThemeMode = thMode;
        var themeMatched = false;
        for (var k = 0; k < themeModeCombo.model.length; ++k) {
            if (themeModeCombo.model[k].value === thMode) {
                themeModeCombo.currentIndex = k;
                themeMatched = true;
                break;
            }
        }
        if (!themeMatched) themeModeCombo.currentIndex = 0;

        // 7. Account Mask
        initialMasked = (backend ? Boolean(backend.masked) : Boolean(s.account_mask || false));
        maskSwitch.checked = initialMasked;
    }

    function saveAndApply() {
        closeOpenComboPopup();
        savedApplied = true;
        var selectedRotMode = (rotationModeCombo.currentIndex >= 0 && rotationModeCombo.currentIndex < rotationModeCombo.model.length) ?
                              rotationModeCombo.model[rotationModeCombo.currentIndex].value : "gemini";
        var selectedStrat = (strategyCombo.currentIndex >= 0 && strategyCombo.currentIndex < strategyCombo.model.length) ?
                            strategyCombo.model[strategyCombo.currentIndex].value : "highest-quota";
        var selectedTheme = (themeModeCombo.currentIndex >= 0 && themeModeCombo.currentIndex < themeModeCombo.model.length) ?
                            themeModeCombo.model[themeModeCombo.currentIndex].value : "system";
        var selectedLang = (languageCombo.currentIndex >= 0 && languageCombo.currentIndex < languageCombo.model.length) ?
                           languageCombo.model[languageCombo.currentIndex].value : "system";
        var isMasked = maskSwitch.checked;
        var isPrewarm = prewarmSwitch.checked;
        var isNotify = notificationSwitch.checked;
        var gemThresh = Number(geminiSlider.value.toFixed(2));
        var claudeThresh = Number(claudeSlider.value.toFixed(2));

        var payload = {
            "mode": selectedRotMode,
            "rotation_strategy": selectedStrat,
            "gemini_threshold": gemThresh,
            "claude_threshold": claudeThresh,
            "hourly_warmup": isPrewarm,
            "notifications_enabled": isNotify,
            "account_mask": isMasked,
            "theme_mode": selectedTheme,
            "language": selectedLang
        };

        // 1. Immediately apply Theme Mode live
        if (theme) {
            theme.setThemeMode(selectedTheme);
        }

        // 2. Immediately apply Language live
        if (translator) {
            translator.setLanguage(selectedLang);
        }

        // 3. Immediately apply Mask, Rotation Mode & Persist
        if (backend) {
            backend.setMasked(isMasked);
            backend.setThemeMode(selectedTheme);
            if (typeof backend.setRotationMode === "function") {
                backend.setRotationMode(selectedRotMode);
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
        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: 48

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 14
                spacing: 8

                Text {
                    text: qsTr("Preferences")
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                }

                Rectangle {
                    id: settingsVersionBadge
                    objectName: "settingsVersionBadge"
                    height: 20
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
                            text: qsTr("v%1").arg(Qt.application.version || "5.4.3")
                            font.family: theme.monoFont
                            font.pixelSize: 10
                            renderType: Text.NativeRendering
                            color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                        }
                    }
                }

                Item { Layout.fillWidth: true }

                Button {
                    Layout.preferredWidth: 28
                    Layout.preferredHeight: 28
                    flat: true
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A3129") : "transparent"
                        radius: 0
                        border.width: 1
                        border.color: parent.visualFocus ? root.focusColor : "transparent"
                    }
                    contentItem: AppIcon {
                        name: "close"
                        size: 13
                        tint: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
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
                    anchors.leftMargin: 18
                    anchors.rightMargin: 18
                    spacing: 12

                    Item { Layout.preferredHeight: 4 }

                    // 1. Auto-Rotation Mode (6 simplified modes)
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        Text {
                            text: qsTr("Rotation Mode")
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                        }

                        ComboBox {
                            id: rotationModeCombo
                            Layout.fillWidth: true
                            Layout.preferredHeight: 34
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

                            indicator: Text {
                                x: rotationModeCombo.width - width - 10
                                y: rotationModeCombo.topPadding + (rotationModeCombo.availableHeight - height) / 2
                                text: "▼"
                                font.pixelSize: 8
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                            }

                            background: Rectangle {
                                color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                radius: 0
                                border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                              ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA")
                                border.width: 1
                            }

                            contentItem: Text {
                                leftPadding: 10
                                rightPadding: 24
                                text: rotationModeCombo.displayText
                                font.pixelSize: 12
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }

                            delegate: ItemDelegate {
                                width: rotationModeCombo.width
                                height: 32
                                highlighted: rotationModeCombo.highlightedIndex === index
                                contentItem: Text {
                                    text: modelData.text
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    font.pixelSize: 12
                                    verticalAlignment: Text.AlignVCenter
                                    leftPadding: 8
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
                                    border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                                    border.width: 1
                                    radius: 0
                                }
                            }
                        }
                    }

                    // 2. Rotation Strategy
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        Text {
                            text: qsTr("Auto-Rotation Strategy")
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                        }

                        ComboBox {
                            id: strategyCombo
                            Layout.fillWidth: true
                            Layout.preferredHeight: 34
                            textRole: "text"
                            valueRole: "value"
                            model: [
                                { text: qsTr("Highest Quota First"), value: "highest-quota" },
                                { text: qsTr("Round-Robin"), value: "round-robin" },
                                { text: qsTr("Least-Used"), value: "least-used" },
                                { text: qsTr("Sticky Current"), value: "sticky" }
                            ]

                            indicator: Text {
                                x: strategyCombo.width - width - 10
                                y: strategyCombo.topPadding + (strategyCombo.availableHeight - height) / 2
                                text: "▼"
                                font.pixelSize: 8
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                            }

                            background: Rectangle {
                                color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                radius: 0
                                border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                              ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA")
                                border.width: 1
                            }

                            contentItem: Text {
                                leftPadding: 10
                                rightPadding: 24
                                text: strategyCombo.displayText
                                font.pixelSize: 12
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }

                            delegate: ItemDelegate {
                                width: strategyCombo.width
                                height: 32
                                highlighted: strategyCombo.highlightedIndex === index
                                contentItem: Text {
                                    text: modelData.text
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    font.pixelSize: 12
                                    verticalAlignment: Text.AlignVCenter
                                    leftPadding: 8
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
                                    border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                                    border.width: 1
                                    radius: 0
                                }
                            }
                        }
                    }

                    // 3. Gemini Threshold
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: qsTr("Gemini Depletion Threshold")
                                font.pixelSize: 12
                                font.weight: Font.Medium
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                Layout.fillWidth: true
                            }
                            Rectangle {
                                Layout.preferredWidth: 46
                                Layout.preferredHeight: 22
                                radius: 0
                                color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                                border.width: 1
                                Text {
                                    anchors.centerIn: parent
                                    text: Math.round(geminiSlider.value * 100) + "%"
                                    font.pixelSize: 11
                                    font.family: (theme && theme.monoFont) ? theme.monoFont : "monospace"
                                    font.weight: Font.DemiBold
                                    color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                }
                            }
                        }

                        Slider {
                            id: geminiSlider
                            objectName: "geminiSlider"
                            Layout.fillWidth: true
                            from: 0.00
                            to: 0.50
                            stepSize: 0.01
                            value: 0.00

                            background: Rectangle {
                                x: geminiSlider.leftPadding
                                y: geminiSlider.topPadding + geminiSlider.availableHeight / 2 - height / 2
                                width: geminiSlider.availableWidth
                                height: 4
                                radius: 0
                                color: (theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129"

                                Rectangle {
                                    width: geminiSlider.visualPosition * parent.width
                                    height: parent.height
                                    radius: 0
                                    color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                }
                            }

                            handle: Rectangle {
                                x: geminiSlider.leftPadding + geminiSlider.visualPosition * (geminiSlider.availableWidth - width)
                                y: geminiSlider.topPadding + geminiSlider.availableHeight / 2 - height / 2
                                width: 14
                                height: 14
                                radius: 0
                                color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                border.color: (geminiSlider.activeFocus || geminiSlider.visualFocus) ? root.focusColor :
                                              ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162922")
                                border.width: (geminiSlider.activeFocus || geminiSlider.visualFocus) ? 2 : 1
                            }
                        }
                    }

                    // 4. Claude Threshold
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: qsTr("Claude Depletion Threshold")
                                font.pixelSize: 12
                                font.weight: Font.Medium
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                Layout.fillWidth: true
                            }
                            Rectangle {
                                Layout.preferredWidth: 46
                                Layout.preferredHeight: 22
                                radius: 0
                                color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                                border.width: 1
                                Text {
                                    anchors.centerIn: parent
                                    text: Math.round(claudeSlider.value * 100) + "%"
                                    font.pixelSize: 11
                                    font.family: (theme && theme.monoFont) ? theme.monoFont : "monospace"
                                    font.weight: Font.DemiBold
                                    color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                }
                            }
                        }

                        Slider {
                            id: claudeSlider
                            objectName: "claudeSlider"
                            Layout.fillWidth: true
                            from: 0.00
                            to: 0.50
                            stepSize: 0.01
                            value: 0.00

                            background: Rectangle {
                                x: claudeSlider.leftPadding
                                y: claudeSlider.topPadding + claudeSlider.availableHeight / 2 - height / 2
                                width: claudeSlider.availableWidth
                                height: 4
                                radius: 0
                                color: (theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129"

                                Rectangle {
                                    width: claudeSlider.visualPosition * parent.width
                                    height: parent.height
                                    radius: 0
                                    color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                }
                            }

                            handle: Rectangle {
                                x: claudeSlider.leftPadding + claudeSlider.visualPosition * (claudeSlider.availableWidth - width)
                                y: claudeSlider.topPadding + claudeSlider.availableHeight / 2 - height / 2
                                width: 14
                                height: 14
                                radius: 0
                                color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                                border.color: (claudeSlider.activeFocus || claudeSlider.visualFocus) ? root.focusColor :
                                              ((theme && theme.surface1 && theme.surface1.charAt(0) === '#') ? theme.surface1 : "#162922")
                                border.width: (claudeSlider.activeFocus || claudeSlider.visualFocus) ? 2 : 1
                            }
                        }
                    }

                    // 5. Auto Random Prewarm Switch
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                text: qsTr("Auto Random Prewarm")
                                font.pixelSize: 12
                                font.weight: Font.Medium
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                            }
                            Text {
                                text: qsTr("Automatically send 1-token staggered warmup to idle PRO accounts to lock 5H countdowns")
                                font.pixelSize: 11
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }

                        Switch {
                            id: prewarmSwitch
                            objectName: "prewarmSwitch"
                            Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                            checked: true

                            indicator: Rectangle {
                                implicitWidth: 38
                                implicitHeight: 22
                                radius: 0
                                color: prewarmSwitch.checked ?
                                       ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                       ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129")
                                border.color: (prewarmSwitch.activeFocus || prewarmSwitch.visualFocus) ? root.focusColor :
                                              ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA")
                                border.width: 1

                                Rectangle {
                                    x: prewarmSwitch.checked ? parent.width - width - 4 : 4
                                    y: 4
                                    width: 14
                                    height: 14
                                    radius: 0
                                    color: prewarmSwitch.checked ?
                                           ((theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410") :
                                           ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4")
                                    Behavior on x { NumberAnimation { duration: 120 } }
                                }
                            }
                        }
                    }

                    // 6. Desktop Notifications Switch
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                text: qsTr("Desktop Notifications")
                                font.pixelSize: 12
                                font.weight: Font.Medium
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                            }
                            Text {
                                text: qsTr("Show system toast on account switch and quota depletion")
                                font.pixelSize: 11
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }

                        Switch {
                            id: notificationSwitch
                            Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                            checked: true

                            indicator: Rectangle {
                                implicitWidth: 38
                                implicitHeight: 22
                                radius: 0
                                color: notificationSwitch.checked ?
                                       ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                       ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129")
                                border.color: (notificationSwitch.activeFocus || notificationSwitch.visualFocus) ? root.focusColor :
                                              ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA")
                                border.width: 1

                                Rectangle {
                                    x: notificationSwitch.checked ? parent.width - width - 4 : 4
                                    y: 4
                                    width: 14
                                    height: 14
                                    radius: 0
                                    color: notificationSwitch.checked ?
                                           ((theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410") :
                                           ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4")
                                    Behavior on x { NumberAnimation { duration: 120 } }
                                }
                            }
                        }
                    }

                    // 7. Mask Account Identifiers Switch
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                text: qsTr("Mask Account Identifiers")
                                font.pixelSize: 12
                                font.weight: Font.Medium
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                            }
                            Text {
                                text: qsTr("Mask account usernames into c***8 format in table view")
                                font.pixelSize: 11
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }

                        Switch {
                            id: maskSwitch
                            Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                            checked: backend ? Boolean(backend.masked) : false
                            onToggled: {
                                if (backend) backend.setMasked(checked);
                            }

                            indicator: Rectangle {
                                implicitWidth: 38
                                implicitHeight: 22
                                radius: 0
                                color: maskSwitch.checked ?
                                       ((theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1") :
                                       ((theme && theme.surface3 && theme.surface3.charAt(0) === '#') ? theme.surface3 : "#1A3129")
                                border.color: (maskSwitch.activeFocus || maskSwitch.visualFocus) ? root.focusColor :
                                              ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA")
                                border.width: 1

                                Rectangle {
                                    x: maskSwitch.checked ? parent.width - width - 4 : 4
                                    y: 4
                                    width: 14
                                    height: 14
                                    radius: 0
                                    color: maskSwitch.checked ?
                                           ((theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410") :
                                           ((theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4")
                                    Behavior on x { NumberAnimation { duration: 120 } }
                                }
                            }
                        }
                    }

                    // 8. Theme Mode Selection
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        Text {
                            text: qsTr("Theme")
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                        }

                        ComboBox {
                            id: themeModeCombo
                            Layout.fillWidth: true
                            Layout.preferredHeight: 34
                            textRole: "text"
                            valueRole: "value"
                            model: [
                                { text: qsTr("Follow System"), value: "system" },
                                { text: qsTr("Dark Mode"), value: "dark" },
                                { text: qsTr("Light Mode (White Theme)"), value: "light" }
                            ]

                            onActivated: {
                                var val = model[currentIndex].value;
                                if (theme) theme.setThemeMode(val);
                                if (backend) backend.setThemeMode(val);
                            }

                            indicator: Text {
                                x: themeModeCombo.width - width - 10
                                y: themeModeCombo.topPadding + (themeModeCombo.availableHeight - height) / 2
                                text: "▼"
                                font.pixelSize: 8
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                            }

                            background: Rectangle {
                                color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                radius: 0
                                border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                              ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA")
                                border.width: 1
                            }

                            contentItem: Text {
                                leftPadding: 10
                                rightPadding: 24
                                text: themeModeCombo.displayText
                                font.pixelSize: 12
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }

                            delegate: ItemDelegate {
                                width: themeModeCombo.width
                                height: 32
                                highlighted: themeModeCombo.highlightedIndex === index
                                contentItem: Text {
                                    text: modelData.text
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    font.pixelSize: 12
                                    verticalAlignment: Text.AlignVCenter
                                    leftPadding: 8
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
                                    border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                                    border.width: 1
                                    radius: 0
                                }
                            }
                        }
                    }

                    // 9. Language Selection
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        Text {
                            text: qsTr("Language")
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                        }

                        ComboBox {
                            id: languageCombo
                            Layout.fillWidth: true
                            Layout.preferredHeight: 34
                            textRole: "text"
                            valueRole: "value"
                            model: [
                                { text: qsTr("Follow System"), value: "system" },
                                { text: "English", value: "en" },
                                { text: "简体中文", value: "zh-CN" }
                            ]

                            onActivated: {
                                var val = model[currentIndex].value;
                                if (translator) translator.setLanguage(val);
                            }

                            indicator: Text {
                                x: languageCombo.width - width - 10
                                y: languageCombo.topPadding + (languageCombo.availableHeight - height) / 2
                                text: "▼"
                                font.pixelSize: 8
                                color: (theme && theme.text3 && theme.text3.charAt(0) === '#') ? theme.text3 : "#A8BEB4"
                            }

                            background: Rectangle {
                                color: (theme && theme.surface2 && theme.surface2.charAt(0) === '#') ? theme.surface2 : "#0F1D18"
                                radius: 0
                                border.color: (parent.activeFocus || parent.visualFocus) ? root.focusColor :
                                              ((theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA")
                                border.width: 1
                            }

                            contentItem: Text {
                                leftPadding: 10
                                rightPadding: 24
                                text: languageCombo.displayText
                                font.pixelSize: 12
                                color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }

                            delegate: ItemDelegate {
                                width: languageCombo.width
                                height: 32
                                highlighted: languageCombo.highlightedIndex === index
                                contentItem: Text {
                                    text: modelData.text
                                    color: (theme && theme.text1 && theme.text1.charAt(0) === '#') ? theme.text1 : "#E6F0EA"
                                    font.pixelSize: 12
                                    verticalAlignment: Text.AlignVCenter
                                    leftPadding: 8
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
                                    border.color: (theme && theme.border && theme.border.charAt(0) === '#') ? theme.border : "#1AE6F0EA"
                                    border.width: 1
                                    radius: 0
                                }
                            }
                        }
                    }

                    Item { Layout.preferredHeight: 4 }
                }
            }
        }

        // Dialog Footer
        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: 52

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
                spacing: 12

                Button {
                    text: qsTr("+ Add Account")
                    Layout.preferredHeight: 32
                    Layout.minimumWidth: 96
                    flat: true
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: parent.hovered ? ((theme && theme.surface3) ? theme.surface3 : "#1A3129") :
                               Qt.alpha((theme && theme.accent) ? theme.accent : "#8BCBB1", 0.14)
                        radius: 0
                        border.color: parent.visualFocus ? root.focusColor : ((theme && theme.accent) ? theme.accent : "#8BCBB1")
                        border.width: 1
                    }
                    contentItem: Text {
                        text: parent.text
                        color: (theme && theme.accentText) ? theme.accentText : ((theme && theme.text1) ? theme.text1 : "#E6F0EA")
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.addAccountRequested()
                }

                Item { Layout.fillWidth: true }

                Button {
                    text: qsTr("Cancel")
                    Layout.preferredHeight: 32
                    Layout.preferredWidth: 84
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
                        font.pixelSize: 12
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.close()
                }

                Button {
                    text: qsTr("Save & Apply")
                    Layout.preferredHeight: 32
                    Layout.minimumWidth: 100
                    focusPolicy: Qt.StrongFocus
                    background: Rectangle {
                        color: (theme && theme.accent && theme.accent.charAt(0) === '#') ? theme.accent : "#8BCBB1"
                        radius: 0
                        border.width: parent.visualFocus ? 1 : 0
                        border.color: root.focusColor
                        opacity: parent.pressed ? 0.85 : (parent.hovered ? 0.95 : 1.0)
                    }
                    contentItem: Text {
                        text: parent.text
                        color: (theme && theme.accentForeground && theme.accentForeground.length > 0) ? theme.accentForeground : "#0A1410"
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.saveAndApply()
                }
            }
        }
    }
}
