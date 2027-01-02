/* Swaps what a box shows without moving the visitor: what they were reading
   stays where it is, boxes scrolled inside it stay scrolled, and focus goes to
   the element of the same id. Used by fill() with keep. Internal. */

/** How many elements in sight are tried to find one that is also in the new content */
const MOST_MARKS = 50;

/** @param {Element} box @param {string} id @returns {HTMLElement | undefined} */
const findInBox = (box, id) => /** @type {HTMLElement[]} */ ([...box.querySelectorAll('[id]')]).find((element) => element.id === id);

/* The element in box that stands where old stood: the same id, else the only
   one of its kind with the same words */
function findTwin(box, old) {
    if (old.id) {
        return findInBox(box, old.id);
    }
    const alike = [...box.querySelectorAll(old.localName)].filter((element) => element.textContent === old.textContent);
    return alike.length === 1 ? alike[0] : undefined;
}

/* The box around element that scrolls it, else the page */
function findScroller(element) {
    for (let box = element.parentElement; box && box !== document.body && box !== document.documentElement; box = box.parentElement) {
        if (box.scrollHeight > box.clientHeight && /auto|scroll/.test(getComputedStyle(box).overflowY)) {
            return box;
        }
    }
    return document.scrollingElement;
}

/* Whether element says where the visitor is in content: one with no box has
   no place, and one that sticks stays where it is while the page moves */
function isMark(element, content) {
    if (!element.getClientRects().length) {
        return false;
    }
    for (let node = element; node && node !== content; node = node.parentElement) {
        if (/sticky|fixed/.test(getComputedStyle(node).position)) {
            return false;
        }
    }
    return true;
}

/* The first elements of content that start in sight below viewTop */
function findMarks(content, viewTop) {
    const marks = [];
    for (const old of content.querySelectorAll('*')) {
        if (old.getBoundingClientRect().top >= viewTop && isMark(old, content)) {
            marks.push({ old, from: 'top' });
            if (marks.length === MOST_MARKS) {
                break;
            }
        }
    }
    return marks;
}

/* Notes what of content is in sight in scroller. The function it gives back
   scrolls that to where it was, once the content has changed. Nothing is held
   while the start of the content is in sight, so what is new there shows. */
function markReading(scroller, content) {
    const isPage = scroller === document.scrollingElement;
    const findTop = (box) => (box === document.scrollingElement ? 0 : box.getBoundingClientRect().top + box.clientTop);
    const viewTop = findTop(scroller);
    const isPast = scroller === content ? content.scrollTop > 0 : content.getBoundingClientRect().top < viewTop;
    if (!isPast) {
        return () => {};
    }
    const measure = (element, from) => element.getBoundingClientRect()[from] - findTop(isPage ? document.scrollingElement : scroller);
    // all of it above the view: the visitor reads what comes after it
    const isBehind = scroller !== content && content.getBoundingClientRect().bottom <= viewTop;
    const marks = isBehind ? [{ old: content, from: 'bottom' }] : findMarks(content, viewTop);
    const places = marks.map(({ old, from }) => ({ old, from, at: measure(old, from) }));
    return (newScroller = scroller, newContent = content) => {
        scroller = newScroller;
        for (const { old, from, at } of places) {
            const twin = old === content ? newContent : findTwin(newContent, old);
            if (twin) {
                const moved = measure(twin, from) - at;
                if (moved) {
                    // rounded here, as some browsers keep whole pixels and would cut the rest off
                    scroller.scrollTo({ top: Math.round(scroller.scrollTop + moved), behavior: 'instant' });
                }
                return;
            }
        }
    };
}

/* Where an element sits in box, as the number of the child to take at each step */
function tracePath(box, element) {
    const path = [];
    for (let node = element; node !== box; node = node.parentElement) {
        path.unshift([...node.parentElement.children].indexOf(node));
    }
    return path;
}

/* Notes the boxes scrolled inside box, box itself too */
function markScrolled(box) {
    return [box, ...box.querySelectorAll('*')]
        .filter((element) => element.scrollTop > 0 || element.scrollLeft)
        .map((element) => {
            const { id, localName, scrollTop, scrollLeft } = element;
            const path = tracePath(box, element);
            const restoreReading = markReading(element, element);
            return () => {
                // box itself has no steps, so it is its own twin
                const twin = (id && element !== box && findInBox(box, id)) || path.reduce((node, at) => node?.children[at], box);
                if (twin?.localName === localName) {
                    twin.scrollTo({ top: scrollTop, left: scrollLeft, behavior: 'instant' });
                    restoreReading(twin, twin);
                }
            };
        });
}

/**
 * Waits until nothing scrolls box any more, 1 second at most: a swap would stop
 * a smooth scroll part way. Timers, as frames stop in a hidden tab.
 * @param {HTMLElement} box
 * @returns {Promise<void>}
 */
export async function waitForStill(box) {
    const scroller = findScroller(box);
    const readPlace = () => `${scroller?.scrollTop} ${box.scrollTop}`;
    const until = Date.now() + 1000;
    let place;
    do {
        place = readPlace();
        await new Promise((resolve) => setTimeout(resolve, 50));
    } while (readPlace() !== place && Date.now() < until);
}

/**
 * Runs swap, which changes what box shows, and holds the visitor's place.
 * @param {HTMLElement} region - box, and what shows instead of it, such as an empty message.
 * @param {HTMLElement} box
 * @param {() => void} swap
 * @returns {boolean} Whether focus was in region. If its element went, it is then
 *   on the one of the same id if there is one, else the caller has to give it a place.
 */
export function swapKeepingPlace(region, box, swap) {
    const focused = /** @type {HTMLElement} */ (document.activeElement);
    const hadFocus = region.contains(focused);
    const restores = markScrolled(box);
    const restoreReading = markReading(findScroller(box), box);
    swap();
    restores.forEach((restore) => restore());
    restoreReading();
    if (hadFocus && !(box.contains(focused) && document.activeElement === focused)) {
        // one that was only moved is its own twin
        const twin = box.contains(focused) ? focused : focused.id && findInBox(box, focused.id);
        if (twin) {
            twin.focus({ preventScroll: true });
        }
    }
    return hadFocus;
}
