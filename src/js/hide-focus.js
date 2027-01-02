/* Where focus goes when the element that holds it is hidden or closed.
   Internal: used by motion.js. */
import { announce } from './status.js';

/* Where each stand-in was put: it is gone once focus leaves it, and that is still the place to go back to */
const stoodIn = new WeakMap();

/* Where a span is not allowed: the stand-in goes after the whole list or table */
const ITEMS_ONLY = ['ul', 'ol', 'menu', 'dl', 'table', 'thead', 'tbody', 'tfoot', 'tr', 'colgroup', 'select', 'optgroup', 'datalist'];

/* Depth UI's own stand-in: it takes focus where the hidden element was, so
   the next Tab goes on from there, and goes away once focus moves on. */
function holdFocusAfter(element, said, how) {
    const page = element.ownerDocument;
    let spot = element;
    // a <div> in a <dl> holds only terms and descriptions, like the <dl> itself
    while (ITEMS_ONLY.includes(spot.parentNode?.localName) || spot.parentNode?.parentNode?.localName === 'dl') {
        spot = spot.parentNode;
    }
    const stand = page.createElement('span');
    stand.className = 'dp-hidden';
    stand.tabIndex = -1;
    stand.textContent = String(said ?? '');
    spot.after(stand);
    stoodIn.set(stand, spot.parentNode);
    // switching window or tab also blurs, and focus is still here on return
    stand.addEventListener('blur', () => page.activeElement !== stand && stand.remove());
    takeFocus(stand, how);
}

/* One of a set, so another of the set can take over its focus: a list item, a
   table row, or anything placed in one of the grids or a row of chips */
const isOneOfSet = (element) =>
    ['li', 'tr'].includes(element.localName) ||
    element.classList.contains('dp-list-item') ||
    ['dp-tiles', 'dp-grid', 'dp-chips'].some((grid) => element.parentNode?.classList?.contains(grid));

/** What a visitor can move to or press */
export const TAB_STOPS = 'a[href], button, input, select, textarea, summary, [tabindex]';
const findTabStops = (box) => [...box.querySelectorAll(TAB_STOPS)].filter((stop) => stop.getAttribute('tabindex') !== '-1');
const HEADINGS = 'h1, h2, h3, h4, h5, h6';
/* Where the search for a list's heading ends: a heading further out names something else */
const SCOPES = 'body, main, section, article, aside, nav, dialog, .dp-card';

/**
 * How focus is to move on from held. A control that showed no focus ring was
 * clicked, and the page must not scroll under the pointer. Read this while held
 * still has focus.
 * @param {HTMLElement | null} held - The control with focus, if it is inside what is hidden.
 * @returns {FocusOptions}
 */
export function chooseFocusOptions(held) {
    try {
        return { preventScroll: Boolean(held) && !held.matches(':focus-visible') };
    } catch {
        return {}; // a browser that doesn't know :focus-visible scrolls as it always did
    }
}

/* Whether node took focus: a hidden, disabled or inert one does not */
function takeFocus(node, how) {
    node.focus(how);
    return node.ownerDocument.activeElement === node;
}

/* For a heading or a box, which takes focus only while it holds it */
function lendFocus(node, how) {
    if (node.hasAttribute('tabindex')) {
        return takeFocus(node, how);
    }
    const page = node.ownerDocument;
    const done = new AbortController();
    const giveBack = () => {
        // switching window or tab also blurs, and focus is still here on return
        if (page.activeElement !== node) {
            node.removeAttribute('tabindex');
            done.abort();
        }
    };
    node.setAttribute('tabindex', '-1');
    node.addEventListener('blur', giveBack, { signal: done.signal });
    const taken = takeFocus(node, how);
    giveBack();
    return taken;
}

/* The others of the set, the nearest first: those after, then those before.
   A table's rows carry on into its next body. */
function findNeighbors(item) {
    const table = item.localName === 'tr' && item.closest('tbody') && item.closest('table');
    const all = table ? [...table.querySelectorAll('tbody tr')].filter((row) => row.closest('table') === table) : [...item.parentNode.children];
    const at = all.indexOf(item);
    return [...all.slice(at + 1), ...all.slice(0, at).reverse()].filter(
        (other) => isOneOfSet(other) && !other.hidden && !other.hasAttribute('data-dp-leaving')
    );
}

const isDismiss = (control) => Boolean(control?.hasAttribute('data-dp-dismiss'));

/* The same control in the neighbor, such as its Remove button, else its first
   one, else the neighbor itself. The same is the one in the same place, unless
   that takes a dismiss button to something else, such as a link the next Enter
   would follow. */
function focusNeighbor(item, held, how) {
    const place = findTabStops(item).indexOf(held);
    return findNeighbors(item).some((near) => {
        const stops = findTabStops(near);
        const same = (isDismiss(held) && !isDismiss(stops[place]) && stops.find(isDismiss)) || stops[place];
        const wanted = held === item ? [] : [same, ...stops];
        return wanted.some((stop) => stop && takeFocus(stop, how)) || lendFocus(near, how);
    });
}

