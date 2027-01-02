/* Toasts: short messages in a corner of the screen, also read out through the
   status line. One region holds them, made at the first toast. It is a popover,
   so it sits above the page, and it moves into an open modal dialog, because
   everything outside one is inert. */
import { announce, topHost } from './status.js';
import { hide } from './motion.js';
import { chooseFocusOptions, returnFocus, tracePlace } from './hide-focus.js';
import { describeValue } from './describe-value.js';
import { sayWord } from './words.js';

/**
 * Why something went away. The onClose of toast() gets one of these, and a
 * dp:close event carries 'close' or 'code'.
 * - 'time': its time was over
 * - 'close': the visitor pressed the close or dismiss button
 * - 'action': the visitor pressed the message's own button, such as Undo
 * - 'replaced': a newer toast() with the same id changed the message
 * - 'code': your code hid it with dp.hide(), or took the element out
 * @typedef {'time' | 'close' | 'action' | 'replaced' | 'code'} CloseReason
 */

/** The name of the word a screen reader hears before the message, for each tone */
const TONES = { neutral: '', ok: 'done', danger: 'error' };
/** How long a timed toast stays when no other time is given, in ms */
const DEFAULT_TIME_MS = 30_000;
/** The longest wait setTimeout can hold, in ms. It fires at once past this. */
const LONGEST_TIMER_MS = 2_147_483_647;
/** The shortest time between two readings of one message's changing words, in ms */
const SPEECH_GAP_MS = 5000;
/** How long the words of a toast with an id wait for others of the same moment, in ms */
const SAME_MOMENT_MS = 80;

/** @type {HTMLElement | undefined} */
let region;
/** How often in a short time the region comes back to a page that takes it away */
const MOST_RETURNS = 3;
const SHORT_TIME_MS = 2000;
/** @type {number[]} When the region came back lately */
let returns = [];
/** @type {ResizeObserver | undefined} Watches the region's size while it holds toasts */
let sizes;
/** @type {HTMLElement[]} Where focus was before it went into the region, from tracePlace() */
let cameFrom = [];
/** @typedef {{ stop: () => void, recheck: () => void, restart: (ms: number) => void }} Timer */
/**
 * All that is known of one toast beside its element
 * @typedef {object} Message
 * @property {string | null} id - null for one without.
 * @property {{ label: string, onClick: () => void }} [action] - What its button does now.
 * @property {(reason: CloseReason) => void} [onClose] - Still waiting for its reason.
 * @property {Timer} [timer] - A timed toast has one, and one with an id.
 * @property {string} [words] - What was last read of one with an id,
 * @property {string} [tone] - in which tone,
 * @property {number} readAt - and when.
 * @property {ReturnType<typeof setTimeout>} [waiting] - Newer words, waiting to be read.
 * @property {boolean} [isWatched] - Your code moved it, and the page is watched for its end.
 */
/** @type {WeakMap<Element, Message>} */
const messages = new WeakMap();
/** @type {Map<string, HTMLElement>} The newest toast of each id */
const byId = new Map();
/** @type {Set<string>} The ids whose older onClose is being told it was replaced */
const replacing = new Set();
/** @type {Map<object, string>} Messages of this moment, read together so none is lost. Of one with an id, the newest. */
const unsaid = new Map();
/** @type {number | ((message: string) => number)} What setToastTime() set, else the default */
let siteTime = DEFAULT_TIME_MS;
let isAskingSiteTime = false;

/**
 * @param {string} name @param {string} className @param {string} [text]
 * @returns {HTMLElement}
 */
function make(name, className, text) {
    const element = document.createElement(name);
    element.className = className;
    if (text !== undefined) {
        element.textContent = text;
    }
    return element;
}

/** @param {string} className @param {string} [text] */
function makeButton(className, text) {
    const button = make('button', className, text);
    button.setAttribute('type', 'button');
    return button;
}

/* Puts the region where it can be seen and used, and opens it. Moving a popover
   closes it, so the toasts in it are marked as shown: they don't enter again. */
function placeRegion() {
    const host = topHost();
    const canPop = typeof region.showPopover === 'function';
    if (region.parentNode === host && (!canPop || region.matches(':popover-open'))) {
        return;
    }
    const held = /** @type {HTMLElement | null} */ (region.contains(document.activeElement) ? document.activeElement : null);
    for (const item of region.children) {
        item.setAttribute('data-dp-shown', '');
    }
    host.append(region);
    if (canPop && !region.matches(':popover-open')) {
        region.showPopover();
    }
    held?.focus();
    // a page that takes the region away at once leaves no change of size to notice
    setTimeout(comeBack, 100);
}

