/* A popover stays open when the Tab key walks out of it, on top of whatever has
   focus then. This closes it instead. */
/**
 * Closes a popover when keyboard focus moves out of it.
 * @param {HTMLElement} popover - An element with the popover attribute.
 * @returns {void}
 */
export function closeWhenLeft(popover) {
    popover.addEventListener('focusout', ({ relatedTarget }) => {
        if (relatedTarget instanceof Node && !popover.contains(relatedTarget) && popover.matches(':popover-open')) {
            popover.hidePopover();
        }
    });
}

/* A button that opens or closes this popover: its own click answers */
const worksFor = (button, popover) => button.getAttribute('popovertarget') === popover.id;

function onFocusOut({ target, relatedTarget }) {
    const popover = target instanceof Element ? /** @type {HTMLElement | null} */ (target.closest('.dp-popover[popover]')) : null;
    // One with popover="manual" is meant to stay open
    if (popover?.popover !== 'auto' || !(relatedTarget instanceof Element) || popover.contains(relatedTarget)) {
        return;
    }
    if (!worksFor(relatedTarget, popover) && popover.matches(':popover-open')) {
        popover.hidePopover();
    }
}

/**
 * Closes a .dp-popover when keyboard focus moves out of it, as the menu closes
 * on Tab, also for popovers added later. dp.start() calls it once.
 * @example startPopovers()
 * @returns {void}
 */
export function startPopovers() {
    document.addEventListener('focusout', onFocusOut);
}
