// Progressive enhancement: every search form also works as a regular GET form.
(function () {
    'use strict';

    const DELAY_MS = 220;
    const PERSIAN_DIGITS = '۰۱۲۳۴۵۶۷۸۹';
    const digits = (value) => String(value).replace(/\d/g, (digit) => PERSIAN_DIGITS[digit]);
    const create = (tag, className, text) => {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined) element.textContent = text;
        return element;
    };
    const closeHandlers = new Set();

    function init(form) {
        const input = form.querySelector('.search-input');
        const clear = form.querySelector('.search-clear');
        const panel = form.querySelector('.search-panel');
        const quick = form.querySelector('[data-search-quick]');
        const results = form.querySelector('[data-search-results]');
        const all = form.querySelector('[data-search-all]');
        const heading = form.querySelector('[data-search-heading]');
        const feedback = form.querySelector('[data-search-feedback]');
        const status = form.querySelector('[data-search-status]');
        const list = form.querySelector('[role="listbox"]');
        if (!input || !clear || !panel || !quick || !results || !all) return;

        let controller;
        let timer;
        let generation = 0;
        let active = -1;
        let composing = false;
        let optionId = 0;
        const options = () => Array.from(panel.querySelectorAll('[role="option"]'))
            .filter((item) => !item.closest('[hidden]'));

        function select(index) {
            const items = options();
            active = items[index] ? index : -1;
            items.forEach((item, i) => item.setAttribute('aria-selected', String(i === active)));
            if (active < 0) {
                input.removeAttribute('aria-activedescendant');
                return;
            }
            const item = items[active];
            input.setAttribute('aria-activedescendant', item.id);
            // Scroll the suggestion surface, without shifting the page behind it.
            const bounds = item.getBoundingClientRect();
            const surface = panel.getBoundingClientRect();
            if (bounds.bottom > surface.bottom - 8) panel.scrollTop += bounds.bottom - surface.bottom + 8;
            if (bounds.top < surface.top + 8) panel.scrollTop -= surface.top - bounds.top + 8;
        }

        function invalidate() {
            generation += 1;
            clearTimeout(timer);
            controller?.abort();
            controller = null;
            panel.classList.remove('is-loading');
            list.removeAttribute('aria-busy');
        }

        function close() {
            invalidate();
            panel.hidden = true;
            input.setAttribute('aria-expanded', 'false');
            select(-1);
        }
        closeHandlers.add(close);

        function fitPanel() {
            if (panel.hidden) return;
            const viewport = window.visualViewport;
            const bottom = viewport ? viewport.offsetTop + viewport.height : window.innerHeight;
            const viewportLeft = viewport?.offsetLeft || 0;
            const viewportRight = viewportLeft + (viewport?.width || window.innerWidth);
            // The tablet header puts its actions on a different edge of the row.
            // Keep previews inside the visible viewport at every header layout.
            const formLeft = form.getBoundingClientRect().left;
            const panelWidth = panel.getBoundingClientRect().width;
            const left = Math.max(viewportLeft + 16, Math.min(formLeft, viewportRight - panelWidth - 16));
            panel.style.left = `${left - formLeft}px`;
            const room = bottom - panel.getBoundingClientRect().top - 12;
            panel.style.maxHeight = `${Math.max(100, Math.min(480, room))}px`;
        }

        function open() {
            closeHandlers.forEach((handler) => { if (handler !== close) handler(); });
            panel.hidden = false;
            input.setAttribute('aria-expanded', 'true');
            fitPanel();
        }

        function message(text) {
            feedback.textContent = text;
            feedback.hidden = !text;
            status.textContent = text;
        }

        function showQuick() {
            invalidate();
            results.replaceChildren();
            quick.hidden = false;
            all.hidden = true;
            heading.textContent = 'از دسته‌بندی‌ها شروع کنید';
            message(quick.children.length ? '' : 'نام محصول یا طعم دلخواهتان را بنویسید.');
            select(-1);
            open();
        }

        function addOption(url, className) {
            const option = create('a', `search-option ${className}`);
            option.href = url;
            option.id = `${input.id}-option-${optionId++}`;
            option.setAttribute('role', 'option');
            option.setAttribute('aria-selected', 'false');
            return option;
        }

        function render(data, query) {
            panel.classList.remove('is-loading');
            list.removeAttribute('aria-busy');
            results.replaceChildren();
            quick.hidden = true;
            heading.textContent = 'پیشنهادهای جستجو';

            if (data.products.length) {
                const group = create('div', 'search-product-options');
                group.setAttribute('role', 'group');
                group.setAttribute('aria-label', 'محصولات');
                for (const product of data.products) {
                    const option = addOption(product.url, 'search-product');
                    const thumbnail = create('span', 'search-product-image');
                    if (product.image) {
                        const image = create('img');
                        image.alt = '';
                        image.src = product.image;
                        image.addEventListener('error', () => { image.remove(); }, { once: true });
                        thumbnail.append(image);
                    }
                    const info = create('span', 'search-product-info');
                    info.append(create('span', 'search-product-title', product.title));
                    info.append(create('span', 'search-product-meta', product.category));
                    const price = create('span', 'search-product-price', `${product.price} تومان`);
                    if (product.in_stock === false) price.append(create('span', 'search-product-unavailable', 'ناموجود'));
                    option.append(thumbnail, info, price);
                    group.append(option);
                }
                results.append(group);
            }
            if (data.categories.length) {
                const group = create('div', 'search-category-options');
                group.setAttribute('role', 'group');
                group.setAttribute('aria-label', 'دسته‌بندی‌ها');
                for (const category of data.categories) {
                    const option = addOption(category.url, 'search-category');
                    option.append(create('span', '', category.title), create('span', 'search-product-meta', 'دسته‌بندی ←'));
                    group.append(option);
                }
                results.append(group);
            }

            message(!data.products.length && !data.categories.length
                ? `نتیجه‌ای برای «${query}» پیدا نشد. با کلمات کمتری امتحان کنید.` : '');
            all.hidden = data.total === 0;
            const url = new URL(form.action);
            url.searchParams.set('q', query);
            all.href = url.href;
            all.textContent = `مشاهده همه ${digits(data.total)} محصول ←`;
            status.textContent = data.total ? `${digits(data.total)} محصول پیدا شد.` : feedback.textContent;
            select(-1);
            fitPanel();
        }

        async function request(query, ticket) {
            if (ticket !== generation || document.activeElement !== input) return;
            controller = new AbortController();
            const url = new URL(form.dataset.suggestUrl, window.location.href);
            url.searchParams.set('q', query);
            try {
                const response = await fetch(url, { signal: controller.signal, headers: { Accept: 'application/json' } });
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                const data = await response.json();
                if (ticket !== generation || document.activeElement !== input || panel.hidden) return;
                render(data, query);
            } catch (error) {
                if (error.name === 'AbortError' || ticket !== generation || panel.hidden) return;
                panel.classList.remove('is-loading');
                list.removeAttribute('aria-busy');
                message('پیشنهادها در دسترس نیستند. برای جستجو Enter را بزنید.');
            }
        }

        function suggest() {
            invalidate();
            clear.hidden = !input.value;
            select(-1);
            if (composing) return;
            const query = input.value.trim().slice(0, 100);
            if (!query) return showQuick();
            results.replaceChildren();
            quick.hidden = true;
            all.hidden = true;
            message('در حال جستجو…');
            heading.textContent = 'پیشنهادهای جستجو';
            // Opening other forms invalidates their requests, never this form's request.
            open();
            panel.classList.add('is-loading');
            list.setAttribute('aria-busy', 'true');
            const ticket = generation;
            timer = setTimeout(() => request(query, ticket), DELAY_MS);
        }

        input.addEventListener('focus', suggest);
        input.addEventListener('input', suggest);
        input.addEventListener('compositionstart', () => { composing = true; invalidate(); });
        input.addEventListener('compositionend', () => { composing = false; suggest(); });
        input.addEventListener('keydown', (event) => {
            if (composing || event.isComposing) return;
            if (event.key === 'Escape' && !panel.hidden) {
                event.preventDefault();
                event.stopPropagation();
                close();
                return;
            }
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault();
                if (panel.hidden) { suggest(); return; }
                const items = options();
                if (!items.length) return;
                const step = event.key === 'ArrowDown' ? 1 : -1;
                select(active < 0 ? (step > 0 ? 0 : items.length - 1) : (active + step + items.length) % items.length);
            } else if (event.key === 'Enter' && !panel.hidden && active >= 0) {
                event.preventDefault();
                options()[active]?.click();
            }
        });
        form.addEventListener('submit', close);
        form.addEventListener('focusout', (event) => { if (!form.contains(event.relatedTarget)) close(); });
        document.addEventListener('pointerdown', (event) => { if (!form.contains(event.target)) close(); });
        window.addEventListener('resize', () => { if (!form.getClientRects().length) close(); else fitPanel(); });
        window.visualViewport?.addEventListener('resize', fitPanel);
        clear.hidden = !input.value;
        clear.addEventListener('click', () => {
            input.value = '';
            clear.hidden = true;
            input.focus();
            showQuick();
        });
    }

    document.querySelectorAll('.search-form[data-suggest-url]').forEach(init);
    // A real submit button remains available when JavaScript is disabled.
    const sortForm = document.querySelector('.search-sort-form');
    if (sortForm) {
        sortForm.classList.add('is-enhanced');
        sortForm.querySelector('select').addEventListener('change', () => sortForm.requestSubmit());
    }
    document.addEventListener('keydown', (event) => {
        if (event.isComposing || event.defaultPrevented) return;
        const typing = event.target instanceof Element
            && event.target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])');
        const shortcut = (event.key.toLowerCase() === 'k' && (event.ctrlKey || event.metaKey))
            || (event.key === '/' && !typing && !event.ctrlKey && !event.metaKey && !event.altKey);
        if (!shortcut) return;
        const forms = Array.from(document.querySelectorAll('.search-form'));
        const form = forms.find((item) => item.classList.contains('search-form--page'))
            || forms.find((item) => item.getClientRects().length);
        if (!form) return;
        event.preventDefault();
        form.querySelector('.search-input').focus();
    });
})();
