// Reusable product gallery. Without JavaScript, image and thumbnail links still open the originals.
(function () {
    'use strict';

    const persianNumber = (value) => String(value).replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[digit]);
    const clamp = (value, minimum, maximum) => Math.max(minimum, Math.min(maximum, value));
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

    function init(gallery) {
        if (gallery.dataset.galleryReady) return;
        gallery.dataset.galleryReady = 'true';
        const main = gallery.querySelector('[data-gallery-image]');
        const stage = gallery.querySelector('[data-gallery-stage]');
        const openLink = gallery.querySelector('[data-gallery-open]');
        const thumbnails = gallery.querySelector('[data-gallery-thumbnails]');
        const count = gallery.querySelector('[data-gallery-count]');
        if (!main || !stage || !openLink || !thumbnails) {
            if (count) count.textContent = '۰ از ۰';
            gallery.dataset.galleryTotal = '0';
            return;
        }

        const seen = new Set();
        const items = [];
        gallery.querySelectorAll('[data-gallery-thumb]').forEach((thumbnail) => {
            const src = thumbnail.href;
            if (!src || seen.has(src)) { thumbnail.remove(); return; }
            seen.add(src);
            const image = thumbnail.querySelector('img');
            items.push({ src, alt: image?.alt || main.alt, thumbnail });
        });
        if (!items.length) return;
        gallery.dataset.galleryTotal = String(items.length);
        const previous = gallery.querySelectorAll('[data-gallery-prev]');
        const next = gallery.querySelectorAll('[data-gallery-next]');
        const hint = gallery.querySelector('[data-gallery-hint]');
        const dialog = gallery.querySelector('[data-gallery-dialog]');
        const expand = gallery.querySelector('[data-gallery-expand]');
        const zoomStage = gallery.querySelector('[data-gallery-zoom-stage]');
        const zoomImage = gallery.querySelector('[data-gallery-zoom-image]');
        const zoomButton = gallery.querySelector('[data-gallery-zoom]');
        const resetButton = gallery.querySelector('[data-gallery-reset]');
        const closeButton = gallery.querySelector('[data-gallery-close]');
        const zoomHint = gallery.querySelector('[data-gallery-zoom-hint]');
        const dialogCount = gallery.querySelector('[data-gallery-dialog-count]');
        const hasDialog = dialog && typeof dialog.showModal === 'function';
        let index = 0;
        let imageAnimation;
        let launcher;
        let previousBodyOverflow;
        let scale = 1;
        let panX = 0;
        let panY = 0;
        let suppressMainClick = false;
        let suppressThumbClick = false;
        let cancelZoomGesture = () => {};

        function watchImage(image, surface, feedback) {
            if (!image || !surface || !feedback) return;
            const update = () => {
                const failed = image.complete && image.naturalWidth === 0;
                surface.classList.toggle('is-image-error', failed);
                feedback.hidden = !failed;
                feedback.textContent = items.length > 1
                    ? 'این تصویر در دسترس نیست. تصویر دیگری را انتخاب کنید.'
                    : 'تصویر این محصول در دسترس نیست.';
            };
            image.addEventListener('load', update);
            image.addEventListener('error', update);
            if (image.complete) update();
        }
        watchImage(main, stage, gallery.querySelector('[data-gallery-error]'));
        watchImage(zoomImage, zoomStage, gallery.querySelector('[data-gallery-zoom-error]'));

        function centerThumbnail(behavior = 'smooth') {
            const thumbnail = items[index].thumbnail;
            const left = thumbnail.offsetLeft - thumbnails.offsetLeft;
            const target = left - (thumbnails.clientWidth - thumbnail.offsetWidth) / 2;
            thumbnails.scrollTo({ left: target, behavior: reducedMotion.matches ? 'auto' : behavior });
        }

        function applyZoom() {
            // Bound the actual contained photograph, including portrait images on wide screens.
            const fittedScale = Math.min(
                zoomStage.clientWidth / (zoomImage.naturalWidth || zoomStage.clientWidth),
                zoomStage.clientHeight / (zoomImage.naturalHeight || zoomStage.clientHeight),
            );
            const imageWidth = (zoomImage.naturalWidth || zoomStage.clientWidth) * fittedScale;
            const imageHeight = (zoomImage.naturalHeight || zoomStage.clientHeight) * fittedScale;
            const maximumX = Math.max(0, (imageWidth * scale - zoomStage.clientWidth) / 2);
            const maximumY = Math.max(0, (imageHeight * scale - zoomStage.clientHeight) / 2);
            panX = clamp(panX, -maximumX, maximumX);
            panY = clamp(panY, -maximumY, maximumY);
            zoomImage.style.transform = `translate3d(${panX}px, ${panY}px, 0) scale(${scale})`;
            zoomStage.classList.toggle('is-zoomed', scale > 1);
            zoomButton.setAttribute('aria-pressed', String(scale > 1));
            zoomButton.setAttribute('aria-label', scale > 1 ? 'اندازه اصلی تصویر' : 'بزرگنمایی تصویر');
            resetButton.disabled = scale === 1 && panX === 0 && panY === 0;
            zoomHint.textContent = scale > 1
                ? 'برای دیدن جزئیات، تصویر را بکشید یا از کلیدهای جهت استفاده کنید.'
                : 'برای بزرگنمایی، دو انگشت را از هم دور کنید یا از دکمه بالا استفاده کنید.';
        }

        function resetZoom() {
            cancelZoomGesture();
            scale = 1;
            panX = 0;
            panY = 0;
            applyZoom();
        }

        function render(animate = false, direction = 0) {
            const item = items[index];
            imageAnimation?.cancel();
            main.style.transform = '';
            stage.classList.remove('is-image-error');
            gallery.querySelector('[data-gallery-error]')?.setAttribute('hidden', '');
            main.src = item.src;
            main.alt = item.alt;
            openLink.href = item.src;
            gallery.dataset.galleryIndex = String(index);
            const label = `${persianNumber(index + 1)} از ${persianNumber(items.length)}`;
            count.textContent = label;
            items.forEach((entry, itemIndex) => {
                if (index === itemIndex) entry.thumbnail.setAttribute('aria-current', 'true');
                else entry.thumbnail.removeAttribute('aria-current');
            });
            if (animate && !reducedMotion.matches && typeof main.animate === 'function') {
                imageAnimation = main.animate([
                    { opacity: .45, transform: `translate3d(${direction * 24}px, 0, 0)` },
                    { opacity: 1, transform: 'translate3d(0, 0, 0)' },
                ], { duration: 210, easing: 'ease-out' });
            }
            if (dialog.open) {
                zoomStage.classList.remove('is-image-error');
                gallery.querySelector('[data-gallery-zoom-error]')?.setAttribute('hidden', '');
                zoomImage.src = item.src;
                zoomImage.alt = item.alt;
                dialogCount.textContent = label;
                resetZoom();
            }
            centerThumbnail(animate ? 'smooth' : 'auto');
            // Warm the adjacent originals without fetching every full-sized image at once.
            if (items.length > 1) {
                for (const offset of [-1, 1]) {
                    const image = new Image();
                    image.src = items[(index + offset + items.length) % items.length].src;
                }
            }
        }

        function goTo(target, direction = 0) {
            const nextIndex = (target + items.length) % items.length;
            if (nextIndex === index) { main.style.transform = ''; return; }
            index = nextIndex;
            render(true, direction);
        }

        function closeDialog() {
            if (dialog.open) dialog.close();
        }

        function openDialog(event) {
            if (suppressMainClick) { event?.preventDefault(); return; }
            if (!hasDialog) return;
            event?.preventDefault();
            if (dialog.open) return;
            launcher = document.activeElement;
            previousBodyOverflow = document.body.style.overflow;
            zoomImage.src = items[index].src;
            zoomImage.alt = items[index].alt;
            dialogCount.textContent = count.textContent;
            dialog.showModal();
            document.body.style.overflow = 'hidden';
            resetZoom();
            closeButton.focus({ preventScroll: true });
        }

        previous.forEach((button) => { button.hidden = items.length < 2; button.addEventListener('click', () => goTo(index - 1, -1)); });
        next.forEach((button) => { button.hidden = items.length < 2; button.addEventListener('click', () => goTo(index + 1, 1)); });
        stage.classList.toggle('is-draggable', items.length > 1);
        thumbnails.hidden = items.length < 2;
        hint.hidden = items.length < 2;
        expand.hidden = !hasDialog;
        items.forEach((item, itemIndex) => {
            item.thumbnail.addEventListener('click', (event) => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                if (suppressThumbClick) return;
                goTo(itemIndex, itemIndex > index ? 1 : -1);
            });
        });
        openLink.addEventListener('click', (event) => {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            openDialog(event);
        });
        expand.addEventListener('click', openDialog);

        function keyboard(event) {
            if (event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return;
            let target;
            if (event.key === 'ArrowLeft') target = index - 1;
            else if (event.key === 'ArrowRight') target = index + 1;
            else if (event.key === 'Home') target = 0;
            else if (event.key === 'End') target = items.length - 1;
            else return;
            event.preventDefault();
            goTo(target, target > index ? 1 : -1);
        }
        stage.addEventListener('keydown', (event) => {
            if (event.target === stage && (event.key === 'Enter' || event.key === ' ')) {
                event.preventDefault();
                openDialog(event);
                return;
            }
            keyboard(event);
        });
        thumbnails.addEventListener('keydown', (event) => {
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
            keyboard(event);
            items[index].thumbnail.focus({ preventScroll: true });
        });

        // Touch keeps vertical page scrolling native; only an intentional horizontal drag changes slides.
        let drag;
        stage.addEventListener('pointerdown', (event) => {
            if (event.button !== 0 || !event.isPrimary || event.target.closest('button') || items.length < 2) return;
            drag = { id: event.pointerId, x: event.clientX, y: event.clientY, dx: 0, horizontal: false };
        });
        stage.addEventListener('pointermove', (event) => {
            if (!drag || drag.id !== event.pointerId) return;
            const dx = event.clientX - drag.x;
            const dy = event.clientY - drag.y;
            if (!drag.horizontal && Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) { drag = null; return; }
            if (!drag.horizontal && Math.abs(dx) > 8 && Math.abs(dx) > Math.abs(dy) * 1.2) {
                drag.horizontal = true;
                stage.setPointerCapture(event.pointerId);
                stage.classList.add('is-dragging');
                imageAnimation?.cancel();
            }
            if (!drag.horizontal) return;
            drag.dx = dx;
            main.style.transform = `translate3d(${dx * .65}px, 0, 0)`;
        });
        function endDrag(event) {
            if (!drag || drag.id !== event.pointerId) return;
            const finished = drag;
            drag = null;
            stage.classList.remove('is-dragging');
            main.style.transform = '';
            if (!finished.horizontal) return;
            suppressMainClick = true;
            setTimeout(() => { suppressMainClick = false; }, 0);
            if (event.type !== 'pointercancel' && Math.abs(finished.dx) > Math.min(70, stage.clientWidth * .14)) {
                goTo(index + (finished.dx < 0 ? 1 : -1), finished.dx < 0 ? 1 : -1);
            }
        }
        stage.addEventListener('pointerup', endDrag);
        stage.addEventListener('pointercancel', endDrag);
        stage.addEventListener('lostpointercapture', (event) => {
            if (event.target === stage && drag?.id === event.pointerId) {
                drag = null;
                stage.classList.remove('is-dragging');
                main.style.transform = '';
            }
        });
        stage.addEventListener('dragstart', (event) => event.preventDefault());

        // Native touch scrolling has momentum; add equivalent mouse dragging to the thumbnail strip.
        let thumbDrag;
        thumbnails.classList.add('is-draggable');
        thumbnails.addEventListener('pointerdown', (event) => {
            if (event.pointerType !== 'mouse' || event.button !== 0) return;
            thumbDrag = { id: event.pointerId, x: event.clientX, left: thumbnails.scrollLeft, moved: false };
        });
        thumbnails.addEventListener('pointermove', (event) => {
            if (!thumbDrag || thumbDrag.id !== event.pointerId) return;
            const dx = event.clientX - thumbDrag.x;
            if (Math.abs(dx) > 5 && !thumbDrag.moved) {
                thumbDrag.moved = true;
                thumbnails.setPointerCapture(event.pointerId);
                thumbnails.classList.add('is-dragging');
            }
            if (thumbDrag.moved) thumbnails.scrollLeft = thumbDrag.left - dx;
        });
        function endThumbDrag(event) {
            if (!thumbDrag || thumbDrag.id !== event.pointerId) return;
            if (thumbDrag.moved) {
                suppressThumbClick = true;
                setTimeout(() => { suppressThumbClick = false; }, 0);
            }
            thumbDrag = null;
            thumbnails.classList.remove('is-dragging');
        }
        thumbnails.addEventListener('pointerup', endThumbDrag);
        thumbnails.addEventListener('pointercancel', endThumbDrag);
        thumbnails.addEventListener('lostpointercapture', endThumbDrag);
        thumbnails.addEventListener('dragstart', (event) => event.preventDefault());

        if (hasDialog) {
            closeButton.addEventListener('click', closeDialog);
            dialog.addEventListener('close', () => {
                document.body.style.overflow = previousBodyOverflow;
                resetZoom();
                if (launcher instanceof HTMLElement && launcher.isConnected) launcher.focus({ preventScroll: true });
            });
            dialog.addEventListener('keydown', (event) => {
                if (event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return;
                if (scale > 1 && ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) {
                    event.preventDefault();
                    panX += event.key === 'ArrowLeft' ? 48 : event.key === 'ArrowRight' ? -48 : 0;
                    panY += event.key === 'ArrowUp' ? 48 : event.key === 'ArrowDown' ? -48 : 0;
                    applyZoom();
                } else keyboard(event);
            });
            zoomButton.addEventListener('click', () => { cancelZoomGesture(); scale = scale > 1 ? 1 : 2; panX = 0; panY = 0; applyZoom(); });
            resetButton.addEventListener('click', resetZoom);
            zoomStage.addEventListener('dblclick', (event) => {
                event.preventDefault();
                cancelZoomGesture();
                scale = scale > 1 ? 1 : 2;
                panX = 0;
                panY = 0;
                applyZoom();
            });
            zoomStage.addEventListener('wheel', (event) => {
                event.preventDefault();
                scale = clamp(scale * Math.exp(-event.deltaY * .002), 1, 4);
                if (scale < 1.03) { scale = 1; panX = 0; panY = 0; }
                applyZoom();
            }, { passive: false });
            const pointers = new Map();
            let pan;
            let pinch;
            cancelZoomGesture = () => {
                const captured = [...pointers.keys()];
                pointers.clear();
                pan = null;
                pinch = null;
                zoomStage.classList.remove('is-panning');
                captured.forEach((id) => {
                    if (zoomStage.hasPointerCapture(id)) zoomStage.releasePointerCapture(id);
                });
            };
            function beginPan(point, swipe = true) {
                pan = { ...point, offsetX: panX, offsetY: panY, dx: 0, dy: 0, swipe };
                zoomStage.classList.toggle('is-panning', scale > 1);
            }
            function pinchPosition() {
                const [first, second] = [...pointers.values()];
                const box = zoomStage.getBoundingClientRect();
                return {
                    distance: Math.max(1, Math.hypot(second.x - first.x, second.y - first.y)),
                    x: (first.x + second.x) / 2 - box.left - box.width / 2,
                    y: (first.y + second.y) / 2 - box.top - box.height / 2,
                };
            }
            function beginPinch() {
                const position = pinchPosition();
                pinch = {
                    distance: position.distance, scale,
                    // Keep the detail between the fingers under the gesture's midpoint.
                    x: (position.x - panX) / scale,
                    y: (position.y - panY) / scale,
                };
                pan = null;
                zoomStage.classList.add('is-panning');
            }
            zoomStage.addEventListener('pointerdown', (event) => {
                if (event.button !== 0) return;
                const point = { id: event.pointerId, x: event.clientX, y: event.clientY };
                pointers.set(event.pointerId, point);
                zoomStage.setPointerCapture(event.pointerId);
                if (pointers.size > 1) beginPinch();
                else beginPan(point);
            });
            zoomStage.addEventListener('pointermove', (event) => {
                if (!pointers.has(event.pointerId)) return;
                pointers.set(event.pointerId, { id: event.pointerId, x: event.clientX, y: event.clientY });
                if (pinch && pointers.size > 1) {
                    const position = pinchPosition();
                    scale = clamp(pinch.scale * position.distance / pinch.distance, 1, 4);
                    panX = position.x - pinch.x * scale;
                    panY = position.y - pinch.y * scale;
                    applyZoom();
                    return;
                }
                if (!pan || pan.id !== event.pointerId) return;
                pan.dx = event.clientX - pan.x;
                pan.dy = event.clientY - pan.y;
                if (scale === 1) return;
                panX = pan.offsetX + pan.dx;
                panY = pan.offsetY + pan.dy;
                applyZoom();
            });
            function endPan(event) {
                if (!pointers.has(event.pointerId)) return;
                pointers.delete(event.pointerId);
                // Lifting one finger after a pinch continues panning, never a slide swipe.
                if (pinch) {
                    if (pointers.size > 1) beginPinch();
                    else {
                        pinch = null;
                        if (pointers.size) beginPan([...pointers.values()][0], false);
                        else zoomStage.classList.remove('is-panning');
                    }
                    return;
                }
                const finished = pan;
                pan = null;
                zoomStage.classList.remove('is-panning');
                if (finished?.swipe && event.type === 'pointerup' && scale === 1 && Math.abs(finished.dx) > 55 && Math.abs(finished.dx) > Math.abs(finished.dy) * 1.2) {
                    goTo(index + (finished.dx < 0 ? 1 : -1), finished.dx < 0 ? 1 : -1);
                }
            }
            zoomStage.addEventListener('pointerup', endPan);
            zoomStage.addEventListener('pointercancel', endPan);
            zoomStage.addEventListener('lostpointercapture', endPan);
            zoomImage.addEventListener('load', applyZoom);
            zoomStage.addEventListener('dragstart', (event) => event.preventDefault());
        }

        window.addEventListener('resize', () => { centerThumbnail('auto'); if (dialog.open) applyZoom(); });
        render();
    }

    document.querySelectorAll('[data-product-gallery]').forEach(init);
})();