/* The nearest heading above box, within the section or card it is in */
function findHeading(box) {
    // the box may itself be a <section>; only what is around it can end the search
    for (let node = box; node.parentNode && (node === box || !node.matches(SCOPES)); node = node.parentNode) {
        const siblings = [...node.parentNode.children];
        for (const before of siblings.slice(0, siblings.indexOf(node)).reverse()) {
            const heading = before.matches(HEADINGS) ? before : before.matches('header, .dp-card-head') && before.querySelector(HEADINGS);
            if (heading) {
                return heading;
            }
        }
    }
    return null;
}

/* After a field's last chip: the input it was chosen with */
function focusFieldControl(item, how) {
    const row = item.parentNode;
    const field = row.classList.contains('dp-chips') && row.closest('.dp-field');
    return Boolean(field) && [...field.querySelectorAll('input, select, textarea')].some((control) => !row.contains(control) && takeFocus(control, how));
}

/* Whether box still has anything to show without gone */
const holdsMore = (box, gone) =>
    [...box.childNodes].some(
        (node) =>
            node !== gone &&
            (node.nodeType === 1 ? !node.hidden && !node.hasAttribute('data-dp-leaving') : node.nodeType === 3 && node.textContent.trim() !== '')
    );

/* After the last of a set: the heading over the list, table or grid, else the box itself */
function focusBox(item, how) {
    let box = item.localName === 'tr' ? item.closest('table') : item.parentNode;
    const heading = findHeading(box);
    if (heading && lendFocus(heading, how)) {
        return true;
    }
    // a row of chips left empty is 0px high, so what holds it takes the focus
    if (box.classList.contains('dp-chips')) {
        for (let gone = item; box !== box.ownerDocument.body && !holdsMore(box, gone); box = box.parentNode) {
            gone = box;
        }
    }
    return lendFocus(box, how);
}

/**
 * A control and what holds it, the nearest first, up to <body>. Read it while
 * the control is on the page, to give focus back there later.
 * @param {any} node - The control.
 * @returns {HTMLElement[]}
 */
export function tracePlace(node) {
    const place = [];
    for (; node?.nodeType === 1 && node !== node.ownerDocument.body; node = node.parentNode ?? stoodIn.get(node)) {
        place.push(node);
    }
    return place;
}

/**
 * Gives focus back to a control, or as near to where it was as can be: one
 * that is hidden now passes it on as hide() does, and one that is gone leaves
 * it to what held it.
 * @param {HTMLElement[]} place - From tracePlace().
 * @param {FocusOptions} how - From chooseFocusOptions().
 * @returns {boolean} Whether focus moved.
 */
export function returnFocus(place, how) {
    for (const node of place.filter((one) => one.isConnected)) {
        const gone = node.closest('[hidden]');
        if (gone) {
            moveFocusOn(gone, node, '', how);
            return true;
        }
        if (takeFocus(node, how) || lendFocus(node, how)) {
            return true;
        }
    }
    return false;
}

/**
 * Focus is about to go away with the element. It goes to a neighbor in the
 * set, else to what holds the set, else to a spot where the element was.
 * Where focus wasn't inside, nothing moves and the words are only read out.
 * @param {Element} element - What is being hidden.
 * @param {HTMLElement | null} held - The control inside it with focus.
 * @param {string} said - What a screen reader hears. Nothing if empty.
 * @param {FocusOptions} how - From chooseFocusOptions().
 * @returns {void}
 */
export function moveFocusOn(element, held, said, how) {
    if (held && !(isOneOfSet(element) && (focusNeighbor(element, held, how) || focusFieldControl(element, how) || focusBox(element, how)))) {
        holdFocusAfter(element, said, how); // heard as focus comes to it
    } else if (said) {
        announce(String(said));
    }
}

/**
 * A dialog or popover is closed, not hidden: a hidden modal would leave the
 * whole page unusable. The browser gives focus back where it can.
 * @param {any} element - The dialog or popover.
 * @param {HTMLElement | null} held - The control inside it that had focus.
 * @param {string} said - What a screen reader hears. Nothing if empty.
 * @param {FocusOptions} how - From chooseFocusOptions().
 * @returns {void}
 */
export function closeOverlay(element, held, said, how) {
    const page = element.ownerDocument;
    const isFocusLost = () => !page.activeElement || page.activeElement === page.body || element.contains(page.activeElement);
    if (held && isFocusLost()) {
        takeFocus(held, how); // inert took focus away, and the browser only returns it from inside
    }
    if (element.hasAttribute('popover') && element.matches(':popover-open')) {
        element.hidePopover();
    } else if (element.localName === 'dialog' && element.open) {
        element.close();
    }
    if (isFocusLost()) {
        if (held) {
            holdFocusAfter(element, said, how);
        } else if (said) {
            announce(String(said));
        }
    }
}
