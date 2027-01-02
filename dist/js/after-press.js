/* Waits for a press to end. A message that goes when a field loses focus moves
   the buttons under it, and the press that took the focus away would miss its
   button. Internal: used by form.js. */

const watchedPages = new WeakSet();
let isMouseDown = false;

/** @param {Document} page Follows whether the mouse is down, once for each page. */
export function watchMouse(page) {
    if (!watchedPages.has(page)) {
        watchedPages.add(page);
        page.addEventListener('mousedown', () => (isMouseDown = true), true);
        page.addEventListener('mouseup', () => (isMouseDown = false), true);
    }
}

/**
 * Runs something that moves the page: after the press that is taking focus from
 * an element, or at once when there is none.
 * @param {Element} left - What changed, on a page given to watchMouse().
 * @param {() => void} run
 * @returns {void}
 */
export function afterPress(left, run) {
    const page = left.ownerDocument;
    if (isMouseDown && page.activeElement !== left) {
        // a tick later, so the click of this press comes first
        page.addEventListener('mouseup', () => setTimeout(run), { capture: true, once: true });
    } else {
        run();
    }
}
