/* dp:state, the one event for a part whose state changed. Internal: used by
   loading.js and sidebar.js. */

/**
 * Sends dp:state from the part that changed. It bubbles and can't be stopped.
 * @param {Element} element - The part, after it shows its new state.
 * @param {{ state: string, count?: number, error?: unknown }} detail - The state, and what came with it.
 * @returns {void}
 */
export function sendState(element, detail) {
    element.dispatchEvent(new CustomEvent('dp:state', { bubbles: true, detail }));
}
