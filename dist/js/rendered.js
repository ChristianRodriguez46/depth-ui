/* Rendered: turns the effects on while <html> has data-dp-version="rendered"
   and off again when it changes to basic. Each effect is its own file and is
   downloaded only if the page has something for it. refresh() starts the
   effects for content that came later, and never one twice. */
import { get } from './settings.js';

const GLASS = '.dp-nav, .dp-hero-note, .dp-panel-button';

let on = false;
let round = 0; // goes up each time the effects go off, so a late start knows it is late
/** @type {Map<Element | string, () => void>} What runs now: an element, or 'glass' and 'tilt' for the whole page */
let running = new Map();
/** @type {WeakSet<Element>} */
let glassed = new WeakSet(); // the parts the glass effect already covers

/** @param {Document | Element | DocumentFragment} part */
async function turnOn(part) {
    const now = round;
    const jobs = [];
    // Stop the effects of parts taken off the page, so they don't keep running or stay in memory
    for (const [key, stop] of running) {
        if (key instanceof Element && !key.isConnected) {
            running.delete(key);
            try {
                stop();
            } catch (error) {
                console.error('[depth-ui] An effect did not stop cleanly.', error); // the others still start
            }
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
        jobs.push(
            load()
                .then((module) => fresh.map((key) => [key, ticket, begin(module, key)]))
                .catch((error) => {
                    console.error('[depth-ui] An effect did not start.', error);
                    fresh.forEach((key) => running.get(key) === ticket && running.delete(key));
                    return [];
                })
        );
    };

    // Glass covers its parts when it starts, so new parts start it again
    const newGlass = all(GLASS).filter((element) => !glassed.has(element));
    if (newGlass.length) {
        newGlass.forEach((element) => glassed.add(element));
        running.get('glass')?.();
        running.delete('glass');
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

    for (const started of await Promise.all(jobs)) {
        for (const [key, ticket, stop] of started) {
            if (now === round && running.get(key) === ticket) {
                running.set(key, stop);
            } else {
                stop(); // switched back, or started again, while loading
            }
        }
    }
}

function turnOff() {
    round += 1;
    running.forEach((stop) => stop());
    running = new Map();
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
