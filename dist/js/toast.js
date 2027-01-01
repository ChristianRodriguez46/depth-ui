/* Toasts: short messages in a corner of the screen, also read out through the
   status line. One region holds them, made at the first toast. It is a popover,
   so it sits above the page, and it moves into an open modal dialog, because
   everything outside one is inert. */
import { announce, topHost } from './status.js';
import { hide } from './motion.js';

/** The word a screen reader hears before the message, for each tone */
const TONES = { neutral: '', ok: 'Done', danger: 'Error' };
/** The default time of a timed toast, in ms: a start, and more for each character */
const BASE_MS = 5000;
const CHARACTER_MS = 60;
/** The longest wait setTimeout can hold, in ms. It fires at once past this. */
const LONGEST_TIMER_MS = 2_147_483_647;

/** @type {HTMLElement | undefined} */
let region;
/** @type {ResizeObserver | undefined} Watches the region's size while it holds toasts */
let sizes;
/** @type {HTMLElement | null} What had focus before it went into the region */
let cameFrom = null;
/** @type {WeakMap<Element, () => void>} Ends the timer of each timed toast */
const timers = new WeakMap();
/** @type {string[]} Messages of this moment, read together so none is lost */
let unsaid = [];
/** @type {number | ((message: string) => number) | null} The time given to setToastTime() */
let siteTime = null;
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
            cameFrom = /** @type {HTMLElement} */ (relatedTarget);
        }
    });
    new MutationObserver((changes) => {
        // a toast your own code removed stops counting down too; one it moved goes on
        const removed = /** @type {Element[]} */ (changes.flatMap((change) => [...change.removedNodes]));
        removed.filter((gone) => !gone.isConnected).forEach((gone) => timers.get(gone)?.());
        tidyRegion();
    }).observe(region, { childList: true, subtree: true, attributeFilter: ['hidden'] });
    sizes = new ResizeObserver(measureReach);
    // a window that only gets taller or shorter moves the region without resizing it
    addEventListener('resize', measureReach);
    // toggle and close don't bubble, so listen in the capture phase
    document.addEventListener('toggle', followDialogs, true);
    document.addEventListener('close', followDialogs, true);
}

/* Takes away hidden toasts and closes the region once it is empty, so no empty
   landmark is left on the page. It follows every change in the region, so it
   works however a toast leaves, also by your own dp.hide(). */
function tidyRegion() {
    for (const item of [...region.children]) {
        if (item.hasAttribute('hidden')) {
            timers.get(item)?.();
            item.remove();
        }
    }
    if (region.children.length) {
        return;
    }
    sizes.disconnect();
    if (typeof region.hidePopover === 'function' && region.matches(':popover-open')) {
        region.hidePopover();
    }
    measureReach();
}

/* Moves focus out of a toast that is about to close: to the next toast, else
   back to where it was before the region. */
function passFocusOn(item) {
    if (!item.contains(document.activeElement)) {
        return;
    }
    const all = [...region.children];
    const at = all.indexOf(item);
    const next = [...all.slice(at + 1), ...all.slice(0, at).reverse()].find(
        (other) => other.matches('.dp-toast') && !other.hasAttribute('data-dp-leaving') && !other.hasAttribute('hidden')
    );
    const target = next?.querySelector('.dp-close') ?? (cameFrom?.isConnected ? cameFrom : null);
    /** @type {HTMLElement | null | undefined} */ (target)?.focus();
}

async function closeToast(item) {
    timers.get(item)?.();
    passFocusOn(item);
    await hide(item);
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
        timer = setTimeout(() => (chosenTiming() === 'stay' ? stop() : closeToast(item)), Math.max(leftMs, 0));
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
    timers.set(item, stop);
    run();
    if (document.hidden) {
        hold('tab');
    }
}

/* The page's or the visitor's choice: 'stay', 'timed' or null */
const chosenTiming = () => document.documentElement.getAttribute('data-dp-toasts');

