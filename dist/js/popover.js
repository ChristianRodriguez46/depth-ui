/* A popover stays open when focus walks out of it, on top of whatever has focus
   then. This closes it instead: the nav's menu, the accessibility panel and
   every .dp-popover, by one rule. */

/** Popovers that close when left, besides every .dp-popover. */
const watched = new WeakSet();

/** The buttons written to open or close a popover. @param {Element} popover */
const buttonsFor = (popover) =>
    [.../** @type {ParentNode} */ (popover.getRootNode()).querySelectorAll('[popovertarget]')].filter(
        (button) => /** @type {HTMLButtonElement} */ (button).popoverTargetElement === popover
    );

/* Every popover an element is in. As the browser counts it, a popover is also in
   whatever holds its button, wherever it is written. */
function popoversAround(element, found = new Set()) {
    for (let node = element; node; node = node.parentElement) {
        if (node.hasAttribute('popover') && !found.has(node)) {
            found.add(node);
            buttonsFor(node).forEach((button) => popoversAround(button, found));
        }
    }
    return found;
}

/* One with popover="manual" is meant to stay open */
const closesWhenLeft = (popover) => watched.has(popover) || (popover.matches('.dp-popover') && popover.popover === 'auto');

/* A .dp-popover's own button answers for itself, or its click would open it again */
const isOwnButton = (element, popover) => popover.matches('.dp-popover') && element.popoverTargetElement === popover;

function onFocusOut({ target, relatedTarget }) {
    if (!(target instanceof Element) || !(relatedTarget instanceof Element)) {
        return;
    }
    const entered = popoversAround(relatedTarget);
    for (const popover of popoversAround(target)) {
        // Focus that goes to something around a popover, such as <main tabindex="-1">, hasn't left it
        const stays = entered.has(popover) || relatedTarget.contains(popover) || isOwnButton(relatedTarget, popover);
        if (!stays && closesWhenLeft(popover) && popover.matches(':popover-open')) {
            /** @type {HTMLElement} */ (popover).hidePopover();
        }
    }
}

/**
 * Closes a popover when keyboard focus moves out of it.
 *
 * Focus has not left while it is in a popover opened from this one, wherever
 * that one is written, or on an element around this one.
 *
 * @param {HTMLElement} popover - An element with the popover attribute.
 * @returns {void}
 * @example closeWhenLeft(menu);
 * @see startPopovers
 */
export function closeWhenLeft(popover) {
    watched.add(popover);
    // On the popover too: a listener on the document can't see inside a shadow root
    popover.addEventListener('focusout', onFocusOut);
    startPopovers();
}

/**
 * Closes every .dp-popover when keyboard focus moves out of it, also those added
 * later, by the rule of closeWhenLeft(). One with popover="manual" stays open,
 * and so does one whose focus goes to its own button. dp.start() calls it.
 *
 * @returns {void}
 * @example startPopovers();
 * @see closeWhenLeft
 */
export function startPopovers() {
    document.addEventListener('focusout', onFocusOut); // the same function is added only once
}
