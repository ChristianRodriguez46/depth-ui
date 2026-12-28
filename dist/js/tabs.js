/* Tabs: turns links to sections into tabs, by the ARIA pattern. One stop for
   Tab, arrow keys, Home and End, and only the chosen panel shows. The address
   can open a tab, Back works, and find in page reaches a hidden panel. Without
   this file the links jump to sections that all show. */

const FOCUSABLE = 'a[href], button, input, select, textarea, summary, [tabindex]';
/* Those of them Tab passes by all the same */
const PASSED_BY = '[disabled], fieldset[disabled] *, input[type="hidden"], [tabindex="-1"]';

let listening = false;
let shownAtStart = []; // the panels this history entry showed before, as after a reload
let made = 0; // numbers the ids given to tabs that have none
/** The panels given a tabindex here. One the page wrote itself stays as written. */
const madeFocusable = new WeakSet();

/** The matching elements of one set of tabs, leaving out any nested set's. */
const ownOf = (set, selector) => /** @type {HTMLElement[]} */ ([...set.querySelectorAll(selector)]).filter((part) => part.closest('.dp-tabs') === set);

/** The id an address points at. An address that is badly written is read as it is. @param {string} hash */
function idOf(hash) {
    const id = hash.slice(1);
    try {
        return decodeURIComponent(id);
    } catch {
        return id;
    }
}

/** Each tab of a set with the panel its link points at. A link without one is left a link. */
function pairsOf(set) {
    const panels = ownOf(set, '.dp-tabs-panel');
    return ownOf(set, '.dp-tabs-tab').flatMap((tab) => {
        const href = tab.getAttribute('href') ?? '';
        const panel = href.startsWith('#') && panels.find((one) => one.id === idOf(href));
        return panel ? [{ tab, panel }] : [];
    });
}

/** Scrolls the row of tabs, and nothing else, until the whole tab shows. */
function showInRow(tab) {
    const row = tab.closest('.dp-tabs-list');
    const box = row.getBoundingClientRect();
    const { left, right } = tab.getBoundingClientRect();
    const past = left < box.left ? left - box.left : Math.max(0, right - box.right);
    if (past) {
        row.scrollLeft += past;
    }
}

/** Shows one tab's panel and hides the others, and has a newly shown panel send dp:select. */
function select(pairs, chosen) {
    // Hidden this way, find in page still looks inside, where the browser can
    const hiding = 'onbeforematch' in document ? 'until-found' : '';
    const isNew = chosen.tab.getAttribute('aria-selected') !== 'true';
    for (const { tab, panel } of pairs) {
        const isChosen = tab === chosen.tab;
        tab.setAttribute('aria-selected', String(isChosen));
        tab.setAttribute('tabindex', isChosen ? '0' : '-1');
        // A hidden panel can still be focused itself, so Tab has to pass it by
        if (madeFocusable.has(panel)) {
            panel.setAttribute('tabindex', isChosen ? '0' : '-1');
        }
        if (isChosen) {
            panel.removeAttribute('hidden');
        } else {
            panel.setAttribute('hidden', hiding);
        }
    }
    showInRow(chosen.tab);
    if (isNew) {
        chosen.panel.dispatchEvent(new CustomEvent('dp:select', { bubbles: true }));
    }
}

/** Selects, in every set around an element, the tab whose panel holds it. Says whether any tab changed. */
function reveal(element) {
    let changed = false;
    for (let panel = element.closest('.dp-tabs-panel'); panel; panel = panel.parentElement?.closest('.dp-tabs-panel')) {
        const set = panel.closest('.dp-tabs');
        const pairs = set ? pairsOf(set) : [];
        const pair = pairs.find((one) => one.panel === panel);
        if (pair && pair.tab.getAttribute('aria-selected') === 'false') {
            select(pairs, pair);
            changed = true;
        }
    }
    return changed;
}

/**
 * The page's history state with the ids of the shown panels added, for Back and
 * Forward. State that isn't a plain object is the page's alone, and stays so.
 */
function stateWithTabs() {
    const { state } = history;
    const shown = [...document.querySelectorAll('.dp-tabs-tab[aria-selected="true"]')].map((tab) => tab.getAttribute('aria-controls'));
    return state === null || Object.getPrototypeOf(state) === Object.prototype ? { ...state, dpTabs: shown } : state;
}

/** Notes on the current history entry what it shows. */
const remember = () => history.replaceState(stateWithTabs(), '');

/** The element the address points at, or null. */
const addressed = () => (location.hash ? document.getElementById(idOf(location.hash)) : null);

/* A link to a place on the page: open the tabs around it */
function followAddress() {
    const target = addressed();
    if (target && reveal(target)) {
        target.scrollIntoView({ block: 'nearest' }); // the browser couldn't, while it was hidden
    }
    remember();
}

