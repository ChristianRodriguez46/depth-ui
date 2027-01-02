export type Control = import('./field-parts.js').Control;
export type FormOptions<Answer = unknown, Errors extends {
    [Name in keyof Errors]: string | readonly string[] | null | undefined;
} = any> = {
    /**
     * - Sends the answers, with the pressed button's name and value. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
     */
    send?: (data: FormData) => Promise<Answer>;
    /**
     * - The message after sending, as text or as a function of what send() gave back and the FormData it got. 'Sent. Thank you.' if left out, or if the function gives no text.
     */
    sent?: string | ((answer: Answer, data: FormData) => string | null | undefined);
    /**
     * - The message when sending fails, as text or as a function of what send() threw. Our own sentence if left out, or if the function gives no text. The answers always stay.
     */
    failed?: string | ((error: any) => string | null | undefined);
    /**
     * - A server's message for each field, as a function of what send() threw: the field's name, and its message or a list whose first text shows.
     */
    fieldErrors?: (error: any) => Errors | null | undefined;
};
/**
 * @template [Answer=unknown] What send() gives back, such as an order.
 * @template {{ [Name in keyof Errors]: string | readonly string[] | null | undefined }} [Errors=any] The messages by name, as a type or an interface.
 * @typedef {object} FormOptions
 * @property {(data: FormData) => Promise<Answer>} [send] - Sends the answers, with the pressed button's name and value. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
 * @property {string | ((answer: Answer, data: FormData) => string | null | undefined)} [sent] - The message after sending, as text or as a function of what send() gave back and the FormData it got. 'Sent. Thank you.' if left out, or if the function gives no text.
 * @property {string | ((error: any) => string | null | undefined)} [failed] - The message when sending fails, as text or as a function of what send() threw. Our own sentence if left out, or if the function gives no text. The answers always stay.
 * @property {(error: any) => Errors | null | undefined} [fieldErrors] - A server's message for each field, as a function of what send() threw: the field's name, and its message or a list whose first text shows.
 */
/**
 * Makes a form check its answers, show each problem next to its field, and
 * report sending, sent and failed. Own wording: data-dp-missing and data-dp-wrong on a control.
 * A reset takes the messages, the marks and the state back. A button with
 * formnovalidate, such as Save draft, sends without the checks. Where its method
 * is dialog, such as Cancel, it only closes the dialog, unless it keeps the answers.
 * After sending, the form empties. A submit button with data-dp-keep-answers,
 * such as Save draft, leaves the answers in the form, on the screen only. The
 * next change to one takes the sent words and the state away. It only counts
 * with send, and says nothing about the checks: that is formnovalidate's job.
 * Calling it again on the same form changes its options and adds nothing twice.
 * While it sends, the pressed button shows that it is busy. fetch() does not fail
 * on a 404 or 500, so send must check response.ok and throw, or the form says
 * "Sent" when the server refused.
 * What send() gives back or throws never shows by itself. To show the server's
 * own words, make sent or failed a function that returns them. They go in as
 * text, never as HTML. A function that gives undefined, null or an empty string
 * leaves our sentence. One that throws, or gives something other than text, does
 * too, and says so in the console.
 * With fieldErrors, each message stands at its field like our own, and the first
 * wrong field gets focus, unless the visitor has moved on meanwhile. The line of
 * the form shows the words of failed, then a summary when two or more fields are
 * wrong, or when the field isn't given focus. A message goes when its answer changes. A name that is no field of the
 * form shows in that line when another name is one, and stays off the page when
 * none is. The console names it both times. The state is "error".
 * @template [Answer=unknown] What send() gives back.
 * @template {{ [Name in keyof Errors]: string | readonly string[] | null | undefined }} [Errors=any] What fieldErrors gives.
 * @param {HTMLFormElement} element - The form to check and send.
 * @param {FormOptions<Answer, Errors>} [options] - How it sends, and what it says afterwards.
 * @returns {void}
 * @throws {TypeError} When element is not a form.
 * @example
 * dp.enhanceForm(document.querySelector('form'), {
 *     send: async (data) => {
 *         const response = await fetch('/order', { method: 'POST', body: data });
 *         const answer = await response.json();
 *         if (!response.ok) throw new Error('Refused', { cause: answer });
 *         return answer;
 *     },
 *     sent: (answer) => `Order ${answer.number} received.`,
 *     failed: (error) => error.cause?.message, // a lost connection has none, so our sentence shows
 *     fieldErrors: (error) => error.cause?.errors // { quantity: 'Order 1 to 6 at a time.' }
 * })
 */
export declare function enhanceForm<Answer = unknown, Errors extends {
    [Name in keyof Errors]: string | readonly string[] | null | undefined;
} = any>(element: HTMLFormElement, options?: FormOptions<Answer, Errors>): void;
/**
 * Sets up a <form data-dp-form> with the usual options, unless it already is.
 * start() and refresh() use it.
 * @param {HTMLFormElement} element
 * @returns {void}
 */
export declare function startForm(element: HTMLFormElement): void;
