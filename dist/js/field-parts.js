/* What belongs to a field and what describes its controls. Internal: shared by
   form.js, server-messages.js and field.js. */

/** @typedef {HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement} Control */

const DESCRIBING = '.dp-input-group-text, .dp-field-hint, .dp-field-count, .dp-field-error';
export const NON_ANSWER_TYPES = ['hidden', 'button', 'submit', 'reset', 'image'];
/* A popover or dialog written inside a field has words for its own controls */
const ASIDES = '[popover], dialog';
/* The ids made here, which a copied row brings along */
const MADE_ID = /^dp-(part|error)-\d+$/;

let ids = 0;
/** @type {WeakSet<Element>} Parts the script tied, so it may untie them again */
const tiedHere = new WeakSet();

/** @param {Element} element @returns {HTMLElement | null} The field an element belongs to. */
export const findField = (element) => element?.closest?.('.dp-field') ?? null;

/**
 * The controls of a field that hold an answer, leaving out those of a field nested in it.
 * @param {Element} field
 * @returns {Control[]}
 */
export const findControls = (field) =>
    /** @type {Control[]} */ ([...field.querySelectorAll('input, select, textarea')]).filter(
        (control) => findField(control) === field && !NON_ANSWER_TYPES.includes(control.getAttribute('type'))
    );

/** @param {Element} element @param {Element} field @returns {boolean} Is it in a popover or dialog of this field? */
function isAside(element, field) {
    const aside = element.closest(ASIDES);
    return Boolean(aside) && aside !== field && findField(aside) === field;
}

/**
 * What matches among a field's own words and parts, not those of a nested field, popover or dialog.
 * @param {Element} field
 * @param {string} selector
 * @returns {HTMLElement[]}
 */
export const findOwn = (field, selector) =>
    /** @type {HTMLElement[]} */ ([...field.querySelectorAll(selector)]).filter((element) => findField(element) === field && !isAside(element, field));

/** @param {Element} element @param {string} name @returns {string[]} The ids listed in an attribute. */
const readIds = (element, name) => (element.getAttribute(name) ?? '').split(/\s+/).filter(Boolean);

/**
 * Adds an id to an element's description, or takes it out. Other ids stay.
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
 * The part's id, made if it has none. A copied row brings the made ids of the
 * original along, so those are replaced, in the copy's descriptions too.
 * @param {Element} field
 * @param {Element} part
 * @param {'part' | 'error'} kind
 * @returns {string}
 */
export function giveId(field, part, kind) {
    const old = part.id;
    if (old && !(MADE_ID.test(old) && part.ownerDocument.querySelectorAll(`#${old}`).length > 1)) {
        return old;
    }
    let id;
    do {
        id = `dp-${kind}-${(ids += 1)}`;
    } while (part.ownerDocument.getElementById(id));
    part.id = id;
    for (const owner of [field, ...findControls(field)]) {
        if (readIds(owner, 'aria-describedby').includes(old)) {
            setDescribed(owner, old, false);
            setDescribed(owner, id, true);
        }
    }
    return id;
}

/** @param {Element} part @param {Element} field @returns {boolean} Does it say something the visitor can see? */
function isShown(part, field) {
    for (let node = /** @type {HTMLElement} */ (part); node && node !== field; node = /** @type {HTMLElement} */ (node.parentNode)) {
        // Its own display, not whether it is on screen: a closed dialog's fields are tied before it opens
        if (node.hidden || getComputedStyle(node).display === 'none') {
            return false;
        }
    }
    // Hidden by itself, not along with the whole field
    if (getComputedStyle(part).visibility === 'hidden' && getComputedStyle(field).visibility !== 'hidden') {
        return false;
    }
    return Boolean(part.textContent.trim());
}

/** @param {Control[]} controls @returns {boolean} One control, or choices that share a name. */
const isOneQuestion = (controls) =>
    controls.length === 1 || controls.every((one) => one.getAttribute('name') && one.getAttribute('name') === controls[0].getAttribute('name'));

/* The group of a fieldset, or each control. An error written in the page goes
   to the controls marked wrong, and to none when that can't be known. */
/** @param {Element} field @param {Element} part @param {Control[]} controls @returns {Element[]} */
function findDescribed(field, part, controls) {
    if (field.matches('fieldset')) {
        return [field];
    }
    if (!part.matches('.dp-field-error')) {
        return controls;
    }
    const wrong = controls.filter((one) => one.getAttribute('aria-invalid') === 'true');
    return wrong.length || !isOneQuestion(controls) ? wrong : controls;
}

/** @param {Element} field @param {Element} part @param {Control[]} controls Ties one part, or unties it once it is hidden. */
function describePart(field, part, controls) {
    // A hint in the label is read with the name, and a picture says nothing
    if (part.closest('label, legend') || part.getAttribute('aria-hidden') === 'true') {
        return;
    }
    if (part.id) {
        giveId(field, part, 'part');
    }
    const everyone = [field, ...controls];
    if (!isShown(part, field)) {
        if (tiedHere.delete(part)) {
            everyone.forEach((one) => setDescribed(one, part.id, false));
        }
        return;
    }
    const isTied = everyone.some((one) => [...readIds(one, 'aria-describedby'), ...readIds(one, 'aria-labelledby')].includes(part.id));
    const owners = isTied ? [] : findDescribed(field, part, controls);
    if (owners.length) {
        const id = giveId(field, part, 'part');
        owners.forEach((owner) => setDescribed(owner, id, true));
        tiedHere.add(part);
    }
}

/**
 * Ties a field's units, hints, count and written error to what they describe,
 * while they are shown. What the page already ties stays.
 * @param {Element} field
 * @returns {void}
 */
export function describeField(field) {
    const controls = findControls(field).filter((control) => !isAside(control, field));
    findOwn(field, DESCRIBING).forEach((part) => describePart(field, part, controls));
}
