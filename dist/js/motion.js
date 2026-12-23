/* Motion for parts that come and go. CSS owns the motion: each part's
   transitions sit inside both motion gates (the device's reduced-motion
   setting and the panel's Stop motion), so with motion off nothing runs and
   these settle at once. The script only waits for the motion to end. */

/* The hide() under way on each element, with the inert it had before */
const leaving = new WeakMap();

/** @param {unknown} element @param {string} name */
function needElement(element, name) {
    if (!element || typeof (/** @type {Element} */ (element).getAnimations) !== 'function') {
        throw new TypeError(`${name}() needs an element`);
    }
}

/* Motion that will end on its own: not paused, not a loop, not driven by scrolling */
function findRunning(element, subtree) {
    const { timeline } = element.ownerDocument;
    return element
        .getAnimations({ subtree })
        .filter(
            (animation) =>
                animation.playState === 'running' &&
                animation.playbackRate !== 0 &&
                animation.timeline === timeline &&
                animation.effect?.getComputedTiming().endTime !== Infinity
        );
}

/** @param {Animation} animation @returns {number} Milliseconds until it should be over */
function getTimeLeftMs(animation) {
    const end = Number(animation.effect?.getComputedTiming().endTime) || 0;
    const now = Number(animation.currentTime) || 0;
    return (animation.playbackRate < 0 ? now : end - now) / Math.abs(animation.playbackRate);
}

/* Waits until list() is empty. It reads the list again each time, so motion
   that replaces another is waited for too, and motion paused on the way (which
   never says it finished) is dropped once its time is up. */
async function waitForMotion(element, list) {
    const page = element.ownerDocument;
    const done = new AbortController();
    const tabHidden = new Promise((resolve) => page.addEventListener('visibilitychange', () => page.hidden && resolve(undefined), { signal: done.signal }));
    // a hidden tab draws nothing, so its motion would never end
    for (let running = list(); running.length && !page.hidden; running = list()) {
        let timer;
        const overdue = new Promise((resolve) => (timer = setTimeout(resolve, Math.max(0, ...running.map(getTimeLeftMs)) + 50)));
        await Promise.race([Promise.allSettled(running.map((animation) => animation.finished)), overdue, tabHidden]);
        clearTimeout(timer);
    }
    done.abort();
}

/**
 * Waits until the transitions and animations running on an element end. It
 * settles at once when nothing runs: motion is off, the tab is hidden, or
 * nothing changed. Paused motion, loops (a spinner, the skeleton shimmer) and
 * scroll-driven animations are not waited for.
 * @example await dp.settled(sheet); // its closing motion is over
 * @example await dp.settled(card, { subtree: true }); // the card's parts too
 * @param {Element} element - The element whose motion to wait for.
 * @param {object} [options] - All optional.
 * @param {boolean} [options.subtree] - Also wait for the elements inside it and for its pseudo-elements, such as ::before. Off if left out.
 * @returns {Promise<void>} Settles when the motion is over. Never rejects, also when a motion is cancelled.
 * @throws {TypeError} When element is not an element.
 */
export async function settled(element, options) {
    needElement(element, 'settled');
    const { subtree = false } = options ?? {};
    await waitForMotion(element, () => findRunning(element, Boolean(subtree)));
}

/* Where a span is not allowed: the stand-in goes after the whole list or table */
const ITEMS_ONLY = ['ul', 'ol', 'menu', 'dl', 'table', 'thead', 'tbody', 'tfoot', 'tr', 'colgroup', 'select', 'optgroup', 'datalist'];

/* Depth UI's own stand-in: it takes focus where the hidden element was, so
   the next Tab goes on from there, and goes away once focus moves on. */
function holdFocusAfter(element, said) {
    const page = element.ownerDocument;
    let spot = element;
    // a <div> in a <dl> holds only terms and descriptions, like the <dl> itself
    while (ITEMS_ONLY.includes(spot.parentNode?.localName) || spot.parentNode?.parentNode?.localName === 'dl') {
        spot = spot.parentNode;
    }
    const stand = page.createElement('span');
    stand.className = 'dp-hidden';
    stand.tabIndex = -1;
    stand.textContent = String(said ?? '');
    spot.after(stand);
    // switching window or tab also blurs, and focus is still here on return
    stand.addEventListener('blur', () => page.activeElement !== stand && stand.remove());
    stand.focus();
}

