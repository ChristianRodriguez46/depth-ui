export type CloseReason = 'time' | 'close' | 'action' | 'replaced' | 'code';
/**
 * Shows a short message in a corner of the screen and reads it out. It stays
 * until the visitor closes it. It closes by itself only when you pass timed, or
 * when data-dp-toasts="timed" is on <html>. An error or a toast with an action
 * always stays, and so does every toast when data-dp-toasts is "stay", as the
 * visitor can choose in the settings panel. The time stands still while the
 * pointer or focus is on the toast, and while the tab is hidden.
 * @example dp.toast('Saved', { tone: 'ok' })
 * @example dp.toast('Item removed', { action: { label: 'Undo', onClick: restore } })
 * @example dp.toast('Order removed', { action: { label: 'Undo', onClick: putBack }, onClose: (reason) => reason !== 'action' && deleteOnServer() })
 * @example dp.toast('Saved', { timed: 8000 }) // closes after 8 seconds
 * @param {string} message - Plain text. It is shown as text, never as HTML.
 * @param {object} [options] - All optional.
 * @param {'neutral' | 'ok' | 'danger'} [options.tone] - 'danger' is for errors. 'neutral' if left out or unknown.
 * @param {{ label: string, onClick: () => void }} [options.action] - One button, such as Undo. Pressing it runs onClick and closes the toast.
 * @param {boolean | number | null} [options.timed] - A number closes it after that many
 *   milliseconds, true after the time from setToastTime() (30 seconds if none
 *   was set), false keeps it. Left out, undefined or null: the page decides. A
 *   number over 2147483647 keeps it. Anything else warns in the console and
 *   keeps it.
 * @param {((reason: CloseReason) => void) | null} [options.onClose] - Runs once
 *   when this message is over, with why: 'time', 'close' or 'action' as soon as
 *   it starts to leave ('action' before the button's onClick), 'code' once
 *   dp.hide() or your own code has taken it away. It does not run when the
 *   visitor leaves the page. An error it throws goes to the console, and the
 *   message still closes. null is as if left out.
 * @returns {HTMLElement} The toast. Close it yourself with dp.hide().
 * @throws {TypeError} When message is empty or not text, action lacks a label or an onClick function, or onClose is not a function.
 */
export declare function toast(message: string, options?: {
    tone?: 'neutral' | 'ok' | 'danger';
    action?: {
        label: string;
        onClick: () => void;
    };
    timed?: boolean | number | null;
    onClose?: ((reason: CloseReason) => void) | null;
}): HTMLElement;
/**
 * Sets how long timed messages stay, from the next toast() on.
 *
 * It sets how long, never whether: a message is still timed only by timed or
 * data-dp-toasts="timed", and errors, toasts with an action and the visitor's
 * choice to keep messages still win. Toasts already showing keep their time.
 * Short times are hard on slow readers and screen reader users.
 *
 * @param {number | ((message: string) => number) | null} time - Milliseconds for
 *   every timed message, or a function that gets the message text and gives
 *   them, or null for the default of 30 seconds. A time over 2147483647 keeps
 *   the message until it is closed. The function is called once for each timed
 *   message; a toast it shows itself gets 30 seconds. Another value warns in the
 *   console and sets the default. A function that throws or gives no positive
 *   number warns, and that message stays 30 seconds.
 * @returns {void}
 *
 * @example
 * dp.setToastTime(12000); // 12 seconds
 *
 * @example
 * // or 30 seconds, and more for a very long text
 * dp.setToastTime((message) => Math.max(30000, message.length * 120));
 */
export declare function setToastTime(time: number | ((message: string) => number) | null): void;
