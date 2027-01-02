/* Tooltips. A .dp-tooltip belongs to the control that names it with
   aria-describedby or aria-labelledby. It shows on hover and keyboard focus,
   stays while the pointer is on it, and Escape closes it without moving focus.
   The listeners sit on the document, so tooltips added later work too. */

const SHOW_DELAY_MS = 150;
const HIDE_DELAY_MS = 150; // long enough to cross the gap onto the tooltip
const GAP_PX = 4;
const ANCHOR = '--dp-tooltip';

/** The tooltip on screen. @type {{ control: HTMLElement, tooltip: HTMLElement, anchorName: string } | null} */
let shown = null;
let showTimer = 0;
let hideTimer = 0;
/** The control whose tooltip was closed by hand, quiet until the pointer or focus leaves it. @type {Element | null} */
let dismissed = null;
/** Watches for the shown control leaving the page. Made once, by the first tooltip. @type {MutationObserver | undefined} */
let removal;

/** The control around an element that has a tooltip, with that tooltip. @param {EventTarget | null} element */
function findPair(element) {
    const control = element instanceof Element ? /** @type {HTMLElement | null} */ (element.closest('[aria-describedby], [aria-labelledby]')) : null;
    if (!control) {
        return null;
    }
    const ids = `${control.getAttribute('aria-describedby') ?? ''} ${control.getAttribute('aria-labelledby') ?? ''}`;
    const tooltip = ids
        .split(/\s+/)
        .filter(Boolean)
        .map((id) => control.ownerDocument.getElementById(id))
        .find((found) => found?.classList.contains('dp-tooltip'));
    return tooltip && 'showPopover' in tooltip ? { control, tooltip } : null;
}

/* Above the control, or below where there is no room, for browsers without
   anchor positioning. With it, popover.css's way does this and follows the page. */
function place() {
    if (!shown || CSS.supports('top: anchor(bottom)')) {
        return;
    }
    const { control, tooltip } = shown;
    // Measured from the corner, as wherever it stood before would limit its width
    tooltip.style.top = '0';
    tooltip.style.left = '0';
    const around = control.getBoundingClientRect();
    const { width, height } = tooltip.getBoundingClientRect();
    const above = around.top - height - GAP_PX;
    const left = around.left + (around.width - width) / 2;
    tooltip.style.top = `${above >= 0 ? above : around.bottom + GAP_PX}px`;
    tooltip.style.left = `${Math.max(GAP_PX, Math.min(left, document.documentElement.clientWidth - width - GAP_PX))}px`;
}

function hide() {
    clearTimeout(hideTimer);
    if (!shown) {
        return;
    }
    const { control, tooltip, anchorName } = shown;
    shown = null;
    removal.disconnect();
    control.style.setProperty('anchor-name', anchorName);
    if (tooltip.isConnected && tooltip.matches(':popover-open')) {
        tooltip.hidePopover();
    }
}

/** Closes the tooltip by the visitor's own act, which also stops one about to show. @param {Element} control */
function dismiss(control) {
    clearTimeout(showTimer);
    dismissed = control;
    hide();
}

/** @param {{ control: HTMLElement, tooltip: HTMLElement }} pair */
function show({ control, tooltip }) {
    clearTimeout(showTimer);
    clearTimeout(hideTimer);
    if (shown?.tooltip === tooltip && shown.control === control) {
        return;
    }
    hide();
    if (!control.isConnected || !tooltip.isConnected || !tooltip.hasAttribute('popover')) {
        return;
    }
    const anchorName = control.style.getPropertyValue('anchor-name');
    control.style.setProperty('anchor-name', anchorName ? `${anchorName}, ${ANCHOR}` : ANCHOR);
    tooltip.showPopover();
    shown = { control, tooltip, anchorName };
    removal ??= new MutationObserver(() => {
        if (!shown.control.isConnected) {
            hide();
        }
    });
    removal.observe(control.ownerDocument, { childList: true, subtree: true });
    place();
}

/** @param {Element | undefined} part @param {EventTarget | null} node */
const holds = (part, node) => Boolean(part && node instanceof Node && part.contains(node));

/** Whether a node is on the shown tooltip or its control. @param {EventTarget | null} node */
const isOnShown = (node) => holds(shown?.control, node) || holds(shown?.tooltip, node);

/* Showing and hiding wait on their own timers: passing over another control on
   the way out must not keep the shown tooltip open */
function onPointerOver(event) {
    if (event.pointerType === 'touch') {
        return; // a finger has no hover; a tap on a word is a click
    }
    if (isOnShown(event.target)) {
        clearTimeout(hideTimer);
        return;
    }
    const pair = findPair(event.target);
    if (pair && pair.control !== dismissed) {
        clearTimeout(showTimer);
        showTimer = window.setTimeout(() => show(pair), SHOW_DELAY_MS);
    }
}

/** @param {PointerEvent} event */
function onPointerOut({ pointerType, target, relatedTarget }) {
    if (pointerType === 'touch') {
        return;
    }
    const control = findPair(target)?.control;
    if (control && !holds(control, relatedTarget)) {
        clearTimeout(showTimer);
        if (control === dismissed) {
            dismissed = null;
        }
    }
    if (isOnShown(target) && !isOnShown(relatedTarget)) {
        clearTimeout(hideTimer);
        hideTimer = window.setTimeout(hide, HIDE_DELAY_MS);
    }
}

/** @param {FocusEvent} event */
function onFocusIn(event) {
    const pair = findPair(event.target);
    if (pair && pair.control === event.target && pair.control.matches(':focus-visible')) {
        show(pair);
    }
}

/** @param {FocusEvent} event */
function onFocusOut(event) {
    if (event.target === dismissed) {
        dismissed = null;
    }
    if (event.target === shown?.control) {
        hide();
    }
}

/* A press on the control has its own result, so the tooltip gets out of the
   way. A word does nothing else, so a press or a tap shows it. */
function onClick(event) {
    const pair = findPair(event.target);
    if (pair?.control.classList.contains('dp-tooltip-word')) {
        dismissed = null;
        show(pair);
    } else if (pair) {
        dismiss(pair.control);
    }
}

/** A press anywhere else closes it. @param {Event} event */
function onPointerDown(event) {
    const target = event.target;
    if (!isOnShown(target)) {
        hide();
    }
}

/** @param {KeyboardEvent} event */
function onKey(event) {
    if (event.key === 'Escape' && shown) {
        event.preventDefault(); // so a dialog or menu around the control stays open
        dismiss(shown.control);
    }
}

/**
 * Starts every tooltip on the page, and those added later. dp.start() calls it
 * once.
 * @example startTooltip()
 * @returns {void}
 */
export function startTooltip() {
    document.addEventListener('pointerover', onPointerOver);
    document.addEventListener('pointerout', onPointerOut);
    document.addEventListener('focusin', onFocusIn);
    document.addEventListener('focusout', onFocusOut);
    document.addEventListener('click', onClick);
    document.addEventListener('pointerdown', onPointerDown, true);
    document.addEventListener('keydown', onKey, true);
    document.addEventListener('scroll', place, true);
    window.addEventListener('resize', place);
}
