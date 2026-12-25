/**
 * Says on a menu's button that the menu is closed, before it first opens. A
 * browser without popovers can't open one, so nothing is said there.
 * @param {Element} button
 */
export declare function markMenuButton(button: Element): void;
/**
 * Starts every dropdown menu on the page, and those added later. dp.start()
 * calls it once.
 * @example startMenu()
 * @returns {void}
 */
export declare function startMenu(): void;