/* The page took away the dialog or the body that held the region: its messages
   stay on screen. A page whose own code takes the region away each time gets
   its way after a few tries, and the messages close. */
function comeBack() {
    if (region.isConnected || !region.children.length) {
        return;
    }
    const now = Date.now();
    returns = returns.filter((at) => now - at < SHORT_TIME_MS);
    if (returns.length === MOST_RETURNS) {
        returns = [];
        region.replaceChildren();
        console.warn(
            '[depth-ui] This page keeps taking .dp-toasts away, so its messages are closed. To close them yourself, call dp.hide() on each .dp-toast.'
        );
        return;
    }
    returns.push(now);
    placeRegion();
    for (const item of region.children) {
        messages.get(item)?.timer?.recheck();
    }
}

/* Says how far up from the window's end the open region reaches. base.css adds
   it to the page's scroll-padding, so focus lands above the toasts. A region
   that is closed, or gone with the page around it, has no height. */
function measureReach() {
    const { style, clientHeight } = document.documentElement;
    const { height, top } = region.getBoundingClientRect();
    if (height) {
        style.setProperty('--dp-toast-reach', `calc(${Math.round(clientHeight - top)}px + 1em)`);
    } else {
        style.removeProperty('--dp-toast-reach');
    }
}

/** A dialog opened or closed: the toasts on screen go to the one now on top. */
function followDialogs(event) {
    if (event.target?.matches?.('dialog') && region.children.length) {
        placeRegion();
    }
}

function makeRegion() {
    region = make('div', 'dp-toasts');
    region.setAttribute('popover', 'manual');
    region.setAttribute('role', 'region');
    region.addEventListener('focusin', ({ relatedTarget }) => {
        if (relatedTarget && !region.contains(/** @type {Node} */ (relatedTarget))) {
            cameFrom = tracePlace(relatedTarget);
        }
    });
    new MutationObserver((changes) => {
        // a toast your own code removed stops counting down too, also one inside what it removed; one it moved goes on
        const removed = /** @type {Element[]} */ (changes.flatMap((change) => [...change.removedNodes])).filter((node) => node.nodeType === 1);
        removed
            .flatMap((node) => (node.matches('.dp-toast') ? [node] : [...node.querySelectorAll('.dp-toast')]))
            .forEach((item) => (item.isConnected ? followMoved(item) : dropToast(item)));
        tidyRegion();
    }).observe(region, { childList: true, subtree: true, attributeFilter: ['hidden'] });
    sizes = new ResizeObserver(() => {
        comeBack();
        measureReach();
    });
    // a window that only gets taller or shorter moves the region without resizing it
    addEventListener('resize', measureReach);
    // toggle and close don't bubble, so listen in the capture phase
    document.addEventListener('toggle', followDialogs, true);
    document.addEventListener('close', followDialogs, true);
}

function callOnClose(onClose, reason) {
    try {
        onClose?.(reason);
    } catch (error) {
        console.error('[depth-ui] The onClose of a toast failed.', error);
    }
}

/* Tells the call why its toast goes, once: the first reason counts */
function reportClose(item, reason) {
    const message = messages.get(item);
    const onClose = message?.onClose;
    if (onClose) {
        message.onClose = undefined;
        callOnClose(onClose, reason);
    }
}

/* Tells the older call that a newer one changed its message. A toast() with the
   same id from inside that onClose adds a message of its own: changing this one
   again would write over the newer words, and could go on without end. */
function reportReplaced(id, onClose) {
    replacing.add(id);
    callOnClose(onClose, 'replaced');
    replacing.delete(id);
}

/* The one place that forgets a toast that is over: its time stops and its id no
   longer names it. Words still waiting are read, unless the visitor closed it,
   so its id is kept until then: a newer message of that id drops them. */
function forgetToast(item, reason) {
    const message = messages.get(item);
    if (!message) {
        return;
    }
    message.timer?.stop();
    if (reason === 'close' || reason === 'action') {
        dropWaiting(message);
    }
    if (message.waiting === undefined) {
        releaseId(item, message);
    }
}

/** @param {Message} message */
function dropWaiting(message) {
    clearTimeout(message.waiting);
    message.waiting = undefined;
}

/** @param {Element} item @param {Message} message */
function releaseId(item, message) {
    if (byId.get(message.id) === item) {
        byId.delete(message.id);
    }
}

/* Your own code took the toast away: it is forgotten, and its call hears of it */
function dropToast(item) {
    forgetToast(item, 'code');
    reportClose(item, 'code');
}

