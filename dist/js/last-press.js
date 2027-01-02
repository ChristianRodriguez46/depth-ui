/* The button the visitor pressed last, for browsers that don't focus it. Safari
   gives a clicked or tapped button no focus, so what closes with that button
   can't tell by focus that the visitor closed it. Internal: used by motion.js
   and loading.js. */
import { TAB_STOPS } from './hide-focus.js';

/** @type {Element | null} */
let pressed = null;

/* A press that isn't on a control, or that a script made, counts for nothing */
function notePress({ target, isTrusted }) {
    pressed = (isTrusted && target?.closest?.(TAB_STOPS)) || null;
}

/**
 * Follows the visitor's presses, once for the page.
 * @returns {void}
 */
export function startPresses() {
    document.addEventListener('click', notePress, true);
    // focus comes before the click of the same press, so this is the visitor moving on
    document.addEventListener('focusin', () => (pressed = null), true);
}

/**
 * Whether the visitor is in an element: focus is, or the last press was and
 * focus has gone nowhere else since.
 * @param {Element} element
 * @returns {boolean}
 * @example isVisitorIn(notice) // true right after a click on its close button, in every browser
 */
export function isVisitorIn(element) {
    return element.contains(element.ownerDocument.activeElement) || (pressed !== null && element.contains(pressed));
}

/**
 * A press counts once: what is shown again later wasn't pressed again.
 * @param {Element} element - What the press has closed.
 * @returns {void}
 */
export function forgetPress(element) {
    if (pressed && element.contains(pressed)) {
        pressed = null;
    }
}
