/**
 * Shows a short message in a corner of the screen and reads it out. It stays
 * until the visitor closes it. It closes by itself only when you pass timed, or
 * when data-dp-toasts="timed" is on <html>. An error or a toast with an action
 * always stays, and so does every toast when data-dp-toasts is "stay", as the
 * visitor can choose in the settings panel. The time stands still while the
 * pointer or focus is on the toast, and while the tab is hidden.
 * @example dp.toast('Saved', { tone: 'ok' })
 * @example dp.toast('Item removed', { action: { label: 'Undo', onClick: restore } })
 * @param {string} message - Plain text. It is shown as text, never as HTML.
 * @param {object} [options] - All optional.
 * @param {'neutral' | 'ok' | 'danger'} [options.tone] - 'danger' is for errors. 'neutral' if left out or unknown.
 * @param {{ label: string, onClick: () => void }} [options.action] - One button, such as Undo. Pressing it runs onClick and closes the toast.
 * @param {boolean} [options.timed] - true closes it after a few seconds, longer for longer text; false keeps it.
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
