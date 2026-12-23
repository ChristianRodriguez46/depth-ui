/* Forms: checks the answers, shows each problem next to its field, and keeps
   everything the visitor typed when sending fails.

     dp.enhanceForm(element, { send: async (data) => { ... }, sent: 'Thanks. We will write back.' });

   Without "send" the form goes to its own action the normal way, after the
   same checks. <form data-dp-form> gets that from start() and refresh()
   without any script of yours. Own wording: data-dp-missing and data-dp-wrong
   on a control. */
import { announce } from './status.js';

/** @typedef {HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement} Control */

let ids = 0;
/** @type {WeakMap<HTMLFormElement, FormOptions>} */
const forms = new WeakMap(); // form -> its newest options; the listeners go on once
/** @param {Control} control @returns {HTMLElement | null} */
const fieldOf = (control) => control.closest('.dp-field');

/**
 * The controls of a form that the browser checks, without its submit button.
 * @param {HTMLFormElement} form
 * @param {Element | null} button - The submit button.
 * @returns {Control[]}
 */
const controlsOf = (form, button) => /** @type {Control[]} */ ([...form.elements]).filter((control) => control.willValidate && control !== button);

/** @param {Control} control @returns {string} The message, or '' when the answer is fine. */
function problem(control) {
    if (control.validity.valid) {
        return '';
    }
    // In a group of choices any of them may carry the wording
    const wording =
        control.dataset.dpMissing ||
        /** @type {HTMLElement | null | undefined} */ (control.closest('fieldset.dp-field')?.querySelector('[data-dp-missing]'))?.dataset.dpMissing;
    return control.validity.valueMissing ? wording || 'Please fill this in.' : control.dataset.dpWrong || control.validationMessage;
}

/** The question a control belongs to, in the words the visitor sees: the label, or the legend of a group.
    @param {Control} control @returns {string} */
function questionName(control) {
    const field = fieldOf(control);
    const text = field?.matches('fieldset') ? field.querySelector('legend') : field?.querySelector('.dp-field-label');
    return (text?.textContent || control.labels?.[0]?.textContent || control.name || 'a question')
        .replace(/\s+/g, ' ')
        .trim()
        .replace(/[.:?!]+$/, ''); // it goes in a list that ends with its own full stop
}

/**
 * The summary line for the questions still wrong, such as "3 answers need a look: Name, Phone, Group size."
 * A group of choices is one question.
 * @param {Control[]} wrong
 * @returns {{ count: number, text: string }}
 */
function summary(wrong) {
    const names = [...new Map(wrong.map((control) => [fieldOf(control) ?? control, questionName(control)])).values()];
    const shown = names.length > 3 ? `${names.slice(0, 3).join(', ')} and ${names.length - 3} more` : names.join(', ');
    return { count: names.length, text: `${names.length} ${names.length === 1 ? 'answer needs' : 'answers need'} a look: ${shown}.` };
}

/* Writes or clears the message for one control, and links the two together */
/** @param {Control} control @returns {string} */
function check(control) {
    const message = problem(control);
    const field = fieldOf(control);
    if (!field) {
        return message;
    }
    let line = field.querySelector('.dp-field-error');
    if (!line) {
        line = document.createElement('p');
        line.className = 'dp-field-error';
        field.append(line);
    }
    line.id ||= `dp-error-${(ids += 1)}`;
    line.textContent = message;

    // A group of choices has one message, and the group points to it
    const owner = field.matches('fieldset') ? field : control;
    for (const one of owner === control ? [control] : field.querySelectorAll('input')) {
        if (message) {
            one.setAttribute('aria-invalid', 'true');
        } else {
            one.removeAttribute('aria-invalid');
        }
    }
    const described = (owner.getAttribute('aria-describedby') || '').split(' ').filter((id) => id && id !== line.id);
    if (message) {
        described.push(line.id);
    }
    if (described.length) {
        owner.setAttribute('aria-describedby', described.join(' '));
    } else {
        owner.removeAttribute('aria-describedby');
    }
    return message;
}

