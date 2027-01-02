/* Loading: switches a region between loading, ready, empty and error.

     <section data-dp-region>
         <div data-dp-content></div>
         <div class="dp-state" data-dp-when="empty" hidden>...</div>
         <div class="dp-state" data-dp-when="error" hidden>... <button data-dp-retry>Try again</button></div>
     </section>

     dp.fill(region, {
         name: 'menu',
         source: (signal) => dp.fetchJson('menu.json', signal),
         skeleton: () => dp.skeletons.list(8),
         render: (items) => items.map(row)
     });

   The skeleton shows only when the wait is longer than --dp-skeleton-delay,
   and goes the moment the content is there. Nothing is held back on purpose. */
import { announce } from './status.js';
import { isVisitorIn } from './last-press.js';
import { describeValue } from './describe-value.js';
import { sendState } from './state-event.js';
import { setUpContent } from './content-setup.js';
import { swapKeepingPlace, waitForStill } from './keep-place.js';
import { sayWord } from './words.js';

const runs = new WeakMap(); // region -> its newest request, so an old answer can't win
/* Regions that said "Loading" and have not said how it ended, also when a newer load took over */
const saidLoading = new WeakSet();
const shownCounts = new WeakMap(); // region -> how many items its content has

const STATES = ['loading', 'ready', 'empty', 'error'];

/** @param {unknown} region @param {string} name */
function needElement(region, name) {
    if (!(region instanceof Element)) {
        throw new TypeError(`[depth-ui] ${name}() needs an element, and got ${describeValue(region)}.`);
    }
}

/** @param {HTMLElement} region @returns {HTMLElement} */
const contentOf = (region) => /** @type {HTMLElement | null} */ (region.querySelector('[data-dp-content]')) || region;

/**
 * @typedef {'loading' | 'ready' | 'empty' | 'error'} RegionState
 */

/**
 * Sets the state of a region by hand. fill() does this for you.
 * Handy when you load things yourself: the region shows its content when
 * it is 'ready', and the part marked data-dp-when="empty" or "error" only in that state.
 * When this changes the state, the region sends dp:state.
 * @example dp.showState(document.querySelector('[data-dp-region]'), 'empty')
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {RegionState} state - 'loading' (the shapes show while you wait), 'ready' (the content shows), 'empty' (there was nothing to show) or 'error' (it went wrong).
 * @returns {void}
 * @throws {TypeError} When region is not an element or the state is not one of the four.
 */
export function showState(region, state) {
    needElement(region, 'showState');
    if (!STATES.includes(state)) {
        const hint = /** @type {unknown} */ (state) === 'loaded' ? " 'loaded' is now 'ready'." : '';
        const given = typeof state === 'string' ? JSON.stringify(state) : describeValue(state);
        throw new TypeError(`[depth-ui] showState() knows ${STATES.join(', ')}, not ${given}.${hint}`);
    }
    // only a change is news, so a listener that calls this again comes to an end
    const isNews = region.dataset.dpRegion !== state;
    applyState(region, state);
    if (isNews) {
        sendState(region, { state });
    }
}

