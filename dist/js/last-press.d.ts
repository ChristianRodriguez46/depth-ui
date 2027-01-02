/**
 * Follows the visitor's presses, once for the page.
 * @returns {void}
 */
export declare function startPresses(): void;
/**
 * Whether the visitor is in an element: focus is, or the last press was and
 * focus has gone nowhere else since.
 * @param {Element} element
 * @returns {boolean}
 * @example isVisitorIn(notice) // true right after a click on its close button, in every browser
 */
export declare function isVisitorIn(element: Element): boolean;
/**
 * A press counts once: what is shown again later wasn't pressed again.
 * @param {Element} element - What the press has closed.
 * @returns {void}
 */
export declare function forgetPress(element: Element): void;
