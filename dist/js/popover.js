/* A popover stays open when the Tab key walks out of it, on top of whatever has
   focus then. This closes it instead. */
export function closeWhenLeft(popover) {
    popover.addEventListener('focusout', ({ relatedTarget }) => {
        if (relatedTarget && !popover.contains(relatedTarget) && popover.matches(':popover-open')) {
            popover.hidePopover();
        }
    });
}
