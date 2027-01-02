/** @param {Document} page Follows whether the mouse is down, once for each page. */
export declare function watchMouse(page: Document): void;
/**
 * Runs something that moves the page: after the press that is taking focus from
 * an element, or at once when there is none.
 * @param {Element} left - What changed, on a page given to watchMouse().
 * @param {() => void} run
 * @returns {void}
 */
export declare function afterPress(left: Element, run: () => void): void;
