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
    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', () => {
            sidebar.classList.toggle('open');
            document.body.classList.toggle('mg-sidebar-open');
            if (sidebarOverlay) sidebarOverlay.classList.toggle('open');
        });
    }

    // Close sidebar on overlay click
    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', closeMgSidebar);
    }

    // Close sidebar when clicking outside (mobile)
    document.addEventListener('click', (e) => {
        if (sidebar && sidebar.classList.contains('open') &&
            !sidebar.contains(e.target) && !sidebarToggle.contains(e.target)) {
            closeMgSidebar();
        }
    });

    // Close sidebar when clicking a nav link
    document.querySelectorAll('.mg-nav a').forEach(link => {
        link.addEventListener('click', closeMgSidebar);
    });

    function closeMgSidebar() {
        if (sidebar) sidebar.classList.remove('open');
        if (document.body) document.body.classList.remove('mg-sidebar-open');
        if (sidebarOverlay) sidebarOverlay.classList.remove('open');
    }

    // ---------- User dropdown ----------
    const userBtn = document.getElementById('mgUserBtn');
    const userMenu = document.getElementById('mgUserMenu');
    if (userBtn && userMenu) {
        userBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            userMenu.classList.toggle('open');
        });
        document.addEventListener('click', (e) => {
            if (!userMenu.contains(e.target) && !userBtn.contains(e.target)) {
                userMenu.classList.remove('open');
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
        ctx.font = '500 11px Vazirmatn';
        ctx.textAlign = 'center';
        labels.forEach((l, i) => {
            const x = pad + i * ((w - pad * 2) / labels.length) + ((w - pad * 2) / labels.length) / 2;
            ctx.fillText(l, x, h - 8);
        });
    }

    // Draw charts if data present
    const dailyLabelsEl = document.getElementById('chart-daily-labels');
    const dailyValuesEl = document.getElementById('chart-daily-values');
    if (dailyLabelsEl && dailyValuesEl) {
        const labels = JSON.parse(dailyLabelsEl.textContent || '[]');
        const values = JSON.parse(dailyValuesEl.textContent || '[]');
        drawBarChart('chartDaily', labels, values, '#15803D');
    }

    const monthlyLabelsEl = document.getElementById('chart-monthly-labels');
    const monthlyValuesEl = document.getElementById('chart-monthly-values');
    if (monthlyLabelsEl && monthlyValuesEl) {
        const labels = JSON.parse(monthlyLabelsEl.textContent || '[]');
        const values = JSON.parse(monthlyValuesEl.textContent || '[]');
        drawBarChart('chartMonthly', labels, values, '#b45309');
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
