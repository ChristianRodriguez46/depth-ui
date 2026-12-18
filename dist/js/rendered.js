/* Rendered: turns the effects on while <html> has data-dp-version="rendered"
   and off again when it changes to basic. Each effect is its own file and is
   downloaded only if the page has something for it. */
import { get } from './settings.js';

let stops = [];
let on = false;

async function turnOn() {
    const jobs = [];
    const use = (found, file, start) => found.length && jobs.push(import(file).then((module) => start(module, found)));
    const all = (selector) => [...document.querySelectorAll(selector)];

    use(all('.dp-nav, .dp-hero__note, .dp-panel-button'), './effects/glass.js', ({ glass }) => [glass()]);
    use([document.body], './effects/tilt.js', ({ tilt }) => [tilt()]);
    use(all('[data-dp-sway]'), './effects/object.js', ({ sway }, found) => found.map(sway));
    use(all('[data-dp-knot]'), './effects/knot.js', ({ knot }, found) => found.map(knot));

    const results = await Promise.allSettled(jobs);
    results.forEach((result) => result.status === 'rejected' && console.error('[depth-ui] An effect did not start.', result.reason));
    const started = results.flatMap((result) => (result.status === 'fulfilled' && result.value) || []);
    if (on) {
        stops.push(...started);
    } else {
        started.forEach((stop) => stop());   // switched back while loading
    }
}

function sync() {
    const wanted = get('version') === 'rendered' && !matchMedia('(forced-colors: active)').matches;
    if (wanted === on) {
        return;
    }
    on = wanted;
    if (on) {
        turnOn();
    } else {
        stops.forEach((stop) => stop());
        stops = [];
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
