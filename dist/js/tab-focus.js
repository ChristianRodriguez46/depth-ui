/* Firefox leaves the page where it is while one line of the focused control
   shows, so a bar can go on covering the rest of it. Other browsers bring all
   of it into view, between the page's scroll padding (base.css). After the Tab
   key this does the same in Firefox. A mouse click never scrolls. */

/* What stays put on the screen lies in that padding itself, so scrolling
   wouldn't help and the page would jump. A sticky box that scrolls, such as a
   sidebar, does bring its own links into view. */
function staysPut(element) {
    const { position, overflowY } = getComputedStyle(element);
    return position === 'fixed' || (position === 'sticky' && overflowY === 'visible');
}

function showFocused(before) {
    const focused = document.activeElement;
    if (!focused || focused === before) {
        return;
    }
    for (let part = focused; part; part = part.parentElement) {
        if (staysPut(part)) {
            return;
        }
    }
    focused.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

/**
 * Starts bringing what the Tab key reaches wholly into view, in Firefox only.
 * @returns {void}
 */
export function startTabFocus() {
    if (!globalThis.CSS?.supports('-moz-appearance', 'none')) {
        return;
    }
    document.addEventListener('keydown', ({ key }) => {
        if (key === 'Tab') {
            const before = document.activeElement;
            requestAnimationFrame(() => showFocused(before)); // the browser moves focus after this event
        }
    });
}
