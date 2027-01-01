/**
 * The page's own bar: the first .dp-nav that isn't inside content such as a
 * card or an article. A bar in content is part of that content.
 * @returns {HTMLElement | null}
 */
export declare const pageBar: () => HTMLElement | null;
/**
 * Brings every started bar up to date with the sections now on the page.
 * @returns {void}
 */
export declare function followSections(): void;
/**
 * Starts the navigation bar: closes the phone menu after a choice and marks the
 * link of the section in view. Runs once for each bar.
 * @param {HTMLElement | null} [nav] - The .dp-nav element. The page's own bar if left out.
 * @returns {void}
 */
export declare function startNav(nav?: HTMLElement | null): void;
