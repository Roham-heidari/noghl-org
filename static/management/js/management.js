// ============================================================
// TATLI DANE — Management Dashboard JavaScript
// RTL | Sidebar | User Dropdown | Charts | Auto-dismiss alerts
// ============================================================

(function () {
    'use strict';

    // ---------- Sidebar toggle (mobile) ----------
    const sidebarToggle = document.getElementById('mgSidebarToggle');
    const sidebar = document.querySelector('.mg-sidebar');
    const sidebarOverlay = document.querySelector('.mg-sidebar-overlay');
    const sidebarQuery = window.matchMedia('(max-width: 1023px)');
    let sidebarScrollPosition = 0;
    function syncSidebarAccess() {
        if (sidebar) sidebar.inert = sidebarQuery.matches && !sidebar.classList.contains('open');
    }
    syncSidebarAccess();
    sidebarQuery.addEventListener('change', () => { closeMgSidebar(); syncSidebarAccess(); });
    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', () => {
            if (sidebar.classList.contains('open')) { closeMgSidebar(); return; }
            sidebarScrollPosition = window.scrollY;
            document.body.style.top = `-${sidebarScrollPosition}px`;
            sidebar.classList.add('open');
            document.body.classList.add('mg-sidebar-open');
            if (sidebarOverlay) sidebarOverlay.classList.add('open');
            sidebarToggle.setAttribute('aria-expanded', 'true');
            syncSidebarAccess();
            sidebar.querySelector('button, a')?.focus({ preventScroll: true });
        });
    }

    // Close sidebar on overlay click
    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', closeMgSidebar);
    }

    // Close sidebar when clicking outside (mobile)
    document.addEventListener('click', (e) => {
        if (sidebar && sidebar.classList.contains('open') &&
            !sidebar.contains(e.target) && !sidebarToggle?.contains(e.target)) {
            closeMgSidebar();
        }
    });

    // Close sidebar when clicking a nav link
    document.querySelectorAll('.mg-nav a').forEach(link => {
        link.addEventListener('click', closeMgSidebar);
    });

    function closeMgSidebar() {
        const wasOpen = sidebar?.classList.contains('open');
        if (sidebar) sidebar.classList.remove('open');
        if (document.body) document.body.classList.remove('mg-sidebar-open');
        if (sidebarOverlay) sidebarOverlay.classList.remove('open');
        sidebarToggle?.setAttribute('aria-expanded', 'false');
        if (wasOpen) {
            document.body.style.top = '';
            window.scrollTo({ top: sidebarScrollPosition, behavior: 'instant' });
            sidebarToggle?.focus({ preventScroll: true });
        }
        syncSidebarAccess();
    }
    sidebar?.querySelector('.mg-sidebar-close')?.addEventListener('click', closeMgSidebar);
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape') closeMgSidebar();
        if (e.key !== 'Tab' || !sidebar?.classList.contains('open')) return;
        const controls = [...sidebar.querySelectorAll('a, button')].filter(el => el.getClientRects().length && !el.disabled);
        const first = controls[0], last = controls[controls.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    });

    // ---------- User dropdown ----------
    const userBtn = document.getElementById('mgUserBtn');
    const userMenu = document.getElementById('mgUserMenu');
    if (userBtn && userMenu) {
        userBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            const open = userBtn.parentElement.classList.toggle('open');
            userBtn.setAttribute('aria-expanded', String(open));
        });
        document.addEventListener('click', (e) => {
            if (!userMenu.contains(e.target) && !userBtn.contains(e.target)) {
                userBtn.parentElement.classList.remove('open');
                userBtn.setAttribute('aria-expanded', 'false');
            }
        });
        document.addEventListener('keydown', e => {
            if (e.key === 'Escape' && userBtn.parentElement.classList.contains('open')) {
                userBtn.parentElement.classList.remove('open');
                userBtn.setAttribute('aria-expanded', 'false');
                userBtn.focus();
            }
        });
    }

    // ---------- Auto-dismiss alerts ----------
    setTimeout(() => {
        document.querySelectorAll('.alert, .mg-alert').forEach(el => {
            el.style.opacity = '0';
            el.style.transform = 'translateY(-10px)';
            setTimeout(() => el.remove(), 300);
        });
    }, 5000);

    // ---------- Confirm deletes ----------
    document.querySelectorAll('[data-confirm]').forEach(el => {
        el.addEventListener('click', (e) => {
            if (!confirm(el.getAttribute('data-confirm') || 'مطمئن هستید؟')) {
                e.preventDefault();
            }
        });
    });

    // ---------- Simple bar charts (canvas fallback) ----------
    function drawBarChart(canvasId, labels, values, color) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        const ctx = canvas.getContext('2d');
        const dpr = window.devicePixelRatio || 1;
        const rect = canvas.getBoundingClientRect();
        if (!rect.width || !rect.height || !labels.length) return;
        canvas.width = rect.width * dpr;
        canvas.height = rect.height * dpr;
        ctx.scale(dpr, dpr);
        const w = rect.width, h = rect.height;
        const pad = 40;
        const max = Math.max(...values, 1);
        const barW = (w - pad * 2) / labels.length * 0.6;
        ctx.clearRect(0, 0, w, h);
        values.forEach((v, i) => {
            const bh = (v / max) * (h - pad - 24);
            const x = pad + i * ((w - pad * 2) / labels.length) + ((w - pad * 2) / labels.length - barW) / 2;
            const y = h - pad - bh;
            ctx.fillStyle = color;
            ctx.fillRect(x, y, barW, bh);
            ctx.fillStyle = '#7a6f66';
            ctx.font = '700 11px Vazirmatn';
            ctx.textAlign = 'center';
            ctx.fillText(Math.round(v), x + barW / 2, y - 8);
        });
        ctx.fillStyle = '#7a6f66';
        ctx.font = '500 12px Vazirmatn';
        ctx.textAlign = 'center';
        const labelStep = Math.max(1, Math.ceil(labels.length / Math.max(2, Math.floor(w / 70))));
        labels.forEach((l, i) => {
            if (i % labelStep !== 0 && i !== labels.length - 1) return;
            const x = pad + i * ((w - pad * 2) / labels.length) + ((w - pad * 2) / labels.length) / 2;
            ctx.fillText(l, x, h - 8);
        });
    }

    // Draw charts if data present
    for (const [period, canvasId, color] of [['daily', 'chartDaily', '#15803D'], ['monthly', 'chartMonthly', '#b45309']]) {
        const labelsEl = document.getElementById(`chart-${period}-labels`);
        const valuesEl = document.getElementById(`chart-${period}-values`);
        const canvas = document.getElementById(canvasId);
        if (!labelsEl || !valuesEl || !canvas) continue;
        const labels = JSON.parse(labelsEl.textContent || '[]');
        const values = JSON.parse(valuesEl.textContent || '[]').map(Number);
        const draw = () => drawBarChart(canvasId, labels, values, color);
        draw();
        if ('ResizeObserver' in window) new ResizeObserver(draw).observe(canvas.parentElement);
        else window.addEventListener('resize', draw);
        document.fonts?.ready.then(draw);
    }

    // ---------- Theme toggle (dark / light mode) ----------
    (function () {
        const html = document.documentElement;
        const key = 'td-theme';
        const saved = localStorage.getItem(key);
        const systemDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
        const isDark = saved === 'dark' || (saved === null && systemDark);
        if (isDark) html.classList.add('dark-mode');

        const btn = document.getElementById('themeToggle');
        if (btn) {
            const updateIcon = function () {
                btn.innerHTML = html.classList.contains('dark-mode')
                    ? '<i class="fa-solid fa-sun"></i>'
                    : '<i class="fa-regular fa-moon"></i>';
            };
            btn.addEventListener('click', function () {
                html.classList.toggle('dark-mode');
                const dark = html.classList.contains('dark-mode');
                localStorage.setItem(key, dark ? 'dark' : 'light');
                updateIcon();
            });
            updateIcon();
        }
    })();
})();
