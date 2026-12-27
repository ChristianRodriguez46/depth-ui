/* Fields: ties each hint, unit and count to its control for screen readers,
   and runs the show password button, the character counter and the length of a
   one-time code. One set of listeners on the page serves every field, also the
   ones added later.

     <input class="dp-one-time-code-input" maxlength="6">           keeps digits only, so a paste with spaces or dashes fits
     <button type="button" data-dp-password-toggle aria-pressed="false">   shows the password of its field
     <p class="dp-field-count">                                            counts the field's maxlength

   The input group is CSS only, and so are the boxes of a code. */
import { announce } from './status.js';

/** @typedef {HTMLInputElement | HTMLTextAreaElement} TextControl */

let ids = 0;
/* What says more about a control, wherever it stands in the field */
const DESCRIBING = '.dp-input-group-text, .dp-field-hint, .dp-field-count, .dp-field-error';
const NON_ANSWER_TYPES = ['hidden', 'button', 'submit', 'reset', 'image'];
/* A popover or dialog written inside a field holds its own things, not the field's */
const BOUNDARY = '.dp-field, [popover], dialog';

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

/**
 * The field an element belongs to.
 * @example findField(input)?.matches('fieldset')
 * @param {Element} element
 * @returns {HTMLElement | null}
 */
export function findField(element) {
    const found = /** @type {HTMLElement | null} */ (element?.closest?.(BOUNDARY) ?? null);
    return found?.matches('.dp-field') ? found : null;
}

/**
 * What matches inside a field and belongs to it, not to a field nested in it.
 * @example findOwn(field, '.dp-field-error')[0]
 * @param {Element} field
 * @param {string} selector
 * @returns {HTMLElement[]}
 */
export function findOwn(field, selector) {
    return /** @type {HTMLElement[]} */ ([...field.querySelectorAll(selector)].filter((element) => element.closest(BOUNDARY) === field));
}

/**
 * The controls of a field that hold an answer.
 * @example findControls(field).length
 * @param {Element} field
 * @returns {HTMLInputElement[]}
 */
export function findControls(field) {
    return /** @type {HTMLInputElement[]} */ (findOwn(field, 'input, select, textarea')).filter(
        (control) => !NON_ANSWER_TYPES.includes(control.getAttribute('type'))
    );
}

/** @param {Element} element @param {string} name @returns {string[]} The ids listed in an attribute. */
const readIds = (element, name) => (element.getAttribute(name) ?? '').split(/\s+/).filter(Boolean);

/**
 * Adds an id to an element's description, or takes it out. Other ids stay.
 * @example setDescribed(input, 'email-hint', true)
 * @param {Element} element
 * @param {string} id
 * @param {boolean} isDescribing
 * @returns {void}
 */
export function setDescribed(element, id, isDescribing) {
    const listed = readIds(element, 'aria-describedby').filter((one) => one !== id);
    if (isDescribing) {
        listed.push(id);
    }
    if (listed.length) {
        element.setAttribute('aria-describedby', listed.join(' '));
    } else {
        element.removeAttribute('aria-describedby');
    }
}

/**
 * Ties a field's units, hints, count and written error to what they describe:
 * the group of a fieldset, or each control. What the page already ties stays.
 * @example describeField(document.querySelector('.dp-field'))
 * @param {Element} field
 * @returns {void}
 */
export function describeField(field) {
    const controls = findControls(field);
    const owners = field.matches('fieldset') ? [field] : controls;
    const tied = new Set([field, ...controls].flatMap((one) => [...readIds(one, 'aria-describedby'), ...readIds(one, 'aria-labelledby')]));
    for (const part of findOwn(field, DESCRIBING)) {
        // A hint in the label is read with the name, and an empty line says nothing yet
        if (part.closest('label, legend') || part.getAttribute('aria-hidden') === 'true' || !part.textContent.trim() || tied.has(part.id)) {
            continue;
        }
        part.id ||= `dp-part-${(ids += 1)}`;
        owners.forEach((owner) => setDescribed(owner, part.id, true));
    }
}

/** @param {Element} counter @returns {TextControl | null} The control in the counter's field that has a maxlength. */
function findCounted(counter) {
    const field = findField(counter);
    return (field && findControls(field).find((control) => control.hasAttribute('maxlength'))) || null;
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
    // the values change after this event
    setTimeout(() => form.querySelectorAll('.dp-field-count').forEach((counter) => showCount(counter, false)));
}

/**
 * Sets up the fields in a part of the page: listens once for the whole page,
 * fills the counters in that part and ties each field's hints to its controls.
 * start() and refresh() use it.
 * @example startFields(document)
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export function startFields(part) {
    if (!listening.has(document)) {
        listening.add(document);
        document.addEventListener('click', toggleFromClick);
        document.addEventListener('input', handleInput, true); // capture: a code is clean before the form checks it
        document.addEventListener('submit', hideOnSubmit, true);
        document.addEventListener('reset', resetFields, true);
        document.documentElement.setAttribute('data-dp-field-ready', ''); // the password buttons show from here on
    }
    findAll(/** @type {Element} */ (part), '.dp-one-time-code-input[maxlength]').forEach(takeOverLength);
    findAll(/** @type {Element} */ (part), '.dp-field-count').forEach((counter) => showCount(counter, false));
    findAll(/** @type {Element} */ (part), '.dp-field').forEach(describeField);
}
