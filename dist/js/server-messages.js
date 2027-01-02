/* A server's messages at the fields: reading what fieldErrors gives, and the
   record of which control each is about. The browser calls a refused control
   valid, so this record is what says it is wrong. Internal: used by form.js,
   which writes the messages. */
import { describeValue } from './describe-value.js';
import { findField, NON_ANSWER_TYPES } from './field-parts.js';

/** @typedef {import('./field-parts.js').Control} Control */

/**
 * What one answer of the server left on a form.
 * @typedef {object} Refusal
 * @property {string} general - The words of "failed" for the whole form, or ''.
 * @property {string} spare - The words for a form that would be left with none.
 * @property {string[]} strays - Texts whose name is no field of the form now.
 * @property {Control[]} named - The controls the server named, in page order.
 * @property {boolean} hasSummary - Did the line start with a summary? It then counts down to the last one.
 * @property {string} written - What the form's line was given.
 */

/** @type {WeakMap<Control, { text: string, controls: Control[] }>} A message, with the controls that share its answer */
const messages = new WeakMap();
/** @type {WeakMap<HTMLFormElement, Refusal>} */
const refusals = new WeakMap();

/** @param {Control} control @returns {boolean} Is it wrong by the browser's own checks? */
export const failsOwnCheck = (control) => control.willValidate && !control.validity.valid;

/** @param {Control} control @returns {string} The server's message about this answer, or ''. */
export const readServerMessage = (control) => messages.get(control)?.text ?? '';

/** @param {Control} control @returns {boolean} By the browser's checks, or by the server's word. */
export const isWrong = (control) => failsOwnCheck(control) || Boolean(readServerMessage(control));

/** @param {Control} control @returns {boolean} A radio button or checkbox. */
export const isChoice = (control) => control.type === 'radio' || control.type === 'checkbox';

/**
 * The control to focus in a refused question: its chosen choice, if it has one.
 * @param {Control} first - The first wrong control.
 * @param {Control[]} wrong
 * @returns {Control}
 */
export const findChosen = (first, wrong) =>
    wrong.find((one) => isChoice(one) && /** @type {HTMLInputElement} */ (one).checked && one.name === first.name && findField(one) === findField(first)) ??
    first;

/** @param {HTMLFormElement} form @returns {Refusal | undefined} */
export const findRefusal = (form) => refusals.get(form);

/**
 * Forgets the message of a control, and of the other choices of its name: one answer.
 * @param {Control} control
 * @returns {Control[]} Those that had it.
 */
export function forgetServerMessage(control) {
    const controls = messages.get(control)?.controls ?? [];
    for (const one of controls) {
        messages.delete(one);
        // a field's own check takes its mark off, and there is none here
        if (!findField(one)) {
            one.removeAttribute('aria-invalid');
        }
    }
    return controls;
}

/**
 * Forgets everything the server said about a form.
 * @param {HTMLFormElement} form
 * @returns {{ control: Control, text: string }[]} The messages that were still there.
 */
export function forgetRefusal(form) {
    refusals.delete(form);
    // By the controls, not the record: one outside the form may carry a message from a form this one replaced
    return /** @type {Control[]} */ ([...form.elements]).flatMap((control) => {
        const text = readServerMessage(control);
        forgetServerMessage(control);
        return text ? [{ control, text }] : [];
    });
}

/** @param {Element} control @returns {boolean} Can a server's message be about it? Hidden inputs, buttons and disabled controls hold no answer. */
const holdsAnswer = (control) =>
    ['input', 'select', 'textarea'].includes(control.localName) &&
    !NON_ANSWER_TYPES.includes(/** @type {Control} */ (control).type) &&
    !control.matches(':disabled');

/**
 * The fields of a form by their exact name, with those outside it that have form="id".
 * @param {HTMLFormElement} form
 * @returns {Map<string, Control[]>} In page order.
 */
export function controlsByName(form) {
    const fields = new Map();
    for (const control of /** @type {Control[]} */ ([...form.elements])) {
        if (control.name && holdsAnswer(control)) {
            fields.set(control.name, [...(fields.get(control.name) ?? []), control]);
        }
    }
    return fields;
}

/** @param {unknown} value @returns {boolean} */
const isText = (value) => typeof value === 'string' && Boolean(value.trim());

/** @param {unknown} value @returns {boolean} How a server says a field has nothing wrong. */
const isNothing = (value) => value === undefined || value === null || (typeof value === 'string' && !value.trim()) || (Array.isArray(value) && !value.length);