/* A toast your code put elsewhere on the page is out of the region's sight,
   so the page is watched until that one is hidden or gone */
function followMoved(item) {
    const message = messages.get(item);
    // one with no time to stop and no onClose to tell leaves nothing behind
    if (!message || message.isWatched || !(message.onClose || message.timer)) {
        return;
    }
    message.isWatched = true;
    const watcher = new MutationObserver(() => {
        if (!item.isConnected || item.hidden) {
            watcher.disconnect();
            dropToast(item);
        }
    });
    watcher.observe(document, { childList: true, subtree: true, attributeFilter: ['hidden'] });
}

/* Takes away hidden toasts and closes the region once it is empty, so no empty
   landmark is left on the page. It follows every change in the region, so it
   works however a toast leaves, also by your own dp.hide(). */
function tidyRegion() {
    // dp.hide() leaves focus on a stand-in where the message with it was
    const focused = /** @type {HTMLElement} */ (document.activeElement);
    if (region.contains(focused) && focused.matches('.dp-hidden')) {
        returnFocus(cameFrom, chooseFocusOptions(focused));
    }
    for (const item of [...region.children]) {
        if (item.hasAttribute('hidden')) {
            item.remove();
            dropToast(item);
        }
    }
    if (region.children.length) {
        return;
    }
    sizes.disconnect();
    cameFrom = [];
    if (typeof region.hidePopover === 'function' && region.matches(':popover-open')) {
        region.hidePopover();
    }
    measureReach();
}

/* Moves focus out of a toast that is about to close: back to where it was
   before the region, else to the next toast. The page scrolls there for a
   keyboard only: a mouse can press a toast far from where focus was. */
function passFocusOn(item) {
    const focused = /** @type {HTMLElement} */ (document.activeElement);
    const how = chooseFocusOptions(focused);
    if (!item.contains(focused) || returnFocus(cameFrom, how)) {
        return;
    }
    const all = [...region.children];
    const at = all.indexOf(item);
    const next = [...all.slice(at + 1), ...all.slice(0, at).reverse()].find(
        (other) => other.matches('.dp-toast') && !other.hasAttribute('data-dp-leaving') && !other.hasAttribute('hidden')
    );
    /** @type {HTMLElement | null | undefined} */ (next?.querySelector('.dp-close'))?.focus(how);
}

/* A toast that is already on its way keeps the reason it left for */
function closeToast(item, reason) {
    const isLeaving = item.hidden || item.hasAttribute('data-dp-leaving');
    messages.get(item)?.timer?.stop(); // before focus leaves it and lets the time run
    passFocusOn(item);
    hide(item);
    forgetToast(item, reason);
    if (!isLeaving) {
        reportClose(item, reason);
    }
}

/* Closes the toast after ms, and never when ms is longer than a timer holds.
   The time stands still while the pointer or focus is on it, and while the tab
   is hidden, also through a restart. */
function startTimer(item, ms) {
    const holds = new Set();
    const ended = new AbortController();
    const { signal } = ended;
    let leftMs = ms;
    let since = 0;
    let timer;
    const run = () => {
        since = Date.now();
        if (leftMs <= LONGEST_TIMER_MS) {
            // a visitor who chose 'stay' while it counted down keeps this one too
            timer = setTimeout(() => (chosenTiming() === 'stay' ? (leftMs = Infinity) : closeToast(item, 'time')), Math.max(leftMs, 0));
        }
    };
    const hold = (reason) => {
        if (!holds.size) {
            clearTimeout(timer);
            leftMs -= Date.now() - since;
        }
        holds.add(reason);
    };
    const release = (reason) => {
        if (holds.delete(reason) && !holds.size) {
            run();
        }
    };
    item.addEventListener('pointerenter', () => hold('pointer'), { signal });
    item.addEventListener('pointerleave', () => release('pointer'), { signal });
    item.addEventListener('focusin', () => hold('focus'), { signal });
    item.addEventListener('focusout', ({ relatedTarget }) => !item.contains(relatedTarget) && release('focus'), { signal });
    document.addEventListener('visibilitychange', () => (document.hidden ? hold('tab') : release('tab')), { signal });
    const stop = () => {
        clearTimeout(timer);
        ended.abort();
    };
    // A toast taken away together with its dialog may never hear that focus or the mouse has left it
    const recheck = () => {
        if (!item.contains(document.activeElement)) {
            release('focus');
        }
        if (!item.matches(':hover')) {
            release('pointer');
        }
    };
    const restart = (newMs) => {
        clearTimeout(timer);
        leftMs = newMs;
        if (!holds.size) {
            run();
        }
    };
    messages.get(item).timer = { stop, recheck, restart };
    run();
    if (document.hidden) {
        hold('tab');
    }
}