/* What a state looks like on the region, without telling anyone */
function applyState(region, state) {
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
 * The address is read against the address of the page (not against a <base>
 * tag), so a base tag injected into the page can't send the request elsewhere.
 * A file of this site that redirects to another site fails instead of being
 * read. A request to another site is made as you wrote it.
 * @template [T=any] What the file holds, such as a list of menu items.
 * @example const items = await dp.fetchJson('menu.json')
 * @example dp.fill(region, { source: (signal) => dp.fetchJson('menu.json', signal), render: (items) => items.map(row) })
 * @param {string} address - Where the file is, such as 'menu.json'.
 * @param {AbortSignal} [signal] - Stops the request, such as the one fill() passes in.
 * @returns {Promise<T>} The data in the file.
 * @throws {Error} The promise rejects if the server answers 404, 500 and so on, if the answer isn't JSON, or if a file of this site redirects to another site.
 */
export async function fetchJson(address, signal) {
    const url = new URL(address, location.href);
    const response = await fetch(url.href, { signal, credentials: 'same-origin' });
    if (url.origin === location.origin) {
        cameFromOwnSite(response, url);
    }
    if (!response.ok) {
        throw new Error(`${address} answered ${response.status}`);
    }
    return response.json();
}

/* Attributes that hold an address. to, from, by and values are where SVG
   animations can put one. The others are old or rare, and cost nothing to check. */
const LINKS = [
    'href',
    'src',
    'srcset',
    'action',
    'xlink:href',
    'data',
    'poster',
    'background',
    'ping',
    'cite',
    'codebase',
    'longdesc',
    'manifest',
    'usemap',
    'lowsrc',
    'dynsrc',
    'to',
    'from',
    'by',
    'values'
];
/* A form's action may only be an address of this site (a form sends what the visitor typed).
   formaction isn't here: REACHES_OUT drops it on every button. */
const OWN_SITE_ONLY = ['action'];
/* Links may also open the mail or phone app. */
const MAY_CONTACT = ['href', 'xlink:href'];
/* Attributes that reach past the part: style can lay an invisible button over
   the whole page, and these others point at a form, popover or button of the
   page around it by id. A part gets classes instead. */
const REACHES_OUT = new Set([
    'style',
    'form',
    'formaction',
    'formmethod',
    'formenctype',
    'formtarget',
    'formnovalidate',
    'popovertarget',
    'popovertargetaction',
    'commandfor',
    'command'
]);

/* Elements that act outside the part they sit in, or run or load something
   as soon as they are on the page. A part is a piece of a page: it has no
   business changing the base address, redirecting, loading styles or frames. */
const OUTSIDE = new Set([
    'script',
    'base',
    'meta',
    'link',
    'style',
    'iframe',
    'frame',
    'frameset',
    'object',
    'embed',
    'applet',
    'portal',
    'noscript',
    'foreignobject',
    'bgsound'
]);

// Browsers ignore spaces and control characters in an address: "java\tscript:" still runs
const squash = (value) => value.replace(/[\u0000-\u0020\u007f-\u009f\u00a0\u1680\u2000-\u200f\u2028\u2029\u202f\u205f\u3000\ufeff]/g, '');

/* Whether one address may stay: http(s) or no scheme at all, plus mailto and
   tel for links. Anything else (javascript:, data:, vbscript:, blob: ...) goes. */
function isSafeAddress(value, name) {
    const plain = squash(value);
    const scheme = /^([a-z][a-z0-9+.-]*):/i.exec(plain)?.[1].toLowerCase();
    if (OWN_SITE_ONLY.includes(name)) {
        try {
            const url = new URL(plain, location.href);
            return url.origin === location.origin && (url.protocol === 'http:' || url.protocol === 'https:');
        } catch {
            return false;
        }
    }
    if (!scheme) {
        return true;
    }
    return scheme === 'http' || scheme === 'https' || (MAY_CONTACT.includes(name) && (scheme === 'mailto' || scheme === 'tel'));
}

/* srcset holds several addresses with sizes, values several separated by ";". */
function isSafeValue(name, value, tag) {
    if (name === 'srcset') {
        return value.split(',').every((candidate) => !candidate.trim() || isSafeAddress(candidate.trim().split(/\s+/)[0], name));
    }
    if (name === 'values') {
        return value.split(';').every((item) => isSafeAddress(item, name));
    }
    if (tag === 'use' && MAY_CONTACT.includes(name)) {
        return squash(value).startsWith('#'); // <use> may point at a shape in the part, not at another file
    }
    return isSafeAddress(value, name);
}

/* Only the page's own site. A page from anywhere else could hold anything. */
function ownSite(address) {
    if (typeof address !== 'string' || !address.trim()) {
        throw new TypeError('fetchHtml needs the address of a page');
    }
    const url = new URL(address, location.href);
    // data:, javascript: and file pages have no site of their own ("null")
    if (url.origin === 'null' || url.origin !== location.origin) {
        throw new Error(`fetchHtml only reads pages of this site, not ${url.origin}`);
    }
    return url;
}

/* fetch follows redirects, so a page of this site can send it on to another
   site. response.url is where it ended up. It is empty only when nothing says
   otherwise, and then it is the address that was asked for, already checked. */
function cameFromOwnSite(response, address) {
    let url = null;
    try {
        url = new URL(response.url || address);
    } catch {
        // Not an address at all, so not one of this site's
    }
    if (!url || url.origin === 'null' || url.origin !== location.origin) {
        throw new Error(`fetchHtml only reads pages of this site, not ${url ? url.origin : response.url}`);
    }
}

/* Takes out what would run or act as soon as the part is on the page:
   scripts, inline handlers such as onerror, srcdoc frames, the elements in
   OUTSIDE, the attributes in REACHES_OUT, rel="opener", and addresses that
   are not http(s) or relative. This happens in
   the parsed page, which runs and loads nothing, before the part is copied
   into this one. What a <template> holds is cleaned too: it is kept apart,
   where querySelectorAll doesn't look, until a script uses it. */
function defuse(part) {
    for (const element of [...part.querySelectorAll('*')]) {
        if (OUTSIDE.has((element.localName ?? element.tagName).toLowerCase())) {
            element.remove();
        }
    }
    for (const element of [part, ...part.querySelectorAll('*')]) {
        const tag = (element.localName ?? element.tagName ?? '').toLowerCase();
        for (const { name, value } of [...(element.attributes ?? [])]) {
            const lower = name.toLowerCase();
            const opener = lower === 'rel' && /(^|\s)opener(\s|$)/i.test(value);
            if (
                lower.startsWith('on') ||
                lower === 'srcdoc' ||
                REACHES_OUT.has(lower) ||
                opener ||
                (LINKS.includes(lower) && !isSafeValue(lower, value, tag))
            ) {
                element.removeAttribute(name);
            }
        }
        if (element.tagName === 'TEMPLATE') {
            defuse(element.content); // has no attributes of its own
        }
    }
    return part;
}

/**
 * Takes one part out of another page of the site, such as the list in menu.html.
 * The same page is what visitors without JavaScript open through a link.
 *
 * Only pages of the same site are read, also when the server redirects. The
 * address is read against the address of the page, not against a <base> tag.
 *
 * The part comes without anything that could run or act outside it:
 * - scripts and inline event handlers such as onclick, also inside a <template>
 * - <base>, <meta>, <link>, <style>, <iframe>, <frame>, <object>, <embed>, <applet>,
 *   <portal>, <noscript> and <foreignObject>, which change the page, load other
 *   files or redirect. Style the part with your own stylesheet instead.
 * - the srcdoc attribute
 * - addresses (href, src, srcset, poster, xlink:href and the like) that are not
 *   http(s) or relative: javascript:, data:, vbscript: and blob: links are dropped.
 *   mailto: and tel: stay on links only.
 * - a form action that points to another site
 * - style, form and the form... attributes on buttons, popovertarget, commandfor
 *   and rel="opener", which reach the page around the part. Use classes instead.
 *
 * Text, images, links, forms, video, audio and SVG shapes are kept.
 * @example const list = await dp.fetchHtml('menu.html', '#items')
 * @example dp.fill(region, { source: (signal) => dp.fetchHtml('menu.html', '#items', signal) })
 * @param {string} url - The page, on the same site.
 * @param {string} selector - The part, as a CSS selector, such as '#items'.
 * @param {AbortSignal} [signal] - Stops the request, such as the one fill() passes in.
 * @returns {Promise<Element | null>} A copy of the part, or null when the page has none or the part is one of the removed elements.
 * @throws {Error} The promise rejects if the address is on another site, also after a redirect (this only reads your own site's pages), or the server answers with an error.
 */
export async function fetchHtml(url, selector, signal) {
    const address = ownSite(url);
    const response = await fetch(address.href, { signal, credentials: 'same-origin' });
    cameFromOwnSite(response, address);
    if (!response.ok) {
        throw new Error(`${url} answered ${response.status}`);
    }
    const page = new DOMParser().parseFromString(await response.text(), 'text/html');
    const part = page.querySelector(selector);
    if (!part || OUTSIDE.has((part.localName ?? part.tagName).toLowerCase())) {
        return null;
    }
    return document.importNode(defuse(part), true);
}

/* The mark dp.html() puts on HTML you wrote. It is a symbol, so JSON from a
   server can't carry it: { "html": "..." } in fetched data stays data. */
/** @type {unique symbol} */
const OWN_HTML = Symbol.for('depth-ui.own-html');

/**
 * Marks HTML you wrote yourself, so fill() puts it in as HTML. Use it only
 * for your own markup: never for text or data from a visitor or a server,
 * because the HTML runs as it is. Everything else render() gives back is
 * shown as text.
 * @example dp.fill(region, { source: async () => 'Hello', render: () => dp.html('<p>My own <b>HTML</b></p>') })
 * @param {string} markup - Your own HTML.
 * @returns {OwnHtml} Something to give back from render() or skeleton().
 * @throws {TypeError} If markup isn't a string.
 */
export function html(markup) {
    if (typeof markup !== 'string') {
        throw new TypeError(`[depth-ui] html() needs a string, and got ${describeValue(markup)}.`);
    }
    return Object.freeze({ [OWN_HTML]: markup });
}

/* "made" is what render() or skeleton() gave back. Text goes in as text, so
   words from a visitor can never turn into HTML. HTML has to be marked with
   dp.html(), and only for HTML you wrote yourself. */
function put(box, made) {
    if (made == null) {
        box.replaceChildren();
        return;
    }
    if (typeof made === 'object' && OWN_HTML in made) {
        box.innerHTML = made[OWN_HTML];
        return;
    }
    if (typeof made === 'object' && !(made instanceof Node) && !Array.isArray(made) && 'html' in made) {
        throw new TypeError(
            "[depth-ui] render() gave back { html }, which isn't read any more: data from a server could use it to run code. Wrap HTML you wrote yourself in dp.html('...')."
        );
    }
    const items = Array.isArray(made) ? made : [made];
    for (const item of items) {
        if (!(item instanceof Node) && typeof item !== 'string' && typeof item !== 'number') {
            throw new TypeError(`[depth-ui] render() gave back ${describeValue(item)}. Give back text, elements, or dp.html('...') for your own HTML.`);
        }
    }
    box.replaceChildren(...items.map((item) => (typeof item === 'number' ? String(item) : item)));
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
 * HTML you wrote yourself, marked by dp.html(). Make it only with dp.html().
 * @typedef {{ readonly [OWN_HTML]: string }} OwnHtml
 */

/**
 * What render() and skeleton() give back: an element, text, a list of them,
 * or dp.html('...') for HTML you wrote yourself. null shows nothing.
 * @typedef {Node | string | number | (Node | string | number)[] | OwnHtml | null | undefined} Made
 */

/**
 * @template [T=any] What source gives back, such as a list of menu items.
 * @typedef {object} FillOptions
 * @property {(signal: AbortSignal) => Promise<T>} source - Gets the data, such as (signal) => dp.fetchJson('menu.json', signal). The signal stops the request when a newer fill() starts.
 * @property {string} [name] - What is loading, for screen readers: 'the menu'. 'this part' if left out.
 * @property {() => Made} [skeleton] - Shapes to show while waiting, such as () => dp.skeletons.list(8).
 * @property {(data: T) => Made} [render] - Turns the data into what is shown. Text is shown as text; HTML only through dp.html('...'). Shows the data as it is if left out.
 * @property {(data: T) => boolean} [isEmpty] - Whether there is nothing to show. Empty lists and null count as nothing if left out.
 * @property {(data: T) => number} [count] - How many items arrived, for screen readers. The length of a list if left out.
 * @property {boolean} [keep] - Loads new content without clearing the old. See fill().
 */

/**
 * Loads content into a region: shows a skeleton only if the wait is long,
 * then the content, the empty state or the error state with Try again.
 * Once dp.start() has run, what it shows is set up as dp.refresh(region) does,
 * so remove buttons and sortable tables in it work.
 * A newer call on the same region cancels the older one. The region sends
 * dp:state for loading and then for how it ended; a cancelled call sends no end.
 *
 * With keep, a region that is ready or empty goes on showing what it has while
 * the new content is on its way: it is only marked busy, with no skeleton and no
 * "Loading". When the new content comes, focus goes to the element of the same
 * id, what the visitor was reading stays where it is, and it is read out only
 * when the number of items changed, which a list the server wrote doesn't have
 * on its first such load. When it fails, the old content stays, the
 * region keeps its state, and dp:state says 'error' with what was thrown. The
 * first load, and one after an error, go as without keep. The content is
 * replaced, so don't use keep around fields someone is filling in.
 * @template [T=any] What source gives back.
 * @example dp.fill(region, { name: 'the menu', source: (signal) => dp.fetchJson('menu.json', signal), skeleton: () => dp.skeletons.list(8), render: (items) => items.map((item) => item.name) })
 * @example dp.fill(region, { source: async () => 'Hello', render: () => dp.html('<p>My own <b>HTML</b></p>') })
 * @example let next; async function load() { await dp.fill(region, { source, render, keep: true }); clearTimeout(next); next = setTimeout(load, 30000); } // stays up to date
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {FillOptions<T>} options - What to load and how to show it. Only source is needed.
 * @returns {Promise<void>} Done when the content, the empty state or the error state is showing. A failed load doesn't reject: the region shows its error state, with Try again, or with keep what it had.
 * @throws {TypeError} The promise rejects if region isn't an element, an option that takes a function got something else, or keep isn't true or false.
 */
export async function fill(region, options) {
    needElement(region, 'fill');
    const { name: given, source, skeleton, render = (data) => data, isEmpty = isNothing, count = howMany, keep } = options ?? {};
    for (const [key, value] of Object.entries({ source, skeleton, render, isEmpty, count })) {
        if (typeof value !== 'function' && (key === 'source' || value !== undefined)) {
            throw new TypeError(`[depth-ui] fill() needs ${key} to be a function, and got ${describeValue(value)}.`);
        }
    }
    if (keep !== undefined && typeof keep !== 'boolean') {
        throw new TypeError(`[depth-ui] fill() needs keep to be true or false, and got ${describeValue(keep)}.`);
    }
    const isNamed = typeof given === 'string' && Boolean(given.trim());
    const name = isNamed ? given : sayWord('thisPart');
    const logName = isNamed ? given : 'this part'; // the console stays in English
    runs.get(region)?.abort();
    const run = new AbortController();
    runs.set(region, run);

    const isKept = keep === true && ['ready', 'empty'].includes(region.dataset.dpRegion);
    // what is kept stays usable, so where focus is counts when the new content comes
    let hadFocus = !isKept && region.contains(document.activeElement);
    const wasAsked = isVisitorIn(region); // such as with Try again
    if (isKept) {
        region.setAttribute('aria-busy', 'true');
    } else {
        if (skeleton) {
            try {
                put(contentOf(region), skeleton());
            } catch (error) {
                console.error(`[depth-ui] The skeleton for ${logName} failed.`, error);
            }
        }
        applyState(region, 'loading');
    }

    const retry = /** @type {HTMLElement | null} */ (region.querySelector('[data-dp-retry]'));
    if (retry) {
        retry.onclick = () => fill(region, options);
    }

    // A short wait is silent, the same way it is invisible
    const delay = parseFloat(getComputedStyle(region).getPropertyValue('--dp-skeleton-delay')) * 1000;
    const timer = isKept
        ? undefined
        : setTimeout(
              () => {
                  saidLoading.add(region);
                  announce(sayWord('loading', name));
              },
              Number.isNaN(delay) ? 200 : delay
          );

    /** @type {{ state: RegionState, count?: number, error?: unknown }} */
    let ending;
    try {
        sendState(region, { state: 'loading' });
        const data = await source(run.signal);
        if (run.signal.aborted) {
            return;
        }
        const box = contentOf(region);
        if (isKept) {
            await waitForStill(box);
            if (run.signal.aborted) {
                return; // a newer load took over while the page was moving
            }
        }
        // undefined for content that something else put there
        const itemsBefore = region.dataset.dpRegion === 'empty' ? 0 : shownCounts.get(region);
        /* Shows the new content, and says whether focus was in the old one */
        const show = (swap) => {
            if (isKept) {
                hadFocus = swapKeepingPlace(region, box, swap);
            } else {
                swap();
            }
        };
        if (isEmpty(data)) {
            show(() => applyState(region, 'empty'));
            shownCounts.set(region, 0);
            ending = { state: 'empty' };
            if (!isKept || itemsBefore !== 0) {
                announce(sayWord('nothing', name));
            }
        } else {
            const height = box.offsetHeight;
            const made = render(data);
            const items = count(data); // after render, which may work it out, and before put: one that throws must not show ready
            show(() => {
                put(box, made);
                applyState(region, 'ready');
                setUpContent(region);
            });
            if (!isKept) {
                hold(box, height);
            }
            shownCounts.set(region, items);
            ending = { state: 'ready', count: items };
            const isNews = isKept ? itemsBefore !== undefined && itemsBefore !== items : wasAsked;
            if (saidLoading.has(region) || isNews) {
                announce(sayWord('loaded', name, items));
            }
        }
    } catch (error) {
        if (run.signal.aborted) {
            return;
        }
        console.error(`[depth-ui] Loading ${logName} failed.`, error);
        ending = { state: 'error', error };
        if (isKept) {
            region.setAttribute('aria-busy', 'false'); // what it had stays, and nothing is read out
        } else {
            applyState(region, 'error');
            // Say what to do next, not only what went wrong
            announce(sayWord('loadFailed', name, retry?.textContent.trim() || undefined));
        }
    } finally {
        clearTimeout(timer);
    }
    saidLoading.delete(region); // the ending is said, or nothing was

    // "Try again" had focus and is gone now: keep the keyboard in this region.
    // Safari still reports a hidden button as focused for a moment, so a
    // focused element that can't be seen counts as gone too.
    const focused = document.activeElement;
    if (hadFocus && (!region.contains(focused) || focused?.checkVisibility?.() === false)) {
        if (region.dataset.dpRegion === 'error' && retry) {
            retry.focus({ preventScroll: true });
        } else {
            region.tabIndex = -1;
            region.focus({ preventScroll: true });
        }
    }

    // last, so a listener that moves focus or loads again has the final word
    if (!run.signal.aborted) {
        sendState(region, ending);
    }
}
