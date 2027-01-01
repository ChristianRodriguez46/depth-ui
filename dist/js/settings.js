/* Settings: what the visitor chose, kept as data-dp-* attributes on <html>.

     theme     fig, orchard, harbor, or your own
     look      light, dark, or nothing to follow the device
     version   basic or rendered
     text      115, 130, 150
     motion    off, or nothing to follow the device
     contrast  more
     links     underline
     spacing   wide
     toasts    stay, timed

   Choices are saved in this browser only. A page can set any of them in its
   HTML; a visitor's choice wins over that. Nothing here runs on import, so
   the file is safe to load on a server. */

import { THEMES } from './themes.js';

const KEY = 'depth-ui';
/**
 * The names of all settings, in the order they are applied.
 * @example dp.settings.get(NAMES[0]) // the theme
 * @type {string[]}
 */
export const NAMES = ['theme', 'look', 'version', 'text', 'motion', 'contrast', 'links', 'spacing', 'toasts'];

/* What each setting can be; '' means "nothing chosen". Anything else is
   ignored, so a broken or edited save can't put odd values on the page. A
   theme is one of Depth UI's (tools/build.py finds them in the CSS) or one of
   your own with a plain name, which can't change a path or break out of an
   attribute. head.js and the Choices type below have the same lists: change
   all three together (tests/unit/settings-types.test.js checks the type). */
const PLAIN = /^[a-z][a-z0-9-]{0,31}$/;
/**
 * Whether set() would keep this theme name. The panel offers only these.
 * @param {string} value - A theme name.
 * @returns {boolean}
 */
export const isTheme = (value) => THEMES.includes(value) || PLAIN.test(value);
const VALUES = {
    look: ['light', 'dark'],
    version: ['basic', 'rendered'],
    text: ['115', '130', '150'],
    motion: ['off'],
    contrast: ['more'],
    links: ['underline'],
    spacing: ['wide'],
    toasts: ['stay', 'timed']
};
/* What the page shows when neither its HTML nor the visitor says */
export const USUAL = { theme: 'fig', version: 'basic' };
const allowed = (name, value) => value === '' || (typeof value === 'string' && (name === 'theme' ? isTheme(value) : VALUES[name].includes(value)));

/** @param {any} choices @returns {Record<string, string>} Only the known settings with allowed values. */
const known = (choices) =>
    choices && typeof choices === 'object'
        ? Object.fromEntries(NAMES.filter((name) => Object.hasOwn(choices, name) && allowed(name, choices[name])).map((name) => [name, choices[name]]))
        : {};

const attribute = (name) => `data-dp-${name}`;
/** @type {Record<string, string> | null} */
let defaults = null; // what the page's own HTML says
let started = false;
/** @type {Record<string, string> | null} */
let unsaved = null; // the choices, while storage won't take them

function read() {
    if (unsaved) {
        return unsaved;
    }
    try {
        return known(JSON.parse(localStorage.getItem(KEY)));
    } catch {
        return {}; // storage is blocked or broken
    }
}

function write(saved) {
    try {
        localStorage.setItem(KEY, JSON.stringify(saved));
        unsaved = null;
    } catch {
        unsaved = saved; // so the next choice is added to it
    }
}

const notify = () => document.dispatchEvent(new CustomEvent('dp:settings'));

/* Read once, the first time it's needed, so set() works before startSettings().
   head.js runs earlier and may have changed <html>; it keeps the originals. */
const pageDefaults = () => (defaults ??= window.depthDefaults || Object.fromEntries(NAMES.map((name) => [name, get(name)])));

function apply(saved) {
    const page = pageDefaults(); // before the first attribute changes
    for (const name of NAMES) {
        const value = saved[name] ?? page[name];
        if (value) {
            document.documentElement.setAttribute(attribute(name), value);
        } else {
            document.documentElement.removeAttribute(attribute(name));
        }
    }
    notify();
}

