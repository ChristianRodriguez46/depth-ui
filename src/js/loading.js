/* Loading: switches a region between loading, loaded, empty and error.

     <section data-dp-region>
         <div data-dp-content></div>
         <div class="dp-state" data-dp-when="empty" hidden>...</div>
         <div class="dp-state" data-dp-when="error" hidden>... <button data-dp-retry>Try again</button></div>
     </section>

     load(region, {
         name: 'menu',
         fetch: (signal) => getJson('menu.json', signal),
         skeleton: () => skeletons.list(8),
         render: (items) => items.map(row)
     });

   The skeleton shows only when the wait is longer than --dp-skeleton-delay,
   and goes the moment the content is there. Nothing is held back on purpose. */
import { say } from './status.js';

const runs = new WeakMap(); // region -> its newest request, so an old answer can't win

/** @param {HTMLElement} region @returns {HTMLElement} */
const contentOf = (region) => /** @type {HTMLElement | null} */ (region.querySelector('[data-dp-content]')) || region;

/**
 * @typedef {'loading' | 'loaded' | 'empty' | 'error'} RegionState
 */

/**
 * Sets the state of a region by hand. load() does this for you.
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {RegionState} state
 * @returns {void}
 */
export function setState(region, state) {
    const box = contentOf(region);
    region.dataset.dpRegion = state;
    region.setAttribute('aria-busy', String(state === 'loading'));
    box.inert = state === 'loading'; // the shapes can't be reached or read out
    if (box !== region) {
        box.hidden = state === 'empty' || state === 'error';
    }
    if (state === 'loading') {
        box.dataset.dpState = 'loading';
    } else {
        delete box.dataset.dpState;
    }
    for (const part of /** @type {NodeListOf<HTMLElement>} */ (region.querySelectorAll('[data-dp-when]'))) {
        part.hidden = part.dataset.dpWhen !== state;
    }
}

/**
 * Fetches a JSON file and fails clearly when the server answers with an error.
 * @example getJson('menu.json', signal)
 * @param {string} address
 * @param {AbortSignal} [signal] - Stops the request, such as the one load() passes in.
 * @returns {Promise<any>} The data in the file.
 */
export async function getJson(address, signal) {
    const response = await fetch(address, { signal });
    if (!response.ok) {
        throw new Error(`${address} answered ${response.status}`);
    }
    return response.json();
}

/* Attributes that hold an address, so a javascript: link could run from them.
   to, from and values are where SVG animations can put one. */
const LINKS = ['href', 'src', 'action', 'formaction', 'xlink:href', 'data', 'to', 'from', 'values'];
// Browsers ignore spaces and control characters in an address: "java\tscript:" still runs
const isScript = (value) => /^javascript:/i.test(value.replace(/[\u0000-\u0020]/g, ''));

/* Only the page's own site. A page from anywhere else could hold anything. */
function ownSite(address) {
    if (typeof address !== 'string' || !address.trim()) {
        throw new TypeError('getPart needs the address of a page');
    }
    const url = new URL(address, location.href);
    // data:, javascript: and file pages have no site of their own ("null")
    if (url.origin === 'null' || url.origin !== location.origin) {
        throw new Error(`getPart only reads pages of this site, not ${url.origin}`);
    }
    return url;
}

/* Takes out what would run as soon as the part is on the page: scripts,
   inline handlers such as onerror, javascript: links and srcdoc frames. This
   happens in the parsed page, which runs and loads nothing, before the part
   is copied into this one. */
function defuse(part) {
    for (const script of part.querySelectorAll('script')) {
        script.remove();
    }
    for (const element of [part, ...part.querySelectorAll('*')]) {
        for (const { name, value } of [...element.attributes]) {
            const lower = name.toLowerCase();
            if (lower.startsWith('on') || lower === 'srcdoc' || (LINKS.includes(lower) && isScript(value))) {
                element.removeAttribute(name);
            }
        }
    }
    return part;
}

/**
 * Takes one part out of another page of the site, such as the list in menu.html.
 * The same page is what visitors without JavaScript open through a link.
 * Only pages of the same site are read, and the part comes without scripts,
 * inline event handlers or javascript: links.
 * @example getPart('menu.html', '#items', signal)
 * @param {string} address - The page, on the same site.
 * @param {string} selector - The part, as a CSS selector.
 * @param {AbortSignal} [signal]
 * @returns {Promise<Element | null>} A copy of the part, or null when the page has none.
 */
