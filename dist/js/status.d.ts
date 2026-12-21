/**
 * Adds the hidden status line to the page, once.
 * @returns {void}
 */
export declare function startStatus(): void;
/**
 * Reads a short message out to screen readers, such as "Sent" or "Loading the menu".
 * Nothing shows on screen.
 * @example dp.announce('Saved')
 * @param {string} message - What to say.
 * @returns {void}
 */
export declare function announce(message: string): void;
