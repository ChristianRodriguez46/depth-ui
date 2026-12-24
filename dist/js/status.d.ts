/**
 * The open modal dialog that has focus or was opened last, else <body>: where
 * something new can be seen and heard.
 * @example topHost().append(line)
 * @returns {Element}
 */
export declare function topHost(): Element;
/**
 * Adds the hidden status line to the page and starts following modal dialogs, once.
 * @returns {void}
 */
export declare function startStatus(): void;
/**
 * Reads a short message out to screen readers, such as "Sent" or "Loading the menu".
 * Nothing shows on screen. The same message twice in a row is read twice.
 * While a modal dialog is open, the message is read from inside it.
 * @example dp.announce('Saved')
 * @param {string} message - What to say.
 * @returns {void}
 */
export declare function announce(message: string): void;
