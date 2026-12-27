/* Firefox leaves the page where it is while one line of the focused control
   shows, so a bar or the edge of a scrolling box can go on hiding the rest.
   Other browsers bring all of it into view, inside the page's scroll padding
   (base.css). After the Tab key this does the same in Firefox. A mouse click
   never scrolls. */

/* Whether a sticky part has reached the place where it sticks to the window */
function isStuck(part, { position, top, bottom }) {
    const box = part.getBoundingClientRect();
    const isAt = (gap, style) => Math.abs(gap - parseFloat(style)) <= 1;
    return position === 'sticky' && (isAt(box.top, top) || isAt(document.documentElement.clientHeight - box.bottom, bottom));
}

/**
 * Scrolls an element into view when only a part of it shows. What stays put on
 * the window, such as a sticky sidebar, isn't covered by the bars: there only
 * its own scrolling box may move, never the page.
 * @param {Element} element
 */
function showAllOf(element) {
    const box = element.getBoundingClientRect();
    const isCutBy = ({ top, right, bottom, left }) => box.top < top - 1 || box.right > right + 1 || box.bottom > bottom + 1 || box.left < left - 1;
    let isCut = false;
    let staysPut = false;
    for (let part = element; part && part !== document.body; part = part.parentElement) {
        const style = getComputedStyle(part);
        if (part !== element && style.overflowY !== 'visible') {
            isCut ||= isCutBy(part.getBoundingClientRect());
            staysPut = false; // what is sticky in here sticks to this box
        }
        staysPut ||= style.position === 'fixed' || isStuck(part, style);
        if (style.position === 'fixed') {
            break;
        }
    }
    if (!staysPut) {
        const root = document.documentElement;
        const { scrollPaddingTop, scrollPaddingBottom } = getComputedStyle(root);
        const top = parseFloat(scrollPaddingTop) || 0;
        const bottom = root.clientHeight - (parseFloat(scrollPaddingBottom) || 0);
        isCut ||= isCutBy({ top, right: root.clientWidth, bottom, left: 0 });
    }
    if (isCut) {
        const { scrollX, scrollY } = window;
        element.scrollIntoView({ block: 'nearest', inline: 'nearest' });
        if (staysPut) {
            scrollTo({ left: scrollX, top: scrollY, behavior: 'instant' });
        }
    }
}

/**
 * Starts showing all of what the Tab key reaches, in Firefox only: a second
 * scroll in the others would cut their own short.
 * @returns {void}
 */
export function startTabFocus() {
    if (!globalThis.CSS?.supports('-moz-appearance', 'none')) {
        return;
    }
    document.addEventListener('keydown', ({ key }) => {
        if (key !== 'Tab') {
            return;
        }
        const before = document.activeElement;
        // the browser moves focus after this event
        requestAnimationFrame(() => {
            const focused = document.activeElement;
            if (focused && focused !== before && focused !== document.body) {
                showAllOf(focused);
            }
        });
    });
}