export async function getPart(address, selector, signal) {
    const url = ownSite(address);
    const response = await fetch(url, { signal });
    if (!response.ok) {
        throw new Error(`${address} answered ${response.status}`);
    }
    const page = new DOMParser().parseFromString(await response.text(), 'text/html');
    const part = page.querySelector(selector);
    return part && document.importNode(defuse(part), true);
}

/* "made" is an element, a list of elements, or HTML you wrote yourself. Use
   elements, not HTML, for anything that came from a visitor. */
function fill(box, made) {
    if (typeof made === 'string') {
        box.innerHTML = made;
    } else if (made) {
        box.replaceChildren(...(Array.isArray(made) ? made : [made]));
    }
}

const howMany = (data) => (Array.isArray(data) ? data.length : (data?.children?.length ?? 1));
const isNothing = (data) => data == null || howMany(data) === 0;

/* Keeps the region as tall as its skeleton was when the content turns out a
   little shorter, so the page below stays where it is. It lets go when the
   window changes size, or at once when the difference is large. */
function hold(box, height) {
    const less = height - box.offsetHeight;
    if (less < 1 || less > height * 0.15) {
        return;
    }
    box.style.minBlockSize = `${height}px`;
    const stop = new AbortController();
    const release = () => {
        box.style.minBlockSize = '';
        stop.abort();
    };
    addEventListener('resize', release, { signal: stop.signal });
    document.addEventListener('dp:settings', release, { signal: stop.signal });
}

/**
 * @typedef {object} LoadOptions
 * @property {(signal: AbortSignal) => Promise<any>} fetch - Gets the data, such as getJson('menu.json', signal).
 * @property {string} [name] - What is loading, for screen readers: 'the menu'. 'content' if left out.
 * @property {() => (Element | Element[] | string)} [skeleton] - Shapes to show while waiting, such as skeletons.list(8).
 * @property {(data: any) => (Element | Element[] | string)} [render] - Turns the data into elements. Strings are HTML: use elements for anything a visitor wrote.
 * @property {(data: any) => boolean} [isEmpty] - Whether there is nothing to show. Empty lists and null count as nothing.
 * @property {(data: any) => number} [count] - How many items arrived, for screen readers.
 */

/**
 * Loads content into a region: shows a skeleton only if the wait is long,
 * then the content, the empty state or the error state with Try again.
 * A newer call on the same region cancels the older one.
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {LoadOptions} options
 * @returns {Promise<void>}
 */
export async function load(region, options) {
    const { name = 'content', fetch: request, skeleton, render = (data) => data, isEmpty = isNothing, count = howMany } = options;
    runs.get(region)?.abort();
    const run = new AbortController();
    runs.set(region, run);

    const hadFocus = region.contains(document.activeElement);
    if (skeleton) {
        fill(contentOf(region), skeleton());
    }
    setState(region, 'loading');

    const retry = /** @type {HTMLElement | null} */ (region.querySelector('[data-dp-retry]'));
    if (retry) {
        retry.onclick = () => load(region, options);
    }

    // A short wait is silent, the same way it is invisible
    const delay = parseFloat(getComputedStyle(region).getPropertyValue('--dp-skeleton-delay')) * 1000;
    let spoke = false;
    const timer = setTimeout(
        () => {
            spoke = true;
            say(`Loading ${name}`);
        },
        Number.isNaN(delay) ? 200 : delay
    );

    try {
        const data = await request(run.signal);
        if (run.signal.aborted) {
            return;
        }
        if (isEmpty(data)) {
            setState(region, 'empty');
            say(`Nothing to show in ${name}`);
        } else {
            const box = contentOf(region);
            const height = box.offsetHeight;
            fill(box, render(data));
            setState(region, 'loaded');
            hold(box, height);
            const items = count(data);
            if (spoke || hadFocus) {
                say(`Finished loading ${name}${items > 1 ? `, ${items} items` : ''}`);
            }
        }
    } catch (error) {
        if (run.signal.aborted) {
            return;
        }
        console.error(`[depth-ui] Loading ${name} failed.`, error);
        setState(region, 'error');
        say(`Loading ${name} failed`);
    } finally {
        clearTimeout(timer);
    }

    // "Try again" had focus and is gone now: keep the keyboard in this region
    if (hadFocus && !region.contains(document.activeElement)) {
        if (region.dataset.dpRegion === 'error' && retry) {
            retry.focus({ preventScroll: true });
        } else {
            region.tabIndex = -1;
            region.focus({ preventScroll: true });
        }
    }
}
