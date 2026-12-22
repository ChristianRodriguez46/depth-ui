/* One hidden line that screen readers read out. Everything in the library that
   has news uses it, so messages never talk over each other. */
/** @type {HTMLElement | null} */
let line = null;
let pending = 0;

/**
 * Adds the hidden status line to the page, once.
 * @returns {void}
 */
export function startStatus() {
    if (line?.isConnected) {
        return;
    }
    line = document.createElement('div');
    line.className = 'dp-hidden';
    line.id = 'dp-status';
    line.setAttribute('role', 'status');
    document.body.append(line);
}

/**
 * Reads a short message out to screen readers, such as "Sent" or "Loading the menu".
 * Nothing shows on screen. The same message twice in a row is read twice.
 * @example dp.announce('Saved')
 * @param {string} message - What to say.
 * @returns {void}
 */
export function announce(message) {
    const fresh = !line?.isConnected;
    startStatus();
    clearTimeout(pending);
    if (fresh || line.textContent === message) {
        /* Screen readers skip text put in a line that was only just added, or
           text that didn't change. Empty it, then say it a moment later. */
        line.textContent = '';
        pending = setTimeout(() => {
            line.textContent = message;
        }, 100);
    } else {
        line.textContent = message;
    }
}
