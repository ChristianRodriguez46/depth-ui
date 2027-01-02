/* Content that arrives after start() is set up as the page was. start() says here
   how, so a part that brings content, such as fill(), can ask for it without
   importing the whole library. Internal. */

/** @type {((part: Element) => void) | undefined} */
let setUp;

/**
 * Keeps how new content is set up. start() gives it.
 * @param {(part: Element) => void} run
 * @returns {void}
 */
export function rememberSetUp(run) {
    setUp = run;
}

/**
 * Sets up the content that arrived in part. Before start() it does nothing, as
 * start() sets up the whole page. A failure goes to the console, and the content
 * stays.
 * @param {Element} part
 * @returns {void}
 */
export function setUpContent(part) {
    try {
        setUp?.(part);
    } catch (error) {
        console.error('[depth-ui] Setting up new content failed.', error);
    }
}