/* The page's or the visitor's choice: 'stay', 'timed' or null */
const chosenTiming = () => document.documentElement.getAttribute('data-dp-toasts');

/** @returns {value is number} */
const isTime = (value) => Number.isFinite(value) && value > 0;

/* The type is named too, so the text '8000' doesn't read as the number */
const warnBadTime = (expected, outcome, value) =>
    console.warn(`[depth-ui] ${expected} a positive number of milliseconds, not this ${typeof value}:`, value, `\n${outcome}.`);

/* The time of a timed message that brings none of its own */
function readSiteTime(message) {
    if (typeof siteTime !== 'function') {
        return siteTime;
    }
    // a message the function shows itself would ask the function again, without end
    if (isAskingSiteTime) {
        return DEFAULT_TIME_MS;
    }
    isAskingSiteTime = true;
    try {
        const ms = siteTime(message);
        if (isTime(ms)) {
            return ms;
        }
        warnBadTime('The function given to setToastTime() must give', 'The toast stays 30 seconds', ms);
    } catch (error) {
        console.warn('[depth-ui] The function given to setToastTime() threw, so the toast stays 30 seconds.', error);
    } finally {
        isAskingSiteTime = false;
    }
    return DEFAULT_TIME_MS;
}

/* How long the message stays, in ms. Infinity: until it is closed. */
function findStayTime(message, tone, action, timed) {
    const choice = chosenTiming();
    const asked = timed ?? choice === 'timed';
    if (typeof asked !== 'boolean' && !isTime(asked)) {
        warnBadTime('toast() takes timed as true, false or', 'The toast stays until it is closed', asked);
        return Infinity;
    }
    if (asked === false || choice === 'stay' || tone === 'danger' || action) {
        return Infinity;
    }
    return asked === true ? readSiteTime(message) : asked;
}

function sayUnsaid() {
    if (unsaid.size) {
        announce([...unsaid.values()].join('\n'));
        unsaid.clear();
    }
}

/* Reads words together with the others of the same moment: one said alone right
   after would take their place in the status line. Messages that change often
   end in answers of their own, each a moment apart, so their words wait for
   those. */
/** @param {string} text @param {object} [message] - One with an id: its words wait a moment. */
function speak(text, message) {
    unsaid.delete(message); // its older words of this moment are out of date
    unsaid.set(message ?? {}, text);
    if (message) {
        setTimeout(sayUnsaid, SAME_MOMENT_MS);
    } else {
        queueMicrotask(sayUnsaid);
    }
}

function checkAction(action) {
    if (action && (typeof action.label !== 'string' || !action.label.trim() || typeof action.onClick !== 'function')) {
        throw new TypeError('toast() needs an action with a label and an onClick function');
    }
}

function checkOnClose(onClose) {
    if (onClose !== undefined && onClose !== null && typeof onClose !== 'function') {
        throw new TypeError(`toast() needs onClose to be a function, and got ${describeValue(onClose)}`);
    }
}

/* The button, such as Undo, as the newest call wants it. One that stays is the
   same element, so it keeps focus; one that goes hands focus to the close button. */
function setAction(item, action) {
    let button = item.querySelector('.dp-toast-action');
    const close = item.querySelector('.dp-close');
    if (!action) {
        if (button && button === document.activeElement) {
            close.focus(chooseFocusOptions(button));
        }
        button?.remove();
        return;
    }
    if (!button) {
        button = makeButton('dp-button dp-button--plain dp-button--small dp-toast-action');
        button.addEventListener('click', () => {
            const { action } = messages.get(item);
            closeToast(item, 'action');
            action.onClick();
        });
        close.before(button);
    }
    button.textContent = action.label;
    messages.get(item).action = action;
}

/* Puts the tone, the words and the button of a call into a toast */
function writeToast(item, message, tone, action, toneWord) {
    item.classList.remove(...Object.keys(TONES).map((name) => `dp-toast--${name}`));
    if (tone !== 'neutral') {
        item.classList.add(`dp-toast--${tone}`);
    }
    const prefix = toneWord ? [make('span', 'dp-hidden', `${toneWord}: `)] : [];
    item.querySelector('.dp-toast-text').replaceChildren(...prefix, document.createTextNode(message));
    item.querySelector('.dp-close').setAttribute('aria-label', sayWord('close'));
    setAction(item, action);
}

