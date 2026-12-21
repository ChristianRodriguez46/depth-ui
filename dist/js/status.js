/* One hidden line that screen readers read out. Everything in the library that
   has news uses it, so messages never talk over each other. */
/** @type {HTMLElement | null} */
let line = null;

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
 * Nothing shows on screen.
 * @example dp.announce('Saved')
 * @param {string} message - What to say.
 * @returns {void}
 */
export function announce(message) {
    startStatus();
    line.textContent = message;
}
