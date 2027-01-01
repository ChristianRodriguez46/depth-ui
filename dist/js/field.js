/* Fields: ties each hint, unit and count to its control for screen readers,
   and runs the show password button, the clear button of a search, the
   character counter and the length of a one-time code. One set of listeners
   on the page serves every field, also the ones added later.

     <input class="dp-one-time-code-input" maxlength="6">           keeps digits only, so a paste with spaces or dashes fits
     <button type="button" data-dp-password-toggle aria-pressed="false">   shows the password of its field
     <p class="dp-field-count">                                            counts the field's maxlength
     <button type="button" data-dp-search-clear hidden>                    empties the input of its group

   The input group is CSS only, and so are the boxes of a code. */
import { describeField, findField, findOwn } from './field-parts.js';
import { announce } from './status.js';

/** @typedef {HTMLInputElement | HTMLTextAreaElement} TextControl */

const listening = new WeakSet();
/** @type {WeakMap<Element, TextControl>} The input a pressed button shows */
const shown = new WeakMap();
/** @type {WeakMap<Element, number>} How close to the limit each counter was last */
const levels = new WeakMap();

const FINE = 0;
const NEAR = 1;
const FULL = 2;
const OVER = 3;

/** @param {Element} element @param {string} selector @returns {Element[]} The matches in element, itself included. */
const findAll = (element, selector) => [...(element instanceof Element && element.matches(selector) ? [element] : []), ...element.querySelectorAll(selector)];

/** @param {Element} counter @returns {TextControl | null} The control in the counter's field that has a maxlength. */
function findCounted(counter) {
    const field = findField(counter);
    return /** @type {TextControl | null} */ ((field && findOwn(field, 'input[maxlength], textarea[maxlength]')[0]) || null);
}

/** @param {number} count @returns {string} */
const nameCharacters = (count) => `${count} ${count === 1 ? 'character' : 'characters'}`;

/** @param {number} left - Characters still free. @param {number} limit @returns {number} */
function findLevel(left, limit) {
    if (left < 0) {
        return OVER;
    }
    if (left === 0) {
        return FULL;
    }
    return left <= Math.min(10, Math.floor(limit / 5)) ? NEAR : FINE;
}

/**
 * Writes "42 / 60" into a counter. It is read out only when the text gets close
 * to the limit, reaches it or passes it, never on every key.
 * @param {Element} counter
 * @param {boolean} speak - Read a newly reached threshold out.
 */
function showCount(counter, speak) {
    const control = findCounted(counter);
    const limit = Number(control?.getAttribute('maxlength') || NaN);
    if (!control || !Number.isInteger(limit) || limit < 0) {
        return; // no usable limit: the text written in the page stays
    }
    // The same count the browser's maxlength uses, so the two never disagree
    const used = control.value.length;
    counter.textContent = `${used} / ${limit}`;
    counter.setAttribute('dir', 'ltr'); // or right to left pages would read "60 / 42"
    const left = limit - used;
    const level = findLevel(left, limit);
    if (level === OVER) {
        counter.setAttribute('data-dp-over', '');
    } else {
        counter.removeAttribute('data-dp-over');
    }
    if (speak && level > (levels.get(counter) ?? FINE)) {
        const messages = { [NEAR]: `${nameCharacters(left)} left`, [FULL]: 'No characters left', [OVER]: `${nameCharacters(-left)} over the limit` };
        announce(messages[level]);
    }
    levels.set(counter, level);
}

/** @param {Element} button @param {TextControl} input @param {boolean} show */
function showPassword(button, input, show) {
    /** @type {HTMLInputElement} */ (input).type = show ? 'text' : 'password';
    button.setAttribute('aria-pressed', String(show));
    if (show) {
        shown.set(button, input);
    } else {
        shown.delete(button);
    }
}

/** @param {Element} button @returns {HTMLInputElement | null} The input a clear button empties: the one in its group that takes text now. */
const findCleared = (button) => button.closest('.dp-input-group')?.querySelector('input:read-write') ?? null;

/** @param {Element} button Shows the clear button only while there is something to empty. */
function showClear(button) {
    /** @type {HTMLElement} */ (button).hidden = !findCleared(button)?.value;
}

/** @param {Document | Element | DocumentFragment} part Matches the counters and clear buttons in it to the text that is there now. */
function matchText(part) {
    findAll(/** @type {Element} */ (part), '.dp-field-count').forEach((counter) => showCount(counter, false));
    findAll(/** @type {Element} */ (part), '[data-dp-search-clear]').forEach(showClear);
}

