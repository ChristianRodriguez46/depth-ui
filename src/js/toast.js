/* Toasts: short messages in a corner of the screen, also read out through the
   status line. One region holds them, made at the first toast. It is a popover,
   so it sits above the page, and it moves into an open modal dialog, because
   everything outside one is inert. */
import { announce, topHost } from './status.js';
import { hide } from './motion.js';
import { chooseFocusOptions, returnFocus, tracePlace } from './hide-focus.js';
import { describeValue } from './describe-value.js';

/**
 * Why something went away. The onClose of toast() gets one of these, and a
 * dp:close event carries 'close' or 'code'.
 * - 'time': its time was over
 * - 'close': the visitor pressed the close or dismiss button
 * - 'action': the visitor pressed the message's own button, such as Undo
 * - 'replaced': a newer message took its place. Nothing sends this yet.
 * - 'code': your code hid it with dp.hide(), or took the element out
 * @typedef {'time' | 'close' | 'action' | 'replaced' | 'code'} CloseReason
 */

/** The word a screen reader hears before the message, for each tone */
const TONES = { neutral: '', ok: 'Done', danger: 'Error' };
/** How long a timed toast stays when no other time is given, in ms */
const DEFAULT_TIME_MS = 30_000;
/** The longest wait setTimeout can hold, in ms. It fires at once past this. */
const LONGEST_TIMER_MS = 2_147_483_647;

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
/** @type {WeakMap<Element, { stop: () => void, recheck: () => void }>} The timer of each timed toast */
const timers = new WeakMap();
/** @type {WeakMap<Element, (reason: CloseReason) => void>} The onClose of each toast still waiting for its reason */
const onCloses = new WeakMap();
/** @type {string[]} Messages of this moment, read together so none is lost */
let unsaid = [];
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
        timers.get(item)?.recheck();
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
    region.setAttribute('aria-label', 'Messages');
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
            .forEach((item) => (item.isConnected ? followMoved(item) : forgetToast(item)));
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

/* Tells the call why its toast goes, once: the first reason counts */
function reportClose(item, reason) {
    const onClose = onCloses.get(item);
    onCloses.delete(item);
    try {
        onClose?.(reason);
    } catch (error) {
        console.error('[depth-ui] The onClose of a toast failed.', error);
    }
}

/* Your own code took the toast away: its time stops, and its call hears of it */
function forgetToast(item) {
    timers.get(item)?.stop();
    reportClose(item, 'code');
}

/* A toast your code put elsewhere on the page is out of the region's sight,
   so the page is watched until that one is hidden or gone */
function followMoved(item) {
    if (!onCloses.has(item)) {
        return;
    }
    const watcher = new MutationObserver(() => {
        if (!item.isConnected || item.hidden) {
            watcher.disconnect();
            forgetToast(item);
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
            forgetToast(item);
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
    timers.get(item)?.stop();
    passFocusOn(item);
    hide(item);
    if (!isLeaving) {
        reportClose(item, reason);
    }
}

/* Closes the toast after ms. The time stands still while the pointer or focus
   is on it, and while the tab is hidden. */
function startTimer(item, ms) {
    const holds = new Set();
    const ended = new AbortController();
    const { signal } = ended;
    let leftMs = ms;
    let since = 0;
    let timer;
    const run = () => {
        since = Date.now();
        // a visitor who chose 'stay' while it counted down keeps this one too
        timer = setTimeout(() => (chosenTiming() === 'stay' ? stop() : closeToast(item, 'time')), Math.max(leftMs, 0));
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
    timers.set(item, { stop, recheck });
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

/** @param {string} text */
function speak(text) {
    if (!unsaid.length) {
        queueMicrotask(() => {
            announce(unsaid.join('\n'));
            unsaid = [];
        });
    }
    unsaid.push(text);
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

function buildToast(message, tone, action) {
    const item = make('div', tone === 'neutral' ? 'dp-toast' : `dp-toast dp-toast--${tone}`);
    const icon = make('span', 'dp-toast-icon');
    icon.setAttribute('aria-hidden', 'true');
    const text = make('p', 'dp-toast-text');
    if (TONES[tone]) {
        text.append(make('span', 'dp-hidden', `${TONES[tone]}: `));
    }
    text.append(document.createTextNode(message));
    item.append(icon, text);
    if (action) {
        const button = makeButton('dp-button dp-button--plain dp-button--small dp-toast-action', action.label);
        button.addEventListener('click', () => {
            closeToast(item, 'action');
            action.onClick();
        });
        item.append(button);
    }
    const close = makeButton('dp-close');
    close.setAttribute('aria-label', 'Close');
    close.addEventListener('click', () => closeToast(item, 'close'));
    item.append(close);
    return item;
}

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
export function toast(message, options) {
    if (typeof message !== 'string' || !message.trim()) {
        throw new TypeError('toast() needs a message');
    }
    const { tone: asked = 'neutral', action, timed, onClose } = options ?? {};
    checkAction(action);
    checkOnClose(onClose);
    const tone = Object.hasOwn(TONES, asked) ? asked : 'neutral';
    if (tone !== asked) {
        console.warn(`[depth-ui] toast() knows the tones neutral, ok and danger, not ${String(asked)}.`);
    }
    if (!region) {
        makeRegion();
    }
    placeRegion();
    sizes.observe(region);
    const item = buildToast(message, tone, action);
    if (onClose) {
        onCloses.set(item, onClose);
    }
    region.append(item);
    // down to the newest, but one taller than the region shows its start and its close button
    region.scrollTop = item.offsetTop;
    speak(TONES[tone] ? `${TONES[tone]}: ${message}` : message);
    const stayMs = findStayTime(message, tone, action, timed);
    if (stayMs <= LONGEST_TIMER_MS) {
        startTimer(item, stayMs);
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
