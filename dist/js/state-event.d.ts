/**
 * Sends dp:state from the part that changed. It bubbles and can't be stopped.
 * @param {Element} element - The part, after it shows its new state.
 * @param {{ state: string, count?: number, error?: unknown }} detail - The state, and what came with it.
 * @returns {void}
 */
export declare function sendState(element: Element, detail: {
    state: string;
    count?: number;
    error?: unknown;
}): void;
