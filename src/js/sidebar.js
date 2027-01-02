/* Sidebar: the collapse button, and what the browser remembers of it. The rest
   of the sidebar is CSS alone.

     <aside class="dp-sidebar" data-dp-remember="main">    kept under this name

   head.js puts a kept choice back before the first paint. It has the same key
   and values: change both together. */
import { sendState } from './state-event.js';

/** What a kept choice is stored under, before the sidebar's name */
const STORAGE_KEY = 'depth-ui-sidebar:';

/** @typedef {'collapsed' | 'open'} SidebarState */

/** @type {WeakSet<Element>} Sidebars that are as the visitor left them, so dp.refresh() leaves them */
const restored = new WeakSet();
let hasWarned = false;

/* The name its choice is kept under, or null when it isn't kept */
function findName(sidebar) {
    const name = sidebar.getAttribute('data-dp-remember');
    if (name === '' && !hasWarned) {
        hasWarned = true;
        console.warn('[depth-ui] data-dp-remember needs a name, such as data-dp-remember="main". Nothing is remembered.');
    }
    return name || null;
}

/* Only the two known values are read back */
function readChoice(name) {
    try {
        const saved = localStorage.getItem(STORAGE_KEY + name);
        return saved === 'collapsed' || saved === 'open' ? saved : null;
    } catch {
        return null; // storage is blocked
    }
}

function saveChoice(name, state) {
    try {
        localStorage.setItem(STORAGE_KEY + name, state);
    } catch {
        // storage is blocked or full: the choice lasts as long as this page
    }
}

/* aria-expanded on the sidebar's own buttons, not on those of one inside it */
function matchButtons(sidebar) {
    const isOpen = String(!sidebar.hasAttribute('data-dp-collapsed'));
    for (const button of sidebar.querySelectorAll('[data-dp-sidebar-toggle]')) {
        if (button.closest('.dp-sidebar') === sidebar) {
            button.setAttribute('aria-expanded', isOpen);
        }
    }
}

/* Sets the look with no motion: the visitor didn't just ask for it */
function showAtOnce(sidebar, isCollapsed) {
    sidebar.setAttribute('data-dp-restoring', '');
    sidebar.toggleAttribute('data-dp-collapsed', isCollapsed);
    sidebar.getBoundingClientRect(); // the browser takes the new look in while motion is off
    sidebar.removeAttribute('data-dp-restoring');
}

/** @param {Event} event - A click anywhere on the page. */
function toggleSidebar(event) {
    const button = /** @type {Element} */ (event.target).closest?.('[data-dp-sidebar-toggle]');
    const sidebar = button?.closest('.dp-sidebar');
    if (!button || !sidebar || event.defaultPrevented) {
        return;
    }
    /** @type {SidebarState} */
    const state = sidebar.toggleAttribute('data-dp-collapsed') ? 'collapsed' : 'open';
    matchButtons(sidebar);
    restored.add(sidebar);
    const name = findName(sidebar);
    if (name) {
        saveChoice(name, state);
    }
    sendState(sidebar, { state });
}

/**
 * Puts a sidebar with data-dp-remember back as the visitor left it, with no
 * motion and no dp:state, and makes its button's aria-expanded match. It reads
 * the saved choice once for each sidebar.
 * @param {Element} sidebar - A .dp-sidebar with data-dp-remember.
 * @returns {void}
 * @example restoreSidebar(document.querySelector('.dp-sidebar[data-dp-remember]'));
 */
export function restoreSidebar(sidebar) {
    const name = findName(sidebar);
    if (!name) {
        return;
    }
    const choice = restored.has(sidebar) ? null : readChoice(name);
    restored.add(sidebar);
    if (choice) {
        showAtOnce(sidebar, choice === 'collapsed');
    }
    matchButtons(sidebar);
}

/* The Back button can bring a page back as it was left, before a choice made since on another page */
function restoreAgain(event) {
    if (event.persisted) {
        for (const sidebar of document.querySelectorAll('.dp-sidebar[data-dp-remember]')) {
            restored.delete(sidebar);
            restoreSidebar(sidebar);
        }
    }
}

/**
 * Makes every button with data-dp-sidebar-toggle collapse and expand the
 * .dp-sidebar around it. One listener covers buttons added later too. The
 * sidebar sends dp:state, and its choice is kept when it has data-dp-remember.
 * A page the Back button brings back takes the choice made since.
 * @returns {() => void} Stops both.
 * @example const stop = startSidebar();
 */
export function startSidebar() {
    document.addEventListener('click', toggleSidebar);
    addEventListener('pageshow', restoreAgain);
    return () => {
        document.removeEventListener('click', toggleSidebar);
        removeEventListener('pageshow', restoreAgain);
    };
}
