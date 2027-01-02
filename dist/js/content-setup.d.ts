/**
 * Keeps how new content is set up. start() gives it.
 * @param {(part: Element) => void} run
 * @returns {void}
 */
export declare function rememberSetUp(run: (part: Element) => void): void;
/**
 * Sets up the content that arrived in part. Before start() it does nothing, as
 * start() sets up the whole page. A failure goes to the console, and the content
 * stays.
 * @param {Element} part
 * @returns {void}
 */
export declare function setUpContent(part: Element): void;
