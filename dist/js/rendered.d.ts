/**
 * Turns the Rendered effects on while <html> has data-dp-version="rendered",
 * and off when it changes. Each effect downloads only if the page uses it.
 * @returns {void}
 */
export declare function startRendered(): void;
/**
 * Starts the Rendered effects inside part that are not running yet. Does
 * nothing in Basic, or for content that is not on the page.
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export declare function refreshRendered(part: Document | Element | DocumentFragment): void;
