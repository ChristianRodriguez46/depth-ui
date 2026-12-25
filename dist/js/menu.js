/* Dropdown menu: arrow keys, Home, End and typeahead, checked choices, closing
   after a choice, and aria-expanded on the button. The popover attribute does
   the rest without this file: opening, Escape and closing on a click outside.
   The listeners sit on the document, so menus added later work too. */

const TYPEAHEAD_PAUSE_MS = 500;
const CHECKABLE = ['menuitemcheckbox', 'menuitemradio'];

/** The button that last opened each menu, where focus goes back to. @type {WeakMap<Element, HTMLElement>} */
const openers = new WeakMap();
const typed = { text: '', menu: null, at: 0 };

/** The items of one menu that can take focus, leaving out any nested menu's. @param {Element} menu */
const itemsOf = (menu) =>
    /** @type {HTMLElement[]} */ ([...menu.querySelectorAll('.dp-menu-item')]).filter(
        (item) => item.closest('.dp-menu') === menu && !item.hasAttribute('disabled') && !item.hidden && !item.closest('[hidden]')
    );

/** The element an event happened on, or null when it wasn't an element. @param {Event} event */
const elementOf = (event) => (event.target instanceof Element ? /** @type {HTMLElement} */ (event.target) : null);

/** The menu a button opens, or null when it opens something else. @param {Element | null | undefined} button */
function menuOf(button) {
    const menu = button && document.getElementById(button.getAttribute('popovertarget') ?? '');
    return menu?.classList.contains('dp-menu') ? menu : null;
}

/** Every button that opens this menu. @param {Element} menu */
const buttonsOf = (menu) => [...document.querySelectorAll('[popovertarget]')].filter((button) => button.getAttribute('popovertarget') === menu.id);

/** The button focus goes back to: the one that last opened the menu, or its first. @param {Element} menu */
const homeOf = (menu) => openers.get(menu) ?? /** @type {HTMLElement | undefined} */ (buttonsOf(menu)[0]);

/** An item's words as typeahead reads them: its aria-label, or its text without the shortcut hint. @param {Node} node */
function labelOf(node) {
    if (node instanceof Element) {
        const name = node.getAttribute('aria-label');
        if (name) {
            return name.trim().toLocaleLowerCase();
        }
    }
    const text = [...node.childNodes]
        .map((child) => {
            if (!(child instanceof Element)) {
                return child.textContent;
            }
            return child.classList.contains('dp-menu-key') || child.getAttribute('aria-hidden') === 'true' ? '' : labelOf(child);
        })
        .join('');
    return text.trim().toLocaleLowerCase();
}

/** Where an arrow key, Home or End moves from an item, going round at both ends. -1 is no item yet. */
function stepFrom(key, at, count) {
    const from = at < 0 && key === 'ArrowUp' ? 0 : at;
    const next = { ArrowDown: from + 1, ArrowUp: from - 1, Home: 0, End: count - 1 }[key];
    return next === undefined || !count ? null : (next + count) % count;
}

/**
 * The next item whose words start with what was typed. The same letter again
 * and again walks through the items that start with it.
 */
function findByTyping(items, at, letter, menu) {
    const now = Date.now();
    const fresh = menu !== typed.menu || now - typed.at > TYPEAHEAD_PAUSE_MS;
    typed.text = (fresh ? '' : typed.text) + letter.toLocaleLowerCase();
    typed.menu = menu;
    typed.at = now;
    const repeated = [...typed.text].every((one) => one === typed.text[0]);
    const query = repeated ? typed.text[0] : typed.text;
    const from = at < 0 ? 0 : at + (repeated ? 1 : 0);
    return items.map((_, i) => items[(from + i) % items.length]).find((item) => labelOf(item).startsWith(query));
}

/** Arrow Down or Up on the button opens the menu at its first or last item. @param {KeyboardEvent} event */
function openFromButton(event, target) {
    const button = target.closest('[popovertarget]');
    const menu = menuOf(button);
    if (!menu || (event.key !== 'ArrowDown' && event.key !== 'ArrowUp')) {
        return;
    }
    event.preventDefault();
    if (!menu.matches(':popover-open')) {
        /** @type {HTMLElement} */ (button).click(); // a real click keeps the menu placed by its button
    }
    const items = itemsOf(menu);
    const toLast = event.key === 'ArrowUp';
    // The menu isn't placed yet, so only the menu may scroll to the item, never the page
    items[toLast ? items.length - 1 : 0]?.focus({ preventScroll: true });
    menu.scrollTop = toLast ? menu.scrollHeight : 0;
}

