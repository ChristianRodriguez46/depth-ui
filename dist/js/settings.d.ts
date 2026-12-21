/** The names of all settings, in the order they are applied. */
export declare const NAMES: string[];
/** Whether set() would keep this theme name. The panel offers only these. */
export declare const isTheme: (value: any) => boolean;
/**
 * Reads one setting from <html>.
 * @example dp.settings.get('theme') // 'orchard'
 * @param {string} name - A setting, such as 'theme' or 'look'.
 * @returns {string} Its value, or '' when nothing is set or there is no page.
 */
export declare function get(name: string): string;
/**
 * Changes settings, saves them in this browser and tells the page.
 * Unknown settings and values, such as text: '200', are ignored.
 * Works before dp.start(), and does nothing on a server.
 * @example dp.settings.set({ theme: 'orchard', look: 'dark' })
 * @param {Record<string, string>} choices - Settings to change. An empty string means "nothing chosen".
 * @returns {void}
 */
export declare function set(choices: Record<string, string>): void;
/**
 * Forgets the visitor's choices and goes back to what the page's HTML says.
 * Works before dp.start(), and does nothing on a server.
 * @example dp.settings.reset()
 * @returns {void}
 */
export declare function reset(): void;
/**
 * Whether the page is dark now, by choice or by the device. false on a server.
 * @example dp.isDark() // true
 * @returns {boolean}
 */
export declare function isDark(): boolean;
/**
 * Whether things should stay still, by choice or by the device's reduced motion setting. false on a server.
 * @example if (!dp.prefersReducedMotion()) { startMyAnimation(); }
 * @returns {boolean}
 */
export declare const prefersReducedMotion: () => boolean;
/**
 * Fills {theme} and {look} in an address for the current settings. A theme
 * that isn't a plain name, such as '../x', becomes 'fig', so the address
 * can't point somewhere else.
 * @example themed('cup/{theme}-{look}.webp') // 'cup/fig-dark.webp'
 * @param {string} address
 * @returns {string}
 */
export declare const themed: (address: string) => string;
/**
 * Puts saved settings on <html> and keeps themed pictures in step. Runs once.
 * @returns {void}
 */
export declare function startSettings(): void;
