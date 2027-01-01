export type Control = import('./field-parts.js').Control;
export type FormOptions = {
    /**
     * - Sends the answers, with the pressed button's name and value. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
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
 * @property {(data: FormData) => Promise<unknown>} [send] - Sends the answers, with the pressed button's name and value. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
 * @property {string} [sent] - The message after sending. 'Sent. Thank you.' if left out.
 * @property {string} [failed] - The message when sending fails. The answers always stay.
 */
/**
 * Makes a form check its answers, show each problem next to its field, and
 * report sending, sent and failed. Own wording: data-dp-missing and data-dp-wrong on a control.
 * A reset takes the messages, the marks and the state back. A button with
 * formnovalidate, such as Save draft, sends without the checks. Where its method
 * is dialog, such as Cancel, it only closes the dialog.
 * Calling it again on the same form changes its options and adds nothing twice.
 * While it sends, the pressed button shows that it is busy. fetch() does not fail
 * on a 404 or 500, so send must check response.ok and throw, or the form says
 * "Sent" when the server refused.
 * @param {HTMLFormElement} element - The form to check and send.
 * @param {FormOptions} [options] - How it sends, and what it says afterwards.
 * @returns {void}
 * @throws {TypeError} When element is not a form.
 * @example
 * dp.enhanceForm(document.querySelector('form'), {
 *     send: async (data) => {
 *         const response = await fetch('/order', { method: 'POST', body: data });
 *         if (!response.ok) throw new Error(`The server answered ${response.status}`);
 *     }
 * })
 */
export declare function enhanceForm(element: HTMLFormElement, { send, sent, failed }?: FormOptions): void;
/**
 * Sets up a <form data-dp-form> with the usual options, unless it already is.
 * start() and refresh() use it.
 * @param {HTMLFormElement} element
 * @returns {void}
 */
export declare function startForm(element: HTMLFormElement): void;