/* On a server there is no page: nothing is set, nothing is dark or moving */
const noPage = () => typeof window === 'undefined' || typeof document === 'undefined';

/**
 * Reads one setting from <html>.
 * @example dp.settings.get('theme') // 'orchard'
 * @param {string} name - A setting: 'theme', 'look', 'version', 'text', 'motion', 'contrast', 'links', 'spacing' or 'toasts'.
 * @returns {string} Its value, or '' when nothing is set or there is no page.
 */
export function get(name) {
    return noPage() ? '' : document.documentElement.getAttribute(attribute(name)) || '';
}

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
export function set(choices) {
    if (noPage()) {
        return; // nothing to change on a server
    }
    const saved = { ...read(), ...known(choices) };
    write(saved);
    apply(saved);
}

/**
 * Forgets the visitor's choices and goes back to what the page's HTML says.
 * Works before dp.start(), and does nothing on a server.
 * @example dp.settings.reset()
 * @returns {void}
 */
export function reset() {
    if (noPage()) {
        return;
    }
    write({});
    apply({});
}

/**
 * Whether the page is dark now, by choice or by the device. false on a server.
 * @example dp.isDark() // true
 * @returns {boolean}
 */
export function isDark() {
    if (noPage()) {
        return false;
    }
    const look = get('look');
    return look ? look === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
}

/**
 * Whether things should stay still, by choice or by the device's reduced motion setting. false on a server.
 * @example if (!dp.prefersReducedMotion()) { startMyAnimation(); }
 * @returns {boolean}
 */
export const prefersReducedMotion = () => !noPage() && (get('motion') === 'off' || matchMedia('(prefers-reduced-motion: reduce)').matches);

/**
 * Fills {theme} and {look} in an address for the current settings. A theme
 * that isn't a plain name, such as '../x', becomes 'fig', so the address
 * can't point somewhere else.
 * @example themed('cup/{theme}-{look}.webp') // 'cup/fig-dark.webp'
 * @param {string} address - An address with {theme} and {look} in it.
 * @returns {string} The address with the current theme and 'light' or 'dark' put in.
 */
export const themed = (address) =>
    address.replaceAll('{theme}', isTheme(get('theme')) ? get('theme') : 'fig').replaceAll('{look}', isDark() ? 'dark' : 'light');

/* Pictures with one version for each theme:
   <img data-dp-themed="cup/{theme}-{look}.webp" src="..."> */
function swapPictures() {
    for (const image of /** @type {NodeListOf<HTMLImageElement>} */ (document.querySelectorAll('img[data-dp-themed]'))) {
        const address = new URL(themed(image.dataset.dpThemed), document.baseURI).href;
        if ((image.currentSrc || image.src) !== address) {
            image.parentElement.querySelectorAll(':scope > source').forEach((source) => source.remove());
            image.src = address;
        }
    }
}

/**
 * What the page shows for one setting before the visitor chooses: what its own
 * HTML says, or else the usual value.
 * @param {string} name - A name from NAMES.
 * @returns {string} The value, or '' when there is none.
 */
export const findPageValue = (name) => pageDefaults()[name] || USUAL[name] || '';

/**
 * Lists the settings this visitor has saved that differ from what the page's
 * own HTML says. Choosing what the page already shows is no difference.
 * @returns {string[]} Names from NAMES, empty when nothing differs.
 */
export function findChangedSettings() {
    const saved = read();
    return NAMES.filter((name) => Object.hasOwn(saved, name) && (saved[name] || USUAL[name] || '') !== findPageValue(name));
}

/**
 * Puts saved settings on <html> and keeps themed pictures in step. Runs once.
 * @returns {void}
 */
export function startSettings() {
    if (started) {
        return;
    }
    started = true;
    pageDefaults();
    document.addEventListener('dp:settings', swapPictures);
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', notify);
    matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', notify);
    apply(read());
}
