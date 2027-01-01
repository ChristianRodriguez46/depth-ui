/**
 * The names of all settings, in the order they are applied.
 * @example dp.settings.get(NAMES[0]) // the theme
 * @type {string[]}
 */
export declare const NAMES: string[];
/**
 * Whether set() would keep this theme name. The panel offers only these.
 * @param {string} value - A theme name.
 * @returns {boolean}
 */
export declare const isTheme: (value: string) => boolean;
export declare const USUAL: {
    theme: string;
    version: string;
};
/**
 * Reads one setting from <html>.
 * @example dp.settings.get('theme') // 'orchard'
 * @param {string} name - A setting: 'theme', 'look', 'version', 'text', 'motion', 'contrast', 'links', 'spacing' or 'toasts'.
 * @returns {string} Its value, or '' when nothing is set or there is no page.
 */
export declare function get(name: string): string;
export type Choices = {
    /**
     * - 'fig', 'orchard', 'harbor', or your own theme with a plain name such as 'ocean'.
     */
    theme?: string;
    /**
     * - Light or dark. '' follows the visitor's device.
     */
    look?: '' | 'light' | 'dark';
    /**
     * - Basic is flat; Rendered adds glass, depth and 3D objects.
     */
    version?: '' | 'basic' | 'rendered';
    /**
     * - Text size in percent. '' is the normal size.
     */
    text?: '' | '115' | '130' | '150';
    /**
     * - 'off' stops motion. '' follows the device.
     */
    motion?: '' | 'off';
    /**
     * - 'more' gives stronger contrast.
     */
    contrast?: '' | 'more';
    /**
     * - 'underline' underlines every text link.
     */
    links?: '' | 'underline';
    /**
     * - 'wide' adds space between letters, words and lines.
     */
    spacing?: '' | 'wide';
    /**
     * - 'stay' keeps every toast until it is closed; 'timed' lets toasts close by themselves.
     */
    toasts?: '' | 'stay' | 'timed';
};
/**
 * The settings you can change, each with the values it takes. An empty string
 * means "nothing chosen", so the page's own HTML decides.
 * @typedef {object} Choices
 * @property {string} [theme] - 'fig', 'orchard', 'harbor', or your own theme with a plain name such as 'ocean'.
 * @property {'' | 'light' | 'dark'} [look] - Light or dark. '' follows the visitor's device.
 * @property {'' | 'basic' | 'rendered'} [version] - Basic is flat; Rendered adds glass, depth and 3D objects.
 * @property {'' | '115' | '130' | '150'} [text] - Text size in percent. '' is the normal size.
 * @property {'' | 'off'} [motion] - 'off' stops motion. '' follows the device.
 * @property {'' | 'more'} [contrast] - 'more' gives stronger contrast.
 * @property {'' | 'underline'} [links] - 'underline' underlines every text link.
 * @property {'' | 'wide'} [spacing] - 'wide' adds space between letters, words and lines.
 * @property {'' | 'stay' | 'timed'} [toasts] - 'stay' keeps every toast until it is closed; 'timed' lets toasts close by themselves.
 */
/**
 * Changes settings, saves them in this browser and tells the page.
 * Unknown settings and values, such as text: '200', are ignored.
 * Works before dp.start(), and does nothing on a server.
 * @example dp.settings.set({ theme: 'orchard', look: 'dark' })
 * @param {Choices} choices - The settings to change. Your editor lists each one and its values.
 * In plain JavaScript a wrong value, such as text: '200', is ignored rather than breaking the page.
 * @returns {void}
 */
export declare function set(choices: Choices): void;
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
 * @param {string} address - An address with {theme} and {look} in it.
 * @returns {string} The address with the current theme and 'light' or 'dark' put in.
 */
export declare const themed: (address: string) => string;
/**
 * What the page shows for one setting before the visitor chooses: what its own
 * HTML says, or else the usual value.
 * @param {string} name - A name from NAMES.
 * @returns {string} The value, or '' when there is none.
 */
export declare const findPageValue: (name: string) => string;
/**
 * Lists the settings this visitor has saved that differ from what the page's
 * own HTML says. Choosing what the page already shows is no difference.
 * @returns {string[]} Names from NAMES, empty when nothing differs.
 */
export declare function findChangedSettings(): string[];
/**
 * Puts saved settings on <html> and keeps themed pictures in step. Runs once.
 * @returns {void}
 */
export declare function startSettings(): void;
