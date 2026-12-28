/**
 * Closes a popover when keyboard focus moves out of it.
 * @param {HTMLElement} popover - An element with the popover attribute.
 * @returns {void}
 */
export declare function closeWhenLeft(popover: HTMLElement): void;
/**
 * Closes a .dp-popover when keyboard focus moves out of it, as the menu closes
 * on Tab, also for popovers added later. dp.start() calls it once.
 * @example startPopovers()
 * @returns {void}
 */
export declare function startPopovers(): void;
