/* Antigravity Hub v5.0.0 Client-Side Dashboard Controller (WKWebView-compatible) */
(function () {
    'use strict';

    const PAGE_SIZE = 20;
    const VALID_THEMES = ['auto', 'dark', 'light'];
    const VALID_LANGS = ['zh-CN', 'en'];
    const VALID_LANG_PREFS = ['system', 'zh-CN', 'en'];
    const ROTATION_MODES = ['gemini', 'ultra_only', 'pro_only', 'opus_55', 'free_only', 'off'];

    const I18N = {
        'zh-CN': {
            add: '+ 添加',
            refresh: '刷新',
            mask: '打码',
            unmask: '明文',
            settings: '设置',
            searchPlaceholder: '搜索账号...',
            statusAll: '状态: 全部',
            statusUsable: '状态: 可用',
            statusPlentiful: '状态: 充足',
            statusWarning: '状态: 告急',
            statusExhausted: '状态: 枯竭',
            statusBlocked: '状态: 受限',
            tierAll: '类别: 全部',
            tierUltra: '类别: 20x ULTRA',
            tierPro: '类别: PRO',
            tierFree: '类别: FREE',
            rotGemini: '全局轮转',
            rotUltra: '仅 Ultra',
            rotPro: 'PRO 轮转',
            rotOpus: 'Claude',
            rotFree: 'FREE',
            rotOff: '关闭轮转',
            thTier: '类别',
            thEmail: '账号',
            thActions: '操作',
            emptyTitle: '未找到匹配的账号',
            emptyReset: '重置筛选条件',
            onboardingTitle: '账号池暂无账号',
            onboardingSub: '一键吸纳当前 IDE 活跃账号，或通过 Google 授权 / JSON 导入。',
            onboardingSyncBtn: '吸纳当前活跃账号',
            onboardingAddBtn: '添加 / 导入账号',
            offlineMsg: '后台服务连接中断，正在重试...',
            batchSelectedPrefix: '已选',
            batchSelectedSuffix: '项',
            batchRefresh: '刷新选中',
            batchExport: '导出',
            batchDelete: '删除选中',
            batchCancel: '取消',
            inUse: '在用',
            switchBtn: '切换',
            reauthBtn: '重授',
            scopeMissingWarn: '缺少 aicode 授权，请点击「重授」补齐',
            unblockBtn: '解封',
            unlockBtn: '解锁',
            noClaude: '无 Claude',
            full: '满额',
            depleted: 'Capped',
            soon: '0s',
            copied: '已复制账号: ',
            copiedMasked: '已复制脱敏保护账号',
            copyFailed: '复制失败，请手动复制',
            refreshingAll: '正在并发刷新全池配额...',
            refreshDone: '全池配额同步成功',
            refreshRow: '正在刷新单账号配额...',
            refreshRowDone: '单账号配额已更新',
            switching: '正在切换账号并重启接力...',
            switchDone: '切换成功，正在重启接力',
            unlocking: '正在解除人工锁定...',
            unlockDone: '已恢复自动轮转',
            unblocking: '正在拉起解封页面...',
            unblockDone: '已拉起解封页面，请在窗口完成验证',
            reordered: '账号顺序已保存',
            reorderSortWarn: '当前处于排序模式，请先恢复默认排序后再调序',
            confirmTitle: '操作确认',
            confirmCancel: '取消',
            confirmOk: '确定',
            deleteActiveOnly: '所选账号为当前【在用】账号，受安全保护不可删除。请先切换至其他账号。',
            deleteConfirmPrefix: '确定要删除选中的 ',
            deleteConfirmSuffix: ' 个账号吗？数据将自动归档，删除后列表不再展示。',
            deleteActiveNote: '注意：当前在用账号将受保护自动保留。',
            deleting: '正在安全删除并归档...',
            deleteDone: '已安全删除并归档 ',
            settingsSaved: '设置已保存并即时生效',
            settingsFailed: '设置保存失败: ',
            noToken: '此账号缺少授权 Token，无法切换',
            ctxSwitch: '立即切换',
            ctxPin: '置顶账号',
            ctxRefresh: '单独刷新配额',
            ctxCopy: '复制邮箱',
            ctxUnblock: '打开解封页',
            ctxRecheckUnblock: '立即复检解封 (秒测)',
            ctxCopyUnblockUrl: '复制解封链接',
            unblockWatching: '已打开独立浏览器，自动监听 10 分钟',
            unblockAlreadyOk: '云端已恢复健康，已自动解锁！',
            unblockChecking: '正在绕过冷却实时探测...',
            unblockStillBlocked: 'Google 仍要求验证（请完成 auth_success_gemini 跳转）',
            unblockUrlCopied: '已复制最新解封链接',
            unblockUrlMissing: '暂无可用解封链接',
            unblockRecoveredToast: '验证通过，已自动解封复权！',
            unblockTimeoutToast: '10 分钟自动监听已结束，可右键立即复检',
            unblockWatchingBtn: '验证中',
            ctxToggleTier: '切换类别 (PRO/FREE)',
            ctxExport: '导出 Token',
            ctxDelete: '删除账号',
            maskOnToast: '已开启账号打码保护',
            maskOffToast: '已切换为明文显示',
            themeAuto: '主题: 跟随系统',
            themeDark: '主题: 暗色',
            themeLight: '主题: 亮色',
            syncJustNow: '刚刚同步',
            syncMinsAgo: ' 分钟前',
            syncHoursAgo: ' 小时前',
            syncDaysAgo: ' 天前',
            syncNever: '尚未实测',
            pendingVerify: '待核验',
            globalResetMsg: '检测到全局重置，已同步最新额度',
            refreshJoined: '全池刷新正在进行中...',
            refreshTimeout: '刷新超时，请稍后重试',
            tosAckRequired: '请先勾选顶部的服务条款与封号风险确认框后再保存启用',
            tosRotConfirmTitle: '服务条款与封号风险警告',
            tosRotConfirmBody: '开启自动轮转切号可能违反《Google Antigravity 附加服务条款》（规避配额限制或非官方运行时凭证切换），存在导致 Antigravity 访问受限或封禁的风险。\n\n公开版默认全部关闭，仅建议手动切换。继续开启即表示您充分知悉上述风险，并自行承担全部责任与后果。',
            tosEnableRiskOk: '我已知晓风险并启用',
            tosKeepOffCancel: '取消（保持关闭）',
            rotUpdateFailed: '轮换模式更新失败: ',
            rotOffUndoToast: '自动轮换已关闭，不再自动切号',
            rotUndoBtn: '撤销关闭',
            rotOffBannerTitle: '自动轮换已关闭',
            rotOffBannerSub: '当前仅手动切号，配额耗尽后不会自动切换',
            rotOffResumeBtn: '一键恢复',
            rotOffDismissTitle: '关闭提醒',
            settingsLoadingWait: '正在加载当前配置，请稍候...'
        },
        'en': {
            add: '+ Add',
            refresh: 'Refresh',
            mask: 'Mask',
            unmask: 'Show',
            settings: 'Settings',
            searchPlaceholder: 'Search accounts...',
            statusAll: 'Status: All',
            statusUsable: 'Status: Usable',
            statusPlentiful: 'Status: Plentiful',
            statusWarning: 'Status: Warning',
            statusExhausted: 'Status: Capped',
            statusBlocked: 'Status: Blocked',
            tierAll: 'Tier: All',
            tierUltra: 'Tier: 20x ULTRA',
            tierPro: 'Tier: PRO',
            tierFree: 'Tier: FREE',
            rotGemini: 'All',
            rotUltra: 'Ultra',
            rotPro: 'PRO',
            rotOpus: 'Claude',
            rotFree: 'FREE',
            rotOff: 'Off',
            thTier: 'Tier',
            thEmail: 'Account',
            thActions: 'Action',
            emptyTitle: 'No matching accounts found',
            emptyReset: 'Reset Filters',
            onboardingTitle: 'No accounts in pool yet',
            onboardingSub: 'Sync your active IDE account in one click, or import via Google OAuth / JSON.',
            onboardingSyncBtn: 'Sync Active Account',
            onboardingAddBtn: 'Add / Import Account',
            offlineMsg: 'Backend connection lost, retrying...',
            batchSelectedPrefix: 'Selected',
            batchSelectedSuffix: '',
            batchRefresh: 'Refresh',
            batchExport: 'Export',
            batchDelete: 'Delete',
            batchCancel: 'Cancel',
            inUse: 'In Use',
            switchBtn: 'Switch',
            reauthBtn: 'Re-auth',
            scopeMissingWarn: 'Missing aicode scope; click Re-auth',
            unblockBtn: 'Unblock',
            unlockBtn: 'Unlock',
            noClaude: 'No Claude',
            full: 'Full',
            depleted: 'Capped',
            soon: '0s',
            copied: 'Copied: ',
            copiedMasked: 'Copied masked account',
            copyFailed: 'Copy failed',
            refreshingAll: 'Refreshing all pool quotas...',
            refreshDone: 'Pool quotas synced',
            refreshRow: 'Refreshing account quota...',
            refreshRowDone: 'Account quota updated',
            switching: 'Switching account and restarting...',
            switchDone: 'Switched successfully',
            unlocking: 'Clearing manual lock...',
            unlockDone: 'Auto rotation resumed',
            unblocking: 'Launching unblock flow...',
            unblockDone: 'Unblock window launched',
            reordered: 'Account order saved',
            reorderSortWarn: 'Reset column sort to default before reordering',
            confirmTitle: 'Confirm Action',
            confirmCancel: 'Cancel',
            confirmOk: 'Confirm',
            deleteActiveOnly: 'Cannot delete the currently active account. Switch to another account first.',
            deleteConfirmPrefix: 'Delete ',
            deleteConfirmSuffix: ' selected account(s)? Data will be archived safely.',
            deleteActiveNote: 'Note: The active account is protected and will be kept.',
            deleting: 'Archiving and deleting...',
            deleteDone: 'Deleted and archived ',
            settingsSaved: 'Settings saved',
            settingsFailed: 'Failed to save settings: ',
            noToken: 'Missing refresh token, cannot switch',
            ctxSwitch: 'Switch Now',
            ctxPin: 'Pin to Top',
            ctxRefresh: 'Refresh Quota',
            ctxCopy: 'Copy Email',
            ctxUnblock: 'Open Unblock Page',
            ctxRecheckUnblock: 'Recheck Unblock (~1s)',
            ctxCopyUnblockUrl: 'Copy Unblock Link',
            unblockWatching: 'Unblock window launched (watching 10 min)',
            unblockAlreadyOk: 'Already healthy and unlocked!',
            unblockChecking: 'Probing Google live...',
            unblockStillBlocked: 'Google still requires verification (complete auth_success_gemini)',
            unblockUrlCopied: 'Fresh unblock link copied',
            unblockUrlMissing: 'No unblock URL available',
            unblockRecoveredToast: 'verified and unlocked!',
            unblockTimeoutToast: '10 min auto-watch ended; right-click to recheck',
            unblockWatchingBtn: 'Verify',
            ctxToggleTier: 'Toggle Tier (PRO/FREE)',
            ctxExport: 'Export Token',
            ctxDelete: 'Delete Account',
            maskOnToast: 'Privacy mask enabled',
            maskOffToast: 'Privacy mask disabled',
            themeAuto: 'Theme: Auto',
            themeDark: 'Theme: Dark',
            themeLight: 'Theme: Light',
            syncJustNow: 'Synced just now',
            syncMinsAgo: 'm ago',
            syncHoursAgo: 'h ago',
            syncDaysAgo: 'd ago',
            syncNever: 'Not synced',
            pendingVerify: 'Pending',
            globalResetMsg: 'Global reset detected, quotas synced',
            refreshJoined: 'Pool refresh already in progress...',
            refreshTimeout: 'Refresh timed out, please retry',
            tosAckRequired: 'Please check the Terms of Service risk acknowledgment box above before saving',
            tosRotConfirmTitle: 'Terms of Service & Account Risk Warning',
            tosRotConfirmBody: 'Enabling auto-rotation may violate the Google Antigravity Additional Terms of Service (quota circumvention / automated credential switching) and can lead to Antigravity access restriction or suspension.\n\nAll automation features are disabled by default (manual switching only). Continuing means you accept full responsibility and all associated risks.',
            tosEnableRiskOk: 'Enable at My Own Risk',
            tosKeepOffCancel: 'Cancel (Keep Off)',
            rotUpdateFailed: 'Rotation update failed: ',
            rotOffUndoToast: 'Auto-rotation turned OFF',
            rotUndoBtn: 'Undo',
            rotOffBannerTitle: 'Auto-rotation is OFF',
            rotOffBannerSub: 'Manual switching only; depleted accounts will not auto-rotate',
            rotOffResumeBtn: 'Resume',
            rotOffDismissTitle: 'Dismiss',
            settingsLoadingWait: 'Loading current settings, please wait...'
        }
    };

    const state = {
        theme: 'auto',
        lang: 'zh-CN',
        langPref: 'system',
        ssrLang: 'en',
        isMasked: false,
        tosRiskAcknowledged: false,
        tosBannerExpanded: false,
        refreshSec: 5,
        hideExhausted: false,
        defaultSort: 'gemini_5h_desc',
        currentSortMode: 'default',
        pageSize: PAGE_SIZE,
        currentPage: 1,
        selectedEmails: new Set(),
        focusedEmail: '',
        isReordering: false,
        dragSrcRow: null,
        dragAllow: false,
        refreshTimerId: null,
        countdownTimerId: null,
        oauthPollTimerId: null,
        unblockPollTimerId: null,
        watchedUnblockEmails: new Set(),
        currentOAuthUrl: '',
        currentOAuthState: '',
        pendingConfirmCb: null,
        toastTimerId: null,
        ctxTargetEmail: '',
        isOffline: false,
        isRefreshing: false,
        refreshPollTimerId: null,
        refreshWatchdogId: null,
        lastRefreshVersion: 0,
        refreshingEmails: new Set(),
        lastEffectiveRowCount: -1,
        rotationInFlight: false,
        unlockInFlight: false,
        lastNonOffRotationMode: '',
        rotationAudit: { updated_by: '', updated_at: 0 },
        rotationOffSessionDismissed: false,
        rotationOffDismissedAt: String(lsGet('hub_rot_off_dismissed_at', '') || ''),
        settingsLoading: false,
        settingsSaving: false,
        settingsLoadSeq: 0,
        settingsLoadedRotMode: null,
        settingsRotModeDirty: false
    };

    function lsGet(key, fallback) {
        try {
            const v = window.localStorage.getItem(key);
            return v === null ? fallback : v;
        } catch (e) {
            return fallback;
        }
    }

    function lsSet(key, val) {
        try {
            window.localStorage.setItem(key, String(val));
        } catch (e) { console.debug('[storage] lsSet:', e); }
    }

    function t(key) {
        const dict = I18N[state.lang] || I18N['zh-CN'];
        return dict[key] !== undefined ? dict[key] : (I18N['zh-CN'][key] || key);
    }

    function getTbody() {
        return document.getElementById('account-table-body') || document.getElementById('account-tbody');
    }

    function getTableWrap() {
        return document.querySelector('.table-wrap');
    }

    function getSearchInput() {
        return document.getElementById('search-input') || document.getElementById('account-search');
    }

    function getRows() {
        const tbody = getTbody();
        if (!tbody) return [];
        return Array.from(tbody.querySelectorAll('tr.acc-row, tr.account-row'));
    }

    function getVisibleRows() {
        return getRows().filter(r => !r.hidden && r.style.display !== 'none');
    }

    function pad2(n) {
        return String(n).padStart(2, '0');
    }

    /* ------------------------------------------------------------
     * 1. URL Query Overrides, Theme Bridge & Bilingual i18n
     * ------------------------------------------------------------ */
    function normalizeThemePref(rawVal) {
        const v = String(rawVal || 'auto').trim().toLowerCase();
        if (v === 'dark' || v === 'light') return v;
        return 'auto';
    }

    function normalizeLangPref(rawVal) {
        const s = String(rawVal || 'system').trim();
        if (VALID_LANG_PREFS.includes(s)) return s;
        const low = s.toLowerCase();
        if (low.startsWith('zh')) return 'zh-CN';
        if (low.startsWith('en')) return 'en';
        return 'system';
    }

    function detectSystemLang() {
        try {
            const navLang = (navigator.language || (navigator.languages && navigator.languages[0]) || '').toLowerCase();
            if (navLang.startsWith('zh')) return 'zh-CN';
            if (navLang.startsWith('en')) return 'en';
        } catch (e) { console.debug('[settings] local sync:', e); }
        return state.ssrLang || 'en';
    }

    function resolveEffectiveLang(pref) {
        const norm = normalizeLangPref(pref);
        if (norm === 'zh-CN' || norm === 'en') return norm;
        const docPref = (document.documentElement.getAttribute('data-lang-pref') || '').trim();
        if (docPref === 'system' && VALID_LANGS.includes(state.ssrLang)) {
            return state.ssrLang;
        }
        return detectSystemLang();
    }

    function persistPreferencePatch(patch) {
        if (!patch || typeof patch !== 'object') return;
        try {
            apiRequest('/api/settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(patch)
            }, 15000).catch(err => { console.debug('[settings] patch failed:', err); });
        } catch (e) { console.debug('[settings] patch error:', e); }
    }

    function normalizePageSize(rawVal) {
        const n = parseInt(String(rawVal || PAGE_SIZE), 10);
        return (n === 10 || n === 15 || n === 20) ? n : PAGE_SIZE;
    }

    function getPageSize() {
        return normalizePageSize(state.pageSize);
    }

    function initFromQueryAndStorage() {
        const params = new URLSearchParams(window.location.search || '');
        const qTheme = params.get('theme');
        const qMasked = params.get('masked');
        const qLang = params.get('lang');
        const qRefresh = params.get('refresh');
        const qPageSize = params.get('page_size');

        const docThemeAttr = document.documentElement.getAttribute('data-theme-pref');
        const savedTheme = lsGet('hub_theme', 'auto');
        if (qTheme !== null) {
            state.theme = normalizeThemePref(qTheme);
        } else if (docThemeAttr !== null && docThemeAttr !== '') {
            state.theme = normalizeThemePref(docThemeAttr);
        } else {
            state.theme = normalizeThemePref(savedTheme);
        }

        const docMaskAttr = document.documentElement.getAttribute('data-account-mask');
        if (qMasked === '1' || qMasked === 'true') {
            state.isMasked = true;
        } else if (qMasked === '0' || qMasked === 'false') {
            state.isMasked = false;
        } else if (docMaskAttr === '1' || docMaskAttr === '0') {
            state.isMasked = (docMaskAttr === '1');
        } else {
            state.isMasked = lsGet('hub_account_mask', '0') === '1';
        }

        const docLangRaw = (document.documentElement.getAttribute('lang') || '').trim();
        state.ssrLang = docLangRaw.toLowerCase().startsWith('zh') ? 'zh-CN' : 'en';
        const docLangPrefRaw = document.documentElement.getAttribute('data-lang-pref');
        const savedLangPref = lsGet('hub_lang_pref', '') || lsGet('hub_lang', '');
        if (qLang !== null && qLang.trim() !== '') {
            state.langPref = normalizeLangPref(qLang);
        } else if (docLangPrefRaw !== null && docLangPrefRaw.trim() !== '') {
            // Authoritative server truth from hub_settings.json always wins over stale localStorage
            state.langPref = normalizeLangPref(docLangPrefRaw);
        } else if (savedLangPref) {
            state.langPref = normalizeLangPref(savedLangPref);
        } else {
            state.langPref = state.ssrLang;
        }
        state.lang = resolveEffectiveLang(state.langPref);

        const savedRefresh = lsGet('hub_refresh_sec', '5');
        const parsedRefresh = parseInt(qRefresh !== null ? qRefresh : savedRefresh, 10);
        state.refreshSec = Number.isFinite(parsedRefresh) && parsedRefresh >= 0 ? parsedRefresh : 5;

        state.hideExhausted = lsGet('hub_hide_exhausted', '0') === '1';
        state.defaultSort = lsGet('hub_default_sort', 'default');
        if (state.defaultSort && state.defaultSort !== 'default') {
            state.currentSortMode = state.defaultSort;
        }
        const docPageSize = document.documentElement.getAttribute('data-page-size');
        if (qPageSize !== null && qPageSize.trim() !== '') {
            state.pageSize = normalizePageSize(qPageSize);
        } else if (docPageSize !== null && docPageSize.trim() !== '') {
            state.pageSize = normalizePageSize(docPageSize);
        } else {
            state.pageSize = normalizePageSize(lsGet('hub_page_size', String(PAGE_SIZE)));
        }
        document.documentElement.setAttribute('data-page-size', String(state.pageSize));
    }

    function resolveEffectiveTheme(pref) {
        if (pref === 'dark' || pref === 'light') return pref;
        if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
            return 'dark';
        }
        return 'light';
    }

    function applyTheme(pref) {
        const normalized = normalizeThemePref(pref);
        state.theme = VALID_THEMES.includes(normalized) ? normalized : 'auto';
        lsSet('hub_theme', state.theme);
        const effective = resolveEffectiveTheme(state.theme);
        document.documentElement.setAttribute('data-theme', effective);
        document.documentElement.setAttribute('data-theme-pref', state.theme);

        const btn = document.getElementById('btn-theme-toggle');
        if (btn) {
            const titleKey = state.theme === 'dark' ? 'themeDark' : (state.theme === 'light' ? 'themeLight' : 'themeAuto');
            btn.title = t(titleKey);
            btn.setAttribute('data-theme-pref', state.theme);
        }

        const cfgTheme = document.getElementById('cfg-theme');
        if (cfgTheme) cfgTheme.value = state.theme;

        try {
            if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.hubTheme) {
                window.webkit.messageHandlers.hubTheme.postMessage(effective === 'dark' ? 'dark' : 'light');
            }
        } catch (e) { console.debug('[theme] native bridge:', e); }
    }

    function cycleTheme() {
        const sysEffective = resolveEffectiveTheme('auto');
        const curEffective = resolveEffectiveTheme(state.theme);
        const isAuto = (state.theme !== 'dark' && state.theme !== 'light');
        let next;
        if (isAuto) {
            next = (curEffective === 'dark') ? 'light' : 'dark';
        } else if (curEffective === 'dark') {
            next = (sysEffective === 'light') ? 'auto' : 'light';
        } else {
            next = (sysEffective === 'dark') ? 'auto' : 'dark';
        }
        applyTheme(next);
        persistPreferencePatch({ theme_mode: next === 'auto' ? 'system' : next });
    }

    function localizeDynamicDom() {
        const isEn = (state.lang === 'en');
        const setText = (sel, txt) => {
            const el = typeof sel === 'string' ? document.querySelector(sel) : sel;
            if (el) el.textContent = txt;
        };
        const setOpts = (selId, map) => {
            const sel = document.getElementById(selId);
            if (!sel) return;
            Array.from(sel.options).forEach(opt => {
                if (map[opt.value] !== undefined) opt.textContent = map[opt.value];
            });
        };

        const rotSel = document.getElementById('btn-rotation-toggle');
        if (rotSel) {
            const map = { gemini: 'rotGemini', ultra_only: 'rotUltra', pro_only: 'rotPro', opus_55: 'rotOpus', free_only: 'rotFree', off: 'rotOff' };
            Array.from(rotSel.options).forEach(opt => {
                if (map[opt.value]) opt.textContent = t(map[opt.value]);
            });
            rotSel.title = isEn ? 'Select auto-rotation mode' : '选择自动轮转模式';
        }

        const setThLabel = (sel, text) => {
            const th = document.querySelector(sel);
            if (!th) return;
            const ind = th.querySelector('.sort-ind');
            if (ind) {
                th.textContent = text + ' ';
                th.appendChild(ind);
            } else {
                th.textContent = text;
            }
        };
        setThLabel('th.th-tier', t('thTier'));
        setThLabel('th.th-email', t('thEmail'));
        setThLabel('th.th-actions', t('thActions'));

        getRows().forEach(row => {
            const inUse = row.querySelector('.btn-in-use');
            if (inUse) inUse.textContent = t('inUse');
            const sw = row.querySelector('.btn-switch');
            if (sw) {
                sw.textContent = sw.classList.contains('is-disabled') ? (isEn ? 'No Token' : '无Token') : t('switchBtn');
            }
            const ra = row.querySelector('.btn-reauth');
            if (ra) ra.textContent = t('reauthBtn');
            const ul = row.querySelector('.btn-region-unlock');
            if (ul) ul.textContent = t('unlockBtn');
            const ub = row.querySelector('.btn-unblock');
            if (ub) ub.textContent = ub.getAttribute('data-watching') === '1' ? t('unblockWatchingBtn') : t('unblockBtn');
            const nc = row.querySelector('.q-disabled');
            if (nc) nc.textContent = t('noClaude');
        });

        // Batch action bar
        const batchBar = document.getElementById('batch-action-bar');
        if (batchBar) {
            const cntSpan = batchBar.querySelector('span');
            const cntEl = document.getElementById('batch-selected-count');
            const cntVal = cntEl ? cntEl.textContent : '0';
            if (cntSpan) {
                cntSpan.innerHTML = isEn
                    ? ('Selected <b id="batch-selected-count">' + cntVal + '</b>')
                    : ('已选 <b id="batch-selected-count">' + cntVal + '</b> 项');
            }
            const bBtns = batchBar.querySelectorAll('.batch-actions .btn-batch');
            if (bBtns[0]) bBtns[0].textContent = t('batchRefresh');
            if (bBtns[1]) bBtns[1].textContent = t('batchExport');
            if (bBtns[2]) bBtns[2].textContent = t('batchDelete');
            if (bBtns[3]) bBtns[3].textContent = t('batchCancel');
        }

        // Pagination tag
        const curPageSize = getPageSize();
        const pageTag = document.querySelector('#pagination-bar .page-size-tag');
        if (pageTag) pageTag.textContent = isEn ? (curPageSize + ' / page') : (curPageSize + ' / 页');

        // Settings modal title, sections, labels, selects & buttons
        setText('#settings-modal-title', isEn ? 'Preferences' : '控制台设置');
        document.querySelectorAll('.cfg-section-title[data-cfg-sec]').forEach(el => {
            const k = el.getAttribute('data-cfg-sec');
            const secLabels = isEn
                ? { rotation: 'ROTATION & QUOTA', behavior: 'AUTOMATION & DISPLAY', appearance: 'APPEARANCE', updates: 'UPDATES' }
                : { rotation: '轮换与配额', behavior: '运行偏好', appearance: '外观与语言', updates: '软件更新' };
            if (secLabels[k]) el.textContent = secLabels[k];
        });
        const labelMap = isEn ? {
            'cfg-rot-mode': 'Rotation Mode',
            'cfg-rot-strategy': 'Auto-Rotation Strategy',
            'cfg-gemini-threshold': 'Gemini Threshold (%)',
            'cfg-claude-threshold': 'Claude Threshold (%)',
            'cfg-auto-refresh-sec': 'Auto Refresh Policy',
            'cfg-hourly-warmup': 'Auto Random Prewarm',
            'cfg-warmup-model': 'Warmup Target',
            'cfg-warmup-stagger': 'Stagger Window (s)',
            'cfg-background-usage': 'Background Quota Polling',
            'cfg-default-sort': 'Default Sort',
            'cfg-mask-default': 'Mask Account Identifiers',
            'cfg-hide-exhausted': 'Hide Exhausted Accounts',
            'cfg-fleet-show-badges': 'Show LAN Device Badges',
            'cfg-fleet-anti-collision': 'LAN Anti-Collision',
            'cfg-theme': 'Theme',
            'cfg-language': 'Language',
            'cfg-page-size': 'Accounts / Page',
            'cfg-update-notify': 'Notify when a new version is available',
            'cfg-auto-update': 'Auto-update seamlessly when available'
        } : {
            'cfg-rot-mode': '自动轮换模式',
            'cfg-rot-strategy': '选号策略',
            'cfg-gemini-threshold': 'Gemini 切换阈值 (%)',
            'cfg-claude-threshold': 'Claude 切换阈值 (%)',
            'cfg-auto-refresh-sec': '自动保鲜刷新',
            'cfg-hourly-warmup': '自动随机预热',
            'cfg-warmup-model': '预热目标',
            'cfg-warmup-stagger': '错峰窗口 (秒)',
            'cfg-background-usage': '后台自动查额度',
            'cfg-default-sort': '默认排序',
            'cfg-mask-default': '默认打码脱敏',
            'cfg-hide-exhausted': '隐藏枯竭账号',
            'cfg-fleet-show-badges': '显示局域网编号',
            'cfg-fleet-anti-collision': '局域网防止撞号',
            'cfg-theme': '外观主题',
            'cfg-language': '界面语言',
            'cfg-page-size': '每页显示数量',
            'cfg-update-notify': '新版本默认升级提示',
            'cfg-auto-update': '发现新版本自动无缝升级'
        };
        setText('#btn-check-update', isEn ? 'Check Now' : '检查更新');
        setText('#btn-apply-update', isEn ? 'Update Now' : '立即更新');
        setText('#btn-banner-update-now', isEn ? 'Update Now' : '立即更新');
        setText('#btn-banner-release-notes', isEn ? 'Notes' : '详情');
        setText('#btn-banner-update-dismiss', isEn ? 'Dismiss' : '忽略');
        Object.keys(labelMap).forEach(forId => {
            const lbl = document.querySelector('#settings-modal label[for="' + forId + '"]');
            if (lbl) lbl.textContent = labelMap[forId];
        });

        setOpts('cfg-rot-mode', isEn
            ? { gemini: 'All · Gemini', ultra_only: 'Ultra Only', pro_only: 'PRO Only', opus_55: 'Claude Only', free_only: 'FREE Only', off: 'Rotation Off' }
            : { gemini: '全局轮转', ultra_only: '仅 Ultra', pro_only: 'PRO 轮转', opus_55: 'Claude 轮转', free_only: 'FREE 轮转', off: '关闭轮转' });
        setOpts('cfg-rot-strategy', isEn
            ? { 'highest-quota': 'Highest Quota First', 'round-robin': 'Round-Robin', 'least-used': 'Least-Used', sticky: 'Sticky Current', 'drain-first': 'Drain-First (Lowest W + Full 5H)', '5h-soonest': '5H Soonest Reset (W Rescue + 5H>5%)' }
            : { 'highest-quota': '最高可用配额优先', 'round-robin': '顺序轮询', 'least-used': '最少使用优先', sticky: '粘性保持当前', 'drain-first': '用尽优先 (周最低+5H满)', '5h-soonest': '5H 临期优先 (周兜底+5H>5%)' });
        setOpts('cfg-auto-refresh-sec', isEn
            ? { '0': 'Manual only (Recommended)', '1800': 'Every 30 min', '3600': 'Every 1 hour', '7200': 'Every 2 hours', '14400': 'Every 4 hours' }
            : { '0': '仅手动刷新 (推荐)', '1800': '每 30 分钟', '3600': '每 1 小时', '7200': '每 2 小时', '14400': '每 4 小时' });
        setOpts('cfg-warmup-model', isEn
            ? { dual: 'Gemini + Claude', gemini_only: 'Gemini Only' }
            : { dual: 'Gemini + Claude', gemini_only: '仅 Gemini' });
        setOpts('cfg-warmup-stagger', isEn
            ? { '60': '60s', '120': '120s', '180': '180s' }
            : { '60': '60 秒', '120': '120 秒', '180': '180 秒' });
        setOpts('cfg-default-sort', isEn
            ? { default: 'Default Import Order', gemini_5h_desc: 'Gemini 5H Descending', gemini_w_desc: 'Gemini W Descending', claude_5h_desc: 'Claude 5H Descending' }
            : { default: '默认导入顺序', gemini_5h_desc: 'Gemini 5H 降序', gemini_w_desc: 'Gemini W 降序', claude_5h_desc: 'Claude 5H 降序' });
        setOpts('cfg-theme', isEn
            ? { auto: 'Follow System', dark: 'Dark', light: 'Light' }
            : { auto: '跟随系统', dark: '暗色', light: '亮色' });
        setOpts('cfg-language', isEn
            ? { system: 'Follow System', en: 'English', 'zh-CN': '简体中文' }
            : { system: '跟随系统', en: 'English', 'zh-CN': '简体中文' });
        setOpts('cfg-page-size', isEn
            ? { '10': '10', '15': '15', '20': '20 (Default)' }
            : { '10': '10', '15': '15', '20': '20 (默认)' });

        const fleetSlotBtn = document.getElementById('cfg-fleet-slot-btn');
        if (fleetSlotBtn) {
            const slotVal = String(fleetSlotBtn.getAttribute('data-slot') || 'auto').toLowerCase();
            fleetSlotBtn.textContent = (slotVal === 'auto') ? (isEn ? 'Auto' : '自动') : ('#' + slotVal);
            fleetSlotBtn.title = isEn ? 'Device Slot (Auto / #1 / #2 / #3 / #4)' : '点击切换本机编号 (Auto / #1 / #2 / #3 / #4)';
        }

        setText('#btn-export-accounts', isEn ? 'Export Backup' : '导出备份');
        setText('#btn-settings-cancel', isEn ? 'Cancel' : '取消');
        setText('#btn-settings-save', isEn ? 'Save & Apply' : '保存应用');

        setText('#cfg-tos-safe-text', isEn
            ? 'Safe Manual Mode (default): Auto-rotation, 1-token prewarm, scheduled cloud refresh, and background polling are all OFF. Manual switching only.'
            : '安全手动模式（默认）：自动轮转、1-token 预热、定时云端刷新与后台查额均已关闭，仅支持手动切号。');
        setText('#cfg-tos-title', isEn ? 'TERMS OF SERVICE & ACCOUNT RISK WARNING' : '服务条款与封号风险警告');
        setText('#cfg-tos-body', isEn
            ? 'Enabling auto-rotation, external 1-token prewarm, scheduled cloud refresh, or background cloud OAuth polling may violate the Google Antigravity Additional Terms of Service (quota circumvention or OAuth credential use outside the official runtime) and can lead to Antigravity access restriction or suspension. All such features are disabled by default; enabling them means you fully understand these risks and accept sole responsibility.'
            : '开启自动轮转切号、外部 1-token 预热、定时云端刷新或后台云端 OAuth 轮询，可能违反《Google Antigravity 附加服务条款》（规避配额限制或在官方运行时外使用 OAuth 凭证），存在导致 Antigravity 访问受限或封禁的风险。上述功能默认全部关闭，手动开启即代表您充分知悉上述风险并自行承担全部责任与后果。');
        setText('#cfg-tos-ack-label', isEn
            ? 'I understand these features may violate Google Antigravity ToS and assume full responsibility.'
            : '我已知悉上述功能可能违反 Google 服务条款，自愿启用并自行承担全部风险与责任。');
        setText('#cfg-tos-compact-text', isEn ? 'Risk Accepted' : '已确认风险');
        const compactPill = document.getElementById('cfg-tos-compact-row');
        if (compactPill) {
            compactPill.title = isEn
                ? 'Opt-in automation active (ToS risk acknowledged; at your own risk)'
                : '已开启可选自动化（已确认服务条款风险，责任自负）';
        }
        setText('#btn-tos-expand', isEn ? 'Details' : '详情');
        setText('#btn-tos-collapse', isEn ? 'Hide' : '收起');

        // Import modal
        setText('#import-modal-title', isEn ? 'Add / Import Account' : '账号导入与纳管');
        const impTabs = document.querySelectorAll('#import-modal .modal-tab');
        impTabs.forEach(tab => {
            const dt = tab.getAttribute('data-tab');
            if (dt === 'oauth') tab.textContent = isEn ? 'Google OAuth' : 'Google 授权';
            else if (dt === 'sync') tab.textContent = isEn ? 'IDE Keychain' : 'IDE 钥匙串';
            else if (dt === 'json') tab.textContent = isEn ? 'File & Backup' : '文件与备份';
        });
        setText('#btn-oauth-isolated', isEn ? 'Isolated Browser OAuth (Recommended)' : '独立容器授权 (防串号推荐)');
        setText('#btn-oauth-browser', isEn ? 'Default Browser OAuth' : '默认浏览器授权');
        setText('#btn-copy-oauth-url', isEn ? 'Copy Link' : '复制链接');
        setText('#btn-cancel-oauth', isEn ? 'Cancel' : '取消');
        setText('#import-oauth-divider', isEn ? 'Or paste callback' : '或手动粘贴回调');
        const manualCodeIn = document.getElementById('oauth-manual-code');
        if (manualCodeIn) manualCodeIn.placeholder = isEn ? 'Paste callback URL or code' : '粘贴回调 URL 或 Code';
        setText('#btn-submit-oauth-code', isEn ? 'Import Code' : '解析入库');
        setText('#import-probe-label', isEn ? 'Detected IDE Account' : '当前检测到的 IDE 账号');
        setText('#btn-sync-active', isEn ? 'Sync Active Account from IDE Keychain' : '立即从 IDE 钥匙串吸纳当前账号');
        setText('#btn-import-legacy-tools', isEn ? 'Migrate' : '一键迁移');
        setText('#import-drop-title', isEn ? 'Choose files or drag & drop here' : '点击选择文件，或拖拽文件到此处');
        setText('#import-drop-formats', isEn ? 'JSON · JSONL · CSV · TXT · Multi-file' : '支持 JSON · JSONL · CSV · TXT · 多文件批量');
        setText('#import-paste-label', isEn ? 'Or paste backup / token text' : '或直接粘贴备份 JSON / CSV / 文本');
        setText('#btn-clear-import', isEn ? 'Clear' : '清空');
        const jsonArea = document.getElementById('import-text-input');
        if (jsonArea) {
            jsonArea.placeholder = isEn
                ? 'Paste Hub backup JSON, Antigravity Tools export, JSONL, CSV, or email:refresh_token lines'
                : '支持粘贴 Hub 备份、Tools 导出、JSONL、CSV 或每行 email:refresh_token';
        }
        updateImportSubmitButtonLabel();

        // Help modal
        setText('#help-modal-title', isEn ? 'Keyboard Shortcuts' : '键盘快捷键');
        const helpGrid = document.getElementById('help-modal-grid');
        if (helpGrid) {
            helpGrid.innerHTML = isEn ? (
                '<div><kbd>J</kbd> / <kbd>↓</kbd> Next row</div>' +
                '<div><kbd>K</kbd> / <kbd>↑</kbd> Previous row</div>' +
                '<div><kbd>Enter</kbd> Switch selected account</div>' +
                '<div><kbd>/</kbd> / <kbd>Ctrl+F</kbd> Search accounts</div>' +
                '<div><kbd>R</kbd> / <kbd>Ctrl+R</kbd> Refresh quotas</div>' +
                '<div><kbd>M</kbd> Toggle privacy mask</div>' +
                '<div><kbd>S</kbd> / <kbd>Ctrl+,</kbd> Open settings</div>' +
                '<div><kbd>?</kbd> / <kbd>F1</kbd> Show shortcuts</div>' +
                '<div><kbd>Esc</kbd> Close modal or clear focus</div>'
            ) : (
                '<div><kbd>J</kbd> / <kbd>↓</kbd> 下一行</div>' +
                '<div><kbd>K</kbd> / <kbd>↑</kbd> 上一行</div>' +
                '<div><kbd>Enter</kbd> 切换选中账号</div>' +
                '<div><kbd>/</kbd> / <kbd>Ctrl+F</kbd> 搜索账号</div>' +
                '<div><kbd>R</kbd> / <kbd>Ctrl+R</kbd> 刷新配额</div>' +
                '<div><kbd>M</kbd> 切换隐私打码</div>' +
                '<div><kbd>S</kbd> / <kbd>Ctrl+,</kbd> 打开设置</div>' +
                '<div><kbd>?</kbd> / <kbd>F1</kbd> 显示帮助</div>' +
                '<div><kbd>Esc</kbd> 关闭弹窗或清空选择</div>'
            );
        }

        // Confirm modal
        setText('#confirm-modal-cancel', t('confirmCancel'));
        setText('#confirm-modal-ok', t('confirmOk'));

        const sc = document.getElementById('footer-shortcuts');
        if (sc) {
            sc.innerHTML = isEn
                ? '<kbd>J/K</kbd> Select <kbd>Enter</kbd> Switch <kbd>/</kbd> Search <kbd>?</kbd> Help'
                : '<kbd>J/K</kbd> 选择 <kbd>Enter</kbd> 切换 <kbd>/</kbd> 搜索 <kbd>?</kbd> 帮助';
        }
        const fSum = document.getElementById('footer-tier-summary');
        if (fSum && isEn && fSum.textContent.startsWith('共 ')) {
            fSum.textContent = fSum.textContent.replace(/^共\s+/, '');
        }
        const obRow = document.getElementById('onboarding-empty-row');
        if (obRow) {
            const obTitle = obRow.querySelector('.onboarding-empty-title');
            if (obTitle) obTitle.textContent = t('onboardingTitle');
            const obSub = obRow.querySelector('.onboarding-empty-sub');
            if (obSub) obSub.textContent = t('onboardingSub');
            const obSync = obRow.querySelector('#btn-empty-sync-active');
            if (obSync) obSync.textContent = t('onboardingSyncBtn');
            const obAdd = obRow.querySelector('#btn-empty-add-account');
            if (obAdd) obAdd.textContent = t('onboardingAddBtn');
        }
        const fltEmptyRow = document.getElementById('filter-empty-row');
        if (fltEmptyRow) {
            const fTitle = fltEmptyRow.querySelector('.empty-state-title');
            if (fTitle) fTitle.textContent = t('emptyTitle');
            const fReset = fltEmptyRow.querySelector('.filter-empty-reset-btn');
            if (fReset) fReset.textContent = t('emptyReset');
        }
    }

    function applyLanguage(lang, persist) {
        const pref = normalizeLangPref(lang);
        state.langPref = pref;
        state.lang = resolveEffectiveLang(pref);
        if (persist !== false) {
            lsSet('hub_lang_pref', state.langPref);
            lsSet('hub_lang', state.lang);
        }
        document.documentElement.setAttribute('lang', state.lang);
        document.documentElement.setAttribute('data-lang-pref', state.langPref);

        const addBtn = document.getElementById('btn-add-account');
        if (addBtn) {
            const sp = addBtn.querySelector('.btn-lbl');
            if (sp) sp.textContent = t('add');
            else if (addBtn.childNodes.length === 1 && addBtn.childNodes[0].nodeType === 3) addBtn.textContent = t('add');
            addBtn.title = state.lang === 'en' ? 'Add or import accounts' : '添加或导入账号';
        }
        const refBtn = document.getElementById('btn-refresh-all');
        if (refBtn && !state.isRefreshing) {
            refBtn.title = state.lang === 'en' ? 'Refresh all pool quotas (R)' : '手动刷新全池配额 (快捷键: R)';
            refBtn.setAttribute('aria-label', t('refresh'));
        }
        const themeBtn = document.getElementById('btn-theme-toggle');
        if (themeBtn) {
            const titleKey = state.theme === 'dark' ? 'themeDark' : (state.theme === 'light' ? 'themeLight' : 'themeAuto');
            themeBtn.title = t(titleKey);
        }
        const setBtn = document.getElementById('btn-settings');
        if (setBtn) {
            setBtn.title = state.lang === 'en' ? 'Console settings (S)' : '控制台设置 (快捷键: S)';
            setBtn.setAttribute('aria-label', t('settings'));
        }
        const searchIn = getSearchInput();
        if (searchIn) searchIn.placeholder = t('searchPlaceholder');

        const statusSel = document.getElementById('status-filter-select');
        if (statusSel) {
            const map = {
                all: 'statusAll',
                usable: 'statusUsable',
                plentiful: 'statusPlentiful',
                healthy: 'statusPlentiful',
                warning: 'statusWarning',
                exhausted: 'statusExhausted',
                blocked: 'statusBlocked'
            };
            Array.from(statusSel.options).forEach(opt => {
                if (map[opt.value]) opt.textContent = t(map[opt.value]);
            });
        }
        const tierSel = document.getElementById('tier-filter-select');
        if (tierSel) {
            const map = { all: 'tierAll', '': 'tierAll', '20x_ultra': 'tierUltra', PRO: 'tierPro', FREE: 'tierFree' };
            Array.from(tierSel.options).forEach(opt => {
                if (map[opt.value]) opt.textContent = t(map[opt.value]);
            });
        }

        const offlineBanner = document.getElementById('offline-banner');
        if (offlineBanner) {
            const sp = offlineBanner.querySelector('.offline-text');
            if (sp) sp.textContent = t('offlineMsg');
        }

        const cfgLang = document.getElementById('cfg-language') || document.getElementById('cfg-lang');
        if (cfgLang) cfgLang.value = state.langPref;

        localizeDynamicDom();
        syncRotationOffBanner();
        applyMask();
        tickCountdowns();
        filterTable();
        syncAllCustomSelects();
    }

    /* ============================================================
     * 2. Toast & Non-blocking Modals
     * ============================================================ */
    function showToast(msg, type, durationMs, opts) {
        const kind = type || 'info';
        const ttl = Number(durationMs) > 0 ? Number(durationMs) : (kind === 'error' ? 4200 : 2800);
        const cfg = (opts && typeof opts === 'object') ? opts : null;
        const hasAction = Boolean(cfg && cfg.actionText && typeof cfg.onAction === 'function');
        const container = document.getElementById('toast-container') || document.getElementById('toast');
        if (!container) return;

        if (container.id === 'toast-container') {
            container.innerHTML = '';
            const item = document.createElement('div');
            item.className = 'toast-item toast-' + kind + (hasAction ? ' has-action' : '');
            if (hasAction) {
                const textSpan = document.createElement('span');
                textSpan.className = 'toast-msg';
                textSpan.textContent = msg;
                item.appendChild(textSpan);
                const actBtn = document.createElement('button');
                actBtn.type = 'button';
                actBtn.className = 'toast-action-btn';
                actBtn.textContent = String(cfg.actionText);
                actBtn.addEventListener('click', (ev) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    clearTimeout(state.toastTimerId);
                    container.classList.remove('show');
                    container.innerHTML = '';
                    try { cfg.onAction(); } catch (err) { console.debug('[toast] onAction:', err); }
                });
                item.appendChild(actBtn);
            } else {
                item.textContent = msg;
            }
            container.appendChild(item);
            container.classList.add('show');
            clearTimeout(state.toastTimerId);
            state.toastTimerId = setTimeout(() => {
                container.classList.remove('show');
                container.innerHTML = '';
            }, ttl);
        } else {
            container.textContent = msg;
            container.className = 'toast font-mono toast-' + kind;
            container.style.display = 'block';
            clearTimeout(state.toastTimerId);
            state.toastTimerId = setTimeout(() => {
                container.style.display = 'none';
            }, ttl);
        }
    }

    function openConfirmModal(title, bodyText, onConfirm, opts) {
        const backdrop = document.getElementById('confirm-modal') || document.getElementById('neo-modal-backdrop');
        const boxEl = backdrop ? backdrop.querySelector('.modal-confirm') : null;
        const titleEl = document.getElementById('confirm-modal-title') || document.getElementById('modal-title');
        const bodyEl = document.getElementById('confirm-modal-body') || document.getElementById('modal-body');
        const okBtn = document.getElementById('confirm-modal-ok') || document.getElementById('modal-btn-confirm');
        const cancelBtn = document.getElementById('confirm-modal-cancel');
        if (!backdrop || !titleEl || !bodyEl) return;

        const cfg = opts || {};
        if (boxEl) boxEl.classList.toggle('is-warning', Boolean(cfg.warning));
        titleEl.textContent = title || t('confirmTitle');
        bodyEl.textContent = bodyText || '';
        state.pendingConfirmCb = typeof onConfirm === 'function' ? onConfirm : null;

        if (okBtn) okBtn.textContent = cfg.okText || t('confirmOk');
        if (cancelBtn) cancelBtn.textContent = cfg.cancelText || t('confirmCancel');
        backdrop.classList.add('show');
        backdrop.hidden = false;
        syncScrollbarGutter();
        scheduleSyncScrollbarGutter();
        setTimeout(() => {
            if (cfg.warning && cancelBtn) cancelBtn.focus();
            else if (okBtn) okBtn.focus();
        }, 30);
    }

    function closeConfirmModal(confirmed) {
        const backdrop = document.getElementById('confirm-modal') || document.getElementById('neo-modal-backdrop');
        if (backdrop) {
            const boxEl = backdrop.querySelector('.modal-confirm');
            if (boxEl) boxEl.classList.remove('is-warning');
            backdrop.classList.remove('show');
            backdrop.hidden = true;
        }
        const cancelBtn = document.getElementById('confirm-modal-cancel');
        const okBtn = document.getElementById('confirm-modal-ok');
        if (cancelBtn) cancelBtn.textContent = t('confirmCancel');
        if (okBtn) okBtn.textContent = t('confirmOk');
        const cb = state.pendingConfirmCb;
        state.pendingConfirmCb = null;
        if (confirmed && typeof cb === 'function') {
            cb();
        }
    }

    function openHelpModal() {
        const backdrop = document.getElementById('help-modal');
        if (!backdrop) {
            openSettingsModal();
            switchSettingsTab('shortcuts');
            return;
        }
        backdrop.classList.add('show');
        backdrop.hidden = false;
        syncScrollbarGutter();
        scheduleSyncScrollbarGutter();
    }

    function closeHelpModal() {
        const backdrop = document.getElementById('help-modal');
        if (backdrop) {
            backdrop.classList.remove('show');
            backdrop.hidden = true;
        }
    }

    function isAnyModalOpen() {
        const ids = ['confirm-modal', 'neo-modal-backdrop', 'help-modal', 'import-modal', 'import-modal-backdrop', 'settings-modal', 'settings-modal-backdrop'];
        return ids.some(id => {
            const el = document.getElementById(id);
            return el && el.classList.contains('show');
        });
    }

    /* ------------------------------------------------------------
     * 3. Live Countdown Ticker (Uniform Xh XXm / Xd XXh, zero seconds)
     * ------------------------------------------------------------ */
    function formatCountdownDiff(diffSec) {
        if (diffSec <= 0) return '0h 00m';
        if (diffSec < 86400) {
            const h = Math.floor(diffSec / 3600);
            const m = Math.floor((diffSec % 3600) / 60);
            return h + 'h ' + pad2(m) + 'm';
        }
        const d = Math.floor(diffSec / 86400);
        const h = Math.floor((diffSec % 86400) / 3600);
        return d + 'd ' + pad2(h) + 'h';
    }

    function formatWallClockReset(epochSec) {
        const d = new Date(epochSec * 1000);
        const now = new Date();
        const hhmm = pad2(d.getHours()) + ':' + pad2(d.getMinutes());
        const sameDay = d.getFullYear() === now.getFullYear()
            && d.getMonth() === now.getMonth()
            && d.getDate() === now.getDate();
        const stamp = sameDay ? hhmm : (pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + hhmm);
        return state.lang === 'en' ? ('Resets ' + stamp) : ('重置于 ' + stamp);
    }

    function formatSyncAge(epochSec) {
        const ts = parseInt(epochSec || '0', 10);
        if (!ts || ts <= 0) return t('syncNever');
        const diff = Math.max(0, Math.floor(Date.now() / 1000) - ts);
        if (diff < 60) return t('syncJustNow');
        if (diff < 3600) return Math.floor(diff / 60) + t('syncMinsAgo');
        if (diff < 86400) return Math.floor(diff / 3600) + t('syncHoursAgo');
        return Math.floor(diff / 86400) + t('syncDaysAgo');
    }

    function updateSyncTooltips() {
        getRows().forEach(row => {
            const refTs = row.getAttribute('data-refreshed-ts') || '0';
            const src = row.getAttribute('data-source') || '';
            const scopeMiss = row.getAttribute('data-scope-missing') === '1';
            const ageStr = formatSyncAge(refTs);
            const srcPart = src ? (' · ' + src) : '';
            const scopePart = scopeMiss ? (state.lang === 'en' ? ' (aicode scope missing)' : ' (缺少 aicode 权限)') : '';
            const syncNote = (state.lang === 'en' ? 'Synced: ' : '实测: ') + ageStr + srcPart + scopePart;
            row.querySelectorAll('.q-cell').forEach(cell => {
                cell.title = syncNote;
            });
            const qRef = row.querySelector('.qact-refresh');
            if (qRef) {
                qRef.title = (state.lang === 'en' ? 'Refresh row (' : '刷新此号 (') + ageStr + ')';
            }
        });
        const refBtn = document.getElementById('btn-refresh-all');
        if (refBtn && !state.isRefreshing) {
            const poolTs = refBtn.getAttribute('data-last-pool-sync') || '0';
            if (parseInt(poolTs, 10) > 0) {
                refBtn.title = (state.lang === 'en' ? 'Refresh all (' : '刷新全池 (') + formatSyncAge(poolTs) + ')';
            }
        }
    }

    function tickCountdowns() {
        const nowSec = Math.floor(Date.now() / 1000);
        document.querySelectorAll('.q-reset[data-reset-ts]').forEach(el => {
            const rawTs = parseInt(el.getAttribute('data-reset-ts') || '0', 10);
            const pct = parseFloat(el.getAttribute('data-quota-pct') || '0');
            const winType = el.getAttribute('data-window') || 'w';
            const unwarmed = el.getAttribute('data-unwarmed') === '1';

            if (el.classList.contains('q-reset-exhausted') || el.classList.contains('q-reset-empty')) {
                el.classList.remove('q-reset-imminent');
                el.textContent = 'Capped';
                return;
            }
            if (el.classList.contains('q-reset-optimistic')) {
                el.classList.remove('q-reset-imminent');
                el.textContent = t('pendingVerify');
                return;
            }
            if (unwarmed || !rawTs || rawTs <= 0) {
                el.classList.remove('q-reset-imminent');
                if (winType === 'w') {
                    el.textContent = (pct === 0 ? t('depleted') : '6d 23h');
                } else if (winType === '5h' && unwarmed) {
                    el.textContent = '4h 59m';
                }
                return;
            }
            const diff = rawTs - nowSec;
            el.classList.toggle('q-reset-imminent', diff > 0 && diff < 600);
            el.title = formatWallClockReset(rawTs);
            el.textContent = formatCountdownDiff(diff);
        });
        updateSyncTooltips();
    }

    function startCountdownTicker() {
        PollRegistry.stop('countdown');
        tickCountdowns();
        PollRegistry.start('countdown', tickCountdowns, 10000);
    }

    /* ------------------------------------------------------------
     * 4. Strict Full Privacy Mask (Always 6 Asterisks: ******)
     * ------------------------------------------------------------ */
    const MASKED_ACCOUNT_TEXT = '******';

    function baseMaskLocal(local) {
        return local ? MASKED_ACCOUNT_TEXT : MASKED_ACCOUNT_TEXT;
    }

    function computeMaskMap(rows) {
        const result = new Map();
        rows.forEach(r => {
            const em = r.getAttribute('data-email') || '';
            if (em) result.set(em, MASKED_ACCOUNT_TEXT);
        });
        return result;
    }

    function applyMask() {
        const maskBtn = document.getElementById('btn-mask-toggle');
        if (maskBtn) {
            maskBtn.classList.toggle('active', state.isMasked);
            maskBtn.classList.toggle('is-active', state.isMasked);
            const tip = state.isMasked
                ? (state.lang === 'en' ? 'Unmask accounts (M)' : '切换为明文显示 (快捷键: M)')
                : (state.lang === 'en' ? 'Mask accounts (M)' : '切换账号打码脱敏 (快捷键: M)');
            maskBtn.title = tip;
            maskBtn.setAttribute('aria-label', state.isMasked ? t('unmask') : t('mask'));
            const lbl = maskBtn.querySelector('.btn-lbl') || document.getElementById('btn-mask-text');
            if (lbl) lbl.textContent = state.isMasked ? t('unmask') : t('mask');
        }
        const cfgMask = document.getElementById('cfg-mask-default');
        if (cfgMask) cfgMask.checked = state.isMasked;

        const rows = getRows();
        rows.forEach(row => {
            const email = row.getAttribute('data-email') || '';
            const shortName = row.getAttribute('data-display-name') || (email.includes('@') ? email.split('@')[0] : email);

            const nameEl = row.querySelector('.acct-name, .email-text');
            if (nameEl) {
                nameEl.textContent = state.isMasked ? MASKED_ACCOUNT_TEXT : shortName;
                nameEl.title = state.isMasked ? t('copiedMasked') : email;
            }
            const cb = row.querySelector('.row-cb, .row-select-cb');
            if (cb) {
                cb.title = state.isMasked ? '' : email;
            }
        });
    }

    function toggleMask() {
        state.isMasked = !state.isMasked;
        lsSet('hub_account_mask', state.isMasked ? '1' : '0');
        applyMask();
        persistPreferencePatch({ account_mask: state.isMasked });
        showToast(state.isMasked ? t('maskOnToast') : t('maskOffToast'), 'info');
    }

    /* ------------------------------------------------------------
     * 5. Filtering, Sorting & Pagination
     * ------------------------------------------------------------ */
    function computeQuotaSortTuple(row, mode) {
        const isUltra = row.getAttribute('data-ultra') === '1';
        const tier = (row.getAttribute('data-tier') || 'FREE').toUpperCase();
        const tierRank = isUltra ? 0 : (tier === 'PRO' ? 1 : 2);
        const isBlocked = row.getAttribute('data-blocked') === '1';
        const isRegion = row.getAttribute('data-region-cn') === '1' || row.getAttribute('data-region-restricted') === '1';
        const has5h = row.getAttribute('data-has-5h') !== '0';
        const cDisabled = row.getAttribute('data-claude-disabled') === '1';

        const isClaude = mode.startsWith('claude_');
        const is5hMode = mode.includes('_5h');
        const raw5h = parseFloat(row.getAttribute(isClaude ? 'data-claude-5h' : 'data-gemini-5h') || '-1');
        const rawW = parseFloat(row.getAttribute(isClaude ? 'data-claude-w' : 'data-gemini-w') || '0');
        const h5 = Number.isFinite(raw5h) ? raw5h : -1;
        const w = Number.isFinite(rawW) ? rawW : 0;

        // Layer 1: Availability Band (0=Usable, 1=5H cooling, 2=Weekly exhausted, 3=Blocked/Disabled)
        let band = 0;
        if (isBlocked || isRegion || (isClaude && cDisabled)) {
            band = 3;
        } else if (w < 0.01) {
            band = 2;
        } else if (has5h && h5 >= 0 && h5 < 0.005) {
            band = 1;
        }

        // Layer 3: Bottleneck-aware effective quota
        const eff5h = (has5h && h5 >= 0) ? Math.min(h5, w) : w;
        const primary = is5hMode ? eff5h : w;
        const secondary = is5hMode ? w : (has5h && h5 >= 0 ? h5 : w);

        // Layer 4: Soonest reset timestamp (smaller = resets sooner, burn first to avoid waste)
        const rstCell = row.querySelector(isClaude ? '.col-claude .q-reset[data-reset-ts]' : '.col-gemini .q-reset[data-reset-ts]');
        const rstTs = rstCell ? parseInt(rstCell.getAttribute('data-reset-ts') || '0', 10) : 0;
        const resetOrder = (Number.isFinite(rstTs) && rstTs > 0) ? rstTs : Number.MAX_SAFE_INTEGER;

        return { band, tierRank, primary, secondary, resetOrder };
    }

    function compareRowsForSort(a, b, mode) {
        if (mode === 'tier' || mode === 'tier_asc') {
            const ta = (a.getAttribute('data-ultra') === '1') ? 0 : ((a.getAttribute('data-tier') || 'FREE').toUpperCase() === 'PRO' ? 1 : 2);
            const tb = (b.getAttribute('data-ultra') === '1') ? 0 : ((b.getAttribute('data-tier') || 'FREE').toUpperCase() === 'PRO' ? 1 : 2);
            if (ta !== tb) return ta - tb;
            return 0;
        }
        if (mode === 'email' || mode === 'email_asc') {
            const ea = (a.getAttribute('data-email') || '').toLowerCase();
            const eb = (b.getAttribute('data-email') || '').toLowerCase();
            return ea.localeCompare(eb);
        }
        if (mode.startsWith('gemini_') || mode.startsWith('claude_')) {
            const ka = computeQuotaSortTuple(a, mode);
            const kb = computeQuotaSortTuple(b, mode);
            // Layer 1: Strict Tier-First (Option B: ALL ULTRA > ALL PRO > ALL FREE, never interleave FREE between PRO)
            if (ka.tierRank !== kb.tierRank) return ka.tierRank - kb.tierRank;
            // Layer 2: Availability Band within tier (Usable > 5H Cooling > Weekly Exhausted > Blocked/Disabled)
            if (ka.band !== kb.band) return ka.band - kb.band;
            // Layer 3: Effective quota (asc or desc)
            const isAsc = mode.endsWith('_asc');
            if (Math.abs(ka.primary - kb.primary) > 1e-6) {
                return isAsc ? (ka.primary - kb.primary) : (kb.primary - ka.primary);
            }
            // Layer 4: Secondary window quota, then soonest reset time
            if (Math.abs(ka.secondary - kb.secondary) > 1e-6) {
                return kb.secondary - ka.secondary;
            }
            if (ka.resetOrder !== kb.resetOrder) {
                return ka.resetOrder - kb.resetOrder;
            }
            return 0;
        }
        return 0;
    }

    function sortValue(row, mode) {
        if (mode === 'tier' || mode === 'tier_asc') {
            const isUltra = row.getAttribute('data-ultra') === '1';
            const tier = row.getAttribute('data-tier') || 'FREE';
            if (isUltra) return 0;
            if (tier === 'PRO') return 1;
            return 2;
        }
        if (mode === 'email' || mode === 'email_asc') {
            return (row.getAttribute('data-email') || '').toLowerCase();
        }
        if (mode.startsWith('gemini_5h')) return parseFloat(row.getAttribute('data-gemini-5h') || '-1');
        if (mode.startsWith('gemini_w')) return parseFloat(row.getAttribute('data-gemini-w') || '0');
        if (mode.startsWith('claude_5h')) return parseFloat(row.getAttribute('data-claude-5h') || '-1');
        if (mode.startsWith('claude_w')) return parseFloat(row.getAttribute('data-claude-w') || '0');
        return parseInt(row.getAttribute('data-index') || row.getAttribute('data-orig-idx') || '0', 10);
    }

    function updateSortHeaders() {
        document.querySelectorAll('th.sortable[data-sort]').forEach(th => {
            const base = th.getAttribute('data-sort') || '';
            const ind = th.querySelector('.sort-ind');
            const m = state.currentSortMode;
            const active = (m === base) || (base === 'gemini_5h_desc' && m.startsWith('gemini_')) || (base === 'claude_5h_desc' && m.startsWith('claude_'));
            th.classList.toggle('is-sorted', active && m !== 'default');
            if (ind) {
                if (!active || m === 'default') ind.textContent = '';
                else if (m.endsWith('_asc') || m === 'tier' || m === 'email') ind.textContent = '▲';
                else ind.textContent = '▼';
            }
        });
    }

    function cycleColumnSort(baseSort) {
        if (baseSort === 'tier' || baseSort === 'email') {
            state.currentSortMode = state.currentSortMode === baseSort ? 'default' : baseSort;
        } else if (baseSort === 'gemini_5h_desc') {
            const seq = ['gemini_5h_desc', 'gemini_w_desc', 'gemini_w_asc', 'default'];
            const idx = seq.indexOf(state.currentSortMode);
            state.currentSortMode = seq[(idx + 1) % seq.length];
        } else if (baseSort === 'claude_5h_desc') {
            const seq = ['claude_5h_desc', 'claude_w_desc', 'claude_w_asc', 'default'];
            const idx = seq.indexOf(state.currentSortMode);
            state.currentSortMode = seq[(idx + 1) % seq.length];
        }
        state.currentPage = 1;
        updateSortHeaders();
        filterTable();
    }

    function filterTable() {
        const tbody = getTbody();
        if (!tbody) return;
        const allRows = getRows();

        if (allRows.length > 0) {
            allRows.sort((a, b) => {
                if (state.currentSortMode !== 'default') {
                    const cmp = compareRowsForSort(a, b, state.currentSortMode);
                    if (cmp !== 0) return cmp;
                }
                const ia = parseInt(a.getAttribute('data-index') || a.getAttribute('data-orig-idx') || '0', 10);
                const ib = parseInt(b.getAttribute('data-index') || b.getAttribute('data-orig-idx') || '0', 10);
                return ia - ib;
            });
            allRows.forEach(r => tbody.appendChild(r));
        }

        const searchIn = getSearchInput();
        const q = searchIn ? searchIn.value.trim().toLowerCase() : '';
        const clearBtn = document.getElementById('btn-search-clear') || document.getElementById('clear-search');
        if (clearBtn) clearBtn.hidden = !q;

        const statusSel = document.getElementById('status-filter-select');
        const statusVal = statusSel ? statusSel.value : 'all';
        const tierSel = document.getElementById('tier-filter-select');
        const tierVal = tierSel ? tierSel.value : 'all';

        let proCount = 0;
        let ultraCount = 0;
        let freeCount = 0;
        const matched = [];

        allRows.forEach(row => {
            const email = (row.getAttribute('data-email') || '').toLowerCase();
            const tier = (row.getAttribute('data-tier') || 'FREE').toUpperCase();
            const isUltra = row.getAttribute('data-ultra') === '1';
            const isBlocked = row.getAttribute('data-blocked') === '1';
            const isCn = row.getAttribute('data-region-cn') === '1' || row.getAttribute('data-region-restricted') === '1';
            const isUsable = row.getAttribute('data-usable') !== '0' && !isBlocked && !isCn;
            const g5 = parseFloat(row.getAttribute('data-gemini-5h') || '-1');
            const gw = parseFloat(row.getAttribute('data-gemini-w') || '1');
            const c5 = parseFloat(row.getAttribute('data-claude-5h') || '-1');
            const cw = parseFloat(row.getAttribute('data-claude-w') || '1');
            const cDisabled = row.getAttribute('data-claude-disabled') === '1';

            if (tier === 'PRO' || isUltra) {
                proCount++;
                if (isUltra) ultraCount++;
            } else {
                freeCount++;
            }

            const matchQ = !q || email.includes(q)
                || (q === 'ultra' && isUltra)
                || (q === 'pro' && tier === 'PRO')
                || (q === 'free' && tier === 'FREE')
                || ((q === 'cn' || q === 'blocked') && (isCn || isBlocked));

            let matchStatus = true;
            if (statusVal === 'usable') matchStatus = isUsable && gw >= 0.01;
            else if (statusVal === 'plentiful' || statusVal === 'healthy') matchStatus = isUsable && gw >= 0.5 && (cDisabled || cw >= 0.5);
            else if (statusVal === 'warning') matchStatus = !isBlocked && gw >= 0.01 && (gw < 0.15 || (!cDisabled && cw < 0.15) || (g5 >= 0 && g5 < 0.15));
            else if (statusVal === 'exhausted') matchStatus = gw < 0.01;
            else if (statusVal === 'blocked') matchStatus = isBlocked || isCn;

            let matchTier = true;
            if (tierVal === '20x_ultra' || tierVal === 'ULTRA') matchTier = isUltra;
            else if (tierVal === 'PRO') matchTier = (tier === 'PRO' || isUltra);
            else if (tierVal === 'FREE') matchTier = (tier === 'FREE' && !isUltra);

            const matchHideEx = !state.hideExhausted || gw >= 0.01;

            if (matchQ && matchStatus && matchTier && matchHideEx) {
                matched.push(row);
            } else {
                row.hidden = true;
                row.style.display = 'none';
            }
        });

        const pageSize = getPageSize();
        const totalMatched = matched.length;
        const totalPages = Math.max(1, Math.ceil(totalMatched / pageSize));
        if (state.currentPage > totalPages) state.currentPage = totalPages;
        if (state.currentPage < 1) state.currentPage = 1;

        const startIdx = (state.currentPage - 1) * pageSize;
        const endIdx = startIdx + pageSize;
        matched.forEach((row, idx) => {
            const visible = idx >= startIdx && idx < endIdx;
            row.hidden = !visible;
            row.style.display = visible ? '' : 'none';
        });

        const onboardingRow = document.getElementById('onboarding-empty-row');
        const filterEmptyRow = document.getElementById('filter-empty-row');
        if (allRows.length === 0) {
            if (onboardingRow) {
                onboardingRow.hidden = false;
                onboardingRow.style.display = '';
            }
            if (filterEmptyRow) {
                filterEmptyRow.hidden = true;
                filterEmptyRow.style.display = 'none';
            }
        } else {
            if (onboardingRow) {
                onboardingRow.hidden = true;
                onboardingRow.style.display = 'none';
            }
            if (filterEmptyRow) {
                const showFilterEmpty = (totalMatched === 0);
                filterEmptyRow.hidden = !showFilterEmpty;
                filterEmptyRow.style.display = showFilterEmpty ? '' : 'none';
            }
        }

        const countPill = document.getElementById('pool-count-pill') || document.getElementById('filter-counter');
        if (countPill) {
            countPill.textContent = totalMatched + ' / ' + allRows.length;
        }

        const tierSummary = document.getElementById('footer-tier-summary');
        if (tierSummary) {
            if (state.lang === 'en') {
                tierSummary.textContent = ultraCount > 0
                    ? (allRows.length + ' · PRO ' + proCount + ' (' + ultraCount + ' ULTRA) · FREE ' + freeCount)
                    : (allRows.length + ' · PRO ' + proCount + ' · FREE ' + freeCount);
            } else {
                tierSummary.textContent = ultraCount > 0
                    ? ('共 ' + allRows.length + ' · PRO ' + proCount + ' (ULTRA ' + ultraCount + ') · FREE ' + freeCount)
                    : ('共 ' + allRows.length + ' · PRO ' + proCount + ' · FREE ' + freeCount);
            }
        }

        const pagBar = document.getElementById('pagination-bar');
        const shortcutsHint = document.getElementById('footer-shortcuts');
        const needPagination = totalMatched > pageSize;
        if (pagBar) {
            pagBar.hidden = !needPagination;
        }
        if (shortcutsHint) {
            shortcutsHint.hidden = needPagination;
        }
        const pageTagEl = document.querySelector('#pagination-bar .page-size-tag');
        if (pageTagEl) pageTagEl.textContent = (state.lang === 'en') ? (pageSize + ' / page') : (pageSize + ' / 页');

        const pageInfo = document.getElementById('page-info') || document.getElementById('page-indicator');
        if (pageInfo) pageInfo.textContent = state.currentPage + ' / ' + totalPages;

        const btnPrev = document.getElementById('btn-prev-page');
        const btnNext = document.getElementById('btn-next-page');
        if (btnPrev) btnPrev.disabled = state.currentPage <= 1;
        if (btnNext) btnNext.disabled = state.currentPage >= totalPages;

        const displayRowCount = totalMatched > 0 ? Math.min(pageSize, totalMatched) : allRows.length;
        state.lastEffectiveRowCount = displayRowCount;
        restoreSelectionState();
        applyFocusHighlight();
        notifyNativeWindowHeight(displayRowCount);
        syncScrollbarGutter();
        if (statusSel) syncCustomSelect(statusSel);
        if (tierSel) syncCustomSelect(tierSel);
    }

    let _scrollbarSyncRafId = 0;
    let _scrollbarResizeObserver = null;

    function measureScrollport(el) {
        if (!el) return { visible: false, hasV: false, nativeSbw: 0, overlayV: false };
        const cs = window.getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden' || el.clientHeight <= 0 || el.clientWidth <= 0) {
            return { visible: false, hasV: false, nativeSbw: 0, overlayV: false };
        }
        const hasV = el.scrollHeight > el.clientHeight + 1;
        const borderLR = (parseFloat(cs.borderLeftWidth) || 0) + (parseFloat(cs.borderRightWidth) || 0);
        const nativeSbw = Math.max(0, Math.round(el.offsetWidth - el.clientWidth - borderLR));
        const overlayV = hasV && nativeSbw === 0;
        return { visible: true, hasV: hasV, nativeSbw: nativeSbw, overlayV: overlayV };
    }

    function setCssVarIfChanged(el, prop, val) {
        if (!el) return;
        if (el.style.getPropertyValue(prop) !== val) {
            el.style.setProperty(prop, val);
        }
    }

    function syncScrollbarGutter() {
        try {
            const tw = getTableWrap();
            if (tw) {
                const m = measureScrollport(tw);
                const gutterVal = m.overlayV ? '14px' : '0px';
                tw.classList.toggle('has-vscroll', m.hasV);
                tw.classList.toggle('has-overlay-vscroll', m.overlayV);
                setCssVarIfChanged(tw, '--ag-table-overlay-gutter', gutterVal);
                setCssVarIfChanged(document.documentElement, '--ag-table-overlay-gutter', gutterVal);
            }

            let anyModalOverlay = false;
            document.querySelectorAll('.modal-body, .settings-body, .import-body-content').forEach(el => {
                const m = measureScrollport(el);
                if (!m.visible) {
                    el.classList.remove('has-vscroll', 'has-overlay-vscroll');
                    setCssVarIfChanged(el, '--ag-modal-overlay-gutter', '0px');
                    return;
                }
                const gutterVal = m.overlayV ? '12px' : '0px';
                if (m.overlayV) anyModalOverlay = true;
                el.classList.toggle('has-vscroll', m.hasV);
                el.classList.toggle('has-overlay-vscroll', m.overlayV);
                setCssVarIfChanged(el, '--ag-modal-overlay-gutter', gutterVal);
            });
            setCssVarIfChanged(document.documentElement, '--ag-modal-overlay-gutter', anyModalOverlay ? '12px' : '0px');
        } catch (e) { console.debug('[ui] minor error:', e); }
    }

    function scheduleSyncScrollbarGutter() {
        if (_scrollbarSyncRafId) return;
        if (typeof window.requestAnimationFrame === 'function') {
            _scrollbarSyncRafId = window.requestAnimationFrame(() => {
                _scrollbarSyncRafId = 0;
                syncScrollbarGutter();
            });
        } else {
            syncScrollbarGutter();
        }
    }

    let _lastPostedHeight = 0;
    let _lastHeightLayoutKey = '';
    let _heightMeasureRafId = 0;

    function getEffectiveRowCountForHeight() {
        if (typeof state.lastEffectiveRowCount === 'number' && state.lastEffectiveRowCount >= 0) {
            return state.lastEffectiveRowCount;
        }
        const vis = getVisibleRows().length;
        return vis > 0 ? vis : getRows().length;
    }

    function notifyNativeWindowHeight(totalRows) {
        try {
            const bridge = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.hubResize;
            if (!bridge) {
                scheduleSyncScrollbarGutter();
                return;
            }
            const pageSize = getPageSize();
            const rawCount = typeof totalRows === 'number' ? totalRows : getEffectiveRowCountForHeight();
            const count = rawCount > 0 ? rawCount : 15;
            const visibleRows = Math.max(9, Math.min(pageSize, count));
            const batchBar = document.getElementById('batch-action-bar');
            const offlineBar = document.getElementById('offline-banner');
            const rotOffBar = document.getElementById('rotation-off-banner');
            const batchVisible = Boolean(batchBar && !batchBar.hidden);
            const offlineVisible = Boolean(offlineBar && !offlineBar.hidden);
            const rotOffVisible = Boolean(rotOffBar && !rotOffBar.hidden);
            const extraH = (batchVisible ? 38 : 0) + (offlineVisible ? 32 : 0) + (rotOffVisible ? 32 : 0);
            const chromeBase = 158;
            const layoutKey = visibleRows + '|' + (batchVisible ? 1 : 0) + '|' + (offlineVisible ? 1 : 0) + '|' + (rotOffVisible ? 1 : 0);

            // Preserve manual user vertical resize on background polls when row count and banners are unchanged
            if (layoutKey === _lastHeightLayoutKey) {
                scheduleSyncScrollbarGutter();
                return;
            }
            _lastHeightLayoutKey = layoutKey;

            const baseTargetH = chromeBase + visibleRows * 38 + extraH;
            if (baseTargetH !== _lastPostedHeight) {
                _lastPostedHeight = baseTargetH;
                bridge.postMessage(baseTargetH);
            }

            if (_heightMeasureRafId && typeof window.cancelAnimationFrame === 'function') {
                window.cancelAnimationFrame(_heightMeasureRafId);
                _heightMeasureRafId = 0;
            }

            const measureAndSync = () => {
                _heightMeasureRafId = 0;
                try {
                    if (count <= pageSize) {
                        const tw = getTableWrap();
                        const viewH = document.documentElement ? document.documentElement.clientHeight : 0;
                        if (tw && viewH > 0 && tw.clientHeight > 0 && tw.scrollHeight > tw.clientHeight + 1) {
                            if (Math.abs(viewH - baseTargetH) <= 24) {
                                const overflow = Math.ceil(tw.scrollHeight - tw.clientHeight);
                                const domBasedH = Math.ceil(viewH + overflow);
                                const maxAllowedH = chromeBase + pageSize * 38 + extraH + 40;
                                if (domBasedH > _lastPostedHeight && domBasedH <= maxAllowedH) {
                                    _lastPostedHeight = domBasedH;
                                    bridge.postMessage(domBasedH);
                                }
                            }
                        }
                    }
                } catch (e) { console.debug('[layout] measure height:', e); }
                syncScrollbarGutter();
            };

            if (typeof window.requestAnimationFrame === 'function') {
                _heightMeasureRafId = window.requestAnimationFrame(measureAndSync);
            } else {
                measureAndSync();
            }
        } catch (e) { console.debug('[layout] schedule height:', e); }
    }

    function clearSearch() {
        const input = getSearchInput();
        if (input) {
            input.value = '';
            input.focus();
        }
        state.currentPage = 1;
        filterTable();
    }

    function resetAllFilters() {
        const input = getSearchInput();
        if (input) input.value = '';
        const statusSel = document.getElementById('status-filter-select');
        if (statusSel) statusSel.value = 'all';
        const tierSel = document.getElementById('tier-filter-select');
        if (tierSel) tierSel.value = 'all';
        state.currentSortMode = 'default';
        state.currentPage = 1;
        updateSortHeaders();
        filterTable();
    }

    function changePage(delta) {
        state.currentPage += delta;
        filterTable();
    }

    /* ------------------------------------------------------------
     * 6. Selection & Batch Actions
     * ------------------------------------------------------------ */
    function updateBatchBar() {
        const bar = document.getElementById('batch-action-bar');
        const countEl = document.getElementById('batch-selected-count');
        const count = state.selectedEmails.size;
        if (countEl) countEl.textContent = String(count);
        if (bar) {
            bar.hidden = count === 0;
        }
        notifyNativeWindowHeight(getEffectiveRowCountForHeight());
        syncScrollbarGutter();
    }

    function updateMasterCheckbox() {
        const masterCb = document.getElementById('select-all-cb') || document.getElementById('master-select-cb');
        if (!masterCb) return;
        const vis = getVisibleRows();
        if (vis.length === 0) {
            masterCb.checked = false;
            masterCb.indeterminate = false;
            return;
        }
        let checked = 0;
        vis.forEach(r => {
            if (state.selectedEmails.has(r.getAttribute('data-email') || '')) checked++;
        });
        masterCb.checked = checked === vis.length;
        masterCb.indeterminate = checked > 0 && checked < vis.length;
    }

    function restoreSelectionState() {
        getRows().forEach(row => {
            const email = row.getAttribute('data-email') || '';
            const cb = row.querySelector('.row-cb, .row-select-cb');
            const selected = state.selectedEmails.has(email);
            row.classList.toggle('is-selected', selected);
            row.classList.toggle('is-row-selected', selected);
            if (cb) cb.checked = selected;
        });
        updateBatchBar();
        updateMasterCheckbox();
    }

    function onRowSelectChange(cb) {
        const row = cb.closest('tr.acc-row, tr.account-row');
        const email = cb.getAttribute('data-email') || (row ? row.getAttribute('data-email') : '') || cb.value;
        if (!email) return;
        if (cb.checked) state.selectedEmails.add(email);
        else state.selectedEmails.delete(email);
        if (row) {
            row.classList.toggle('is-selected', cb.checked);
            row.classList.toggle('is-row-selected', cb.checked);
        }
        updateBatchBar();
        updateMasterCheckbox();
    }

    function toggleSelectAll(masterCb) {
        const check = Boolean(masterCb && masterCb.checked);
        getVisibleRows().forEach(row => {
            const email = row.getAttribute('data-email') || '';
            if (!email) return;
            if (check) state.selectedEmails.add(email);
            else state.selectedEmails.delete(email);
        });
        restoreSelectionState();
    }

    function clearSelection() {
        state.selectedEmails.clear();
        restoreSelectionState();
    }

    async function doBatchRefresh() {
        const list = Array.from(state.selectedEmails);
        if (list.length === 0) return;
        let okCount = 0;
        let failCount = 0;
        for (let i = 0; i < list.length; i++) {
            const progressMsg = state.lang === 'en'
                ? ('Refreshing ' + (i + 1) + '/' + list.length + '...')
                : ('正在刷新 ' + (i + 1) + '/' + list.length + '...');
            showToast(progressMsg, 'info');
            const ok = await refreshSingleAccount(list[i], true);
            if (ok) okCount++;
            else failCount++;
        }
        await fetchTableSafely(true);
        const doneMsg = state.lang === 'en'
            ? ('Batch refresh done (' + okCount + '/' + list.length + (failCount > 0 ? ', ' + failCount + ' failed' : '') + ')')
            : ('批量刷新完成 (' + okCount + '/' + list.length + (failCount > 0 ? ', ' + failCount + ' 失败' : '') + ')');
        showToast(doneMsg, failCount > 0 ? 'error' : 'success');
    }

    async function doBatchExport() {
        if (state.selectedEmails.size === 0) return;
        try {
            const resp = await apiRequest('/api/export_selected', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ emails: Array.from(state.selectedEmails) })
            });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const blob = await resp.blob();
            const now = new Date();
            const ts = now.getFullYear() + pad2(now.getMonth() + 1) + pad2(now.getDate()) + '_' + pad2(now.getHours()) + pad2(now.getMinutes());
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'antigravity_selected_' + ts + '.json';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        } catch (err) {
            showToast('Export failed: ' + err.message, 'error');
        }
    }

    function doBatchDelete() {
        if (state.selectedEmails.size === 0) return;
        const activeRow = document.querySelector('tr.is-active, tr[data-is-active="1"]');
        const activeEmail = activeRow ? (activeRow.getAttribute('data-email') || '') : '';
        const selected = Array.from(state.selectedEmails);
        const toDelete = selected.filter(e => e !== activeEmail);

        if (toDelete.length === 0) {
            openConfirmModal(t('confirmTitle'), t('deleteActiveOnly'), null);
            return;
        }
        let msg = t('deleteConfirmPrefix') + toDelete.length + t('deleteConfirmSuffix');
        if (activeEmail && state.selectedEmails.has(activeEmail)) {
            msg += '\n\n' + t('deleteActiveNote');
        }
        openConfirmModal(t('confirmTitle'), msg, async () => {
            showToast(t('deleting'), 'info');
            try {
                const resp = await apiRequest('/api/delete_accounts', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ emails: toDelete })
                });
                if (!resp.ok) throw new Error('HTTP ' + resp.status);
                const html = await resp.text();
                toDelete.forEach(e => state.selectedEmails.delete(e));
                applyTbodyAndOOB(html);
                showToast(t('deleteDone') + toDelete.length, 'success');
            } catch (err) {
                showToast('Delete failed: ' + err.message, 'error');
            }
        });
    }

    /* ------------------------------------------------------------
     * 7. Polling, Offline Banner & OOB Preservation
     * ------------------------------------------------------------ */
    function setOfflineState(offline) {
        state.isOffline = offline;
        const banner = document.getElementById('offline-banner');
        const dot = document.getElementById('sync-dot');
        if (banner) {
            banner.hidden = !offline;
        }
        if (dot) {
            dot.classList.toggle('is-offline', offline);
        }
        notifyNativeWindowHeight(getEffectiveRowCountForHeight());
        syncScrollbarGutter();
    }

    function applyTbodyAndOOB(html) {
        if (!html) return;
        const parser = new DOMParser();
        const docAll = parser.parseFromString(html, 'text/html');

        const serverVerMarker = docAll.getElementById('hub-version-marker');
        if (serverVerMarker) {
            const clientVer = document.body ? document.body.getAttribute('data-hub-version') : null;
            const serverVer = serverVerMarker.getAttribute('data-version');
            if (clientVer && serverVer && clientVer !== serverVer) {
                window.location.reload();
                return;
            }
        }

        const oobs = docAll.querySelectorAll('[hx-swap-oob]');
        oobs.forEach(oob => {
            const attr = oob.getAttribute('hx-swap-oob') || '';
            let targetEl = null;
            if (attr.includes(':')) {
                const sel = attr.split(':').slice(1).join(':').trim();
                targetEl = document.querySelector(sel);
            } else if (oob.id) {
                targetEl = document.getElementById(oob.id);
            }
            if (!targetEl) return;

            if (targetEl.id === 'btn-rotation-toggle' && (state.rotationInFlight || document.activeElement === targetEl || isCustomSelectOpenFor('btn-rotation-toggle'))) {
                return;
            }
            targetEl.outerHTML = oob.outerHTML;
            if (oob.id === 'btn-rotation-toggle') {
                const freshRot = document.getElementById('btn-rotation-toggle');
                if (freshRot) {
                    enhanceCustomSelect(freshRot);
                    const m = freshRot.getAttribute('data-mode') || freshRot.value || 'off';
                    if (m && m !== 'off' && ROTATION_MODES.includes(m)) {
                        state.lastNonOffRotationMode = m;
                        lsSet('hub_last_non_off_rot', m);
                    }
                }
            }
        });
        syncRotationOffBanner();

        const tableDoc = parser.parseFromString('<table><tbody>' + html + '</tbody></table>', 'text/html');
        const trs = tableDoc.querySelectorAll('tbody > tr.acc-row, tbody > tr.account-row, tr.acc-row, tr.account-row');
        const incomingOnboarding = tableDoc.querySelector('#onboarding-empty-row');
        const incomingFilterEmpty = tableDoc.querySelector('#filter-empty-row');
        const tbody = getTbody();
        if (tbody && (trs.length > 0 || incomingOnboarding)) {
            const wrap = getTableWrap();
            const prevScroll = wrap ? wrap.scrollTop : 0;
            const prevFilterEmpty = document.getElementById('filter-empty-row');

            tbody.innerHTML = '';
            if (trs.length > 0) {
                trs.forEach(tr => tbody.appendChild(document.importNode(tr, true)));
                if (incomingFilterEmpty) {
                    tbody.appendChild(document.importNode(incomingFilterEmpty, true));
                } else if (prevFilterEmpty) {
                    tbody.appendChild(prevFilterEmpty);
                }
            } else if (incomingOnboarding) {
                tbody.appendChild(document.importNode(incomingOnboarding, true));
            }

            localizeDynamicDom();
            filterTable();
            applyMask();
            tickCountdowns();
            initDragSort();

            if (wrap) wrap.scrollTop = prevScroll;
        }
        syncScrollbarGutter();
    }

    function applyRowRefreshingClasses() {
        if (state.refreshingEmails.size === 0) return;
        getRows().forEach(row => {
            const em = row.getAttribute('data-email') || '';
            if (state.refreshingEmails.has(em)) {
                row.classList.add('is-refreshing');
                const btn = row.querySelector('.qact-refresh');
                if (btn) btn.classList.add('is-spinning');
            }
        });
    }

    let _tableFetchSeq = 0;
    let _tableFetchCtrl = null;

    async function fetchTableSafely(force) {
        if (state.isReordering) return;
        if (state.isRefreshing && !force) return;
        const seq = ++_tableFetchSeq;
        if (_tableFetchCtrl) {
            try { _tableFetchCtrl.abort(); } catch (e) { console.debug('[table] abort prev:', e); }
        }
        const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
        _tableFetchCtrl = ctrl;
        try {
            const resp = await apiRequest('/api/table', { cache: 'no-store', signal: ctrl ? ctrl.signal : undefined }, 15000);
            if (seq !== _tableFetchSeq) return;
            if (!resp.ok) {
                setOfflineState(true);
                return;
            }
            const html = await resp.text();
            if (seq !== _tableFetchSeq) return;
            setOfflineState(false);
            applyTbodyAndOOB(html);
            applyRowRefreshingClasses();
            updateSyncTooltips();
        } catch (e) {
            if (e && e.name === 'AbortError' && seq !== _tableFetchSeq) return;
            console.debug('[table] fetchTableSafely failed:', e);
            setOfflineState(true);
        } finally {
            if (_tableFetchCtrl === ctrl) _tableFetchCtrl = null;
        }
    }

    function setupAutoRefreshTimer() {
        PollRegistry.stop('autoRefresh');
        state.refreshTimerId = null;
        if (state.refreshSec > 0) {
            PollRegistry.start('autoRefresh', () => fetchTableSafely(false), state.refreshSec * 1000);
        }
    }

    /* ------------------------------------------------------------
     * 8. Account Actions, Copy & Context Menu
     * ------------------------------------------------------------ */
    function fallbackCopyText(text) {
        const prevActive = document.activeElement;
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.top = '0';
        ta.style.left = '0';
        ta.style.width = '1px';
        ta.style.height = '1px';
        ta.style.opacity = '0';
        ta.style.pointerEvents = 'none';
        document.body.appendChild(ta);
        ta.focus({ preventScroll: true });
        ta.select();
        if (ta.setSelectionRange) ta.setSelectionRange(0, ta.value.length);
        let ok = false;
        try {
            ok = document.execCommand('copy');
        } catch (e) {
            ok = false;
        }
        document.body.removeChild(ta);
        if (prevActive && typeof prevActive.focus === 'function') {
            try { prevActive.focus({ preventScroll: true }); } catch (e) { console.debug('[copy] restore focus:', e); }
        }
        return ok;
    }

    function copyText(text, triggerBtn) {
        if (!text) return;
        const done = () => {
            showToast(state.isMasked ? t('copiedMasked') : (t('copied') + text), 'success');
            if (triggerBtn) {
                const orig = triggerBtn.innerHTML;
                triggerBtn.textContent = '✓';
                triggerBtn.classList.add('is-copied');
                setTimeout(() => {
                    triggerBtn.innerHTML = orig;
                    triggerBtn.classList.remove('is-copied');
                }, 900);
            }
        };

        if (window.isSecureContext && navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(done).catch(() => {
                if (fallbackCopyText(text)) done();
                else showToast(t('copyFailed'), 'error');
            });
        } else if (fallbackCopyText(text)) {
            done();
        } else {
            showToast(t('copyFailed'), 'error');
        }
    }

    const PollRegistry = (() => {
        const tasks = new Map();
        let paused = false;

        function schedule(name, entry) {
            if (paused || !entry.active) return;
            if (entry.timerId) {
                clearTimeout(entry.timerId);
                entry.timerId = null;
            }
            entry.timerId = setTimeout(async () => {
                entry.timerId = null;
                if (paused || !entry.active || entry.running) return;
                entry.running = true;
                try {
                    await entry.fn();
                } catch (err) {
                    console.debug('[PollRegistry:' + name + ']', err);
                } finally {
                    entry.running = false;
                    if (entry.active && !paused && tasks.get(name) === entry) {
                        schedule(name, entry);
                    }
                }
            }, entry.intervalMs);
        }

        return {
            start(name, fn, intervalMs) {
                this.stop(name);
                const entry = {
                    fn,
                    intervalMs: Math.max(50, Number(intervalMs) || 1000),
                    timerId: null,
                    active: true,
                    running: false
                };
                tasks.set(name, entry);
                schedule(name, entry);
            },
            stop(name) {
                const entry = tasks.get(name);
                if (!entry) return;
                entry.active = false;
                if (entry.timerId) {
                    clearTimeout(entry.timerId);
                    entry.timerId = null;
                }
                tasks.delete(name);
            },
            has(name) {
                return tasks.has(name);
            },
            pauseAll() {
                if (paused) return;
                paused = true;
                tasks.forEach(entry => {
                    if (entry.timerId) {
                        clearTimeout(entry.timerId);
                        entry.timerId = null;
                    }
                });
            },
            resumeAll() {
                if (!paused) return;
                paused = false;
                tasks.forEach((entry, name) => {
                    if (entry.active && !entry.running && !entry.timerId) {
                        schedule(name, entry);
                    }
                });
            }
        };
    })();

    const SLOW_API_PATTERNS = ['/api/switch', '/api/refresh', '/api/rotate-on-429', '/api/oauth/'];

    function resolveApiTimeout(url, timeoutMs) {
        if (typeof timeoutMs === 'number' && timeoutMs > 0) return timeoutMs;
        const u = String(url || '');
        for (let i = 0; i < SLOW_API_PATTERNS.length; i++) {
            if (u.indexOf(SLOW_API_PATTERNS[i]) === 0) return 60000;
        }
        return 15000;
    }

    async function apiRequest(url, opts, timeoutMs) {
        const reqOpts = Object.assign({ cache: 'no-store' }, opts || {});
        const effTimeout = resolveApiTimeout(url, timeoutMs);
        if (typeof AbortController !== 'undefined' && effTimeout > 0) {
            const ctrl = new AbortController();
            const extSignal = reqOpts.signal;
            let onExtAbort = null;
            if (extSignal) {
                if (extSignal.aborted) {
                    ctrl.abort();
                } else {
                    onExtAbort = () => ctrl.abort();
                    extSignal.addEventListener('abort', onExtAbort, { once: true });
                    ctrl.signal.addEventListener('abort', () => {
                        try { extSignal.removeEventListener('abort', onExtAbort); } catch (e) { console.debug('[apiRequest] removeEventListener:', e); }
                    }, { once: true });
                }
            }
            const timer = setTimeout(() => ctrl.abort(), effTimeout);
            reqOpts.signal = ctrl.signal;
            try {
                return await fetch(url, reqOpts);
            } catch (err) {
                if (extSignal && onExtAbort) {
                    try { extSignal.removeEventListener('abort', onExtAbort); } catch (e) { console.debug('[apiRequest] removeEventListener:', e); }
                }
                throw err;
            } finally {
                clearTimeout(timer);
            }
        }
        return await fetch(url, reqOpts);
    }

    async function fetchWithTimeout(url, options, timeoutMs) {
        return await apiRequest(url, options, timeoutMs);
    }

    function setLoadingBar(active, done, total) {
        const bar = document.getElementById('loading-bar');
        const fill = document.getElementById('loading-bar-fill');
        if (!bar) return;
        bar.classList.toggle('is-active', Boolean(active));
        if (active && total > 0) {
            bar.classList.add('is-determinate');
            const pct = Math.max(4, Math.min(100, Math.round((done / total) * 100)));
            if (fill) fill.style.width = pct + '%';
        } else {
            bar.classList.remove('is-determinate');
            if (fill) fill.style.width = active ? '' : '0%';
        }
        bar.style.display = active ? 'block' : 'none';
    }

    function setRefreshButtonLabel(targetBtn, text) {
        if (!targetBtn) return;
        const lbl = document.getElementById('btn-refresh-lbl') || targetBtn.querySelector('.btn-lbl');
        const hasText = Boolean(text && String(text).trim().length > 0);
        targetBtn.classList.toggle('has-progress', hasText);
        if (lbl) {
            lbl.textContent = hasText ? String(text) : '';
            lbl.hidden = !hasText;
        }
    }

    function finishRefreshUI(targetBtn) {
        PollRegistry.stop('refreshPoll');
        state.refreshPollTimerId = null;
        if (state.refreshWatchdogId) {
            clearTimeout(state.refreshWatchdogId);
            state.refreshWatchdogId = null;
        }
        state.isRefreshing = false;
        setLoadingBar(false, 0, 0);
        if (targetBtn) {
            targetBtn.disabled = false;
            targetBtn.classList.remove('is-spinning', 'is-refreshing', 'has-progress');
            setRefreshButtonLabel(targetBtn, '');
        }
    }

    function showRefreshSummaryToast(info) {
        const okCnt = info.success !== undefined ? info.success : (info.okCnt || 0);
        const totCnt = info.total !== undefined ? info.total : (info.totCnt || 0);
        const blockedList = Array.isArray(info.blocked) ? info.blocked : String(info.blocked || '').split(',').filter(Boolean);
        const recList = Array.isArray(info.recovered) ? info.recovered : String(info.recovered || '').split(',').filter(Boolean);
        const globalReset = Boolean(info.global_reset_detected);

        if (globalReset) {
            const gMsg = state.lang === 'en'
                ? ('Global reset detected, synced (' + okCnt + '/' + totCnt + ')')
                : ('检测到全局重置，已同步 (' + okCnt + '/' + totCnt + ')');
            showToast(gMsg, 'success', 4500);
        } else if (recList.length > 0 && blockedList.length === 0) {
            const msg = state.lang === 'en'
                ? ('Refreshed (' + okCnt + '/' + totCnt + '), unblocked: ' + recList.join(', '))
                : ('刷新完成 (' + okCnt + '/' + totCnt + ')，已自动解封: ' + recList.join(', '));
            showToast(msg, 'success', 4200);
        } else if (blockedList.length > 0 && totCnt > 0) {
            const msg = state.lang === 'en'
                ? ('Refreshed (' + okCnt + '/' + totCnt + '); ' + blockedList.length + ' need verification')
                : ('刷新完成 (' + okCnt + '/' + totCnt + ')，' + blockedList.length + ' 个需 Google 验证');
            showToast(msg, 'error', 5200);
        } else if (totCnt > 0) {
            const msg = state.lang === 'en'
                ? ('Pool quotas synced (' + okCnt + '/' + totCnt + ')')
                : ('全池配额同步完成 (' + okCnt + '/' + totCnt + ')');
            showToast(msg, 'success');
        } else {
            showToast(t('refreshDone'), 'success');
        }
    }

    async function triggerFullRefresh(btn) {
        const targetBtn = btn || document.getElementById('btn-refresh-all');
        if (state.isRefreshing) {
            showToast(t('refreshJoined'), 'info');
            return;
        }
        state.isRefreshing = true;
        state.lastRefreshVersion = 0;

        if (targetBtn) {
            targetBtn.disabled = true;
            targetBtn.classList.add('is-spinning', 'is-refreshing');
        }
        setLoadingBar(true, 0, 0);
        showToast(t('refreshingAll'), 'info');

        try {
            const startResp = await fetchWithTimeout('/api/refresh/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: '{}'
            }, 15000);

            if (startResp.status === 404) {
                const resp = await fetchWithTimeout('/api/refresh', { method: 'POST' }, 90000);
                if (!resp.ok) throw new Error('HTTP ' + resp.status);
                const okCnt = resp.headers.get('X-Refresh-Ok') || '';
                const totCnt = resp.headers.get('X-Refresh-Total') || '';
                const blockedRaw = decodeURIComponent(resp.headers.get('X-Refresh-Blocked') || '');
                const recRaw = decodeURIComponent(resp.headers.get('X-Refresh-Recovered') || '');
                const globalReset = resp.headers.get('X-Refresh-Global-Reset') === '1';
                const html = await resp.text();
                applyTbodyAndOOB(html);
                updateSyncTooltips();
                setOfflineState(false);
                showRefreshSummaryToast({ okCnt, totCnt, blocked: blockedRaw, recovered: recRaw, global_reset_detected: globalReset });
                finishRefreshUI(targetBtn);
                return;
            }

            if (!startResp.ok) throw new Error('HTTP ' + startResp.status);
            const initData = await startResp.json();
            if (initData.version) state.lastRefreshVersion = initData.version;
            if (initData.total > 0) {
                setRefreshButtonLabel(targetBtn, (initData.done || 0) + '/' + initData.total);
                setLoadingBar(true, initData.done || 0, initData.total);
            }

            if (!initData.running) {
                await fetchTableSafely(true);
                setOfflineState(false);
                showRefreshSummaryToast(initData);
                finishRefreshUI(targetBtn);
                return;
            }

            state.refreshWatchdogId = setTimeout(() => {
                if (state.isRefreshing) {
                    finishRefreshUI(targetBtn);
                    showToast(t('refreshTimeout'), 'error', 4200);
                }
            }, 90000);

            PollRegistry.start('refreshPoll', async () => {
                if (!state.isRefreshing) {
                    PollRegistry.stop('refreshPoll');
                    return;
                }
                try {
                    const sResp = await apiRequest('/api/refresh/status', { method: 'GET' }, 10000);
                    if (!sResp.ok) return;
                    const st = await sResp.json();
                    if (st.total > 0) {
                        setRefreshButtonLabel(targetBtn, (st.done || 0) + '/' + st.total);
                        setLoadingBar(true, st.done || 0, st.total);
                    }
                    if (st.version && st.version > state.lastRefreshVersion) {
                        state.lastRefreshVersion = st.version;
                        await fetchTableSafely(true);
                    }
                    if (!st.running) {
                        await fetchTableSafely(true);
                        setOfflineState(false);
                        showRefreshSummaryToast(st);
                        finishRefreshUI(targetBtn);
                    }
                } catch (e) {
                    console.debug('[refreshPoll]', e);
                }
            }, 400);
        } catch (err) {
            showToast('Refresh failed: ' + err.message, 'error');
            finishRefreshUI(targetBtn);
        }
    }

    async function refreshSingleAccount(email, silent) {
        if (!email) return false;
        if (!silent) showToast(t('refreshRow'), 'info');
        state.refreshingEmails.add(email);
        const row = getRows().find(r => r.getAttribute('data-email') === email);
        const rowBtn = row ? row.querySelector('.qact-refresh') : null;
        if (row) row.classList.add('is-refreshing');
        if (rowBtn) rowBtn.classList.add('is-spinning');

        try {
            const resp = await fetchWithTimeout('/api/refresh', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email: email })
            }, 30000);
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const blockedRaw = decodeURIComponent(resp.headers.get('X-Refresh-Blocked') || '');
            const recRaw = decodeURIComponent(resp.headers.get('X-Refresh-Recovered') || '');
            const html = await resp.text();
            if (!silent) {
                applyTbodyAndOOB(html);
                updateSyncTooltips();
                if (recRaw) {
                    showToast(recRaw + ' ' + t('unblockRecoveredToast'), 'success', 4200);
                } else if (blockedRaw) {
                    showToast(t('unblockStillBlocked'), 'error', 4800);
                } else {
                    showToast(t('refreshRowDone'), 'success');
                }
            }
            return true;
        } catch (err) {
            if (!silent) showToast('Refresh failed: ' + err.message, 'error');
            return false;
        } finally {
            state.refreshingEmails.delete(email);
            const curRow = getRows().find(r => r.getAttribute('data-email') === email);
            if (curRow) {
                curRow.classList.remove('is-refreshing');
                const curBtn = curRow.querySelector('.qact-refresh');
                if (curBtn) curBtn.classList.remove('is-spinning');
            }
        }
    }

    function applyOptimisticActiveRow(targetEmail) {
        const normTarget = String(targetEmail || '').trim().toLowerCase();
        if (!normTarget) return '';
        const rows = getRows();
        let prevActiveEmail = '';
        let prevRow = null;
        let targetRow = null;

        for (const row of rows) {
            const em = String(row.getAttribute('data-email') || '').trim();
            if (row.classList.contains('is-active') || row.getAttribute('data-is-active') === '1') {
                prevActiveEmail = em;
                prevRow = row;
            }
            if (em.toLowerCase() === normTarget) {
                targetRow = row;
            }
        }
        if (!targetRow || (prevRow && prevRow === targetRow)) {
            return prevActiveEmail;
        }

        // 0ms 瞬时翻转新旧行的活跃高亮、按钮与本机多机角标
        if (prevRow) {
            prevRow.classList.remove('is-active');
            prevRow.setAttribute('data-is-active', '0');
            const prevActCell = prevRow.querySelector('.act-cell');
            if (prevActCell && prevActCell.querySelector('.btn-in-use')) {
                const isScopeMissing = prevRow.getAttribute('data-scope-missing') === '1';
                const btn = document.createElement('button');
                btn.type = 'button';
                if (isScopeMissing) {
                    btn.className = 'btn-act btn-reauth';
                    btn.textContent = t('reauthBtn');
                    btn.title = t('scopeMissingWarn');
                    btn.setAttribute('data-act', 'reauth');
                } else {
                    btn.className = 'btn-act btn-switch';
                    btn.textContent = t('switchBtn');
                    btn.title = state.lang === 'en' ? 'Switch to this account' : '切换为此账号';
                    btn.setAttribute('onclick', 'doSwitch(this)');
                }
                prevActCell.innerHTML = '';
                prevActCell.appendChild(btn);
            } else {
                const prevSw = prevRow.querySelector('.btn-switch');
                if (prevSw) prevSw.textContent = t('switchBtn');
            }
        }

        targetRow.classList.add('is-active');
        targetRow.setAttribute('data-is-active', '1');
        const targetActCell = targetRow.querySelector('.act-cell');
        if (targetActCell) {
            const span = document.createElement('span');
            span.className = 'btn-act btn-in-use';
            span.textContent = t('inUse');
            span.title = state.lang === 'en' ? 'Currently active in Antigravity' : '当前主程序正在使用此账号';
            targetActCell.innerHTML = '';
            targetActCell.appendChild(span);
        }

        // 同步迁移本机局域网多机角标 (.fleet-badge.is-self)
        if (prevRow) {
            const selfBadge = prevRow.querySelector('.fleet-badge.is-self');
            if (selfBadge) {
                const prevWrap = selfBadge.parentElement;
                let targetWrap = targetRow.querySelector('.fleet-badges');
                if (!targetWrap) {
                    const acctName = targetRow.querySelector('.acct-name');
                    if (acctName && acctName.parentElement) {
                        targetWrap = document.createElement('span');
                        targetWrap.className = 'fleet-badges';
                        acctName.insertAdjacentElement('afterend', targetWrap);
                    }
                }
                if (targetWrap) {
                    targetWrap.appendChild(selfBadge);
                }
                if (prevWrap && prevWrap.children.length === 0) {
                    prevWrap.remove();
                }
            }
        }

        return prevActiveEmail;
    }

    async function doSwitchAccount(emailOrBtn) {
        const email = typeof emailOrBtn === 'string'
            ? emailOrBtn
            : (emailOrBtn && emailOrBtn.closest('tr') ? emailOrBtn.closest('tr').getAttribute('data-email') : '');
        if (!email) return;

        const seq = (state.switchSeq = (state.switchSeq || 0) + 1);
        const prevEmail = applyOptimisticActiveRow(email);

        try {
            const resp = await apiRequest('/api/switch', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'Accept': 'application/json'
                },
                body: 'email=' + encodeURIComponent(email)
            }, 60000);
            if (!resp.ok) {
                const errData = await resp.json().catch(() => ({}));
                if (resp.status === 409 && errData && errData.error_code === 'aicode_scope_missing') {
                    if (seq === state.switchSeq) {
                        if (prevEmail) {
                            applyOptimisticActiveRow(prevEmail);
                        } else {
                            const normTarget = String(email || '').trim().toLowerCase();
                            const targetRow = getRows().find(r => String(r.getAttribute('data-email') || '').trim().toLowerCase() === normTarget);
                            if (targetRow) {
                                targetRow.classList.remove('is-active');
                                targetRow.setAttribute('data-is-active', '0');
                            }
                        }
                        showToast(
                            errData.message || (state.lang === 'en' ? t('scopeMissingWarn') : '该账号缺少 aicode 授权，请点击重授'),
                            'warning',
                            5000
                        );
                        reloadTableNow();
                    }
                    return;
                }
                throw new Error('HTTP ' + resp.status);
            }
            if (seq === state.switchSeq) {
                showToast(t('switchDone'), 'success');
            }
        } catch (err) {
            if (seq === state.switchSeq) {
                if (prevEmail) applyOptimisticActiveRow(prevEmail);
                showToast('Switch failed: ' + err.message, 'error');
            }
        }
    }

    async function doReauthAccount(emailOrBtn) {
        const row = typeof emailOrBtn === 'string'
            ? getRows().find(r => String(r.getAttribute('data-email') || '').trim().toLowerCase() === emailOrBtn.trim().toLowerCase())
            : (emailOrBtn && typeof emailOrBtn.closest === 'function' ? emailOrBtn.closest('tr') : null);
        const email = row && row.getAttribute('data-email')
            ? String(row.getAttribute('data-email')).trim()
            : (typeof emailOrBtn === 'string' ? emailOrBtn.trim() : '');
        if (!email) return;

        const btn = (emailOrBtn && typeof emailOrBtn !== 'string' && emailOrBtn.tagName === 'BUTTON') ? emailOrBtn : null;
        const orig = btn ? btn.textContent : '';
        if (btn) btn.disabled = true;
        try {
            const resp = await apiRequest('/api/oauth/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ isolated: true, open_browser: true, login_hint: email })
            }, 60000);
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok || data.status !== 'ok') {
                showToast((state.lang === 'en' ? 'Re-auth error: ' : '重授失败: ') + (data.message || ('HTTP ' + resp.status)), 'error');
                return;
            }
            state.currentOAuthUrl = data.auth_url || '';
            state.currentOAuthState = data.state || '';
            const statusBox = document.getElementById('oauth-status-box');
            const statusText = document.getElementById('oauth-status-text');
            if (statusBox) {
                statusBox.hidden = false;
                statusBox.style.display = '';
            }
            if (statusText) {
                statusText.textContent = state.lang === 'en'
                    ? ('Waiting for re-auth callback (' + email + ')...')
                    : ('等待浏览器重授回调 (' + email + ')...');
            }
            showToast(
                state.lang === 'en'
                    ? ('Opened OAuth browser for ' + email)
                    : ('已打开浏览器为 ' + email + ' 重新授权'),
                'info',
                8000,
                state.currentOAuthUrl ? {
                    actionText: state.lang === 'en' ? 'Copy Link' : '复制链接',
                    onAction: () => copyText(state.currentOAuthUrl, null)
                } : null
            );
            if (state.currentOAuthState) {
                PollRegistry.start('oauthPoll', async () => {
                    try {
                        const pResp = await apiRequest('/api/oauth/poll?state=' + encodeURIComponent(state.currentOAuthState), { cache: 'no-store' }, 15000);
                        if (!pResp.ok) return;
                        const pData = await pResp.json().catch(() => ({}));
                        if (pData.status === 'success') {
                            PollRegistry.stop('oauthPoll');
                            state.oauthPollTimerId = null;
                            fetchTableSafely(false);
                            showToast(pData.message || ((state.lang === 'en' ? 'Re-authorized ' : '已完成重授 ') + (pData.email || email)), 'success');
                        } else if (pData.status === 'error') {
                            PollRegistry.stop('oauthPoll');
                            state.oauthPollTimerId = null;
                            if (statusText) statusText.textContent = pData.message || '';
                            showToast(pData.message || (state.lang === 'en' ? 'Re-auth failed' : '重授失败'), 'error');
                        }
                    } catch (e) {
                        console.debug('[oauthPoll:reauth]', e);
                    }
                }, 1500);
            }
        } catch (err) {
            showToast((state.lang === 'en' ? 'Re-auth failed: ' : '重授失败: ') + err.message, 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                if (orig) btn.textContent = orig;
            }
        }
    }

    async function reloadTableNow() {
        const seq = ++_tableFetchSeq;
        if (_tableFetchCtrl) {
            try { _tableFetchCtrl.abort(); } catch (e) { console.debug('[table] abort prev:', e); }
        }
        const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
        _tableFetchCtrl = ctrl;
        try {
            const resp = await apiRequest('/api/table', { cache: 'no-store', signal: ctrl ? ctrl.signal : undefined }, 15000);
            if (seq !== _tableFetchSeq || !resp.ok) return;
            const html = await resp.text();
            if (seq !== _tableFetchSeq) return;
            applyTbodyAndOOB(html);
        } catch (e) {
            if (!(e && e.name === 'AbortError' && seq !== _tableFetchSeq)) {
                console.debug('[table] reloadTableNow failed:', e);
            }
        } finally {
            if (_tableFetchCtrl === ctrl) _tableFetchCtrl = null;
        }
    }

    function syncWatchingButtonBadges(watchingList) {
        const setW = new Set(watchingList || []);
        getRows().forEach(r => {
            const em = r.getAttribute('data-email') || '';
            const btn = r.querySelector('.btn-unblock');
            if (!btn) return;
            if (setW.has(em)) {
                btn.classList.add('is-watching');
                btn.setAttribute('data-watching', '1');
                btn.textContent = t('unblockWatchingBtn');
            } else if (btn.getAttribute('data-watching') === '1') {
                btn.classList.remove('is-watching');
                btn.removeAttribute('data-watching');
                btn.textContent = t('unblockBtn');
            }
        });
    }

    function startUnblockStatusPoll() {
        if (PollRegistry.has('unblockPoll')) return;
        PollRegistry.start('unblockPoll', async () => {
            try {
                const resp = await apiRequest('/api/unblock/status', { cache: 'no-store' }, 15000);
                if (!resp.ok) return;
                const data = await resp.json();
                const items = data.items || {};
                const activeList = Array.isArray(data.watching_emails) ? data.watching_emails : [];
                let needTableReload = false;

                Array.from(state.watchedUnblockEmails).forEach(em => {
                    const st = items[em];
                    if (!st) return;
                    if (st.status === 'unblocked') {
                        state.watchedUnblockEmails.delete(em);
                        needTableReload = true;
                        const label = em.split('@')[0];
                        showToast(`🎉 ${label} ${t('unblockRecoveredToast')}`, 'success', 4800);
                        setTimeout(() => { reloadTableNow(); }, 2200);
                    } else if (st.status === 'timeout') {
                        state.watchedUnblockEmails.delete(em);
                        showToast(`${em.split('@')[0]}: ${t('unblockTimeoutToast')}`, 'error', 4800);
                    } else if (st.status === 'region_restricted' || st.status === 'tos_banned') {
                        state.watchedUnblockEmails.delete(em);
                        needTableReload = true;
                        showToast(st.message || st.reason || st.status, 'error', 5200);
                    }
                });

                activeList.forEach(em => state.watchedUnblockEmails.add(em));
                syncWatchingButtonBadges(activeList);

                if (needTableReload) {
                    await reloadTableNow();
                }
                if (activeList.length === 0 && state.watchedUnblockEmails.size === 0) {
                    PollRegistry.stop('unblockPoll');
                    state.unblockPollTimerId = null;
                }
            } catch (e) {
                console.debug('[unblockPoll]', e);
            }
        }, 3000);
    }

    async function doUnblockAccount(emailOrBtn) {
        const email = typeof emailOrBtn === 'string'
            ? emailOrBtn
            : (emailOrBtn && emailOrBtn.closest('tr') ? emailOrBtn.closest('tr').getAttribute('data-email') : '');
        if (!email) return;
        showToast(t('unblocking'), 'info');
        try {
            const resp = await apiRequest('/api/unblock', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'email=' + encodeURIComponent(email)
            });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const st = (resp.headers.get('X-Unblock-Status') || '').trim();
            const html = await resp.text();
            applyTbodyAndOOB(html);
            if (st === 'unblocked') {
                state.watchedUnblockEmails.delete(email);
                showToast(`🎉 ${email.split('@')[0]}: ${t('unblockAlreadyOk')}`, 'success', 4200);
                setTimeout(() => { reloadTableNow(); }, 2200);
            } else if (st === 'tos_banned' || st === 'region_restricted') {
                const reason = decodeURIComponent(resp.headers.get('X-Unblock-Reason') || st);
                showToast(`${email.split('@')[0]}: ${reason}`, 'error', 5200);
            } else {
                state.watchedUnblockEmails.add(email);
                startUnblockStatusPoll();
                showToast(t('unblockWatching'), 'success', 4000);
            }
        } catch (err) {
            showToast('Unblock failed: ' + err.message, 'error');
        }
    }

    async function recheckUnblockAccount(email) {
        if (!email) return;
        showToast(t('unblockChecking'), 'info');
        try {
            const resp = await apiRequest('/api/unblock/check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email: email, force_token: true })
            });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const res = await resp.json();
            await reloadTableNow();
            if (res.unblocked || res.status === 'unblocked') {
                state.watchedUnblockEmails.delete(email);
                showToast(`🎉 ${email.split('@')[0]} ${t('unblockRecoveredToast')}`, 'success', 4600);
            } else if (res.message) {
                showToast(res.message, 'error', 5200);
            } else {
                showToast(t('unblockStillBlocked'), 'error', 4800);
            }
        } catch (err) {
            showToast('Recheck failed: ' + err.message, 'error');
        }
    }

    async function copyUnblockUrl(email) {
        if (!email) return;
        showToast(t('unblockChecking'), 'info');
        try {
            const resp = await apiRequest('/api/unblock/check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email: email, force_token: false })
            });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const res = await resp.json();
            if (res.unblocked) {
                await reloadTableNow();
                showToast(`🎉 ${email.split('@')[0]}: ${t('unblockAlreadyOk')}`, 'success', 4200);
                return;
            }
            if (res.smart_url) {
                await copyText(res.smart_url, null);
                showToast(t('unblockUrlCopied'), 'success', 3200);
            } else {
                showToast(t('unblockUrlMissing'), 'error', 3600);
            }
        } catch (err) {
            showToast('Copy failed: ' + err.message, 'error');
        }
    }

    async function clearManualLock() {
        if (state.unlockInFlight) return;
        state.unlockInFlight = true;
        showToast(t('unlocking'), 'info');
        try {
            const resp = await apiRequest('/api/unlock', { method: 'POST' }, 15000);
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const html = await resp.text();
            applyTbodyAndOOB(html);
            const lockPill = document.getElementById('manual-lock-pill');
            if (lockPill && lockPill.parentNode) {
                lockPill.hidden = true;
            }
            await fetchRotationStatus();
            syncRotationOffBanner();
            showToast(t('unlockDone'), 'success');
        } catch (err) {
            showToast('Unlock failed: ' + err.message, 'error');
        } finally {
            state.unlockInFlight = false;
        }
    }

    async function doCycleTier(arg1, arg2) {
        let email = '';
        let nextTier = '';
        if (typeof arg1 === 'string') {
            email = arg1;
            nextTier = arg2 || 'PRO';
        } else {
            const btn = arg2 || (arg1 && arg1.currentTarget) || null;
            const row = btn ? btn.closest('tr.acc-row, tr.account-row') : null;
            if (!row) return;
            email = row.getAttribute('data-email') || '';
            const cur = (row.getAttribute('data-tier') || 'FREE').toUpperCase();
            nextTier = cur === 'PRO' ? 'FREE' : 'PRO';
        }
        if (!email) return;
        try {
            const resp = await apiRequest('/api/set_tier', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email: email, tier_override: nextTier })
            });
            const data = await resp.json();
            if (data && data.ok) {
                showToast(data.message || 'Tier updated', 'success');
                await fetchTableSafely();
            }
        } catch (err) {
            showToast('Tier update failed: ' + err.message, 'error');
        }
    }

    function getRotationModeLabel(mode) {
        const map = {
            gemini: 'rotGemini',
            ultra_only: 'rotUltra',
            pro_only: 'rotPro',
            opus_55: 'rotOpus',
            free_only: 'rotFree',
            off: 'rotOff'
        };
        return map[mode] ? t(map[mode]) : String(mode || '');
    }

    function getResumeRotationMode() {
        const saved = state.lastNonOffRotationMode || lsGet('hub_last_non_off_rot', '');
        if (saved && saved !== 'off' && ROTATION_MODES.includes(saved)) {
            return saved;
        }
        return 'gemini';
    }

    function formatRotationAuditTimestamp(epochSec) {
        const ts = Number(epochSec || 0);
        if (!Number.isFinite(ts) || ts <= 0) return '';
        const d = new Date(ts * 1000);
        const now = new Date();
        const hhmm = pad2(d.getHours()) + ':' + pad2(d.getMinutes());
        const sameDay = d.getFullYear() === now.getFullYear()
            && d.getMonth() === now.getMonth()
            && d.getDate() === now.getDate();
        if (sameDay) return hhmm;
        return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + hhmm;
    }

    function getRotationOffDismissKey() {
        const ts = state.rotationAudit ? Number(state.rotationAudit.updated_at || 0) : 0;
        return (Number.isFinite(ts) && ts > 0) ? String(ts) : '';
    }

    function resetRotationOffDismiss() {
        state.rotationOffSessionDismissed = false;
        state.rotationOffDismissedAt = '';
        lsSet('hub_rot_off_dismissed_at', '');
    }

    function dismissRotationOffBanner() {
        state.rotationOffSessionDismissed = true;
        const key = getRotationOffDismissKey();
        if (key !== '') {
            state.rotationOffDismissedAt = key;
            lsSet('hub_rot_off_dismissed_at', key);
        }
        syncRotationOffBanner();
    }

    function ensureRotationOffBanner() {
        let banner = document.getElementById('rotation-off-banner');
        if (banner) return banner;
        const tableWrap = getTableWrap();
        if (!tableWrap || !tableWrap.parentNode) return null;
        banner = document.createElement('div');
        banner.id = 'rotation-off-banner';
        banner.className = 'rotation-off-banner';
        banner.setAttribute('role', 'status');
        banner.hidden = true;

        const main = document.createElement('div');
        main.className = 'rotation-off-main';

        const badge = document.createElement('span');
        badge.className = 'rotation-off-badge';
        badge.textContent = 'OFF';
        main.appendChild(badge);

        const title = document.createElement('span');
        title.id = 'rotation-off-title';
        title.className = 'rotation-off-title';
        main.appendChild(title);

        const meta = document.createElement('span');
        meta.id = 'rotation-off-meta';
        meta.className = 'rotation-off-meta';
        main.appendChild(meta);

        const actions = document.createElement('div');
        actions.className = 'rotation-off-actions';

        const resumeBtn = document.createElement('button');
        resumeBtn.type = 'button';
        resumeBtn.id = 'btn-rotation-off-resume';
        resumeBtn.className = 'btn-rot-resume';
        resumeBtn.addEventListener('click', () => { resumeRotationFromBanner(); });
        actions.appendChild(resumeBtn);

        const dismissBtn = document.createElement('button');
        dismissBtn.type = 'button';
        dismissBtn.id = 'btn-rotation-off-dismiss';
        dismissBtn.className = 'btn-rot-dismiss';
        dismissBtn.textContent = '×';
        dismissBtn.setAttribute('aria-label', t('rotOffDismissTitle'));
        dismissBtn.title = t('rotOffDismissTitle');
        dismissBtn.addEventListener('click', () => { dismissRotationOffBanner(); });
        actions.appendChild(dismissBtn);

        banner.appendChild(main);
        banner.appendChild(actions);
        tableWrap.parentNode.insertBefore(banner, tableWrap);
        return banner;
    }

    function syncRotationOffBanner() {
        const rotSel = document.getElementById('btn-rotation-toggle');
        const curMode = rotSel ? (rotSel.getAttribute('data-mode') || rotSel.value || 'off') : 'off';
        const banner = ensureRotationOffBanner();
        if (!banner) return;
        const isOff = (curMode === 'off');
        const wasHidden = banner.hidden;
        if (!isOff) {
            if (state.rotationOffSessionDismissed || state.rotationOffDismissedAt) {
                resetRotationOffDismiss();
            }
        }
        const dismissKey = getRotationOffDismissKey();
        const hasDismissedPersistent = (dismissKey !== '' && state.rotationOffDismissedAt === dismissKey);
        const isDismissed = isOff && (state.rotationOffSessionDismissed || hasDismissedPersistent);
        banner.hidden = (!isOff || isDismissed);
        if (isOff) {
            const titleEl = document.getElementById('rotation-off-title');
            const metaEl = document.getElementById('rotation-off-meta');
            const resumeBtn = document.getElementById('btn-rotation-off-resume');
            const dismissBtn = document.getElementById('btn-rotation-off-dismiss');
            if (titleEl) titleEl.textContent = t('rotOffBannerTitle');
            const audit = state.rotationAudit || {};
            const tsText = formatRotationAuditTimestamp(audit.updated_at);
            if (metaEl) {
                metaEl.textContent = tsText || t('rotOffBannerSub');
            }
            if (resumeBtn) {
                const targetMode = getResumeRotationMode();
                resumeBtn.textContent = t('rotOffResumeBtn') + ' (' + getRotationModeLabel(targetMode) + ')';
                resumeBtn.disabled = Boolean(state.rotationInFlight);
            }
            if (dismissBtn) {
                dismissBtn.setAttribute('aria-label', t('rotOffDismissTitle'));
                dismissBtn.title = t('rotOffDismissTitle');
            }
        }
        if (wasHidden !== banner.hidden) {
            notifyNativeWindowHeight(getEffectiveRowCountForHeight());
            syncScrollbarGutter();
        }
    }

    async function fetchRotationStatus() {
        try {
            const resp = await apiRequest('/api/rotation-status', { cache: 'no-store' }, 15000);
            if (!resp.ok) return null;
            const cfg = await resp.json();
            if (cfg && typeof cfg === 'object') {
                state.rotationAudit = {
                    updated_by: String(cfg.updated_by || ''),
                    updated_at: Number(cfg.updated_at || 0)
                };
                const mode = ROTATION_MODES.includes(cfg.mode) ? cfg.mode : '';
                if (mode && mode !== 'off') {
                    state.lastNonOffRotationMode = mode;
                    lsSet('hub_last_non_off_rot', mode);
                }
                syncRotationOffBanner();
            }
            return cfg;
        } catch (_) {
            return null;
        }
    }

    function resumeRotationFromBanner() {
        if (state.rotationInFlight) return;
        const rotSel = document.getElementById('btn-rotation-toggle');
        if (!rotSel) return;
        const targetMode = getResumeRotationMode();
        if (state.tosRiskAcknowledged) {
            applyRotationMode(rotSel, targetMode, true, { skipUndoToast: true });
            return;
        }
        openConfirmModal(
            t('tosRotConfirmTitle'),
            t('tosRotConfirmBody'),
            () => applyRotationMode(rotSel, targetMode, true, { skipUndoToast: true }),
            {
                warning: true,
                okText: t('tosEnableRiskOk'),
                cancelText: t('tosKeepOffCancel')
            }
        );
    }

    function restoreRotationControlUI(el, mode) {
        if (!el) return;
        const safeMode = ROTATION_MODES.includes(mode) ? mode : 'off';
        el.setAttribute('data-mode', safeMode);
        if (el.tagName === 'SELECT') el.value = safeMode;
        el.className = 'hdr-select rot-' + safeMode;
        syncCustomSelect(el);
    }

    async function applyRotationMode(el, reqMode, acknowledgedRisk, extraOpts) {
        if (!el) return false;
        const prevMode = el.getAttribute('data-mode') || 'off';
        if (state.rotationInFlight) {
            restoreRotationControlUI(el, prevMode);
            return false;
        }
        const optCfg = (extraOpts && typeof extraOpts === 'object') ? extraOpts : {};
        state.rotationInFlight = true;
        el.disabled = true;
        syncCustomSelect(el);
        const resumeBtn = document.getElementById('btn-rotation-off-resume');
        if (resumeBtn) resumeBtn.disabled = true;

        try {
            const payload = { source: optCfg.source || 'web_header' };
            if (reqMode) payload.mode = reqMode;
            if (acknowledgedRisk) payload.tos_risk_acknowledged = true;
            const resp = await apiRequest('/api/toggle-rotation', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            }, 15000);
            let res = null;
            try { res = await resp.json(); } catch (err) { console.debug('[rotation] json parse:', err); }
            if (!resp.ok) {
                const detail = (res && (res.error || res.message)) ? String(res.error || res.message) : ('HTTP ' + resp.status);
                throw new Error(detail);
            }
            const mode = (res && ROTATION_MODES.includes(res.mode)) ? res.mode : 'off';
            if (acknowledgedRisk) state.tosRiskAcknowledged = true;
            state.rotationAudit = {
                updated_by: String((res && res.updated_by) || payload.source || 'web_header'),
                updated_at: Number((res && res.updated_at) || Math.floor(Date.now() / 1000))
            };
            if (prevMode !== 'off' && mode === 'off') {
                state.lastNonOffRotationMode = prevMode;
                lsSet('hub_last_non_off_rot', prevMode);
                resetRotationOffDismiss();
            } else if (mode !== 'off') {
                state.lastNonOffRotationMode = mode;
                lsSet('hub_last_non_off_rot', mode);
            }
            restoreRotationControlUI(el, mode);
            syncRotationOffBanner();
            if (prevMode !== 'off' && mode === 'off' && !optCfg.skipUndoToast) {
                showToast(t('rotOffUndoToast'), 'warning', 5000, {
                    actionText: t('rotUndoBtn'),
                    onAction: () => {
                        const freshEl = document.getElementById('btn-rotation-toggle') || el;
                        applyRotationMode(freshEl, prevMode, false, { skipUndoToast: true, source: 'web_header' });
                    }
                });
            }
            return true;
        } catch (err) {
            restoreRotationControlUI(el, prevMode);
            syncRotationOffBanner();
            showToast(t('rotUpdateFailed') + (err && err.message ? err.message : 'unknown error'), 'error', 4500);
            return false;
        } finally {
            state.rotationInFlight = false;
            el.disabled = false;
            syncCustomSelect(el);
            const freshResumeBtn = document.getElementById('btn-rotation-off-resume');
            if (freshResumeBtn) freshResumeBtn.disabled = false;
        }
    }

    async function onRotationModeChange(el) {
        if (!el) return;
        const prevMode = el.getAttribute('data-mode') || 'off';
        if (state.rotationInFlight) {
            restoreRotationControlUI(el, prevMode);
            return;
        }
        const reqMode = el.tagName === 'SELECT' ? el.value : '';
        if (prevMode === 'off' && reqMode && reqMode !== 'off') {
            el.value = 'off';
            syncCustomSelect(el);
            openConfirmModal(
                t('tosRotConfirmTitle'),
                t('tosRotConfirmBody'),
                () => applyRotationMode(el, reqMode, true),
                {
                    warning: true,
                    okText: t('tosEnableRiskOk'),
                    cancelText: t('tosKeepOffCancel')
                }
            );
            return;
        }
        await applyRotationMode(el, reqMode, false);
    }

    function renderContextMenuItems(menu) {
        if (!menu) return;
        const rows = [
            { act: 'switch', label: t('ctxSwitch') },
            { act: 'refresh', label: t('ctxRefresh') },
            { sep: true, blockedOnly: true },
            { act: 'unblock', label: t('ctxUnblock'), blockedOnly: true },
            { act: 'recheck-unblock', label: t('ctxRecheckUnblock'), blockedOnly: true },
            { act: 'copy-unblock-url', label: t('ctxCopyUnblockUrl'), blockedOnly: true },
            { sep: true },
            { act: 'tier', label: t('ctxToggleTier') },
            { act: 'export', label: t('ctxExport') },
            { act: 'delete', label: t('ctxDelete'), danger: true }
        ];
        menu.innerHTML = rows.map(item => {
            const bAttr = item.blockedOnly ? ' data-blocked-only="1"' : '';
            if (item.sep) return `<div class="ctx-sep"${bAttr}></div>`;
            const cls = 'ctx-item' + (item.danger ? ' ctx-item-danger' : '');
            return `<button type="button" class="${cls}" data-ctx="${item.act}"${bAttr}>${item.label}</button>`;
        }).join('');
        menu.setAttribute('data-lang', state.lang);
    }

    function openContextMenu(e, row) {
        const menu = document.getElementById('row-context-menu');
        if (!menu || !row) return;
        e.preventDefault();
        if (!menu.children.length || menu.getAttribute('data-lang') !== state.lang) {
            renderContextMenuItems(menu);
        }
        state.ctxTargetEmail = row.getAttribute('data-email') || '';
        const isBlocked = row.getAttribute('data-blocked') === '1';

        menu.querySelectorAll('[data-blocked-only="1"]').forEach(el => {
            el.hidden = !isBlocked;
        });

        menu.style.left = '0px';
        menu.style.top = '0px';
        menu.classList.add('show');
        menu.hidden = false;

        const rect = menu.getBoundingClientRect();
        const menuW = rect.width || 184;
        const menuH = rect.height || (isBlocked ? 280 : 240);
        const vw = document.documentElement.clientWidth;
        const vh = document.documentElement.clientHeight;
        const clampedX = Math.max(8, Math.min(e.clientX, vw - menuW - 8));
        const clampedY = Math.max(8, Math.min(e.clientY, vh - menuH - 8));
        menu.style.left = clampedX + 'px';
        menu.style.top = clampedY + 'px';
    }

    function closeContextMenu() {
        const menu = document.getElementById('row-context-menu');
        if (menu) {
            menu.classList.remove('show');
            menu.hidden = true;
        }
    }

    /* ------------------------------------------------------------
     * 8.5 Unified Custom Select Component (Zero-Blue Sharp Dropdown)
     * ------------------------------------------------------------ */
    let _openSelectState = null;

    function getCustomSelectPortal() {
        let portal = document.getElementById('ag-select-portal');
        if (!portal) {
            portal = document.createElement('div');
            portal.id = 'ag-select-portal';
            portal.className = 'ag-select-menu';
            portal.setAttribute('role', 'listbox');
            portal.hidden = true;
            document.body.appendChild(portal);
        }
        return portal;
    }

    function isCustomSelectOpenFor(selectId) {
        return Boolean(_openSelectState && _openSelectState.select && _openSelectState.select.id === selectId);
    }

    function closeCustomSelectMenu() {
        const portal = document.getElementById('ag-select-portal');
        if (portal) {
            portal.classList.remove('show');
            portal.hidden = true;
            portal.innerHTML = '';
        }
        if (_openSelectState && _openSelectState.trigger) {
            _openSelectState.trigger.classList.remove('is-open');
            _openSelectState.trigger.setAttribute('aria-expanded', 'false');
        }
        _openSelectState = null;
    }

    function copySelectVariantClasses(sel, trigger) {
        const keep = ['ag-select-trigger'];
        if (trigger.classList.contains('is-open')) keep.push('is-open');
        const clsList = Array.from(sel.classList || []);
        clsList.forEach(c => {
            if (c === 'ag-select-native') return;
            if (c === 'hdr-select' || c === 'flt-select' || c === 'neo-select' || c === 'filter-active' || c.startsWith('rot-')) {
                keep.push(c);
            }
        });
        trigger.className = keep.join(' ');
    }

    function syncCustomSelect(sel) {
        if (!sel || sel.tagName !== 'SELECT') return;
        let wrap = sel.closest('.ag-select-wrap');
        if (!wrap) {
            enhanceCustomSelect(sel);
            return;
        }
        sel.classList.add('ag-select-native');
        sel.setAttribute('tabindex', '-1');
        sel.setAttribute('aria-hidden', 'true');
        if (sel.id) wrap.setAttribute('data-for', sel.id);

        const trigger = wrap.querySelector('.ag-select-trigger');
        if (!trigger) return;
        copySelectVariantClasses(sel, trigger);
        trigger.disabled = Boolean(sel.disabled);
        if (sel.title) trigger.title = sel.title;
        const selectedOpt = sel.options && sel.selectedIndex >= 0 ? sel.options[sel.selectedIndex] : null;
        const labelEl = trigger.querySelector('.ag-select-label');
        if (labelEl) {
            labelEl.textContent = selectedOpt ? selectedOpt.textContent : '';
        }
        if (_openSelectState && _openSelectState.select === sel) {
            renderCustomSelectOptions(sel, trigger);
        }
    }

    function positionCustomSelectMenu(trigger, portal) {
        const rect = trigger.getBoundingClientRect();
        const vw = document.documentElement.clientWidth || window.innerWidth;
        const vh = document.documentElement.clientHeight || window.innerHeight;
        const minW = Math.max(Math.round(rect.width), 132);
        portal.style.minWidth = minW + 'px';
        portal.style.left = '0px';
        portal.style.top = '0px';
        portal.hidden = false;
        portal.classList.add('show');

        const mRect = portal.getBoundingClientRect();
        const menuW = Math.max(minW, Math.round(mRect.width || minW));
        const menuH = Math.round(mRect.height || 180);

        const spaceBelow = vh - rect.bottom - 8;
        const spaceAbove = rect.top - 8;
        let top = rect.bottom + 3;
        if (spaceBelow < menuH && spaceAbove > spaceBelow) {
            top = Math.max(8, rect.top - menuH - 3);
        } else {
            top = Math.min(rect.bottom + 3, Math.max(8, vh - menuH - 8));
        }

        let left = rect.left;
        if (left + menuW > vw - 8) {
            left = rect.right - menuW;
        }
        left = Math.max(8, Math.min(left, vw - menuW - 8));

        portal.style.left = Math.round(left) + 'px';
        portal.style.top = Math.round(top) + 'px';
    }

    function commitCustomSelectValue(sel, val) {
        const changed = sel.value !== val;
        sel.value = val;
        closeCustomSelectMenu();
        syncCustomSelect(sel);
        if (changed) {
            sel.dispatchEvent(new Event('change', { bubbles: true }));
        }
    }

    function renderCustomSelectOptions(sel, trigger) {
        const portal = getCustomSelectPortal();
        const curVal = sel.value;
        const opts = Array.from(sel.options || []);
        portal.innerHTML = '';
        opts.forEach((opt, idx) => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'ag-select-opt';
            btn.setAttribute('role', 'option');
            btn.setAttribute('data-value', opt.value);
            btn.setAttribute('data-idx', String(idx));
            const isSel = opt.value === curVal;
            const isUltra = opt.value === 'ultra_only' || opt.value === '20x_ultra';
            if (isSel) btn.classList.add('is-selected');
            if (isUltra) btn.classList.add('is-ultra-opt');
            btn.setAttribute('aria-selected', isSel ? 'true' : 'false');
            if (opt.disabled) btn.disabled = true;

            const txt = document.createElement('span');
            txt.className = 'ag-select-opt-text';
            txt.textContent = opt.textContent;
            btn.appendChild(txt);

            const chk = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            chk.setAttribute('class', 'ag-select-opt-check');
            chk.setAttribute('viewBox', '0 0 16 16');
            chk.setAttribute('fill', 'none');
            chk.setAttribute('stroke', 'currentColor');
            chk.setAttribute('stroke-width', '2.2');
            chk.setAttribute('aria-hidden', 'true');
            const path = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
            path.setAttribute('points', '3.5 8.5 6.8 11.8 12.8 4.8');
            chk.appendChild(path);
            btn.appendChild(chk);

            btn.addEventListener('click', (ev) => {
                ev.preventDefault();
                ev.stopPropagation();
                commitCustomSelectValue(sel, opt.value);
                if (trigger && trigger.focus) trigger.focus();
            });
            portal.appendChild(btn);
        });
        positionCustomSelectMenu(trigger, portal);
        const selBtn = portal.querySelector('.ag-select-opt.is-selected');
        if (selBtn && selBtn.scrollIntoView) {
            selBtn.scrollIntoView({ block: 'nearest' });
        }
    }

    function openCustomSelectMenu(sel, trigger) {
        if (!sel || !trigger || sel.disabled) return;
        if (_openSelectState && _openSelectState.select === sel) {
            closeCustomSelectMenu();
            return;
        }
        closeContextMenu();
        closeCustomSelectMenu();
        _openSelectState = {
            select: sel,
            trigger: trigger,
            focusIdx: Math.max(0, sel.selectedIndex)
        };
        trigger.classList.add('is-open');
        trigger.setAttribute('aria-expanded', 'true');
        renderCustomSelectOptions(sel, trigger);
    }

    function moveCustomSelectFocus(delta) {
        if (!_openSelectState) return;
        const portal = document.getElementById('ag-select-portal');
        if (!portal) return;
        const items = Array.from(portal.querySelectorAll('.ag-select-opt:not([disabled])'));
        if (!items.length) return;
        let idx = _openSelectState.focusIdx;
        if (idx < 0 || idx >= items.length) idx = 0;
        else idx = (idx + delta + items.length) % items.length;
        _openSelectState.focusIdx = idx;
        items.forEach((el, i) => el.classList.toggle('is-focused', i === idx));
        items[idx].scrollIntoView({ block: 'nearest' });
    }

    function enhanceCustomSelect(sel) {
        if (!sel || sel.tagName !== 'SELECT') return;
        let wrap = sel.closest('.ag-select-wrap');
        let trigger = wrap ? wrap.querySelector('.ag-select-trigger') : null;
        if (!wrap) {
            wrap = document.createElement('div');
            wrap.className = 'ag-select-wrap';
            if (sel.id) wrap.setAttribute('data-for', sel.id);
            sel.parentNode.insertBefore(wrap, sel);
            wrap.appendChild(sel);
        }
        if (!trigger) {
            trigger = document.createElement('button');
            trigger.type = 'button';
            trigger.className = 'ag-select-trigger';
            trigger.setAttribute('role', 'combobox');
            trigger.setAttribute('aria-haspopup', 'listbox');
            trigger.setAttribute('aria-expanded', 'false');

            const label = document.createElement('span');
            label.className = 'ag-select-label';
            trigger.appendChild(label);

            const chev = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            chev.setAttribute('class', 'ag-select-chevron');
            chev.setAttribute('viewBox', '0 0 12 12');
            chev.setAttribute('fill', 'none');
            chev.setAttribute('stroke', 'currentColor');
            chev.setAttribute('stroke-width', '1.8');
            chev.setAttribute('aria-hidden', 'true');
            const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
            poly.setAttribute('points', '2.5 4.2 6 7.8 9.5 4.2');
            chev.appendChild(poly);
            trigger.appendChild(chev);

            trigger.addEventListener('click', (ev) => {
                ev.preventDefault();
                ev.stopPropagation();
                const activeSel = wrap.querySelector('select');
                if (activeSel) openCustomSelectMenu(activeSel, trigger);
            });

            trigger.addEventListener('keydown', (ev) => {
                const activeSel = wrap.querySelector('select');
                if (!activeSel) return;
                if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
                    ev.preventDefault();
                    ev.stopPropagation();
                    if (!_openSelectState || _openSelectState.select !== activeSel) {
                        openCustomSelectMenu(activeSel, trigger);
                    } else {
                        moveCustomSelectFocus(ev.key === 'ArrowDown' ? 1 : -1);
                    }
                } else if (ev.key === 'Enter' || ev.key === ' ') {
                    ev.preventDefault();
                    ev.stopPropagation();
                    if (_openSelectState && _openSelectState.select === activeSel) {
                        const portal = document.getElementById('ag-select-portal');
                        const items = portal ? Array.from(portal.querySelectorAll('.ag-select-opt:not([disabled])')) : [];
                        const picked = items[_openSelectState.focusIdx] || portal.querySelector('.ag-select-opt.is-selected');
                        if (picked) {
                            commitCustomSelectValue(activeSel, picked.getAttribute('data-value') || '');
                        } else {
                            closeCustomSelectMenu();
                        }
                    } else {
                        openCustomSelectMenu(activeSel, trigger);
                    }
                } else if (ev.key === 'Tab') {
                    closeCustomSelectMenu();
                }
            });

            wrap.appendChild(trigger);
        }
        syncCustomSelect(sel);
    }

    function initAllCustomSelects() {
        document.querySelectorAll('select').forEach(sel => enhanceCustomSelect(sel));
    }

    function syncAllCustomSelects() {
        document.querySelectorAll('select').forEach(sel => syncCustomSelect(sel));
    }

    function handleContextAction(act) {
        const email = state.ctxTargetEmail;
        closeContextMenu();
        if (!email) return;
        const targetRow = getRows().find(r => r.getAttribute('data-email') === email);
        if (act === 'reauth') {
            doReauthAccount(email);
            return;
        }
        if (act === 'switch') {
            if (targetRow && targetRow.getAttribute('data-scope-missing') === '1') {
                showToast(t('scopeMissingWarn'), 'warning', 4500);
                doReauthAccount(email);
                return;
            }
            doSwitchAccount(email);
        }
        else if (act === 'refresh') refreshSingleAccount(email, false);
        else if (act === 'unblock') doUnblockAccount(email);
        else if (act === 'recheck-unblock') recheckUnblockAccount(email);
        else if (act === 'copy-unblock-url') copyUnblockUrl(email);
        else if (act === 'tier') {
            const row = getRows().find(r => r.getAttribute('data-email') === email);
            const cur = row ? (row.getAttribute('data-tier') || 'FREE').toUpperCase() : 'FREE';
            doCycleTier(email, cur === 'PRO' ? 'FREE' : 'PRO');
        } else if (act === 'export') {
            state.selectedEmails.clear();
            state.selectedEmails.add(email);
            doBatchExport();
        } else if (act === 'delete') {
            state.selectedEmails.clear();
            state.selectedEmails.add(email);
            doBatchDelete();
        }
    }

    /* ------------------------------------------------------------
     * 9. Reorder (Boundary-Safe) & Grip-Only Drag Sort
     * ------------------------------------------------------------ */
    let _reorderUnlockTimer = null;
    function setReorderLock(ms) {
        if (_reorderUnlockTimer) {
            clearTimeout(_reorderUnlockTimer);
            _reorderUnlockTimer = null;
        }
        state.isReordering = true;
        if (typeof ms === 'number' && ms > 0) {
            _reorderUnlockTimer = setTimeout(() => {
                _reorderUnlockTimer = null;
                state.isReordering = false;
            }, ms);
        }
    }

    async function saveCurrentAccountOrder() {
        setReorderLock(0);
        const tbody = getTbody();
        if (!tbody) {
            state.isReordering = false;
            return;
        }
        const rows = getRows();
        rows.forEach((r, idx) => {
            r.setAttribute('data-index', String(idx + 1));
            r.setAttribute('data-orig-idx', String(idx + 1));
            const numEl = r.querySelector('.row-num');
            if (numEl) numEl.textContent = String(idx + 1);
        });
        const body = rows.map(r => 'order[]=' + encodeURIComponent(r.getAttribute('data-email') || '')).join('&');
        state.defaultSort = 'default';
        state.currentSortMode = 'default';
        lsSet('hub_default_sort', 'default');
        updateSortHeaders();
        try {
            const resp = await apiRequest('/api/reorder', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: body
            }, 15000);
            if (resp.ok) showToast(t('reordered'), 'success');
        } catch (err) {
            showToast('Reorder failed: ' + err.message, 'error');
        } finally {
            setReorderLock(1200);
        }
    }

    function moveAccountRow(email, direction) {
        if (state.currentSortMode !== 'default') {
            showToast(t('reorderSortWarn'), 'warning');
            return;
        }
        const tbody = getTbody();
        if (!tbody) return;
        const rows = getRows();
        const idx = rows.findIndex(r => r.getAttribute('data-email') === email);
        if (idx === -1) return;
        const targetIdx = idx + direction;
        if (targetIdx < 0 || targetIdx >= rows.length) return;

        state.isReordering = true;
        if (direction < 0) tbody.insertBefore(rows[idx], rows[targetIdx]);
        else tbody.insertBefore(rows[targetIdx], rows[idx]);
        saveCurrentAccountOrder();
    }

    function pinAccountToTop(email) {
        if (state.currentSortMode !== 'default') {
            showToast(t('reorderSortWarn'), 'warning');
            return;
        }
        const tbody = getTbody();
        if (!tbody) return;
        const rows = getRows();
        const idx = rows.findIndex(r => r.getAttribute('data-email') === email);
        if (idx <= 0) return;
        state.isReordering = true;
        tbody.insertBefore(rows[idx], rows[0]);
        saveCurrentAccountOrder();
    }

    let _activePointerDrag = null;

    function clearDragIndicators() {
        getRows().forEach(r => {
            r.classList.remove('drag-over-top', 'drag-over-bottom', 'is-dragging');
            r.style.opacity = '';
        });
        const chip = document.getElementById('drag-ghost-chip');
        if (chip) chip.remove();
        document.body.classList.remove('is-row-dragging');
    }

    function cancelActivePointerDrag() {
        if (!_activePointerDrag) return;
        const ctx = _activePointerDrag;
        _activePointerDrag = null;
        if (ctx.rafId) cancelAnimationFrame(ctx.rafId);
        window.removeEventListener('pointermove', ctx.onMove, true);
        window.removeEventListener('pointerup', ctx.onUp, true);
        window.removeEventListener('pointercancel', ctx.onCancel, true);
        window.removeEventListener('blur', ctx.onCancel);
        window.removeEventListener('keydown', ctx.onKey, true);
        document.removeEventListener('visibilitychange', ctx.onVis);
        try {
            if (ctx.grip && ctx.grip.hasPointerCapture && ctx.grip.hasPointerCapture(ctx.pointerId)) {
                ctx.grip.releasePointerCapture(ctx.pointerId);
            }
        } catch (e) { console.debug('[drag] releasePointerCapture:', e); }
        clearDragIndicators();
        state.dragSrcRow = null;
        state.dragAllow = false;
        state.isReordering = false;
    }

    function initDragSort() {
        const tbody = getTbody();
        if (!tbody) return;
        cancelActivePointerDrag();

        getRows().forEach(row => {
            // 彻底移除 HTML5 DnD，杜绝 macOS WKWebView 偶发漏触发 dragend 导致卡死
            row.removeAttribute('draggable');
            row.ondragstart = null;
            row.ondragend = null;
            row.ondragover = null;
            row.ondragleave = null;
            row.ondrop = null;

            const grip = row.querySelector('.drag-grip, .drag-handle');
            if (!grip) return;
            grip.removeAttribute('draggable');
            grip.style.touchAction = 'none';
            grip.onpointerdown = function (e) {
                if (e.button !== 0) return;
                e.preventDefault();
                e.stopPropagation();

                if (state.currentSortMode !== 'default') {
                    state.currentSortMode = 'default';
                    updateSortHeaders();
                }

                cancelActivePointerDrag();
                if (_reorderUnlockTimer) {
                    clearTimeout(_reorderUnlockTimer);
                    _reorderUnlockTimer = null;
                }

                state.isReordering = true;
                state.dragSrcRow = row;
                row.classList.add('is-dragging');
                document.body.classList.add('is-row-dragging');

                const nameEl = row.querySelector('.acct-name');
                const labelText = nameEl ? nameEl.textContent.trim() : '';
                const vw = document.documentElement.clientWidth;
                const vh = document.documentElement.clientHeight;
                const chip = document.createElement('div');
                chip.id = 'drag-ghost-chip';
                chip.className = 'drag-ghost-chip';
                chip.style.maxWidth = Math.max(120, vw - 16) + 'px';
                const gripSpan = document.createElement('span');
                gripSpan.className = 'drag-ghost-grip';
                gripSpan.textContent = '⠿';
                const textSpan = document.createElement('span');
                textSpan.textContent = labelText;
                chip.appendChild(gripSpan);
                chip.appendChild(textSpan);
                document.body.appendChild(chip);
                const chipW = chip.offsetWidth || 140;
                const chipH = chip.offsetHeight || 26;
                chip.style.left = Math.max(8, Math.min(vw - chipW - 8, e.clientX + 14)) + 'px';
                chip.style.top = Math.max(8, Math.min(vh - chipH - 8, e.clientY - chipH / 2)) + 'px';

                const tableWrap = document.querySelector('.table-wrap');
                const ctx = {
                    grip: grip,
                    pointerId: e.pointerId,
                    srcRow: row,
                    targetRow: null,
                    insertBefore: true,
                    moved: false,
                    rafId: 0,
                    onMove: null,
                    onUp: null,
                    onCancel: null,
                    onKey: null,
                    onVis: null
                };

                function updateDropTarget(clientX, clientY) {
                    const curVw = document.documentElement.clientWidth;
                    const curVh = document.documentElement.clientHeight;
                    chip.style.maxWidth = Math.max(120, curVw - 16) + 'px';
                    chip.style.left = Math.max(8, Math.min(curVw - chip.offsetWidth - 8, clientX + 14)) + 'px';
                    chip.style.top = Math.max(8, Math.min(curVh - chip.offsetHeight - 8, clientY - chip.offsetHeight / 2)) + 'px';

                    if (tableWrap && tableWrap.scrollHeight > tableWrap.clientHeight) {
                        const wr = tableWrap.getBoundingClientRect();
                        if (clientY < wr.top + 32) {
                            tableWrap.scrollTop = Math.max(0, tableWrap.scrollTop - 10);
                        } else if (clientY > wr.bottom - 26) {
                            tableWrap.scrollTop = Math.min(tableWrap.scrollHeight, tableWrap.scrollTop + 10);
                        }
                    }

                    const visibleRows = getRows().filter(r => r.style.display !== 'none' && !r.hidden);
                    visibleRows.forEach(r => r.classList.remove('drag-over-top', 'drag-over-bottom'));
                    if (visibleRows.length === 0) {
                        ctx.targetRow = null;
                        return;
                    }
                    let chosen = visibleRows[visibleRows.length - 1];
                    let before = false;
                    for (let i = 0; i < visibleRows.length; i++) {
                        const rect = visibleRows[i].getBoundingClientRect();
                        if (clientY < rect.top + rect.height / 2) {
                            chosen = visibleRows[i];
                            before = true;
                            break;
                        }
                        if (clientY <= rect.bottom) {
                            chosen = visibleRows[i];
                            before = false;
                            break;
                        }
                    }
                    ctx.targetRow = chosen;
                    ctx.insertBefore = before;
                    if (chosen && chosen !== ctx.srcRow) {
                        chosen.classList.add(before ? 'drag-over-top' : 'drag-over-bottom');
                    }
                }

                function commitDrop() {
                    const src = ctx.srcRow;
                    const tgt = ctx.targetRow;
                    const before = ctx.insertBefore;
                    const didMove = ctx.moved && src && tgt && src !== tgt && src.parentNode === tbody && tgt.parentNode === tbody;
                    cancelActivePointerDrag();
                    let saved = false;
                    if (didMove) {
                        if (before) {
                            if (src.nextSibling !== tgt) {
                                tbody.insertBefore(src, tgt);
                                saved = true;
                                saveCurrentAccountOrder();
                            }
                        } else {
                            if (tgt.nextSibling !== src) {
                                tbody.insertBefore(src, tgt.nextSibling);
                                saved = true;
                                saveCurrentAccountOrder();
                            }
                        }
                    }
                    if (!saved) setReorderLock(800);
                }

                ctx.onMove = function (ev) {
                    if (!_activePointerDrag) return;
                    // 兜底：若系统丢弃 pointerup (左键已松开)，立即收口不卡死
                    if (typeof ev.buttons === 'number' && (ev.buttons & 1) === 0) {
                        commitDrop();
                        return;
                    }
                    if (Math.abs(ev.clientY - e.clientY) > 3 || Math.abs(ev.clientX - e.clientX) > 3) {
                        ctx.moved = true;
                    }
                    updateDropTarget(ev.clientX, ev.clientY);
                };
                ctx.onUp = function () {
                    commitDrop();
                };
                ctx.onCancel = function () {
                    cancelActivePointerDrag();
                };
                ctx.onKey = function (ev) {
                    if (ev.key === 'Escape') {
                        ev.preventDefault();
                        cancelActivePointerDrag();
                    }
                };
                ctx.onVis = function () {
                    if (document.hidden) cancelActivePointerDrag();
                };

                _activePointerDrag = ctx;
                try {
                    if (grip.setPointerCapture) grip.setPointerCapture(e.pointerId);
                } catch (err) { console.debug('[drag] setPointerCapture:', err); }
                window.addEventListener('pointermove', ctx.onMove, true);
                window.addEventListener('pointerup', ctx.onUp, true);
                window.addEventListener('pointercancel', ctx.onCancel, true);
                window.addEventListener('blur', ctx.onCancel);
                window.addEventListener('keydown', ctx.onKey, true);
                document.addEventListener('visibilitychange', ctx.onVis);
            };
        });
    }

    /* ------------------------------------------------------------
     * 10. Settings & Import Modals
     * ------------------------------------------------------------ */
    function openSettingsModal() {
        const el = document.getElementById('settings-modal') || document.getElementById('settings-modal-backdrop');
        if (!el) return;
        el.classList.add('show');
        el.hidden = false;
        loadSettingsToUI();
        syncScrollbarGutter();
        scheduleSyncScrollbarGutter();
    }

    function closeSettingsModal() {
        const el = document.getElementById('settings-modal') || document.getElementById('settings-modal-backdrop');
        if (el) {
            el.classList.remove('show');
            el.hidden = true;
        }
    }

    function toggleSettingsModal() {
        const el = document.getElementById('settings-modal') || document.getElementById('settings-modal-backdrop');
        if (el && el.classList.contains('show')) closeSettingsModal();
        else openSettingsModal();
    }

    function switchSettingsTab(tabName) {
        ['gemini', 'warmup', 'display', 'shortcuts'].forEach(tName => {
            const btn = document.getElementById('tab-btn-cfg-' + tName);
            const pane = document.getElementById('settings-pane-' + tName);
            if (btn) btn.classList.toggle('active', tName === tabName);
            if (pane) pane.style.display = tName === tabName ? 'block' : 'none';
        });
    }

    function hasRiskySettingsSelected() {
        const rotMode = document.getElementById('cfg-rot-mode') ? document.getElementById('cfg-rot-mode').value : 'off';
        const warmupChecked = document.getElementById('cfg-hourly-warmup') ? Boolean(document.getElementById('cfg-hourly-warmup').checked) : false;
        const autoRefEl = document.getElementById('cfg-auto-refresh-sec');
        const autoRefVal = autoRefEl ? parseInt(autoRefEl.value, 10) : 0;
        const bgUsage = document.getElementById('cfg-background-usage') ? Boolean(document.getElementById('cfg-background-usage').checked) : false;
        return (rotMode !== 'off') || warmupChecked || (Number.isFinite(autoRefVal) && autoRefVal > 0) || bgUsage;
    }

    function setTosBannerExpanded(expanded) {
        state.tosBannerExpanded = Boolean(expanded);
        updateSettingsTosBanner();
    }

    function updateSettingsTosBanner() {
        const risky = hasRiskySettingsSelected();
        const banner = document.getElementById('cfg-tos-banner');
        const safeRow = document.getElementById('cfg-tos-safe-row');
        const compactRow = document.getElementById('cfg-tos-compact-row');
        const warnBox = document.getElementById('cfg-tos-warn-box');
        const collapseBtn = document.getElementById('btn-tos-collapse');
        const ackCb = document.getElementById('cfg-tos-ack');
        const acked = Boolean(ackCb && ackCb.checked);
        const saveBtn = document.getElementById('btn-settings-save');
        const showFullWarn = risky && (!acked || state.tosBannerExpanded);
        const showCompact = risky && acked && !state.tosBannerExpanded;
        if (banner) banner.setAttribute('data-risk-active', risky ? '1' : '0');
        if (safeRow) safeRow.hidden = risky;
        if (compactRow) compactRow.hidden = !showCompact;
        if (warnBox) {
            warnBox.hidden = !showFullWarn;
            if (!showFullWarn) warnBox.classList.remove('is-pulse');
        }
        if (collapseBtn) collapseBtn.hidden = !acked;
        const gated = risky && !acked;
        if (saveBtn) {
            saveBtn.classList.toggle('is-risk-gated', gated);
            if (state.settingsLoading || state.settingsSaving) {
                saveBtn.disabled = true;
            }
        }
        syncScrollbarGutter();
        scheduleSyncScrollbarGutter();
    }

    function loadSettingsToUI() {
        const seq = ++state.settingsLoadSeq;
        state.settingsLoading = true;
        state.settingsLoadedRotMode = null;
        state.settingsRotModeDirty = false;
        const saveBtn = document.getElementById('btn-settings-save');
        if (saveBtn) {
            saveBtn.disabled = true;
            saveBtn.setAttribute('aria-busy', 'true');
        }

        const rotSel = document.getElementById('btn-rotation-toggle');
        const cfgRot = document.getElementById('cfg-rot-mode');
        if (cfgRot && rotSel) cfgRot.value = rotSel.getAttribute('data-mode') || 'off';

        const cfgMask = document.getElementById('cfg-mask-default');
        if (cfgMask) cfgMask.checked = state.isMasked;
        const cfgRefresh = document.getElementById('cfg-refresh-sec');
        if (cfgRefresh) cfgRefresh.value = String(state.refreshSec);
        const cfgHide = document.getElementById('cfg-hide-exhausted');
        if (cfgHide) cfgHide.checked = state.hideExhausted;
        const cfgTheme = document.getElementById('cfg-theme');
        if (cfgTheme) cfgTheme.value = state.theme;
        const cfgLang = document.getElementById('cfg-language') || document.getElementById('cfg-lang');
        if (cfgLang) cfgLang.value = state.langPref;
        const cfgPageSize = document.getElementById('cfg-page-size');
        if (cfgPageSize) cfgPageSize.value = String(getPageSize());
        const ackCbInit = document.getElementById('cfg-tos-ack');
        if (ackCbInit) ackCbInit.checked = Boolean(state.tosRiskAcknowledged);
        state.tosBannerExpanded = false;
        updateSettingsTosBanner();
        syncAllCustomSelects();

        apiRequest('/api/settings', { cache: 'no-store' }, 15000).then(r => r.ok ? r.json() : null).then(cfg => {
            if (seq !== state.settingsLoadSeq || !cfg) return;
            if (cfgRot && cfg.rotation_mode) cfgRot.value = cfg.rotation_mode;
            state.settingsLoadedRotMode = ROTATION_MODES.includes(cfg.rotation_mode)
                ? cfg.rotation_mode
                : (cfgRot ? cfgRot.value : 'off');
            state.settingsRotModeDirty = false;
            if (cfg.rotation_updated_by || cfg.rotation_updated_at) {
                state.rotationAudit = {
                    updated_by: String(cfg.rotation_updated_by || state.rotationAudit.updated_by || ''),
                    updated_at: Number(cfg.rotation_updated_at || state.rotationAudit.updated_at || 0)
                };
                syncRotationOffBanner();
            }
            const cfgStrat = document.getElementById('cfg-rot-strategy');
            if (cfgStrat && cfg.rotation_strategy) cfgStrat.value = cfg.rotation_strategy;
            const thrSel = document.getElementById('cfg-gemini-threshold');
            if (thrSel && cfg.gemini_threshold !== undefined) {
                const rawVal = Number(cfg.gemini_threshold);
                if (thrSel.tagName === 'INPUT') {
                    const pctVal = Number.isFinite(rawVal) ? (rawVal <= 1 ? Math.round(rawVal * 100) : Math.round(rawVal)) : 0;
                    thrSel.value = String(Math.max(0, Math.min(50, pctVal)));
                } else {
                    const matchOpt = Array.from(thrSel.options).find(o => Number(o.value) === rawVal);
                    if (matchOpt) thrSel.value = matchOpt.value;
                }
            }
            const cThrSel = document.getElementById('cfg-claude-threshold');
            if (cThrSel && cfg.claude_threshold !== undefined) {
                const rawC = Number(cfg.claude_threshold);
                if (cThrSel.tagName === 'INPUT') {
                    const pctC = Number.isFinite(rawC) ? (rawC <= 1 ? Math.round(rawC * 100) : Math.round(rawC)) : 0;
                    cThrSel.value = String(Math.max(0, Math.min(50, pctC)));
                } else {
                    const matchOpt = Array.from(cThrSel.options).find(o => Number(o.value) === rawC);
                    if (matchOpt) cThrSel.value = matchOpt.value;
                }
            }
            const sortSel = document.getElementById('cfg-default-sort');
            if (sortSel && cfg.default_sort) sortSel.value = cfg.default_sort;
            const warmupCb = document.getElementById('cfg-hourly-warmup');
            if (warmupCb) warmupCb.checked = Boolean(cfg.hourly_warmup);
            const warmupModel = document.getElementById('cfg-warmup-model');
            if (warmupModel && cfg.warmup_model) warmupModel.value = cfg.warmup_model === 'gemini_first' ? 'dual' : cfg.warmup_model;
            const warmupStagger = document.getElementById('cfg-warmup-stagger');
            if (warmupStagger && cfg.warmup_stagger_sec !== undefined) warmupStagger.value = String(cfg.warmup_stagger_sec);
            const bgUsage = document.getElementById('cfg-background-usage');
            if (bgUsage) bgUsage.checked = Boolean(cfg.background_usage_polling);
            const autoRefSel = document.getElementById('cfg-auto-refresh-sec');
            if (autoRefSel) autoRefSel.value = String(cfg.quota_stale_refresh_sec !== undefined ? cfg.quota_stale_refresh_sec : 0);
            if (cfgMask && cfg.account_mask !== undefined) cfgMask.checked = Boolean(cfg.account_mask);
            if (cfgHide && cfg.hide_exhausted !== undefined) cfgHide.checked = Boolean(cfg.hide_exhausted);
            if (cfgTheme && cfg.theme_mode !== undefined) cfgTheme.value = normalizeThemePref(cfg.theme_mode);
            if (cfgLang && cfg.language !== undefined) cfgLang.value = normalizeLangPref(cfg.language);
            if (cfgPageSize && cfg.page_size !== undefined) cfgPageSize.value = String(normalizePageSize(cfg.page_size));
            state.tosRiskAcknowledged = Boolean(cfg.tos_risk_acknowledged);
            if (ackCbInit) ackCbInit.checked = state.tosRiskAcknowledged;
            const fleetBadgesCb = document.getElementById('cfg-fleet-show-badges');
            if (fleetBadgesCb) fleetBadgesCb.checked = (cfg.fleet_show_badges_enabled !== undefined) ? Boolean(cfg.fleet_show_badges_enabled) : true;
            const fleetAntiCb = document.getElementById('cfg-fleet-anti-collision');
            if (fleetAntiCb) fleetAntiCb.checked = (cfg.fleet_anti_collision_enabled !== undefined) ? Boolean(cfg.fleet_anti_collision_enabled) : false;
            const updNotifyCb = document.getElementById('cfg-update-notify');
            if (updNotifyCb) updNotifyCb.checked = (cfg.update_notify_enabled !== undefined) ? Boolean(cfg.update_notify_enabled) : true;
            const autoUpdCb = document.getElementById('cfg-auto-update');
            if (autoUpdCb) autoUpdCb.checked = Boolean(cfg.auto_update_enabled);
            const fleetSlotBtn = document.getElementById('cfg-fleet-slot-btn');
            if (fleetSlotBtn) {
                const slotVal = String(cfg.fleet_node_slot || 'auto').toLowerCase();
                fleetSlotBtn.setAttribute('data-slot', slotVal);
                fleetSlotBtn.textContent = (slotVal === 'auto') ? (state.lang === 'en' ? 'Auto' : '自动') : ('#' + slotVal);
            }
            updateFleetSlotVisibility();
            updateSettingsTosBanner();
            syncAllCustomSelects();
            fetchUpdateStatus();
        }).catch(() => {}).finally(() => {
            if (seq !== state.settingsLoadSeq) return;
            state.settingsLoading = false;
            const btn = document.getElementById('btn-settings-save');
            if (btn) {
                btn.disabled = Boolean(state.settingsSaving);
                btn.removeAttribute('aria-busy');
            }
            updateSettingsTosBanner();
        });
    }

    function updateFleetSlotVisibility() {
        const badgesCb = document.getElementById('cfg-fleet-show-badges');
        const antiCb = document.getElementById('cfg-fleet-anti-collision');
        const fleetSlotBtn = document.getElementById('cfg-fleet-slot-btn');
        if (fleetSlotBtn) {
            fleetSlotBtn.hidden = !Boolean((badgesCb && badgesCb.checked) || (antiCb && antiCb.checked));
        }
    }

    function cycleFleetSlot() {
        const btn = document.getElementById('cfg-fleet-slot-btn');
        if (!btn) return;
        const order = ['auto', '1', '2', '3', '4'];
        const cur = String(btn.getAttribute('data-slot') || 'auto').toLowerCase();
        const next = order[(order.indexOf(cur) + 1) % order.length];
        btn.setAttribute('data-slot', next);
        btn.textContent = (next === 'auto') ? (state.lang === 'en' ? 'Auto' : '自动') : ('#' + next);
    }

    async function saveSettings() {
        if (state.settingsLoading) {
            showToast(t('settingsLoadingWait'), 'info');
            return;
        }
        if (state.settingsSaving) return;
        const rotMode = document.getElementById('cfg-rot-mode') ? document.getElementById('cfg-rot-mode').value : 'off';
        const gEl = document.getElementById('cfg-gemini-threshold');
        const gRaw = parseFloat(gEl ? gEl.value : '0');
        const gThreshold = (Number.isFinite(gRaw) && gRaw > 0)
            ? (gEl && gEl.tagName === 'INPUT' ? Number((Math.min(50, gRaw) / 100).toFixed(4)) : gRaw)
            : 0;
        const cEl = document.getElementById('cfg-claude-threshold');
        const cRaw = parseFloat(cEl ? cEl.value : '0');
        const cThreshold = (Number.isFinite(cRaw) && cRaw > 0)
            ? (cEl && cEl.tagName === 'INPUT' ? Number((Math.min(50, cRaw) / 100).toFixed(4)) : cRaw)
            : 0;
        const defaultSort = document.getElementById('cfg-default-sort') ? document.getElementById('cfg-default-sort').value : 'default';
        const hourlyWarmup = document.getElementById('cfg-hourly-warmup') ? Boolean(document.getElementById('cfg-hourly-warmup').checked) : false;
        const warmupModel = document.getElementById('cfg-warmup-model') ? document.getElementById('cfg-warmup-model').value : 'dual';
        const warmupStagger = parseInt(document.getElementById('cfg-warmup-stagger') ? document.getElementById('cfg-warmup-stagger').value : '60', 10);
        const bgUsage = document.getElementById('cfg-background-usage') ? Boolean(document.getElementById('cfg-background-usage').checked) : false;
        const fleetShowBadgesEnabled = document.getElementById('cfg-fleet-show-badges') ? Boolean(document.getElementById('cfg-fleet-show-badges').checked) : true;
        const fleetAntiCollisionEnabled = document.getElementById('cfg-fleet-anti-collision') ? Boolean(document.getElementById('cfg-fleet-anti-collision').checked) : false;
        const updateNotifyEnabled = document.getElementById('cfg-update-notify') ? Boolean(document.getElementById('cfg-update-notify').checked) : true;
        const autoUpdateEnabled = document.getElementById('cfg-auto-update') ? Boolean(document.getElementById('cfg-auto-update').checked) : false;
        const fleetSlotEl = document.getElementById('cfg-fleet-slot-btn');
        const fleetNodeSlot = fleetSlotEl ? String(fleetSlotEl.getAttribute('data-slot') || 'auto') : 'auto';
        const autoRefEl = document.getElementById('cfg-auto-refresh-sec');
        const autoRefreshSecVal = autoRefEl ? parseInt(autoRefEl.value, 10) : 0;
        const normAutoRefresh = Number.isFinite(autoRefreshSecVal) ? autoRefreshSecVal : 0;
        const refreshVal = parseInt(document.getElementById('cfg-refresh-sec') ? document.getElementById('cfg-refresh-sec').value : String(state.refreshSec), 10);
        const maskEl = document.getElementById('cfg-mask-default');
        const maskChecked = maskEl ? Boolean(maskEl.checked) : state.isMasked;
        const hideEx = document.getElementById('cfg-hide-exhausted') ? document.getElementById('cfg-hide-exhausted').checked : state.hideExhausted;
        const themeVal = normalizeThemePref(document.getElementById('cfg-theme') ? document.getElementById('cfg-theme').value : state.theme);
        const langEl = document.getElementById('cfg-language') || document.getElementById('cfg-lang');
        const langPref = normalizeLangPref(langEl ? langEl.value : state.langPref);
        const pageSizeEl = document.getElementById('cfg-page-size');
        const chosenPageSize = normalizePageSize(pageSizeEl ? pageSizeEl.value : getPageSize());
        const rotStrategy = document.getElementById('cfg-rot-strategy') ? document.getElementById('cfg-rot-strategy').value : 'highest-quota';

        const hasRisky = (rotMode !== 'off') || hourlyWarmup || (normAutoRefresh > 0) || bgUsage;
        const ackCb = document.getElementById('cfg-tos-ack');
        const ackChecked = ackCb ? Boolean(ackCb.checked) : false;
        if (hasRisky && !ackChecked) {
            updateSettingsTosBanner();
            const warnBox = document.getElementById('cfg-tos-warn-box');
            const bodyScroll = document.querySelector('#settings-modal .settings-body');
            if (bodyScroll) bodyScroll.scrollTop = 0;
            if (warnBox) {
                warnBox.classList.add('is-pulse');
                setTimeout(() => warnBox.classList.remove('is-pulse'), 1400);
            }
            showToast(t('tosAckRequired'), 'error', 4200);
            return;
        }
        state.tosRiskAcknowledged = hasRisky && ackChecked;

        state.defaultSort = defaultSort;
        state.currentSortMode = defaultSort;
        lsSet('hub_default_sort', defaultSort);
        updateSortHeaders();
        state.refreshSec = Number.isFinite(refreshVal) && refreshVal >= 0 ? refreshVal : 5;
        lsSet('hub_refresh_sec', String(state.refreshSec));
        setupAutoRefreshTimer();
        state.isMasked = maskChecked;
        lsSet('hub_account_mask', maskChecked ? '1' : '0');
        applyMask();
        state.hideExhausted = hideEx;
        lsSet('hub_hide_exhausted', hideEx ? '1' : '0');
        applyTheme(themeVal);
        applyLanguage(langPref, true);
        if (state.pageSize !== chosenPageSize) {
            state.pageSize = chosenPageSize;
            state.currentPage = 1;
        }
        lsSet('hub_page_size', String(chosenPageSize));
        document.documentElement.setAttribute('data-page-size', String(chosenPageSize));
        filterTable();

        const payload = {
            source: 'web_settings',
            rotation_strategy: rotStrategy,
            gemini_threshold: gThreshold,
            claude_threshold: cThreshold,
            default_sort: defaultSort,
            hourly_warmup: hourlyWarmup,
            warmup_model: warmupModel,
            warmup_stagger_sec: warmupStagger,
            background_usage_polling: bgUsage,
            fleet_show_badges_enabled: fleetShowBadgesEnabled,
            fleet_anti_collision_enabled: fleetAntiCollisionEnabled,
            fleet_sync_enabled: fleetAntiCollisionEnabled,
            fleet_node_slot: fleetNodeSlot,
            update_notify_enabled: updateNotifyEnabled,
            auto_update_enabled: autoUpdateEnabled,
            account_mask: maskChecked,
            theme_mode: themeVal === 'auto' ? 'system' : themeVal,
            language: langPref,
            page_size: chosenPageSize,
            quota_stale_refresh_sec: normAutoRefresh,
            hide_exhausted: state.hideExhausted,
            tos_risk_acknowledged: state.tosRiskAcknowledged
        };
        const baselineRot = state.settingsLoadedRotMode;
        const rotExplicitlyChanged = Boolean(state.settingsRotModeDirty && baselineRot !== null && rotMode !== baselineRot);
        if (rotExplicitlyChanged) {
            payload.mode = rotMode;
        }

        state.settingsSaving = true;
        const saveBtn = document.getElementById('btn-settings-save');
        if (saveBtn) saveBtn.disabled = true;
        try {
            const resp = await apiRequest('/api/settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            }, 15000);
            let savedData = null;
            try { savedData = await resp.json(); } catch (err) { console.debug('[settings] json parse:', err); }
            if (!resp.ok) {
                const detail = (savedData && (savedData.error || savedData.message)) ? String(savedData.error || savedData.message) : ('HTTP ' + resp.status);
                throw new Error(detail);
            }
            const rotBtn = document.getElementById('btn-rotation-toggle');
            const appliedRot = (savedData && ROTATION_MODES.includes(savedData.rotation_mode))
                ? savedData.rotation_mode
                : (rotExplicitlyChanged ? rotMode : (rotBtn ? (rotBtn.getAttribute('data-mode') || 'off') : 'off'));
            if (rotBtn && (rotExplicitlyChanged || (savedData && savedData.rotation_mode))) {
                restoreRotationControlUI(rotBtn, appliedRot);
            }
            if (rotExplicitlyChanged) {
                state.settingsLoadedRotMode = appliedRot;
                state.settingsRotModeDirty = false;
                state.rotationAudit = {
                    updated_by: String((savedData && savedData.rotation_updated_by) || 'web_settings'),
                    updated_at: Number((savedData && savedData.rotation_updated_at) || Math.floor(Date.now() / 1000))
                };
                if (appliedRot !== 'off') {
                    state.lastNonOffRotationMode = appliedRot;
                    lsSet('hub_last_non_off_rot', appliedRot);
                } else if (baselineRot && baselineRot !== 'off') {
                    state.lastNonOffRotationMode = baselineRot;
                    lsSet('hub_last_non_off_rot', baselineRot);
                    resetRotationOffDismiss();
                }
            }
            syncRotationOffBanner();
            closeSettingsModal();
            showToast(t('settingsSaved'), 'success');
        } catch (err) {
            showToast(t('settingsFailed') + (err && err.message ? err.message : 'unknown error'), 'error');
        } finally {
            state.settingsSaving = false;
            const freshBtn = document.getElementById('btn-settings-save');
            if (freshBtn) freshBtn.disabled = Boolean(state.settingsLoading);
        }
    }

    const _importState = {
        files: [],
        previewTimer: null,
        previewSeq: 0,
        lastPreview: null,
        dropBound: false
    };

    function formatImportBytes(bytes) {
        const n = Number(bytes) || 0;
        if (n < 1024) return n + ' B';
        if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
        return (n / (1024 * 1024)).toFixed(2) + ' MB';
    }

    function formatImportTypeLabel(fmt) {
        const isEn = state.lang === 'en';
        const map = {
            hub_backup: isEn ? 'Hub Backup' : 'Hub 备份',
            antigravity_tools_list: 'Antigravity Tools',
            antigravity_tools_single: 'Antigravity Tools',
            json_array: isEn ? 'JSON Array' : 'JSON 数组',
            single_object: isEn ? 'Single JSON' : '单账号 JSON',
            email_map: isEn ? 'Email Map' : '邮箱映射 JSON',
            jsonl: 'JSONL / NDJSON',
            csv_table: isEn ? 'CSV Table' : 'CSV 表格',
            tsv_table: isEn ? 'TSV Table' : 'TSV 表格',
            txt_lines: isEn ? 'Text Lines' : '逐行文本',
            multi_file: isEn ? 'Multi-File' : '多文件合并'
        };
        return map[fmt] || String(fmt || (isEn ? 'Auto' : '自动识别'));
    }

    function updateImportSubmitButtonLabel() {
        const btn = document.getElementById('btn-submit-json-import');
        if (!btn) return;
        const isEn = state.lang === 'en';
        const p = _importState.lastPreview;
        if (p && p.ok && p.valid_count > 0) {
            btn.textContent = isEn
                ? ('Import ' + p.valid_count + ' Account' + (p.valid_count > 1 ? 's' : ''))
                : ('解析合并入库 (' + p.valid_count + ')');
        } else {
            btn.textContent = isEn ? 'Parse & Merge Import' : '解析合并入库';
        }
    }

    function bindImportDropzone() {
        if (_importState.dropBound) return;
        const dz = document.getElementById('import-dropzone');
        if (!dz) return;
        _importState.dropBound = true;

        const stop = (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
        };
        ['dragenter', 'dragover'].forEach(evt => {
            dz.addEventListener(evt, (ev) => {
                stop(ev);
                dz.classList.add('is-dragover');
            });
        });
        ['dragleave', 'dragend'].forEach(evt => {
            dz.addEventListener(evt, (ev) => {
                stop(ev);
                if (!dz.contains(ev.relatedTarget)) {
                    dz.classList.remove('is-dragover');
                }
            });
        });
        dz.addEventListener('drop', (ev) => {
            stop(ev);
            dz.classList.remove('is-dragover');
            const dt = ev.dataTransfer;
            if (dt && dt.files && dt.files.length > 0) {
                ingestImportFiles(dt.files);
            }
        });
    }

    async function probeIdeImportSources() {
        const emailEl = document.getElementById('import-probe-email');
        const badgeEl = document.getElementById('import-probe-badge');
        const legacyRow = document.getElementById('import-legacy-row');
        const legacyText = document.getElementById('import-legacy-text');
        if (!emailEl) return;
        const isEn = state.lang === 'en';
        try {
            const resp = await apiRequest('/api/import/probe', { cache: 'no-store' }, 15000);
            if (!resp.ok) return;
            const info = await resp.json();
            if (info.ide_active_email) {
                emailEl.textContent = info.ide_active_email;
                emailEl.classList.remove('is-muted');
                if (badgeEl) {
                    badgeEl.hidden = false;
                    badgeEl.classList.remove('is-none');
                    badgeEl.textContent = info.already_in_hub
                        ? (isEn ? 'In Pool' : '已在池内')
                        : (isEn ? 'Ready' : '可同步');
                }
            } else {
                emailEl.textContent = isEn ? 'No active IDE account detected' : '未检测到活跃 IDE 登录账号';
                emailEl.classList.add('is-muted');
                if (badgeEl) {
                    badgeEl.hidden = false;
                    badgeEl.classList.add('is-none');
                    badgeEl.textContent = isEn ? 'None' : '未登录';
                }
            }
            if (legacyRow && legacyText) {
                const cnt = Number(info.legacy_tools_count || 0);
                if (cnt > 0) {
                    legacyText.textContent = isEn
                        ? ('Detected legacy Antigravity Tools (' + cnt + ')')
                        : ('检测到旧版 Antigravity Tools 目录 (' + cnt + ' 个账号)');
                    legacyRow.hidden = false;
                } else {
                    legacyRow.hidden = true;
                }
            }
        } catch (err) { console.debug('[import] probe failed:', err); }
    }

    function openImportModal() {
        const el = document.getElementById('import-modal') || document.getElementById('import-modal-backdrop');
        if (el) {
            el.classList.add('show');
            el.hidden = false;
            bindImportDropzone();
            probeIdeImportSources();
            syncScrollbarGutter();
            scheduleSyncScrollbarGutter();
        }
    }

    function closeImportModal() {
        const el = document.getElementById('import-modal') || document.getElementById('import-modal-backdrop');
        if (el) {
            el.classList.remove('show');
            el.hidden = true;
        }
        PollRegistry.stop('oauthPoll');
        state.oauthPollTimerId = null;
        const statusBox = document.getElementById('oauth-status-box');
        if (statusBox) {
            statusBox.hidden = true;
            statusBox.style.display = '';
        }
    }

    function cancelGoogleOAuth() {
        PollRegistry.stop('oauthPoll');
        state.oauthPollTimerId = null;
        state.currentOAuthUrl = '';
        state.currentOAuthState = '';
        const statusBox = document.getElementById('oauth-status-box');
        if (statusBox) {
            statusBox.hidden = true;
            statusBox.style.display = '';
        }
        showToast(state.lang === 'en' ? 'OAuth cancelled' : '已取消授权等待', 'info');
    }

    function switchImportTab(tabName) {
        const target = tabName === 'file' ? 'json' : tabName;
        ['oauth', 'sync', 'json'].forEach(tName => {
            const pane = document.getElementById('import-pane-' + tName)
                || (tName === 'json' ? document.getElementById('import-pane-file') : null);
            const active = (tName === target);
            if (pane) {
                pane.hidden = !active;
                pane.style.display = active ? '' : 'none';
            }
        });
        document.querySelectorAll('#import-modal .modal-tab').forEach(btn => {
            const dt = btn.getAttribute('data-tab') || '';
            btn.classList.toggle('active', dt === target);
        });
        if (target === 'sync') probeIdeImportSources();
        if (target === 'json') bindImportDropzone();
        syncScrollbarGutter();
        scheduleSyncScrollbarGutter();
    }

    async function doStartGoogleOAuth(isolated, btn) {
        const orig = btn ? btn.textContent : '';
        if (btn) btn.disabled = true;
        try {
            const resp = await apiRequest('/api/oauth/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ isolated: Boolean(isolated), open_browser: true })
            }, 60000);
            const data = await resp.json();
            if (!resp.ok || data.status !== 'ok') {
                showToast('OAuth error: ' + (data.message || resp.status), 'error');
                return;
            }
            state.currentOAuthUrl = data.auth_url;
            state.currentOAuthState = data.state;
            const statusBox = document.getElementById('oauth-status-box');
            const statusText = document.getElementById('oauth-status-text');
            if (statusBox) {
                statusBox.hidden = false;
                statusBox.style.display = '';
            }
            if (statusText) {
                statusText.textContent = state.lang === 'en' ? 'Waiting for OAuth callback...' : '等待浏览器授权回调...';
            }

            PollRegistry.start('oauthPoll', async () => {
                try {
                    const pResp = await apiRequest('/api/oauth/poll?state=' + encodeURIComponent(state.currentOAuthState), { cache: 'no-store' }, 15000);
                    if (!pResp.ok) return;
                    const pData = await pResp.json();
                    if (pData.status === 'success') {
                        PollRegistry.stop('oauthPoll');
                        state.oauthPollTimerId = null;
                        closeImportModal();
                        fetchTableSafely(false);
                        showToast(pData.message || ('Added ' + pData.email), 'success');
                    } else if (pData.status === 'error') {
                        PollRegistry.stop('oauthPoll');
                        state.oauthPollTimerId = null;
                        if (statusText) statusText.textContent = pData.message;
                        showToast(pData.message, 'error');
                    }
                } catch (e) {
                    console.debug('[oauthPoll]', e);
                }
            }, 1500);
        } catch (err) {
            showToast('OAuth failed: ' + err.message, 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                if (orig) btn.textContent = orig;
            }
        }
    }

    function copyCurrentOAuthUrl() {
        if (!state.currentOAuthUrl) return;
        copyText(state.currentOAuthUrl, null);
    }

    async function doSubmitManualOAuthCode(btn) {
        const input = document.getElementById('oauth-manual-code');
        const val = input ? input.value.trim() : '';
        if (!val) return;
        if (btn) btn.disabled = true;
        try {
            const resp = await apiRequest('/api/oauth/manual_code', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ code_or_url: val })
            }, 60000);
            const data = await resp.json();
            if (resp.ok && data.status === 'ok') {
                if (input) input.value = '';
                closeImportModal();
                fetchTableSafely();
                showToast(data.message || 'Imported', 'success');
            } else {
                showToast(data.message || 'Failed', 'error');
            }
        } catch (err) {
            showToast('Error: ' + err.message, 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    async function doSyncActiveAccount(btn) {
        if (btn) btn.disabled = true;
        try {
            const resp = await apiRequest('/api/ingest_active', { method: 'POST' }, 15000);
            const data = await resp.json();
            if (resp.ok && data.status === 'ok') {
                closeImportModal();
                fetchTableSafely();
                showToast(data.message || 'Synced', 'success');
            } else {
                showToast(data.message || 'Sync failed', 'error');
            }
        } catch (err) {
            showToast('Error: ' + err.message, 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    async function doImportLegacyTools(btn) {
        if (btn) btn.disabled = true;
        try {
            const resp = await apiRequest('/api/import/legacy_tools', { method: 'POST' }, 15000);
            const data = await resp.json();
            if (resp.ok && data.status === 'ok') {
                closeImportModal();
                fetchTableSafely();
                showToast(data.message || 'Migrated', 'success');
            } else {
                showToast(data.message || 'Migration failed', 'error');
            }
        } catch (err) {
            showToast('Error: ' + err.message, 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    function triggerImportFilePicker() {
        const input = document.getElementById('import-file-input');
        if (!input) return;
        input.value = '';
        input.click();
    }

    function renderImportFileChips() {
        const box = document.getElementById('import-file-chips');
        const clearBtn = document.getElementById('btn-clear-import');
        const ta = document.getElementById('import-text-input');
        const hasAny = _importState.files.length > 0 || Boolean(ta && ta.value.trim());
        if (clearBtn) clearBtn.hidden = !hasAny;
        if (!box) return;
        box.innerHTML = '';
        if (_importState.files.length === 0) {
            box.hidden = true;
            return;
        }
        box.hidden = false;
        _importState.files.forEach((f, idx) => {
            const chip = document.createElement('span');
            chip.className = 'import-file-chip';

            const nm = document.createElement('span');
            nm.className = 'import-file-chip-name';
            nm.textContent = f.name;
            nm.title = f.name;
            chip.appendChild(nm);

            const sz = document.createElement('span');
            sz.className = 'import-file-chip-size';
            sz.textContent = formatImportBytes(f.size);
            chip.appendChild(sz);

            const rm = document.createElement('button');
            rm.type = 'button';
            rm.className = 'import-file-chip-rm';
            rm.textContent = '×';
            rm.setAttribute('aria-label', 'Remove file');
            rm.addEventListener('click', (ev) => {
                ev.preventDefault();
                ev.stopPropagation();
                removeImportFile(idx);
            });
            chip.appendChild(rm);
            box.appendChild(chip);
        });
    }

    function removeImportFile(idx) {
        if (idx >= 0 && idx < _importState.files.length) {
            _importState.files.splice(idx, 1);
        }
        renderImportFileChips();
        scheduleImportPreview(0);
    }

    function clearImportInputs() {
        _importState.files = [];
        _importState.lastPreview = null;
        const ta = document.getElementById('import-text-input');
        if (ta) ta.value = '';
        const fi = document.getElementById('import-file-input');
        if (fi) fi.value = '';
        const pv = document.getElementById('import-preview-box');
        if (pv) {
            pv.hidden = true;
            pv.innerHTML = '';
            pv.classList.remove('is-valid', 'is-invalid');
        }
        renderImportFileChips();
        updateImportSubmitButtonLabel();
        syncScrollbarGutter();
    }

    function readSingleFileAsText(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = (e) => resolve(String((e.target && e.target.result) || ''));
            reader.onerror = () => reject(new Error('Failed to read ' + file.name));
            reader.readAsText(file, 'utf-8');
        });
    }

    async function ingestImportFiles(fileList) {
        const arr = Array.from(fileList || []);
        if (!arr.length) return;
        const isEn = state.lang === 'en';
        const MAX_TOTAL = 1900 * 1024;
        let currentTotal = _importState.files.reduce((acc, f) => acc + (f.size || 0), 0);

        for (const file of arr) {
            if (currentTotal + file.size > MAX_TOTAL) {
                showToast(
                    isEn ? ('File too large (max 2 MB total): ' + file.name) : ('文件总大小超出 2 MB 上限: ' + file.name),
                    'error'
                );
                continue;
            }
            try {
                const content = await readSingleFileAsText(file);
                if (content.indexOf('\u0000') !== -1) {
                    showToast(
                        isEn ? ('Binary file not supported: ' + file.name) : ('不支持二进制文件: ' + file.name),
                        'error'
                    );
                    continue;
                }
                const existingIdx = _importState.files.findIndex(x => x.name === file.name);
                const entry = { name: file.name, size: file.size, content: content };
                if (existingIdx >= 0) {
                    currentTotal -= _importState.files[existingIdx].size;
                    _importState.files[existingIdx] = entry;
                } else {
                    _importState.files.push(entry);
                }
                currentTotal += file.size;
            } catch (err) {
                showToast(err.message, 'error');
            }
        }
        renderImportFileChips();
        scheduleImportPreview(0);
    }

    function handleFileUpload(event) {
        const files = event && event.target && event.target.files ? event.target.files : null;
        if (!files || !files.length) return;
        ingestImportFiles(files);
    }

    function onImportTextInput() {
        renderImportFileChips();
        scheduleImportPreview(240);
    }

    function scheduleImportPreview(delayMs) {
        if (_importState.previewTimer) {
            clearTimeout(_importState.previewTimer);
            _importState.previewTimer = null;
        }
        const ta = document.getElementById('import-text-input');
        const text = ta ? ta.value.trim() : '';
        if (!text && _importState.files.length === 0) {
            _importState.lastPreview = null;
            const pv = document.getElementById('import-preview-box');
            if (pv) {
                pv.hidden = true;
                pv.innerHTML = '';
                pv.classList.remove('is-valid', 'is-invalid');
            }
            updateImportSubmitButtonLabel();
            syncScrollbarGutter();
            return;
        }
        _importState.previewTimer = setTimeout(() => {
            runImportPreview();
        }, delayMs);
    }

    function renderImportPreview(data) {
        const pv = document.getElementById('import-preview-box');
        if (!pv) return;
        _importState.lastPreview = data;
        updateImportSubmitButtonLabel();

        pv.innerHTML = '';
        pv.hidden = false;
        pv.classList.remove('is-valid', 'is-invalid');
        const isEn = state.lang === 'en';

        if (!data || !data.ok) {
            pv.classList.add('is-invalid');
            const errEl = document.createElement('div');
            errEl.textContent = (data && data.message) || (isEn ? 'No valid accounts recognized' : '未能识别出有效账号凭据');
            pv.appendChild(errEl);
            syncScrollbarGutter();
            return;
        }

        pv.classList.add('is-valid');
        const top = document.createElement('div');
        top.className = 'import-preview-top';

        const sum = document.createElement('span');
        sum.className = 'import-preview-summary';
        sum.textContent = isEn
            ? (data.valid_count + ' valid (' + data.add_count + ' new · ' + data.update_count + ' update)')
            : ('识别 ' + data.valid_count + ' 个账号：新增 ' + data.add_count + ' · 更新 ' + data.update_count);
        top.appendChild(sum);

        const fmt = document.createElement('span');
        fmt.className = 'import-preview-fmt';
        fmt.textContent = formatImportTypeLabel(data.detected_format);
        top.appendChild(fmt);
        pv.appendChild(top);

        if (Array.isArray(data.items) && data.items.length > 0) {
            const list = document.createElement('div');
            list.className = 'import-preview-list';
            data.items.slice(0, 12).forEach(item => {
                const pill = document.createElement('span');
                pill.className = 'import-preview-pill';
                const act = document.createElement('span');
                act.className = 'pill-act' + (item.action === 'update' ? ' is-upd' : '');
                act.textContent = item.action === 'update' ? (isEn ? 'UPD' : '更新') : (isEn ? 'NEW' : '新增');
                pill.appendChild(act);
                const em = document.createElement('span');
                em.textContent = item.email;
                pill.appendChild(em);
                list.appendChild(pill);
            });
            if (data.valid_count > 12) {
                const more = document.createElement('span');
                more.className = 'import-preview-pill';
                more.textContent = '+' + (data.valid_count - 12);
                list.appendChild(more);
            }
            pv.appendChild(list);
        }

        if (Array.isArray(data.warnings) && data.warnings.length > 0) {
            const warn = document.createElement('div');
            warn.className = 'import-preview-warn';
            warn.textContent = data.warnings.join(' · ');
            pv.appendChild(warn);
        }
        syncScrollbarGutter();
        scheduleSyncScrollbarGutter();
    }

    async function runImportPreview() {
        const ta = document.getElementById('import-text-input');
        const content = ta ? ta.value.trim() : '';
        if (!content && _importState.files.length === 0) return;
        const seq = ++_importState.previewSeq;
        try {
            const resp = await apiRequest('/api/import/preview', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    json_data: content,
                    files: _importState.files.map(f => ({ name: f.name, content: f.content }))
                })
            });
            if (seq !== _importState.previewSeq) return;
            const data = await resp.json();
            renderImportPreview(data);
        } catch (err) { console.debug('[import] preview:', err); }
    }

    async function doSubmitJsonImport(btn) {
        const ta = document.getElementById('import-text-input');
        const content = ta ? ta.value.trim() : '';
        const hasFiles = _importState.files.length > 0;
        if (!content && !hasFiles) {
            showToast(state.lang === 'en' ? 'Please choose files or paste backup content' : '请先选择文件或粘贴备份内容', 'error');
            return;
        }
        if (btn) btn.disabled = true;
        try {
            const resp = await apiRequest('/api/import', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    json_data: content,
                    files: _importState.files.map(f => ({ name: f.name, content: f.content }))
                })
            });
            const data = await resp.json();
            if (resp.ok && data.status === 'ok') {
                clearImportInputs();
                closeImportModal();
                fetchTableSafely();
                showToast(data.message || 'Imported', 'success');
            } else {
                showToast(data.message || 'Import failed', 'error');
            }
        } catch (err) {
            showToast('Import failed: ' + err.message, 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    async function doExportAccounts() {
        try {
            // POST-only contract: fetch('/api/export', { method: 'POST' })
            const resp = await apiRequest('/api/export', { method: 'POST' }, 15000);
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const blob = await resp.blob();
            const now = new Date();
            const ts = now.getFullYear() + pad2(now.getMonth() + 1) + pad2(now.getDate()) + '_' + pad2(now.getHours()) + pad2(now.getMinutes());
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'antigravity_accounts_backup_' + ts + '.json';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        } catch (err) {
            showToast('Export failed: ' + err.message, 'error');
        }
    }

    /* ------------------------------------------------------------
     * 11. Keyboard Navigation (J/K/Enter///?/F1/Esc)
     * ------------------------------------------------------------ */
    function clearKeyboardFocus() {
        if (!state.focusedEmail) return;
        state.focusedEmail = '';
        applyFocusHighlight();
    }

    function applyFocusHighlight() {
        const rows = getVisibleRows();
        rows.forEach(r => {
            const em = r.getAttribute('data-email') || '';
            const match = Boolean(state.focusedEmail && em === state.focusedEmail);
            r.classList.toggle('is-kbd-focus', match);
            r.classList.toggle('is-focused', match);
        });
    }

    function moveKeyboardFocus(delta) {
        const vis = getVisibleRows();
        if (vis.length === 0) return;
        let idx = vis.findIndex(r => (r.getAttribute('data-email') || '') === state.focusedEmail);
        if (idx === -1) idx = delta > 0 ? 0 : vis.length - 1;
        else idx = Math.max(0, Math.min(vis.length - 1, idx + delta));
        const target = vis[idx];
        state.focusedEmail = target.getAttribute('data-email') || '';
        applyFocusHighlight();
        target.scrollIntoView({ block: 'nearest' });
    }

    function onGlobalKeyDown(e) {
        const tag = e.target && e.target.tagName ? e.target.tagName.toUpperCase() : '';
        const inField = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (e.target && e.target.isContentEditable);

        if (e.key === 'Escape') {
            if (_openSelectState && _openSelectState.select) {
                const tr = _openSelectState.trigger;
                closeCustomSelectMenu();
                if (tr && tr.focus) tr.focus();
                return;
            }
            const menu = document.getElementById('row-context-menu');
            if (menu && menu.classList.contains('show')) { closeContextMenu(); return; }
            const helpEl = document.getElementById('help-modal');
            if (helpEl && helpEl.classList.contains('show')) { closeHelpModal(); return; }
            const confEl = document.getElementById('confirm-modal') || document.getElementById('neo-modal-backdrop');
            if (confEl && confEl.classList.contains('show')) { closeConfirmModal(false); return; }
            const impEl = document.getElementById('import-modal') || document.getElementById('import-modal-backdrop');
            if (impEl && impEl.classList.contains('show')) { closeImportModal(); return; }
            const setEl = document.getElementById('settings-modal') || document.getElementById('settings-modal-backdrop');
            if (setEl && setEl.classList.contains('show')) { closeSettingsModal(); return; }
            if (state.focusedEmail) { clearKeyboardFocus(); return; }
            if (inField && e.target.blur) e.target.blur();
            return;
        }

        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'f') {
            e.preventDefault();
            const si = getSearchInput();
            if (si) { si.focus(); si.select(); }
            return;
        }
        if ((e.metaKey || e.ctrlKey) && e.key === ',') {
            e.preventDefault();
            toggleSettingsModal();
            return;
        }
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'r') {
            e.preventDefault();
            triggerFullRefresh();
            return;
        }
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'd') {
            e.preventDefault();
            toggleMask();
            return;
        }

        if (inField) return;

        const confOpen = document.getElementById('confirm-modal') || document.getElementById('neo-modal-backdrop');
        if (confOpen && confOpen.classList.contains('show') && e.key === 'Enter') {
            e.preventDefault();
            closeConfirmModal(true);
            return;
        }

        if (e.key === '?' || e.key === 'F1') {
            e.preventDefault();
            const helpEl = document.getElementById('help-modal');
            if (helpEl && helpEl.classList.contains('show')) closeHelpModal();
            else if (!isAnyModalOpen()) openHelpModal();
            return;
        }

        if (isAnyModalOpen()) return;

        if (e.key === '/') {
            e.preventDefault();
            const si = getSearchInput();
            if (si) { si.focus(); si.select(); }
        } else if (e.key === 'j' || e.key === 'J' || e.key === 'ArrowDown') {
            e.preventDefault();
            moveKeyboardFocus(1);
        } else if (e.key === 'k' || e.key === 'K' || e.key === 'ArrowUp') {
            e.preventDefault();
            moveKeyboardFocus(-1);
        } else if (e.key === 'Enter' && state.focusedEmail) {
            e.preventDefault();
            const targetEm = state.focusedEmail;
            clearKeyboardFocus();
            doSwitchAccount(targetEm);
        } else if (e.key === 'r' || e.key === 'R') {
            e.preventDefault();
            triggerFullRefresh();
        } else if (e.key === 'm' || e.key === 'M') {
            e.preventDefault();
            toggleMask();
        } else if (e.key === 's' || e.key === 'S') {
            e.preventDefault();
            toggleSettingsModal();
        }
    }

    /* ------------------------------------------------------------
     * 12. DOM Event Delegation & Bootstrap
     * ------------------------------------------------------------ */
    function bindDelegatedEvents() {
        document.querySelectorAll('.btn-unblock[data-watching="1"]').forEach(btn => {
            const row = btn.closest('tr[data-email]');
            if (row) state.watchedUnblockEmails.add(row.getAttribute('data-email') || '');
        });
        if (state.watchedUnblockEmails.size > 0) {
            startUnblockStatusPoll();
        }
        document.addEventListener('mousedown', () => {
            if (state.focusedEmail) clearKeyboardFocus();
        });
        document.addEventListener('click', (e) => {
            if (_openSelectState && !e.target.closest('.ag-select-wrap') && !e.target.closest('#ag-select-portal')) {
                closeCustomSelectMenu();
            }
            const lbl = e.target.closest('label[for]');
            if (lbl) {
                const forId = lbl.getAttribute('for');
                const targetSel = forId ? document.getElementById(forId) : null;
                if (targetSel && targetSel.tagName === 'SELECT' && targetSel.classList.contains('ag-select-native')) {
                    const tr = targetSel.closest('.ag-select-wrap')?.querySelector('.ag-select-trigger');
                    if (tr) {
                        e.preventDefault();
                        tr.focus();
                        openCustomSelectMenu(targetSel, tr);
                        return;
                    }
                }
            }
            const menu = document.getElementById('row-context-menu');
            if (menu && menu.classList.contains('show') && !menu.contains(e.target)) {
                closeContextMenu();
            }

            const ctxBtn = e.target.closest('#row-context-menu [data-ctx]');
            if (ctxBtn) {
                handleContextAction(ctxBtn.getAttribute('data-ctx'));
                return;
            }

            const sortTh = e.target.closest('th.sortable[data-sort]');
            if (sortTh) {
                cycleColumnSort(sortTh.getAttribute('data-sort'));
                return;
            }

            const qact = e.target.closest('.qact-btn[data-act], .btn-reauth[data-act]');
            if (qact) {
                e.preventDefault();
                e.stopPropagation();
                const row = qact.closest('tr.acc-row, tr.account-row');
                const email = row ? row.getAttribute('data-email') : '';
                if (!email) return;
                const act = qact.getAttribute('data-act');
                if (act === 'refresh') refreshSingleAccount(email, false);
                else if (act === 'reauth' && !qact.getAttribute('onclick')) doReauthAccount(qact);
                return;
            }
        });

        document.addEventListener('change', (e) => {
            if (e.target && e.target.tagName === 'SELECT') {
                syncCustomSelect(e.target);
            }
            if (e.target && e.target.matches('.row-cb, .row-select-cb')) {
                onRowSelectChange(e.target);
                return;
            }
            if (e.target && e.target.id === 'cfg-tos-ack') {
                if (e.target.checked) state.tosBannerExpanded = false;
                updateSettingsTosBanner();
                return;
            }
            if (e.target && e.target.id === 'cfg-rot-mode') {
                state.settingsRotModeDirty = true;
            }
            if (e.target && e.target.matches('#cfg-rot-mode, #cfg-hourly-warmup, #cfg-auto-refresh-sec, #cfg-background-usage')) {
                updateSettingsTosBanner();
            }
        });

        document.addEventListener('contextmenu', (e) => {
            const row = e.target.closest('tr.acc-row, tr.account-row');
            if (row) openContextMenu(e, row);
        });

        const searchIn = getSearchInput();
        if (searchIn) {
            searchIn.addEventListener('input', () => {
                state.currentPage = 1;
                filterTable();
            });
        }

        const wrap = getTableWrap();
        if (wrap) {
            wrap.addEventListener('scroll', () => {
                closeContextMenu();
                closeCustomSelectMenu();
            }, { passive: true });
        }
        document.querySelectorAll('.settings-body, .modal-body').forEach(sc => {
            sc.addEventListener('scroll', closeCustomSelectMenu, { passive: true });
        });

        window.addEventListener('keydown', onGlobalKeyDown);
        window.addEventListener('focus', () => fetchTableSafely(false));
        window.addEventListener('pagehide', () => {
            PollRegistry.pauseAll();
        });
        window.addEventListener('pageshow', (ev) => {
            PollRegistry.resumeAll();
            if (ev && ev.persisted) fetchTableSafely(false);
        });
        window.addEventListener('resize', () => {
            closeContextMenu();
            closeCustomSelectMenu();
            scheduleSyncScrollbarGutter();
        }, { passive: true });

        if (typeof ResizeObserver !== 'undefined' && !_scrollbarResizeObserver) {
            _scrollbarResizeObserver = new ResizeObserver(() => {
                scheduleSyncScrollbarGutter();
            });
            const observeTargets = new Set();
            if (wrap) observeTargets.add(wrap);
            document.querySelectorAll('.settings-body, .modal-body, .import-body-content').forEach(el => {
                observeTargets.add(el);
            });
            observeTargets.forEach(el => _scrollbarResizeObserver.observe(el));
        }

        if (window.matchMedia) {
            const mq = window.matchMedia('(prefers-color-scheme: dark)');
            const onSysChange = () => { if (state.theme === 'auto') applyTheme('auto'); };
            if (mq.addEventListener) mq.addEventListener('change', onSysChange);
            else if (mq.addListener) mq.addListener(onSysChange);
        }
    }

    function bootstrap() {
        try {
            if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.hubResize) {
                document.documentElement.dataset.nativeApp = 'macos';
            }
        } catch (e) { console.debug('[bootstrap] nativeApp detect:', e); }
        initFromQueryAndStorage();
        initAllCustomSelects();
        applyTheme(state.theme);
        applyLanguage(state.langPref, true);
        bindDelegatedEvents();
        updateSortHeaders();
        filterTable();
        syncAllCustomSelects();
        const initRotSel = document.getElementById('btn-rotation-toggle');
        const initRotMode = initRotSel ? (initRotSel.getAttribute('data-mode') || initRotSel.value || 'off') : 'off';
        if (initRotMode && initRotMode !== 'off' && ROTATION_MODES.includes(initRotMode)) {
            state.lastNonOffRotationMode = initRotMode;
            lsSet('hub_last_non_off_rot', initRotMode);
        } else {
            state.lastNonOffRotationMode = lsGet('hub_last_non_off_rot', '');
        }
        syncRotationOffBanner();
        fetchRotationStatus();
        applyMask();
        initDragSort();
        startCountdownTicker();
        setupAutoRefreshTimer();
        syncScrollbarGutter();
        setTimeout(async () => {
            const info = await fetchUpdateStatus();
            if (!info || !info.checked_at) {
                setTimeout(() => { fetchUpdateStatus(); }, 3500);
            }
        }, 1200);
        PollRegistry.start('updateStatusPeriodic', () => fetchUpdateStatus(), 1800000);
        try {
            const modalParam = (new URLSearchParams(window.location.search).get('modal') || '').toLowerCase();
            if (modalParam === 'settings') openSettingsModal();
            else if (modalParam === 'import') openImportModal();
            else if (modalParam === 'help') openHelpModal();
        } catch (err) { console.debug('[bootstrap] modal param:', err); }
    }

    let _latestUpdateInfo = null;
    let _updatePollTimer = null;
    let _restartWaitTimer = null;
    let _updatePollNullStreak = 0;

    function renderUpdateUI(info) {
        if (!info || typeof info !== 'object') return;
        _latestUpdateInfo = info;
        const isEn = state.lang === 'en';
        const statusEl = document.getElementById('cfg-update-status');
        const applyBtn = document.getElementById('btn-apply-update');
        const checkBtn = document.getElementById('btn-check-update');
        const banner = document.getElementById('update-banner');
        const bannerText = document.getElementById('update-banner-text');
        const bannerApply = document.getElementById('btn-banner-update-now');
        const bannerNotes = document.getElementById('btn-banner-release-notes');

        const applySt = (info.apply && info.apply.state) ? String(info.apply.state) : 'idle';
        const isUpdating = ['checking', 'downloading', 'verifying', 'installing', 'restarting'].includes(applySt);
        const latestVer = String(info.latest_version || info.current_version || '');
        const avail = Boolean(info.update_available);
        const canSelf = Boolean(info.can_self_update);
        const notifyOn = (info.update_notify_enabled !== undefined) ? Boolean(info.update_notify_enabled) : true;
        const dismissedVer = String(info.dismissed_update_version || '');

        if (statusEl) {
            statusEl.classList.remove('is-avail', 'is-err');
            if (isUpdating) {
                statusEl.classList.add('is-avail');
                const pct = Number((info.apply && info.apply.progress_pct) || 0);
                statusEl.textContent = (info.apply && info.apply.message) || (isEn ? ('Updating (' + pct + '%)...') : ('正在更新 (' + pct + '%)...'));
            } else if (applySt === 'error') {
                statusEl.classList.add('is-err');
                statusEl.textContent = (info.apply && info.apply.error) || (isEn ? 'Update failed' : '更新失败');
            } else if (info.ok === false && info.error) {
                statusEl.classList.add('is-err');
                statusEl.textContent = isEn ? ('Check failed: ' + info.error) : ('检查失败: ' + info.error);
            } else if (avail) {
                statusEl.classList.add('is-avail');
                statusEl.textContent = isEn ? ('New version v' + latestVer + ' available') : ('发现新版本 v' + latestVer);
            } else if (info.checked_at) {
                statusEl.textContent = isEn ? 'Up to date' : '已是最新版本';
            } else {
                statusEl.textContent = isEn ? 'Ready to check' : '点击检查最新版本';
            }
        }

        if (applyBtn) {
            applyBtn.hidden = !(avail && !isUpdating);
            applyBtn.disabled = isUpdating;
            applyBtn.textContent = canSelf
                ? (isEn ? 'Update Now' : '立即更新')
                : (isEn ? 'Download' : '前往下载');
        }
        if (checkBtn) {
            checkBtn.disabled = isUpdating;
        }

        if (banner && bannerText) {
            const shouldShow = (isUpdating || (avail && notifyOn && dismissedVer !== latestVer));
            banner.hidden = !shouldShow;
            if (shouldShow) {
                if (isUpdating) {
                    bannerText.textContent = (info.apply && info.apply.message) || (isEn ? ('Updating to v' + latestVer + '...') : ('正在无缝升级至 v' + latestVer + '...'));
                } else {
                    bannerText.textContent = isEn
                        ? ('Update available: v' + latestVer + ' (current v' + (info.current_version || '') + ')')
                        : ('发现新版本 v' + latestVer + ' (当前 v' + (info.current_version || '') + ')');
                }
                if (bannerApply) {
                    bannerApply.hidden = isUpdating;
                    bannerApply.textContent = canSelf
                        ? (isEn ? 'Update Now' : '立即更新')
                        : (isEn ? 'Download' : '前往下载');
                }
                if (bannerNotes && info.release_url) {
                    bannerNotes.href = info.release_url;
                }
            }
        }
    }

    async function fetchUpdateStatus() {
        try {
            const resp = await apiRequest('/api/update/status', { cache: 'no-store' }, 15000);
            if (!resp.ok) return null;
            const info = await resp.json();
            renderUpdateUI(info);
            return info;
        } catch (_) {
            return null;
        }
    }

    async function checkHubUpdate(force) {
        const isEn = state.lang === 'en';
        const statusEl = document.getElementById('cfg-update-status');
        const checkBtn = document.getElementById('btn-check-update');
        if (statusEl) {
            statusEl.classList.remove('is-avail', 'is-err');
            statusEl.textContent = isEn ? 'Checking...' : '正在检查更新...';
        }
        if (checkBtn) checkBtn.disabled = true;
        try {
            const resp = await apiRequest('/api/update/check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ force: Boolean(force) })
            });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const info = await resp.json();
            renderUpdateUI(info);
            if (info.ok && info.update_available) {
                showToast(isEn ? ('New version v' + info.latest_version + ' available') : ('发现新版本 v' + info.latest_version), 'success');
            } else if (info.ok) {
                showToast(isEn ? 'Already on the latest version' : '当前已是最新版本', 'info');
            } else if (info.error) {
                showToast((isEn ? 'Update check failed: ' : '检查更新失败: ') + info.error, 'error');
            }
        } catch (err) {
            if (statusEl) {
                statusEl.classList.add('is-err');
                statusEl.textContent = (isEn ? 'Check failed: ' : '检查失败: ') + err.message;
            }
            showToast((isEn ? 'Update check failed: ' : '检查更新失败: ') + err.message, 'error');
        } finally {
            if (checkBtn) checkBtn.disabled = false;
        }
    }

    function waitForHubRestartAndReload(targetVer) {
        if (PollRegistry.has('restartWait')) return;
        const startTs = Date.now();
        PollRegistry.start('restartWait', async () => {
            if (Date.now() - startTs > 90000) {
                PollRegistry.stop('restartWait');
                _restartWaitTimer = null;
                return;
            }
            try {
                const resp = await apiRequest('/api/health', { cache: 'no-store' }, 5000);
                if (resp.ok) {
                    const data = await resp.json();
                    if (data && data.ok && (!targetVer || data.version === targetVer)) {
                        PollRegistry.stop('restartWait');
                        _restartWaitTimer = null;
                        window.location.reload();
                    }
                }
            } catch (err) {
                console.debug('[restartWait]', err);
            }
        }, 1200);
    }

    function pollUpdateProgress(targetVer) {
        PollRegistry.stop('updatePoll');
        _updatePollNullStreak = 0;
        PollRegistry.start('updatePoll', async () => {
            const info = await fetchUpdateStatus();
            if (!info) {
                _updatePollNullStreak += 1;
                if (_updatePollNullStreak >= 3) {
                    PollRegistry.stop('updatePoll');
                    _updatePollTimer = null;
                    _updatePollNullStreak = 0;
                    waitForHubRestartAndReload(targetVer);
                }
                return;
            }
            _updatePollNullStreak = 0;
            const st = (info.apply && info.apply.state) || 'idle';
            if (st === 'restarting') {
                PollRegistry.stop('updatePoll');
                _updatePollTimer = null;
                waitForHubRestartAndReload(targetVer);
            } else if (st === 'error' || st === 'idle') {
                PollRegistry.stop('updatePoll');
                _updatePollTimer = null;
                if (st === 'error' && info.apply && info.apply.error) {
                    showToast(info.apply.error, 'error', 5000);
                }
            }
        }, 800);
    }

    async function applyHubUpdate() {
        const isEn = state.lang === 'en';
        if (_latestUpdateInfo && _latestUpdateInfo.update_available && !_latestUpdateInfo.can_self_update && _latestUpdateInfo.release_url) {
            window.open(_latestUpdateInfo.release_url, '_blank', 'noopener,noreferrer');
            return;
        }
        try {
            const resp = await apiRequest('/api/update/apply', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({})
            }, 60000);
            const data = await resp.json();
            if (!resp.ok || !data.ok) {
                throw new Error((data && (data.error || data.message)) || ('HTTP ' + resp.status));
            }
            if (data.status) renderUpdateUI(data.status);
            const targetVer = (_latestUpdateInfo && _latestUpdateInfo.latest_version) || '';
            showToast(isEn ? 'Downloading and installing update...' : '正在下载并无缝更新，完成后将自动重启...', 'info', 4000);
            pollUpdateProgress(targetVer);
        } catch (err) {
            showToast((isEn ? 'Update failed: ' : '更新失败: ') + err.message, 'error', 5000);
        }
    }

    async function dismissUpdateBanner() {
        const ver = (_latestUpdateInfo && _latestUpdateInfo.latest_version) || '';
        const banner = document.getElementById('update-banner');
        if (banner) banner.hidden = true;
        try {
            await apiRequest('/api/update/dismiss', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ version: ver })
            }, 15000);
        } catch (err) {
            console.debug('[dismissUpdateBanner]', err);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bootstrap);
    } else {
        bootstrap();
    }

    /* ------------------------------------------------------------
     * 13. Public Hooks for Swift Wrapper & Inline HTML Handlers
     * ------------------------------------------------------------ */
    window.hubApp = {
        refresh: () => triggerFullRefresh(),
        focusSearch: () => { const si = getSearchInput(); if (si) { si.focus(); si.select(); } },
        openSettings: openSettingsModal,
        toggleMask: toggleMask,
        openHelp: openHelpModal,
        toggleHelp: () => {
            const el = document.getElementById('help-modal');
            if (el && el.classList.contains('show')) closeHelpModal();
            else openHelpModal();
        },
        setTheme: applyTheme,
        cycleTheme: cycleTheme,
        setLang: applyLanguage,
        resetFilters: resetAllFilters,
        syncScrollbarGutter: syncScrollbarGutter,
        syncSelects: syncAllCustomSelects
    };

    window.toggleMask = toggleMask;
    window.toggleAccountMask = toggleMask;
    window.cycleTheme = cycleTheme;
    window.triggerFullRefresh = triggerFullRefresh;
    window.doRefreshQuota = triggerFullRefresh;
    window.openSettingsModal = openSettingsModal;
    window.setTosBannerExpanded = setTosBannerExpanded;
    window.closeSettingsModal = closeSettingsModal;
    window.toggleSettingsModal = toggleSettingsModal;
    window.switchSettingsTab = switchSettingsTab;
    window.saveSettings = saveSettings;
    window.checkHubUpdate = checkHubUpdate;
    window.applyHubUpdate = applyHubUpdate;
    window.dismissUpdateBanner = dismissUpdateBanner;
    window.updateFleetSlotVisibility = updateFleetSlotVisibility;
    window.cycleFleetSlot = cycleFleetSlot;
    window.openImportModal = openImportModal;
    window.closeImportModal = closeImportModal;
    window.switchImportTab = switchImportTab;
    window.doStartGoogleOAuth = doStartGoogleOAuth;
    window.cancelGoogleOAuth = cancelGoogleOAuth;
    window.copyCurrentOAuthUrl = copyCurrentOAuthUrl;
    window.doSubmitManualOAuthCode = doSubmitManualOAuthCode;
    window.doSyncActiveAccount = doSyncActiveAccount;
    window.doImportLegacyTools = doImportLegacyTools;
    window.triggerImportFilePicker = triggerImportFilePicker;
    window.clearImportInputs = clearImportInputs;
    window.onImportTextInput = onImportTextInput;
    window.removeImportFile = removeImportFile;
    window.handleFileUpload = handleFileUpload;
    window.doSubmitJsonImport = doSubmitJsonImport;
    window.doExportAccounts = doExportAccounts;
    window.onRotationModeChange = onRotationModeChange;
    window.toggleRotation = onRotationModeChange;
    window.selectAutoRotation = onRotationModeChange;
    window.resumeRotationFromBanner = resumeRotationFromBanner;
    window.filterTable = filterTable;
    window.clearSearch = clearSearch;
    window.resetAllFilters = resetAllFilters;
    window.changePage = changePage;
    window.toggleSelectAll = toggleSelectAll;
    window.toggleMasterSelect = toggleSelectAll;
    window.clearSelection = clearSelection;
    window.clearAllSelections = clearSelection;
    window.onRowSelectChange = onRowSelectChange;
    window.doBatchRefresh = doBatchRefresh;
    window.doBatchExport = doBatchExport;
    window.doBatchDelete = doBatchDelete;
    window.doSwitch = doSwitchAccount;
    window.doSwitchAccount = doSwitchAccount;
    window.doReauthAccount = doReauthAccount;
    window.doUnblock = doUnblockAccount;
    window.doUnblockAccount = doUnblockAccount;
    window.recheckUnblock = recheckUnblockAccount;
    window.copyUnblockUrl = copyUnblockUrl;
    window.doCycleTier = doCycleTier;
    window.clearManualLock = clearManualLock;
    window.doUnlockProtection = clearManualLock;
    window.copyText = copyText;
    window.moveAccountRow = moveAccountRow;
    window.pinAccountToTop = pinAccountToTop;
    window.openHelpModal = openHelpModal;
    window.closeHelpModal = closeHelpModal;
    window.openConfirmModal = openConfirmModal;
    window.closeConfirmModal = closeConfirmModal;
    window.resolveConfirmModal = closeConfirmModal;
    window.cycleSort = cycleColumnSort;
    window.openNeoModal = openConfirmModal;
    window.closeNeoModal = closeConfirmModal;
    window.confirmNeoModal = () => closeConfirmModal(true);
})();