/**
 * @typedef {object} FormOptions
 * @property {(data: FormData) => Promise<unknown>} [send] - Sends the answers. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
 * @property {string} [sent] - The message after sending. 'Sent. Thank you.' if left out.
 * @property {string} [failed] - The message when sending fails. The answers always stay.
 */

/**
 * Makes a form check its answers, show each problem next to its field, and
 * report sending, sent and failed. Own wording: data-dp-missing and data-dp-wrong on a control.
 * Calling it again on the same form changes its options and adds nothing twice.
 * @example dp.enhanceForm(document.querySelector('form'), { send: (data) => fetch('/order', { method: 'POST', body: data }) })
 * @param {HTMLFormElement} element
 * @param {FormOptions} [options]
 * @returns {void}
 * @throws {TypeError} When element is not a form.
 */
export function enhanceForm(
    element,
    { send, sent = 'Sent. Thank you.', failed = 'That did not go through. Your answers are still here, so please try again.' } = {}
) {
    if (!(element instanceof Element) || element.localName !== 'form') {
        const kind = element === null ? 'null' : element instanceof Element ? `<${element.localName}>` : typeof element;
        throw new TypeError(`[depth-ui] enhanceForm() needs a <form>, and got ${kind}.`);
    }
    const already = forms.has(element);
    forms.set(element, { send, sent, failed });
    if (already) {
        return;
    }
    const button = element.querySelector('[type="submit"], button:not([type])');
    let status = element.querySelector('.dp-form-status');
    if (!status) {
        status = document.createElement('p');
        status.className = 'dp-form-status';
        element.append(status);
    }
    element.noValidate = true; // the messages here replace the browser's bubbles

    // After the first try, a message goes as soon as its answer is right
    element.addEventListener('input', (event) => {
        const target = /** @type {Control} */ (event.target);
        if (fieldOf(target)?.querySelector('.dp-field-error')?.textContent) {
            check(target);
        }
        if (element.dataset.dpState !== 'invalid') {
            return;
        }
        // This asks the controls, not the error lines: a control outside .dp-field has no line
        const wrong = controlsOf(element, button).filter((control) => !control.validity.valid);
        if (!wrong.length) {
            // Every answer is right, so the form stops being invalid and the summary goes
            status.textContent = '';
            delete element.dataset.dpState;
        } else if (status.textContent) {
            status.textContent = summary(wrong).text; // kept true as answers get fixed, without speaking each time
        }
    });

    element.addEventListener('submit', async (event) => {
        if (element.dataset.dpState === 'sending') {
            event.preventDefault();
            return;
        }
        status.textContent = '';
        const wrong = controlsOf(element, button).filter(check);
        if (wrong.length) {
            event.preventDefault();
            element.dataset.dpState = 'invalid';
            // With more than one problem, name them, so nobody stops after fixing the first
            const asked = summary(wrong);
            if (asked.count > 1) {
                status.textContent = asked.text;
                announce(status.textContent);
            }
            // A field in a closed fold or a hidden panel can't take focus: go to the first one that can
            (wrong.find((control) => control.checkVisibility?.() ?? true) ?? wrong[0]).focus();
            return;
        }
        const { send, sent, failed } = forms.get(element);
        if (!send) {
            return;
        }
        event.preventDefault();
        element.dataset.dpState = 'sending';
        button.setAttribute('data-dp-busy', '');
        button.setAttribute('aria-disabled', 'true');
        announce('Sending');
        try {
            await send(new FormData(element));
            element.dataset.dpState = 'sent';
            status.textContent = sent;
            element.reset();
        } catch (error) {
            console.error('[depth-ui] Sending the form failed.', error);
            element.dataset.dpState = 'error';
            status.textContent = failed;
        }
        button.removeAttribute('data-dp-busy');
        button.removeAttribute('aria-disabled');
        announce(status.textContent);
    });
}

/**
 * Sets up a <form data-dp-form> with the usual options, unless it already is.
 * start() and refresh() use it.
 * @param {HTMLFormElement} element
 * @returns {void}
 */
export function startForm(element) {
    if (!forms.has(element)) {
        enhanceForm(element);
    }
}
