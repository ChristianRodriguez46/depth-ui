/* Forms: checks the answers, shows each problem next to its field, and keeps
   everything the visitor typed when sending fails.

     enhanceForm(element, { send: async (data) => { ... }, sent: 'Thanks. We will write back.' });

   Without "send" the form goes to its own action the normal way, after the
   same checks. Own wording: data-dp-missing and data-dp-wrong on a control. */
import { announce } from './status.js';

/** @typedef {HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement} Control */

let ids = 0;
/** @param {Control} control @returns {HTMLElement | null} */
const fieldOf = (control) => control.closest('.dp-field');

/** @param {Control} control @returns {string} The message, or '' when the answer is fine. */
function problem(control) {
    if (control.validity.valid) {
        return '';
    }
    // In a group of choices any of them may carry the wording
    const wording = control.dataset.dpMissing || /** @type {HTMLElement | null | undefined} */ (control.closest('fieldset.dp-field')?.querySelector('[data-dp-missing]'))?.dataset.dpMissing;
    return control.validity.valueMissing
        ? wording || 'Please fill this in.'
        : control.dataset.dpWrong || control.validationMessage;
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
    line.id ||= `dp-error-${ids += 1}`;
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
 * @example dp.enhanceForm(document.querySelector('form'), { send: (data) => fetch('/order', { method: 'POST', body: data }) })
 * @param {HTMLFormElement} element
 * @param {FormOptions} [options]
 * @returns {void}
 */
export function enhanceForm(element, {
    send,
    sent = 'Sent. Thank you.',
    failed = 'That did not go through. Your answers are still here, so please try again.'
} = {}) {
    const button = element.querySelector('[type="submit"], button:not([type])');
    let status = element.querySelector('.dp-form-status');
    if (!status) {
        status = document.createElement('p');
        status.className = 'dp-form-status';
        element.append(status);
    }
    element.noValidate = true;   // the messages here replace the browser's bubbles

    // After the first try, a message goes as soon as its answer is right
    element.addEventListener('input', (event) => {
        const target = /** @type {Control} */ (event.target);
        if (fieldOf(target)?.querySelector('.dp-field-error')?.textContent) {
            check(target);
        }
    });

    element.addEventListener('submit', async (event) => {
        if (element.dataset.dpState === 'sending') {
            event.preventDefault();
            return;
        }
        status.textContent = '';
        const controls = /** @type {Control[]} */ ([...element.elements]).filter((control) => control.willValidate && control !== button);
        const wrong = controls.filter(check);
        if (wrong.length) {
            event.preventDefault();
            element.dataset.dpState = 'invalid';
            wrong[0].focus();
            return;
        }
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