/** @param {Event} event */
function clearFromClick(event) {
    const button = /** @type {Element} */ (event.target)?.closest?.('[data-dp-search-clear]');
    const input = button && findCleared(button);
    if (!input) {
        return;
    }
    event.preventDefault(); // a button written without type="button" must not send the form
    input.value = '';
    input.focus(); // the button goes, so the keyboard would be lost
    // your own filtering hears it, as it hears typing
    input.dispatchEvent(new Event('input', { bubbles: true }));
}

/** @param {Event} event */
function toggleFromClick(event) {
    const button = /** @type {Element} */ (event.target)?.closest?.('[data-dp-password-toggle]');
    if (!button) {
        return;
    }
    event.preventDefault(); // a button written without type="button" must not send the form
    const open = shown.get(button);
    if (open) {
        showPassword(button, open, false);
        return;
    }
    const field = button.closest('.dp-input-group, .dp-field');
    const input = [...(field?.querySelectorAll('input') ?? [])].find((one) => one.type === 'password' && !one.disabled);
    if (input) {
        showPassword(button, input, true);
    }
}

/** @param {Event} event */
function handleClick(event) {
    toggleFromClick(event);
    clearFromClick(event);
}

/** @param {Element} form Hides every password shown in the form. */
function hidePasswords(form) {
    for (const button of form.querySelectorAll('[data-dp-password-toggle]')) {
        const input = shown.get(button);
        if (input) {
            showPassword(button, input, false);
        }
    }
}

/**
 * The browser cuts a paste at maxlength before any script sees it, so "123-456"
 * would lose its last digit. The length moves to data-dp-code-length, and
 * cleanCode() keeps to it. Without the script, maxlength stays.
 * @param {Element} input
 */
function takeOverLength(input) {
    input.setAttribute('data-dp-code-length', input.getAttribute('maxlength'));
    input.removeAttribute('maxlength');
}

/** @param {Event} event Keeps a code to its digits and its length. */
function cleanCode(event) {
    const input = /** @type {HTMLInputElement} */ (event.target);
    const length = Number(input?.getAttribute?.('data-dp-code-length') || NaN);
    if (!Number.isInteger(length) || length < 1 || /** @type {InputEvent} */ (event).isComposing) {
        return;
    }
    const digits = input.value.replace(/\D/g, '').slice(0, length);
    if (digits === input.value) {
        return; // leaves the caret where it is
    }
    const before = input.value.slice(0, input.selectionStart ?? input.value.length).replace(/\D/g, '').length;
    input.value = digits;
    input.setSelectionRange?.(before, before);
}

/** @param {Event} event */
function countFromInput(event) {
    const control = /** @type {Element} */ (event.target);
    const field = findField(control);
    const counter = field && findOwn(field, '.dp-field-count')[0];
    if (counter && findCounted(counter) === control) {
        showCount(counter, true);
    }
}

/** @param {Event} event */
function handleInput(event) {
    cleanCode(event);
    countFromInput(event);
    const group = /** @type {Element} */ (event.target)?.closest?.('.dp-input-group');
    group?.querySelectorAll('[data-dp-search-clear]').forEach(showClear);
}

/** @param {Event} event Ties the words the page's own listeners just showed, and unties those they hid. */
function describeFromInput(event) {
    const field = findField(/** @type {Element} */ (event.target));
    if (field) {
        describeField(field);
    }
}

/* A password goes back to dots before it is sent, so the browser keeps treating it as one */
/** @param {Event} event */
function hideOnSubmit(event) {
    hidePasswords(/** @type {Element} */ (event.target));
}

/** @param {Event} event */
function resetFields(event) {
    const form = /** @type {Element} */ (event.target);
    hidePasswords(form);
    setTimeout(() => matchText(form)); // the values change after this event
}

/**
 * Sets up the fields in a part of the page: listens once for the whole page,
 * fills the counters in that part, shows the clear button of each search that
 * has text and ties each field's hints to its controls.
 * start() and refresh() use it.
 * @example startFields(document)
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export function startFields(part) {
    if (!listening.has(document)) {
        listening.add(document);
        document.addEventListener('click', handleClick);
        document.addEventListener('input', handleInput, true); // capture: a code is clean before the form checks it
        document.addEventListener('input', describeFromInput); // no capture: after the page's own listeners
        document.addEventListener('submit', hideOnSubmit, true);
        document.addEventListener('reset', resetFields, true);
        window.addEventListener('pageshow', () => matchText(document)); // after Back, the text can come back later than this script
        document.documentElement.setAttribute('data-dp-field-ready', ''); // the password buttons show from here on
    }
    findAll(/** @type {Element} */ (part), '.dp-one-time-code-input[maxlength]').forEach(takeOverLength);
    matchText(part);
    findAll(/** @type {Element} */ (part), '.dp-field').forEach(describeField);
}