/** @param {unknown} value @returns {boolean} An object of names and values, such as parsed JSON. */
function isPlainObject(value) {
    if (typeof value !== 'object') {
        return false;
    }
    // its prototype is Object's, also when it comes from another frame, or none
    const parent = Object.getPrototypeOf(value);
    return parent === null || Object.getPrototypeOf(parent) === null;
}

/** @param {unknown} given - What fieldErrors gave. @returns {Map<string, string>} Its usable messages by name. */
function readMessages(given) {
    const found = new Map();
    // "errors": [] is how some servers say there are none
    if (isNothing(given)) {
        return found;
    }
    if (!isPlainObject(given)) {
        let help = '';
        if (Array.isArray(given)) {
            help = ' For a list: Object.fromEntries(list.map((one) => [one.field, one.message])).';
        } else if (given instanceof Promise) {
            help = ' Read the answer in send(), and put what it says in the cause of the error.';
        }
        console.warn(`[depth-ui] fieldErrors() gave ${describeValue(given, { withArticle: true })}, not { fieldName: 'message' }.${help}`);
        return found;
    }
    for (const [name, value] of Object.entries(given)) {
        const text = Array.isArray(value) ? value.find(isText) : value;
        if (isText(text)) {
            found.set(name, text);
        } else if (!isNothing(value)) {
            const help = isPlainObject(value)
                ? `Names are flat, as the name attribute has them, such as "${name}.city".`
                : 'Give a message, or a list of them.';
            console.warn(`[depth-ui] fieldErrors() gave ${describeValue(value, { withArticle: true })} for "${name}", not text, so it is skipped. ${help}`);
        }
    }
    return found;
}

/**
 * The messages for the fields, from what send() threw.
 * @param {(error: any) => unknown} fieldErrors - The site's option.
 * @param {unknown} error
 * @returns {Map<string, string>} By name. Empty when there is nothing usable.
 */
export function readFieldErrors(fieldErrors, error) {
    try {
        return readMessages(fieldErrors(error));
    } catch (problem) {
        console.error('[depth-ui] The "fieldErrors" function of enhanceForm() failed, so no field gets a message.', problem);
        return new Map();
    }
}

/** @param {[string, string][]} unknown - Names and texts. @param {string[]} names - The fields there are. */
function warnNoSuchField(unknown, names) {
    if (unknown.length) {
        const listed = unknown.map(([name, text]) => `"${name}" (${text})`).join(', ');
        console.warn(
            `[depth-ui] fieldErrors() named ${listed}, and this form has no such field. It has: ${names.join(', ') || 'none'}. ` +
                "Return only { fieldName: 'message' }, and a message for the whole form from failed."
        );
    }
}

/**
 * Notes what the server said about a form's fields. The fields are looked up
 * now, for a framework may have drawn the form again since the press.
 * @param {HTMLFormElement} form
 * @param {Map<string, string>} errors - Messages by name.
 * @param {object} since
 * @param {Set<string>} since.namesAtPress - The fields the form had when it was sent.
 * @param {Set<string>} since.changedNames - Those answered anew since then, which get no message.
 * @param {string} since.general - The words of "failed" for the whole form, or ''.
 * @param {string} since.spare - The words for a form that would be left with none.
 * @returns {Refusal | undefined} Nothing when no name is a field: then the messages are not for this form.
 */
export function noteRefusal(form, errors, { namesAtPress, changedNames, general, spare }) {
    const fields = controlsByName(form);
    const isField = (name) => fields.has(name) || namesAtPress.has(name);
    warnNoSuchField(
        // a text failed gave back too, such as one under non_field_errors, reaches the page as it should
        [...errors].filter(([name, text]) => !isField(name) && text !== general),
        [...fields.keys()]
    );
    if (![...errors.keys()].some(isField)) {
        return undefined;
    }
    const named = [];
    const strays = [];
    for (const [name, text] of errors) {
        const controls = fields.get(name);
        if (!controls) {
            strays.push(text);
        } else if (!changedNames.has(name)) {
            named.push(...controls);
            // One message at a time, and our own comes first: it goes as soon as the answer is right. A control
            // without a field line shows none of ours, so the server's is kept.
            const refused = controls.filter((control) => !failsOwnCheck(control) || !findField(control));
            // Choices of one name are one answer; rows of text fields named alike are each their own
            const choices = refused.filter(isChoice);
            refused.forEach((control) => messages.set(control, { text, controls: isChoice(control) ? choices : [control] }));
        }
    }
    const inPageOrder = /** @type {Control[]} */ ([...form.elements]).filter((control) => named.includes(control));
    const refusal = { general, spare, strays, named: inPageOrder, hasSummary: false, written: '' };
    refusals.set(form, refusal);
    return refusal;
}
