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
let timer = 0;
/** The control whose tooltip was closed by hand, quiet until the pointer or focus leaves it. @type {Element | null} */
let dismissed = null;

/** The control around an element that has a tooltip, with that tooltip. @param {EventTarget | null} element */
function findPair(element) {
    const control = element instanceof Element ? /** @type {HTMLElement | null} */ (element.closest('[aria-describedby], [aria-labelledby]')) : null;
    if (!control) {
        return null;
    }
    const ids = `${control.getAttribute('aria-describedby') ?? ''} ${control.getAttribute('aria-labelledby') ?? ''}`;
    const tooltip = ids
        .split(/\s+/)
        .map((id) => control.ownerDocument.getElementById(id))
        .find((found) => found?.classList.contains('dp-tooltip'));
    return tooltip && 'showPopover' in tooltip ? { control, tooltip } : null;
}

/** Above the control, or below where there is no room, for browsers without anchor positioning. */
function place(control, tooltip) {
    if (CSS.supports('top: anchor(bottom)')) {
        return;
    }
    const around = control.getBoundingClientRect();
    const { width, height } = tooltip.getBoundingClientRect();
    const above = around.top - height - GAP_PX;
    const left = around.left + (around.width - width) / 2;
    tooltip.style.top = `${above >= 0 ? above : around.bottom + GAP_PX}px`;
    tooltip.style.left = `${Math.max(GAP_PX, Math.min(left, document.documentElement.clientWidth - width - GAP_PX))}px`;
}

function hide() {
    clearTimeout(timer);
    if (!shown) {
        return;
    }
    const { control, tooltip, anchorName } = shown;
    shown = null;
    control.style.setProperty('anchor-name', anchorName);
    if (tooltip.isConnected && tooltip.matches(':popover-open')) {
        tooltip.hidePopover();
    }
}

/** @param {{ control: HTMLElement, tooltip: HTMLElement }} pair */
function show({ control, tooltip }) {
    clearTimeout(timer);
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
    place(control, tooltip);
}

/** @param {PointerEvent} event */
function onPointerOver(event) {
    if (event.pointerType === 'touch') {
        return; // a finger has no hover; a tap on a word is a click
    }
    if (shown && event.target instanceof Node && shown.tooltip.contains(event.target)) {
        clearTimeout(timer);
        return;
    }
    const pair = findPair(event.target);
    if (pair && pair.control !== dismissed) {
        clearTimeout(timer);
        if (shown?.control !== pair.control) {
            timer = window.setTimeout(() => show(pair), SHOW_DELAY_MS);
        }
    }
}

/** @param {PointerEvent} event */
function onPointerOut(event) {
    if (event.pointerType === 'touch') {
        return;
    }
    const from = event.target;
    const to = event.relatedTarget;
    const stays = (part) => part && to instanceof Node && part.contains(to);
    const left = findPair(from)?.control;
    if (left && !stays(left) && left === dismissed) {
        dismissed = null;
    }
    if (stays(shown?.control) || stays(shown?.tooltip)) {
        return;
    }
    clearTimeout(timer); // a tooltip still waiting to show is not wanted
    if (shown && from instanceof Node && (shown.control.contains(from) || shown.tooltip.contains(from))) {
        timer = window.setTimeout(hide, HIDE_DELAY_MS);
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
        dismissed = pair.control;
        hide();
    }
}

/** A press anywhere else closes it. @param {Event} event */
function onPointerDown(event) {
    const target = event.target;
    if (shown && target instanceof Node && !shown.control.contains(target) && !shown.tooltip.contains(target)) {
        hide();
    }
}

/** @param {KeyboardEvent} event */
function onKey(event) {
    if (event.key === 'Escape' && shown) {
        event.preventDefault(); // so a dialog or menu around the control stays open
        dismissed = shown.control;
        hide();
    }
}

/* Placed by the script, so it can't follow the page as it scrolls */
function onScroll() {
    if (shown && !CSS.supports('top: anchor(bottom)')) {
        hide();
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
    document.addEventListener('scroll', onScroll, true);
}
