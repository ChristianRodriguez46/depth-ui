export type Control = import('./field-parts.js').Control;
export type FormOptions = {
    /**
     * - Sends the answers. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
     */
    send?: (data: FormData) => Promise<unknown>;
    /**
     * - The message after sending. 'Sent. Thank you.' if left out.
     */
    sent?: string;
    /**
     * - The message when sending fails. The answers always stay.
     */
    failed?: string;
};
/**
 * @typedef {object} FormOptions
 * @property {(data: FormData) => Promise<unknown>} [send] - Sends the answers. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
 * @property {string} [sent] - The message after sending. 'Sent. Thank you.' if left out.
 * @property {string} [failed] - The message when sending fails. The answers always stay.
 */
/**
 * Makes a form check its answers, show each problem next to its field, and
 * report sending, sent and failed. Own wording: data-dp-missing and data-dp-wrong on a control.
 * A reset takes the messages, the marks and the state back.
 * Calling it again on the same form changes its options and adds nothing twice.
 * @example dp.enhanceForm(document.querySelector('form'), { send: (data) => fetch('/order', { method: 'POST', body: data }) })
 * @param {HTMLFormElement} element - The form to check and send.
 * @param {FormOptions} [options] - How it sends, and what it says afterwards.
 * @returns {void}
 * @throws {TypeError} When element is not a form.
 */
export declare function enhanceForm(element: HTMLFormElement, { send, sent, failed }?: FormOptions): void;
/**
 * Sets up a <form data-dp-form> with the usual options, unless it already is.
 * start() and refresh() use it.
 * @param {HTMLFormElement} element
 * @returns {void}
 */
export declare function startForm(element: HTMLFormElement): void;
