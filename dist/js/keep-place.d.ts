/**
 * Runs swap, which changes what box shows, and holds the visitor's place.
 * @param {HTMLElement} box
 * @param {() => void} swap
 * @returns {boolean} Whether focus was in box. It is then on the element of the
 *   same id if there is one, else the caller has to give it a place.
 */
export declare function swapKeepingPlace(box: HTMLElement, swap: () => void): boolean;
