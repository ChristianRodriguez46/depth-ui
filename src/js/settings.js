/* Settings: what the visitor chose, kept as data-dp-* attributes on <html>.

     theme     fig, orchard, harbor, or your own
     look      light, dark, or nothing to follow the device
     version   basic or rendered
     text      115, 130, 150
     motion    off, or nothing to follow the device
     contrast  more
     links     underline
     spacing   wide

   Choices are saved in this browser only. A page can set any of them in its
   HTML; a visitor's choice wins over that. Nothing here runs on import, so
   the file is safe to load on a server. */

const KEY = 'depth-ui';
export const NAMES = ['theme', 'look', 'version', 'text', 'motion', 'contrast', 'links', 'spacing'];

const attribute = (name) => `data-dp-${name}`;
let defaults = null;   // what the page's own HTML says

function read() {
    try {
        return JSON.parse(localStorage.getItem(KEY)) || {};
    } catch {
        return {};   // storage is blocked or broken
    }
}

function write(saved) {
    try {
        localStorage.setItem(KEY, JSON.stringify(saved));
    } catch { /* the choice lasts until the page closes */ }
}

const announce = () => document.dispatchEvent(new CustomEvent('dp:settings'));

function apply(saved) {
    for (const name of NAMES) {
        const value = saved[name] ?? defaults[name];
        if (value) {
            document.documentElement.setAttribute(attribute(name), value);
        } else {
            document.documentElement.removeAttribute(attribute(name));
        }
    }
    announce();
}

export function get(name) {
    return document.documentElement.getAttribute(attribute(name)) || '';
}

/** set({ theme: 'orchard' }). An empty string means "nothing chosen". */
export function set(choices) {
    const saved = { ...read(), ...choices };
    write(saved);
    apply(saved);
}

export function reset() {
    write({});
    apply({});
}

export function isDark() {
    const look = get('look');
    return look ? look === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
}

export const isStill = () => get('motion') === 'off' || matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Fills {theme} and {look} in an address, such as "cup/{theme}-{look}.webp". */
export const themed = (address) => address
    .replace('{theme}', get('theme') || 'fig')
    .replace('{look}', isDark() ? 'dark' : 'light');

/* Pictures with one version for each theme:
   <img data-dp-themed="cup/{theme}-{look}.webp" src="..."> */
function swapPictures() {
    for (const image of document.querySelectorAll('img[data-dp-themed]')) {
        const address = new URL(themed(image.dataset.dpThemed), document.baseURI).href;
        if ((image.currentSrc || image.src) !== address) {
            image.parentElement.querySelectorAll(':scope > source').forEach((source) => source.remove());
            image.src = address;
        }
    }
}

export function startSettings() {
    if (defaults) {
        return;
    }
    // head.js runs earlier and may have changed <html>; it keeps the originals
    defaults = window.depthDefaults || Object.fromEntries(NAMES.map((name) => [name, get(name)]));
    document.addEventListener('dp:settings', swapPictures);
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', announce);
    matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', announce);
    apply(read());
}