/** @returns {value is number} */
const isTime = (value) => Number.isFinite(value) && value > 0;

/** @param {string} message */
const defaultTime = (message) => BASE_MS + message.length * CHARACTER_MS;

/* The type is named too, so the text '8000' doesn't read as the number */
const warnBadTime = (expected, value) =>
    console.warn(`[depth-ui] ${expected} a positive number of milliseconds. The default time is used instead of this ${typeof value}:`, value);

/* The time of a timed message that brings none of its own */
function readSiteTime(message) {
    if (typeof siteTime !== 'function') {
        return siteTime ?? defaultTime(message);
    }
    // a message the function shows itself would ask the function again, without end
    if (isAskingSiteTime) {
        return defaultTime(message);
    }
    isAskingSiteTime = true;
    try {
        const ms = siteTime(message);
        if (isTime(ms)) {
            return ms;
        }
        warnBadTime('The function given to setToastTime() must give', ms);
    } catch (error) {
        console.warn('[depth-ui] The function given to setToastTime() threw, so the default time is used.', error);
    } finally {
        isAskingSiteTime = false;
    }
    return defaultTime(message);
}

/* How long the message stays, in ms. Infinity: until it is closed. */
function findStayTime(message, tone, action, timed) {
    const isGiven = timed !== undefined && timed !== null;
    if (isGiven && typeof timed !== 'boolean' && !isTime(timed)) {
        warnBadTime('toast() takes timed as true, false or', timed);
    }
    const choice = chosenTiming();
    const asked = timed ?? choice === 'timed';
    if (asked === false || choice === 'stay' || tone === 'danger' || action) {
        return Infinity;
    }
    return isTime(asked) ? asked : readSiteTime(message);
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
            closeToast(item);
            action.onClick();
        });
        item.append(button);
    }
    const close = makeButton('dp-close');
    close.setAttribute('aria-label', 'Close');
    close.addEventListener('click', () => closeToast(item));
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
 * @example dp.toast('Saved', { timed: 8000 }) // closes after 8 seconds
 * @param {string} message - Plain text. It is shown as text, never as HTML.
 * @param {object} [options] - All optional.
 * @param {'neutral' | 'ok' | 'danger'} [options.tone] - 'danger' is for errors. 'neutral' if left out or unknown.
 * @param {{ label: string, onClick: () => void }} [options.action] - One button, such as Undo. Pressing it runs onClick and closes the toast.
 * @param {boolean | number | null} [options.timed] - A number closes it after that many
 *   milliseconds, true after the time from setToastTime() (5 seconds and 60 ms
 *   for each character if none was set), false keeps it. Left out, undefined or
 *   null: the page decides. A number over 2147483647 keeps it. Anything else
 *   warns in the console and counts as true.
 * @returns {HTMLElement} The toast. Close it yourself with dp.hide().
 * @throws {TypeError} When message is empty or not text, or action lacks a label or an onClick function.
 */
export function toast(message, options) {
    if (typeof message !== 'string' || !message.trim()) {
        throw new TypeError('toast() needs a message');
    }
    const { tone: asked = 'neutral', action, timed } = options ?? {};
    checkAction(action);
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
    region.append(item);
    region.scrollTop = region.scrollHeight;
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
 *   them, or null for the default: 5 seconds and 60 ms for each character. A
 *   time over 2147483647 keeps the message until it is closed. The function is
 *   called once for each timed message; a toast it shows itself gets the
 *   default. Another value, or a function that throws or gives no positive
 *   number, warns in the console and leaves the default.
 * @returns {void}
 *
 * @example
 * dp.setToastTime(12000); // 12 seconds
 *
 * @example
 * dp.setToastTime((message) => 4000 + message.length * 80);
 * dp.setToastTime(null); // back to the default
 */
export function setToastTime(time) {
    const isUsable = time === null || typeof time === 'function' || isTime(time);
    if (!isUsable) {
        warnBadTime('setToastTime() takes a function, null or', time);
    }
    siteTime = isUsable ? time : null;
}