/** @param {KeyboardEvent} event */
function onKey(event) {
    const target = elementOf(event);
    if (!target || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) {
        return;
    }
    const menu = target.closest('.dp-menu');
    if (!menu) {
        openFromButton(event, target);
        return;
    }
    // Tab leaves: close, and let the browser move on from the button
    if (event.key === 'Tab') {
        if (menu.matches(':popover-open')) {
            /** @type {HTMLElement} */ (menu).hidePopover();
            homeOf(menu)?.focus();
        }
        return;
    }
    const items = itemsOf(menu);
    const at = items.indexOf(/** @type {HTMLElement} */ (target.closest('.dp-menu-item')));
    const step = stepFrom(event.key, at, items.length);
    if (step !== null) {
        event.preventDefault();
        items[step].focus();
    } else if (event.key === ' ' && at >= 0 && target.localName === 'a' && !isTyping(menu)) {
        event.preventDefault(); // links don't take Space on their own
        items[at].click();
    } else if (event.key.length === 1 && (event.key !== ' ' || isTyping(menu))) {
        event.preventDefault(); // so a space in a word doesn't press the item
        findByTyping(items, at, event.key, menu)?.focus();
    }
}

/** Whether a word is being typed in this menu right now. @param {Element} menu */
const isTyping = (menu) => typed.menu === menu && Date.now() - typed.at <= TYPEAHEAD_PAUSE_MS;

/** Marks a checkbox item on or off, or a radio item as the one of its group. */
function check(item, menu) {
    const role = item.getAttribute('role');
    if (!CHECKABLE.includes(role)) {
        return;
    }
    if (role === 'menuitemcheckbox') {
        item.setAttribute('aria-checked', String(item.getAttribute('aria-checked') !== 'true'));
        return;
    }
    const group = item.closest('[role="group"]') ?? menu;
    for (const other of itemsOf(menu)) {
        if (other.getAttribute('role') === role && (other.closest('[role="group"]') ?? menu) === group) {
            other.setAttribute('aria-checked', String(other === item));
        }
    }
}

/* Runs before the page's own click handlers, so they read the new choice */
function onClick(event) {
    const target = elementOf(event);
    const opener = target?.closest('[popovertarget]');
    const opened = menuOf(opener);
    if (opened) {
        openers.set(opened, /** @type {HTMLElement} */ (opener));
    }
    const item = target?.closest('.dp-menu-item');
    const menu = item?.closest('.dp-menu');
    if (!menu) {
        return;
    }
    if (item.hasAttribute('disabled') || item.getAttribute('aria-disabled') === 'true') {
        event.preventDefault();
        event.stopPropagation();
        /** @type {HTMLElement} */ (item).focus(); // Safari's click leaves focus behind the menu
        return;
    }
    check(item, menu);
    if (menu.matches(':popover-open')) {
        // Before the page's handler, so one that moves focus, to a dialog say, wins
        homeOf(menu)?.focus({ preventScroll: true });
        /** @type {HTMLElement} */ (menu).hidePopover();
    }
}

let anchorCount = 0;

/**
 * Names the button as the menu's anchor, so the menu opens by it. Some
 * browsers (Firefox) don't take a popovertarget button as the anchor on their
 * own. A name the button already has is kept.
 * @param {HTMLElement} menu
 * @param {HTMLElement | undefined} button
 */
function anchorTo(menu, button) {
    if (!button) {
        return;
    }
    const name = button.style.getPropertyValue('anchor-name') || `--dp-menu-anchor-${(anchorCount += 1)}`;
    button.style.setProperty('anchor-name', name);
    menu.style.setProperty('position-anchor', name);
}

/** Before a menu opens, ties it to the button that opens it. @param {ToggleEvent} event */
function onBeforeToggle(event) {
    const menu = elementOf(event);
    if (menu?.classList.contains('dp-menu') && event.newState === 'open') {
        anchorTo(menu, homeOf(menu));
    }
}

/** @param {Event & { newState?: string }} event */
function onToggle(event) {
    const menu = elementOf(event);
    if (!menu?.classList.contains('dp-menu')) {
        return;
    }
    const open = event.newState === 'open';
    const buttons = buttonsOf(menu);
    for (const button of buttons) {
        button.setAttribute('aria-expanded', String(open));
    }
    const focused = document.activeElement;
    if (open) {
        if (!menu.contains(focused)) {
            itemsOf(menu)[0]?.focus({ preventScroll: true });
        }
        return;
    }
    // Focus is lost when it is still in the menu, or only on something around the
    // button, such as <body>. Anywhere else, the visitor put it there.
    const button = homeOf(menu);
    if (button && (!focused || menu.contains(focused) || focused.contains(button))) {
        button.focus({ preventScroll: true });
    }
}

/**
 * Starts every dropdown menu on the page, and those added later. dp.start()
 * calls it once.
 * @example startMenu()
 * @returns {void}
 */
export function startMenu() {
    document.addEventListener('keydown', onKey);
    document.addEventListener('click', onClick, true);
    document.addEventListener('beforetoggle', onBeforeToggle, true); // nor does beforetoggle
    document.addEventListener('toggle', onToggle, true); // toggle doesn't bubble
}
