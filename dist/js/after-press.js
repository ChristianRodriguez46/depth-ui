/* Waits for a press to end. A message that goes when a field loses focus moves
   the buttons under it, and the press that took the focus away would miss its
   button. Internal: used by form.js. */

const watchedPages = new WeakSet();
let isMouseDown = false;
/** @type {(() => void)[]} What runs once the press ends. */
const waiting = [];

function endPress() {
    isMouseDown = false;
    // a tick later, so the click of this press comes first
    waiting.splice(0).forEach((run) => setTimeout(run));
}

/** @param {Document} page Follows whether the mouse is down, once for each page. */
export function watchMouse(page) {
    if (!watchedPages.has(page)) {
        watchedPages.add(page);
        page.addEventListener('mousedown', () => (isMouseDown = true), true);
        // A drag ends without a mouseup, and so may the press that opens a menu, as Ctrl with a click on a Mac
        for (const end of ['mouseup', 'dragend', 'contextmenu']) {
            page.addEventListener(end, endPress, true);
        }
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
    // What still has focus isn't being left, and a native popup it opened may keep the mouseup
    if (isMouseDown && left.ownerDocument.activeElement !== left) {
        waiting.push(run);
    } else {
        run();
    }
}
