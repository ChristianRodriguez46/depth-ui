/* Hidden lines that screen readers read out. Everything in the library that
   has news uses them, so messages never talk over each other.

   An open modal dialog makes the rest of the page inert, and inert content is
   not read, so a line in <body> goes silent while a dialog is open. Each modal
   dialog therefore gets its own line, made when it opens, and messages go to
   the line of the dialog on top. When the dialog closes, a message that was
   still waiting, or was said a moment before, is said again in <body>. */

/** How long a new or emptied line waits before it gets its text, in ms. */
const SETTLE = 100;
/** A message said this long before its dialog closed is said again in <body>. */
const RECENT = 1000;

/** @type {WeakMap<Element, HTMLElement>} The line of <body> and of each modal dialog */
const lines = new WeakMap();
let listening = false;
let pending = 0;
/** @type {{ line: HTMLElement | null, message: string, at: number, waiting: boolean }} */
const last = { line: null, message: '', at: 0, waiting: false };

/**
 * The open modal dialog that has focus or was opened last, else <body>: where
 * something new can be seen and heard.
 * @example topHost().append(line)
 * @returns {Element}
 */
export function topHost() {
    const focused = document.activeElement?.closest?.('dialog:modal');
    return focused ?? [...document.querySelectorAll('dialog:modal')].at(-1) ?? document.body;
}

/**
 * The line inside host, made if it isn't there.
 * @param {Element} host - <body> or a modal dialog.
 * @returns {{ line: HTMLElement, fresh: boolean }} fresh is true when the line was only just made.
 */
function lineIn(host) {
    const known = lines.get(host);
    if (known?.isConnected && known.parentNode === host) {
        return { line: known, fresh: false };
    }
    const line = document.createElement('div');
    line.className = 'dp-hidden';
    line.setAttribute('role', 'status');
    if (host === document.body) {
        line.id = 'dp-status';
    }
    host.append(line);
    lines.set(host, line);
    return { line, fresh: true };
}

/**
 * Puts message in line. A line that is new, or that already holds the same
 * text, is emptied first and given the text a moment later, because screen
 * readers skip text put in a line just added, or text that didn't change.
 * @param {HTMLElement} line
 * @param {string} message
 * @param {boolean} fresh
 */
function say(line, message, fresh) {
    clearTimeout(pending);
    Object.assign(last, { line, message, at: Date.now(), waiting: false });
    if (fresh || line.textContent === message) {
        line.textContent = '';
        last.waiting = true;
        pending = setTimeout(() => {
            line.textContent = message;
            last.waiting = false;
        }, SETTLE);
    } else {
        line.textContent = message;
    }
}

/** A modal dialog opened: make its line now, so it is ready before any message. */
function opened(event) {
    const dialog = event.target;
    if (event.newState === 'open' && dialog?.matches?.('dialog:modal')) {
        lineIn(dialog);
    }
}

/** A dialog closed: what was just said, or still waiting, inside it is said again in <body>. */
function closed(event) {
    const dialog = event.target;
    const line = dialog?.matches ? lines.get(dialog) : undefined;
    if (!line || last.line !== line) {
        return;
    }
    if (last.waiting || Date.now() - last.at < RECENT) {
        const { line: page, fresh } = lineIn(document.body);
        say(page, last.message, fresh);
    }
    line.textContent = '';
}

/**
 * Adds the hidden status line to the page and starts following modal dialogs, once.
 * @returns {void}
 */
export function startStatus() {
    lineIn(document.body);
    if (!listening) {
        listening = true;
        // toggle and close don't bubble, so listen in the capture phase
        document.addEventListener('toggle', opened, true);
        document.addEventListener('close', closed, true);
    }
}

/**
 * Reads a short message out to screen readers, such as "Sent" or "Loading the menu".
 * Nothing shows on screen. The same message twice in a row is read twice.
 * While a modal dialog is open, the message is read from inside it.
 * @example dp.announce('Saved')
 * @param {string} message - What to say.
 * @returns {void}
 */
export function announce(message) {
    const { line, fresh } = lineIn(topHost());
    say(line, message, fresh);
}
