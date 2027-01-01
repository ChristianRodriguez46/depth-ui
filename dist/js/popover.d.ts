/**
 * Closes a popover when keyboard focus moves out of it.
 *
 * Focus has not left while it is in a popover opened from this one, wherever
 * that one is written, or on an element around this one.
 *
 * @param {HTMLElement} popover - An element with the popover attribute.
 * @returns {void}
 * @example closeWhenLeft(menu);
 * @see startPopovers
 */
export declare function closeWhenLeft(popover: HTMLElement): void;
/**
 * Closes every .dp-popover when keyboard focus moves out of it, also those added
 * later, by the rule of closeWhenLeft(). One with popover="manual" stays open,
 * and so does one whose focus goes to its own button. dp.start() calls it.
 *
 * @returns {void}
 * @example startPopovers();
 * @see closeWhenLeft
 */
export declare function startPopovers(): void;
