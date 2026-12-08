/* Keep display and the submitted native select tied to one backend variant. */
(() => {
    const quantity = document.getElementById('qtyInput');
    if (quantity) {
        const adjust = (step) => {
            const max = Number(quantity.max) || 1;
            const current = Number.parseInt(quantity.value, 10) || 1;
            quantity.value = Math.max(1, Math.min(max, current + step));
        };
        document.getElementById('minusBtn')?.addEventListener('click', () => adjust(-1));
        document.getElementById('plusBtn')?.addEventListener('click', () => adjust(1));
    }

    const select = document.getElementById('weightOptionSelect');
    if (!select) return;
    // Match the storefront's server-side persian_number formatting.
    const number = (value) => value.toLocaleString('en-US').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[digit]);
    const update = () => {
        const option = select.selectedOptions[0];
        const price = Number(option?.dataset.price);
        const weight = Number(option?.dataset.weight);
        const valid = Boolean(option?.value) && Number.isSafeInteger(price) && price > 0
            && Number.isSafeInteger(weight) && weight > 0;
        select.setCustomValidity(valid ? '' : 'لطفاً یک وزن و قیمت معتبر انتخاب کنید.');
        document.getElementById('currentPrice').textContent = valid ? `${number(price)} تومان` : 'قیمت نامشخص';
        document.getElementById('selectedWeight').textContent = valid ? `${number(weight)} گرم` : 'وزن ثبت نشده';
        document.getElementById('weightHint').textContent = valid ? `وزن انتخاب شده: ${number(weight)} گرم` : '';
        const submit = select.form?.querySelector('[type="submit"]');
        if (submit) submit.disabled = !valid;
    };
    select.addEventListener('change', update);
    select.form?.addEventListener('reset', () => setTimeout(update, 0));
    window.addEventListener('pageshow', update);
    update();
})();
