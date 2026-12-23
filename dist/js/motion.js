/* Motion for parts that come and go. CSS owns the motion: each part's
   transitions sit inside both motion gates (the device's reduced-motion
   setting and the panel's Stop motion), so with motion off nothing runs and
   these settle at once. The script only waits for the motion to end. */

/** @param {unknown} element @param {string} name */
function needElement(element, name) {
    if (!element || typeof (/** @type {Element} */ (element).getAnimations) !== 'function') {
        throw new TypeError(`${name}() needs an element`);
    }
}

/**
 * Waits until the transitions and animations running on an element end. It
 * settles at once when nothing runs: motion is off, the tab is hidden, or
 * nothing changed. Loops (a spinner, the skeleton shimmer) and scroll-driven
 * animations never end on their own, so they are not waited for.
 * @example await dp.settled(sheet); // its closing motion is over
 * @example await dp.settled(card, { subtree: true }); // the card's parts too
 * @param {Element} element - The element whose motion to wait for.
 * @param {object} [options] - All optional.
 * @param {boolean} [options.subtree] - Also wait for the elements inside it and for its ::before, ::after and ::backdrop. Off if left out.
 * @returns {Promise<void>} Settles when the motion is over. Never rejects, also when a motion is cancelled.
 * @throws {TypeError} When element is not an element.
 */
export async function settled(element, { subtree = false } = {}) {
    needElement(element, 'settled');
    if (document.hidden) {
        return; // a hidden tab draws nothing, so its motion would never end
    }
    const ending = element
        .getAnimations({ subtree: Boolean(subtree) })
        .filter((animation) => animation.timeline === document.timeline && animation.effect?.getComputedTiming().endTime !== Infinity);
    await Promise.allSettled(ending.map((animation) => animation.finished));
}

/* Depth UI's own stand-in: it takes focus where the hidden element was, so
   the next Tab goes on from there, and goes away once focus moves on. */
function holdFocusAfter(element, said) {
    const stand = document.createElement('span');
    stand.className = 'dp-hidden';
    stand.tabIndex = -1;
    stand.textContent = String(said ?? '');
    element.after(stand);
    stand.addEventListener('blur', () => stand.remove(), { once: true });
    stand.focus();
}

/**
 * Hides an element with its leaving motion, then sets hidden. While it
 * leaves it carries data-dp-leaving, for your CSS to move it out, and it is
 * inert, so nothing in it can be clicked or focused. If focus was inside it,
 * focus moves to a spot where the element was, so the next Tab goes on from
 * there. The element stays in the page: remove hidden to show it again.
 * @example await dp.hide(notice);
 * @example await dp.hide(notice, { said: 'Message dismissed' });
 * @param {HTMLElement} element - What to hide.
 * @param {object} [options] - All optional.
 * @param {string} [options.said] - What a screen reader says when focus lands on that spot. Nothing if left out. Always used as text, never as HTML.
 * @returns {Promise<void>} Settles once the element is hidden.
 * @throws {TypeError} When element is not an element.
 */
export async function hide(element, { said = '' } = {}) {
    needElement(element, 'hide');
    if (element.contains(document.activeElement)) {
        holdFocusAfter(element, said);
    }
    element.inert = true;
    element.setAttribute('data-dp-leaving', '');
    await settled(element);
    element.hidden = true;
    element.removeAttribute('data-dp-leaving');
    element.inert = false;
}
