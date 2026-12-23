/**
 * Shows a short message in a corner of the screen and reads it out. It stays
 * until the visitor closes it. It closes by itself only when you pass timed, or
 * when the page has data-dp-toasts="timed" on <html>; an error or a toast with
 * an action always stays. The time stands still while the pointer or focus is
 * on the toast.
 * @example dp.toast('Saved', { tone: 'ok' })
 * @example dp.toast('Item removed', { action: { label: 'Undo', onClick: restore } })
 * @param {string} message - Plain text. It is shown as text, never as HTML.
 * @param {object} [options] - All optional.
 * @param {'neutral' | 'ok' | 'danger'} [options.tone] - 'danger' is for errors. 'neutral' if left out or unknown.
 * @param {{ label: string, onClick: () => void }} [options.action] - One button, such as Undo. Pressing it runs onClick and closes the toast.
 * @param {boolean} [options.timed] - true closes it after a few seconds; false keeps it, whatever the page says.
 * @returns {HTMLElement} The toast. Close it yourself with dp.hide().
 * @throws {TypeError} When message is empty or not text, or action lacks a label or an onClick function.
 */
export declare function toast(message: string, options?: {
    tone?: 'neutral' | 'ok' | 'danger';
    action?: {
        label: string;
        onClick: () => void;
    };
    timed?: boolean;
}): HTMLElement;
