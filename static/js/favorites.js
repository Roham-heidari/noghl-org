(() => {
    const forms = document.querySelectorAll('.favorite-form');
    const list = document.querySelector('[data-favorites-list]');
    if (!forms.length && !list) return;

    const status = document.createElement('div');
    status.className = 'favorite-status';
    status.setAttribute('role', 'status');
    document.body.append(status);
    let timeout;

    function announce(message) {
        clearTimeout(timeout);
        status.textContent = message;
        timeout = setTimeout(() => { status.textContent = ''; }, 3000);
    }

    function removeCard(form) {
        const card = form.closest('.product-card');
        const neighbor = card.nextElementSibling || card.previousElementSibling;
        const focused = card.contains(document.activeElement);
        card.remove();
        if (!neighbor) document.querySelector('.favorites-empty').hidden = false;
        if (focused) {
            const target = neighbor?.querySelector('.favorite-toggle') || document.querySelector('.favorites-page .btn');
            target.focus();
        }
    }

    async function update(form, buttons) {
        try {
            const response = await fetch(form.action, {
                method: 'POST', body: new FormData(form), headers: { Accept: 'application/json' },
            });
            if (!response.ok) throw new Error();
            const { saved, message } = await response.json();
            for (const button of buttons) {
                button.setAttribute('aria-pressed', String(saved));
                button.title = saved ? 'حذف از علاقه‌مندی‌ها' : 'افزودن به علاقه‌مندی‌ها';
                button.form.elements.intent.value = saved ? 'remove' : 'save';
            }
            if (list && !saved) removeCard(form);
            announce(message);
        } catch {
            announce('تغییر علاقه‌مندی‌ها انجام نشد. دوباره تلاش کنید.');
        } finally {
            buttons.forEach(button => button.removeAttribute('aria-busy'));
        }
    }

    // Serialize guest session writes and keep repeated homepage cards in sync.
    let pending = Promise.resolve();
    for (const form of forms) {
        form.addEventListener('submit', event => {
            event.preventDefault();
            const card = form.closest('.product-card');
            const buttons = document.querySelectorAll(
                `.product-card[data-product-id="${card.dataset.productId}"] .favorite-toggle`
            );
            if (buttons[0].hasAttribute('aria-busy')) return;
            buttons.forEach(button => button.setAttribute('aria-busy', 'true'));
            pending = pending.then(() => update(form, buttons));
        });
    }

    window.addEventListener('pageshow', event => {
        if (event.persisted) location.reload();
    });
})();
