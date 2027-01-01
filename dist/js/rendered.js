/* Rendered: turns the effects on while <html> has data-dp-version="rendered"
   and off again when it changes to basic. Each effect is its own file and is
   downloaded only if the page has something for it. refresh() starts the
   effects for content that came later, and never one twice. */
import { get } from './settings.js';

const GLASS = '.dp-nav, .dp-hero-note, .dp-panel-button';

let on = false;
/** @type {Map<Element | string, () => void>} What runs now: an element, or 'glass' and 'tilt' for the whole page */
const running = new Map();
/** @type {WeakSet<Element>} */
let glassed = new WeakSet(); // the parts the glass effect already covers

/** Stops one effect and forgets it. One that fails is reported, and the others go on. */
function stopEffect(key) {
    const stop = running.get(key);
    running.delete(key);
    try {
        stop?.();
    } catch (error) {
        console.error('[depth-ui] An effect did not stop cleanly.', error);
    }
}

/** @param {Document | Element | DocumentFragment} part */
function turnOn(part) {
    // Stop the effects of parts taken off the page, so they don't keep running or stay in memory
    for (const key of running.keys()) {
        if (key instanceof Element && !key.isConnected) {
            stopEffect(key);
        }
    }
    /** @param {string} selector @returns {Element[]} */
    const all = (selector) =>
        [...(part instanceof Element && part.matches(selector) ? [part] : []), ...part.querySelectorAll(selector)].filter((element) => element.isConnected); // effects need the page around them
    /* Starts an effect for each key that has none yet. The key is taken at
       once, so a second call while the file downloads can't start it again.
       load is a written-out import(), so bundlers such as Vite see each file. */
    const use = (keys, load, begin) => {
        const fresh = keys.filter((key) => !running.has(key));
        if (!fresh.length) {
            return;
        }
        const ticket = () => {};
        fresh.forEach((key) => running.set(key, ticket));
        const fail = (error, key) => {
            console.error('[depth-ui] An effect did not start.', error);
            if (running.get(key) === ticket) {
                running.delete(key);
            }
        };
        load().then(
            (module) =>
                fresh.forEach((key) => {
                    if (running.get(key) !== ticket) {
                        return; // switched off, or started again, while loading
                    }
                    // Kept at once, so it can be stopped while other files still load
                    try {
                        running.set(key, begin(module, key));
                    } catch (error) {
                        fail(error, key);
                    }
                }),
            (error) => fresh.forEach((key) => fail(error, key))
        );
    };

    // Glass covers its parts when it starts, so new parts start it again
    const newGlass = all(GLASS).filter((element) => !glassed.has(element));
    if (newGlass.length) {
        newGlass.forEach((element) => glassed.add(element));
        stopEffect('glass');
        use(
            ['glass'],
            () => import('./effects/glass.js'),
            ({ glass }) => glass()
        );
    }
    use(
        ['tilt'],
        () => import('./effects/tilt.js'),
        ({ tilt }) => tilt()
    ); // it watches for new cards itself
    use(
        all('[data-dp-sway]'),
        () => import('./effects/object.js'),
        ({ sway }, holder) => sway(holder)
    );
    use(
        all('[data-dp-knot]'),
        () => import('./effects/knot.js'),
        ({ knot }, holder) => knot(holder)
    );
}

function turnOff() {
    [...running.keys()].forEach(stopEffect);
    glassed = new WeakSet();
}

function sync() {
    const wanted = get('version') === 'rendered' && !matchMedia('(forced-colors: active)').matches;
    if (wanted === on) {
        return;
    }
    on = wanted;
    if (on) {
        turnOn(document);
    } else {
        turnOff();
    }
}

/**
 * Turns the Rendered effects on while <html> has data-dp-version="rendered",
 * and off when it changes. Each effect downloads only if the page uses it.
 * @returns {void}
 */
export function startRendered() {
    document.addEventListener('dp:settings', sync);
    sync();
}

/**
 * Starts the Rendered effects inside part that are not running yet. Does
 * nothing in Basic, or for content that is not on the page.
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export function refreshRendered(part) {
    if (on) {
        turnOn(part);
    }
}