/* Back, Forward or a link. Only a step that showed tabs before has their ids. @param {PopStateEvent} event */
function onStep(event) {
    const shown = event.state?.dpTabs;
    if (!shown) {
        followAddress();
        return;
    }
    for (const set of document.querySelectorAll('.dp-tabs')) {
        const pairs = pairsOf(set);
        const pair = pairs.find((one) => shown.includes(one.panel.id));
        if (pair?.tab.getAttribute('role') === 'tab') {
            select(pairs, pair);
        }
    }
}

/** The tab an event happened on, once it has been set up. @param {Event} event */
function tabOf(event) {
    const tab = event.target instanceof Element ? /** @type {HTMLElement | null} */ (event.target.closest('.dp-tabs-tab')) : null;
    return tab?.getAttribute('role') === 'tab' ? tab : null;
}

/** Chooses a tab and puts it in the address, by history.pushState or replaceState. */
function choose(tab, write) {
    const pairs = pairsOf(tab.closest('.dp-tabs'));
    const pair = pairs.find((one) => one.tab === tab);
    if (pair && tab.getAttribute('aria-selected') !== 'true') {
        select(pairs, pair);
        write.call(history, stateWithTabs(), '', tab.getAttribute('href'));
    }
}

/* A click with a modifier opens the link elsewhere, as for any link */
function onClick(event) {
    const tab = tabOf(event);
    if (!tab || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
        return;
    }
    event.preventDefault(); // the page stays where it is
    choose(tab, history.pushState);
}

/** @param {KeyboardEvent} event */
function onKey(event) {
    const tab = tabOf(event);
    if (!tab || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) {
        return;
    }
    if (event.key === ' ') {
        event.preventDefault(); // links don't take Space on their own
        tab.click();
        return;
    }
    const tabs = pairsOf(tab.closest('.dp-tabs')).map((pair) => pair.tab);
    const at = tabs.indexOf(tab);
    const forward = getComputedStyle(tab).direction === 'rtl' ? -1 : 1;
    const step = { ArrowRight: forward, ArrowLeft: -forward, Home: -at, End: tabs.length - 1 - at }[event.key];
    if (step === undefined) {
        return;
    }
    event.preventDefault();
    const next = tabs[(at + step + tabs.length) % tabs.length];
    next.focus();
    choose(next, history.replaceState); // arrows through the row don't fill up Back
}

/* Find in page, or a link to text, is about to show something in a hidden panel */
function onFound(event) {
    if (event.target instanceof Element && reveal(event.target)) {
        remember();
    }
}

function listen() {
    if (listening) {
        return;
    }
    listening = true;
    shownAtStart = history.state?.dpTabs ?? [];
    document.addEventListener('click', onClick, true); // before handlers that stop a link
    document.addEventListener('keydown', onKey);
    document.addEventListener('beforematch', onFound);
    addEventListener('popstate', onStep);
}

/**
 * Turns one set of links and sections into tabs. Calling it again picks up
 * tabs added since, and keeps the one that is chosen.
 * @example startTabs(document.querySelector('.dp-tabs'))
 * @param {Element} set - The .dp-tabs element.
 * @returns {void}
 */
export function startTabs(set) {
    const list = ownOf(set, '.dp-tabs-list')[0];
    const pairs = pairsOf(set);
    if (!list || !pairs.length) {
        return;
    }
    listen();
    const chosenBefore = pairs.find(({ tab }) => tab.getAttribute('aria-selected') === 'true');
    list.setAttribute('role', 'tablist');
    for (const { tab, panel } of pairs) {
        tab.id ||= `dp-tab-${++made}`;
        tab.setAttribute('role', 'tab');
        tab.setAttribute('aria-controls', panel.id);
        panel.setAttribute('role', 'tabpanel');
        panel.setAttribute('aria-labelledby', tab.id);
        // A panel with nothing to focus takes focus itself, so Tab reaches its words
        if (!panel.hasAttribute('tabindex') && ![...panel.querySelectorAll(FOCUSABLE)].some((one) => !one.matches(PASSED_BY))) {
            madeFocusable.add(panel);
            panel.setAttribute('tabindex', '0');
        }
    }
    const target = chosenBefore ? null : addressed();
    const asked = target && pairs.find(({ panel }) => panel === target || panel.contains(target));
    const shownBefore = pairs.find(({ panel }) => shownAtStart.includes(panel.id));
    select(pairs, chosenBefore ?? shownBefore ?? asked ?? pairs[0]);
    remember();
    if (asked) {
        // The panels above it are gone now, so the page has to be moved again
        (target === asked.panel ? set : target).scrollIntoView({ block: 'nearest' });
    }
}