function buildToast() {
    const item = make('div', 'dp-toast');
    const icon = make('span', 'dp-toast-icon');
    icon.setAttribute('aria-hidden', 'true');
    const close = makeButton('dp-close');
    close.addEventListener('click', () => closeToast(item, 'close'));
    item.append(icon, make('p', 'dp-toast-text'), close);
    return item;
}

/** @returns {string | null} The id as text, or null when the call has none. */
function readId(id) {
    // an empty one too: two different things must not share a message by accident
    if (id === undefined || id === null || id === '') {
        return null;
    }
    if (typeof id === 'string' || Number.isFinite(id)) {
        return String(id);
    }
    throw new TypeError(`toast() needs id to be text or a number, and got ${Number.isNaN(id) ? 'NaN' : describeValue(id)}`);
}

/* The toast of this id, unless it is gone or already leaving. One in the
   region counts also while a page has the region off for a moment. */
function findShown(id) {
    const item = byId.get(id);
    const isShown = item && !item.hidden && !item.hasAttribute('data-dp-leaving') && (item.parentNode === region || item.isConnected);
    return isShown ? item : undefined;
}

/* A message that changes is read at once the first time and for a new tone,
   then at most once every 5 seconds, always ending with the newest words */
function readChange(item, tone, words) {
    const message = messages.get(item);
    dropWaiting(message);
    if (words === message.words) {
        return;
    }
    const read = () => {
        Object.assign(message, { words, tone, readAt: Date.now(), waiting: undefined });
        speak(words, message);
        if (!findShown(message.id)) {
            releaseId(item, message); // it closed while these words waited
        }
    };
    const waitMs = tone === message.tone ? message.readAt + SPEECH_GAP_MS - Date.now() : 0;
    if (waitMs > 0) {
        message.waiting = setTimeout(read, waitMs);
    } else {
        read();
    }
}

/* Starts the time of a toast, or starts it over. One with an id is watched also
   when it stays, as a later call may give it a time while it is pointed at. */
function setStayTime(item, ms, hasId) {
    const { timer } = messages.get(item);
    if (timer) {
        timer.restart(ms);
    } else if (hasId || ms <= LONGEST_TIMER_MS) {
        startTimer(item, ms);
    }
}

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
export function toast(message, options) {
    if (typeof message !== 'string' || !message.trim()) {
        throw new TypeError('toast() needs a message');
    }
    const { tone: asked = 'neutral', action, timed, onClose, id } = options ?? {};
    checkAction(action);
    checkOnClose(onClose);
    const named = readId(id);
    const name = replacing.has(named) ? null : named;
    const tone = Object.hasOwn(TONES, asked) ? asked : 'neutral';
    if (tone !== asked) {
        console.warn(`[depth-ui] toast() knows the tones neutral, ok and danger, not ${String(asked)}.`);
    }
    if (!region) {
        makeRegion();
    }
    // each time, as the words may have changed since the region was made
    region.setAttribute('aria-label', sayWord('messages'));
    placeRegion();
    sizes.observe(region);
    const shown = findShown(name);
    const previous = shown || name === null ? undefined : messages.get(byId.get(name));
    if (previous) {
        dropWaiting(previous); // nobody should hear older words after the newer ones
    }
    const item = shown ?? buildToast();
    const record = shown ? messages.get(shown) : { id: name, readAt: 0 };
    messages.set(item, record);
    const older = record.onClose;
    const toneWord = TONES[tone] ? sayWord(TONES[tone]) : '';
    writeToast(item, message, tone, action, toneWord);
    record.onClose = onClose ?? undefined;
    if (!shown) {
        region.append(item);
        // down to the newest, but one taller than the region shows its start and its close button
        region.scrollTop = item.offsetTop;
    }
    const words = toneWord ? `${toneWord}: ${message}` : message;
    if (name === null) {
        speak(words);
    } else {
        byId.set(name, item);
        readChange(item, tone, words);
    }
    setStayTime(item, findStayTime(message, tone, action, timed), name !== null);
    if (shown && item.parentNode !== region) {
        followMoved(item);
    }
    // last, so the change is done when the older call hears of it
    if (older) {
        reportReplaced(name, older);
    }
    return item;
}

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
export function setToastTime(time) {
    const isUsable = time === null || typeof time === 'function' || isTime(time);
    if (!isUsable) {
        warnBadTime('setToastTime() takes a function, null or', 'The default of 30 seconds is set', time);
    }
    siteTime = (isUsable ? time : null) ?? DEFAULT_TIME_MS;
}
