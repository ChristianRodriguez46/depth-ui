export type CloseReason = 'time' | 'close' | 'action' | 'replaced' | 'code';
export type Timer = {
    stop: () => void;
    recheck: () => void;
    restart: (ms: number) => void;
};
export type Message = {
    /**
     * - null for one without.
     */
    id: string | null;
    /**
     * - What its button does now.
     */
    action?: {
        label: string;
        onClick: () => void;
    };
    /**
     * - Still waiting for its reason.
     */
    onClose?: (reason: CloseReason) => void;
    /**
     * - A timed toast has one, and one with an id.
     */
    timer?: Timer;
    /**
     * - What was last read of one with an id,
     */
    words?: string;
    /**
     * - in which tone,
     */
    tone?: string;
    /**
     * - and when.
     */
    readAt: number;
    /**
     * - Newer words, waiting to be read.
     */
    waiting?: ReturnType<typeof setTimeout>;
    /**
     * - Your code moved it, and the page is watched for its end.
     */
    isWatched?: boolean;
};
/**
 * Shows a short message in a corner of the screen and reads it out. It stays
 * until the visitor closes it. It closes by itself only when you pass timed, or
 * when data-dp-toasts="timed" is on <html>. An error or a toast with an action
 * always stays, and so does every toast when data-dp-toasts is "stay", as the
 * visitor can choose in the settings panel. The time stands still while the
 * pointer or focus is on the toast, and while the tab is hidden.
 *
 * With an id, a call changes the message of that id while it is on screen,
 * instead of adding one: its words, tone, button and time all come from the
 * newest call. The first words are read out at once, and so is a new tone.
 * After that the newest words are read at most once every 5 seconds, the last
 * ones always, unless the visitor closed the message first. Give each thing its
 * own id, such as `removed-${order.number}`, where each needs its own Undo.
 * @example dp.toast('Saved', { tone: 'ok' })
 * @example dp.toast('Item removed', { action: { label: 'Undo', onClick: restore } })
 * @example dp.toast('Order removed', { action: { label: 'Undo', onClick: putBack }, onClose: (reason) => reason !== 'action' && deleteOnServer() })
 * @example dp.toast('Saved', { timed: 8000 }) // closes after 8 seconds
 * @example dp.toast('Uploading 1 of 3', { id: 'upload' }); dp.toast('Uploaded', { id: 'upload', tone: 'ok' }) // one message
 * @param {string} message - Plain text. It is shown as text, never as HTML.
 * @param {object} [options] - All optional.
 * @param {'neutral' | 'ok' | 'danger'} [options.tone] - 'danger' is for errors. 'neutral' if left out or unknown.
 * @param {{ label: string, onClick: () => void }} [options.action] - One button, such as Undo. Pressing it runs onClick and closes the toast.
 * @param {boolean | number | null} [options.timed] - A number closes it after that many
 *   milliseconds, true after the time from setToastTime() (30 seconds if none
 *   was set), false keeps it. Left out, undefined or null: the page decides. A
 *   number over 2147483647 keeps it. Anything else warns in the console and
 *   keeps it.
 * @param {string | number | null} [options.id] - Names the message, so a later
 *   call with the same id changes it. 7 and '7' are the same id. It is not
 *   written into the page. Left out, undefined, null or '': every call adds one.
 * @param {((reason: CloseReason) => void) | null} [options.onClose] - Runs once
 *   when this message is over, or when a newer call with its id changes it,
 *   with why: 'replaced' after such a call (a toast() with that id from inside
 *   this onClose adds a message of its own), 'time', 'close' or 'action' as soon as
 *   it starts to leave ('action' before the button's onClick), 'code' once
 *   dp.hide() or your own code has taken it away. It does not run when the
 *   visitor leaves the page. An error it throws goes to the console, and the
 *   message still closes. null is as if left out.
 * @returns {HTMLElement} The toast. Close it yourself with dp.hide(). A call that
 *   changed a message gives back that same element.
 * @throws {TypeError} When message is empty or not text, action lacks a label or an onClick function, id is not text or a number, or onClose is not a function.
 */
export declare function toast(message: string, options?: {
    tone?: 'neutral' | 'ok' | 'danger';
    action?: {
        label: string;
        onClick: () => void;
    };
    timed?: boolean | number | null;
    id?: string | number | null;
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
