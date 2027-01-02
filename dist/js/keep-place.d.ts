/**
 * Waits until nothing scrolls box any more, 1 second at most: a swap would stop
 * a smooth scroll part way. Timers, as frames stop in a hidden tab.
 * @param {HTMLElement} box
 * @returns {Promise<void>}
 */
export declare function waitForStill(box: HTMLElement): Promise<void>;
/**
 * Runs swap, which changes what box shows, and holds the visitor's place.
 * @param {HTMLElement} region - box, and what shows instead of it, such as an empty message.
 * @param {HTMLElement} box
 * @param {() => void} swap
 * @returns {boolean} Whether focus was in region. If its element went, it is then
 *   on the one of the same id if there is one, else the caller has to give it a place.
 */
export declare function swapKeepingPlace(region: HTMLElement, box: HTMLElement, swap: () => void): boolean;