/* A dialog or popover is closed, not hidden: a hidden modal would leave the
   whole page unusable. The browser gives focus back where it can. */
function closeOverlay(element, held, said) {
    const page = element.ownerDocument;
    const isFocusLost = () => !page.activeElement || page.activeElement === page.body || element.contains(page.activeElement);
    if (held && isFocusLost()) {
        held.focus(); // inert took focus away, and the browser only returns it from inside
    }
    if (element.hasAttribute('popover') && element.matches(':popover-open')) {
        element.hidePopover();
    } else if (element.localName === 'dialog' && element.open) {
        element.close();
    }
    if (held && isFocusLost()) {
        holdFocusAfter(element, said);
    }
}

async function leave(element, said, entry) {
    const page = element.ownerDocument;
    const isOverlay = element.localName === 'dialog' || (element.hasAttribute('popover') && typeof element.hidePopover === 'function');
    const held = element.contains(page.activeElement) ? /** @type {HTMLElement} */ (page.activeElement) : null;
    // an open modal inside would stay modal under hidden, with nothing on screen to close
    const modals = isOverlay ? [] : [...element.querySelectorAll('dialog:modal')];
    if (held && !isOverlay && !modals.length) {
        holdFocusAfter(element, said);
    }
    element.inert = true;
    // only what data-dp-leaving starts is leaving motion; a countdown already running is not
    const before = new Set(element.getAnimations({ subtree: true }));
    element.setAttribute('data-dp-leaving', '');
    await waitForMotion(element, () =>
        element.hasAttribute('data-dp-leaving') && leaving.get(element) === entry
            ? findRunning(element, true).filter((animation) => !before.has(animation))
            : []
    );
    if (leaving.get(element) !== entry) {
        return; // called off and started again: the later call finishes
    }
    leaving.delete(element);
    element.inert = entry.wasInert;
    if (!element.hasAttribute('data-dp-leaving')) {
        return; // called off
    }
    if (isOverlay) {
        closeOverlay(element, held, said);
    } else {
        modals.forEach((dialog) => dialog.close());
        element.hidden = true;
        // with a modal open the spot outside it could not take focus, so it comes now
        const { activeElement, body } = page;
        if (held && modals.length && (!activeElement || activeElement === body || element.contains(activeElement))) {
            holdFocusAfter(element, said);
        }
    }
    element.removeAttribute('data-dp-leaving');
}

/**
 * Hides an element with its leaving motion, then sets hidden. A dialog is
 * closed with close() and a popover with hidePopover() instead, so it can be
 * opened again; a modal dialog inside the element is closed too. While it
 * leaves it carries data-dp-leaving, for your CSS to move it out, and it is
 * inert, so nothing in it can be clicked or focused. Remove data-dp-leaving to
 * call it off. If focus was inside it, focus moves to a spot where the element
 * was, so the next Tab goes on from there. For an item or a row the spot is
 * after the list or table: to stay inside, focus the next item after await.
 * The element stays in the page: remove hidden to show it again.
 * @example await dp.hide(notice);
 * @example await dp.hide(notice, { said: 'Message dismissed' });
 * @param {HTMLElement} element - What to hide.
 * @param {object} [options] - All optional.
 * @param {string} [options.said] - What a screen reader says when focus lands on that spot. Nothing if left out. Always used as text, never as HTML.
 * @returns {Promise<void>} Settles once the element is hidden or closed, or the hiding is called off.
 * @throws {TypeError} When element is not an element.
 */
export async function hide(element, options) {
    needElement(element, 'hide');
    const { said = '' } = options ?? {};
    const earlier = leaving.get(element);
    if (earlier && element.hasAttribute('data-dp-leaving')) {
        return earlier.done; // already on its way
    }
    const entry = { wasInert: earlier ? earlier.wasInert : element.inert, done: Promise.resolve() };
    leaving.set(element, entry);
    entry.done = leave(element, said, entry);
    return entry.done;
}
