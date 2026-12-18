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
