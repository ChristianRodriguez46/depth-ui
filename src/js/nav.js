/* Navigation: closes the phone menu after a choice, and marks the section in
   view when the links point at parts of the same page. The menu itself opens
   and closes without this file. */
import { findTarget } from './find-by-id.js';
import { closeWhenLeft } from './popover.js';

const IN_CONTENT = 'main, article, aside, dialog, .dp-card, .dp-hero'; // nav.css has the same list

const isPageNav = (nav) => !nav.parentElement?.closest(IN_CONTENT);

/**
 * The page's own bar: the first .dp-nav that isn't inside content such as a
 * card or an article. A bar in content is part of that content.
 * @returns {HTMLElement | null}
 */
export const pageBar = () => /** @type {HTMLElement | null} */ ([...document.querySelectorAll('.dp-nav')].find(isPageNav) ?? null);

/* Says how much of the window's end the page's own tab bar takes. nav.css
   decides when the bar is stuck there and the figure counts. A bar that is not
   stuck now has no true figure to give, so nav.css uses its own. */
function measureTabBar(nav, style) {
    const root = document.documentElement.style;
    const name = '--dp-nav-tabs-measured';
    if (!nav.offsetHeight) {
        root.setProperty(name, '0px'); // a hidden bar takes nothing
    } else if (style.position === 'sticky') {
        root.setProperty(name, `calc(${(parseFloat(style.bottom) || 0) + nav.offsetHeight}px + 1rem)`);
    } else {
        root.removeProperty(name);
    }
}

/** @type {WeakMap<Element, () => void>} Bar -> looks again for the sections its links point at */
const markers = new WeakMap();

/**
 * Marks the link of the section in view.
 * @param {HTMLElement} nav
 * @returns {() => void} Looks for the sections and links again: watches new ones and lets go of removed ones.
 */
function makeSectionMarker(nav) {
    /** @type {Map<Element, HTMLAnchorElement>} */
    const sections = new Map();
    const watcher = new IntersectionObserver(
        (entries) => {
            for (const entry of entries) {
                const link = sections.get(entry.target); // none for one just removed
                if (entry.isIntersecting) {
                    link?.setAttribute('aria-current', 'location'); // a place on this page
                } else {
                    link?.removeAttribute('aria-current');
                }
            }
        },
        { rootMargin: '-45% 0px -54% 0px' }
    ); // a thin line across the middle of the window

    return () => {
        /** @type {Map<Element, HTMLAnchorElement>} */
        const found = new Map();
        for (const link of /** @type {NodeListOf<HTMLAnchorElement>} */ (nav.querySelectorAll('.dp-nav-links a[href^="#"]'))) {
            const section = findTarget(link.hash);
            if (section) {
                found.set(section, link);
            }
        }
        for (const [section, link] of sections) {
            if (found.get(section) !== link) {
                watcher.unobserve(section);
                link.removeAttribute('aria-current');
                sections.delete(section);
            }
        }
        for (const [section, link] of found) {
            if (!sections.has(section)) {
                sections.set(section, link);
                watcher.observe(section); // it reports at once whether the section is in view
            }
        }
    };
}

/**
 * Brings every started bar up to date with the sections now on the page.
 * @returns {void}
 */
export function followSections() {
    document.querySelectorAll('.dp-nav').forEach((nav) => markers.get(nav)?.());
}

/**
 * Starts the navigation bar: closes the phone menu after a choice and marks the
 * link of the section in view. Runs once for each bar.
 * @param {HTMLElement | null} [nav] - The .dp-nav element. The page's own bar if left out.
 * @returns {void}
 */
export function startNav(nav = pageBar() ?? document.querySelector('.dp-nav')) {
    if (!nav || 'dpReady' in nav.dataset) {
        return;
    }
    nav.dataset.dpReady = '';

    const menu = /** @type {HTMLElement | null} */ (nav.querySelector('.dp-nav-menu'));
    menu?.addEventListener('click', (event) => {
        if (/** @type {Element} */ (event.target).closest('a') && menu.matches(':popover-open')) {
            menu.hidePopover();
        }
    });
    if (menu?.popover) {
        closeWhenLeft(menu);
    }

    // How much of the window the bar covers, so nothing you jump to hides under it.
    // Only the page's own bar counts, as a bar inside the content doesn't cover anything.
    new ResizeObserver(() => {
        const style = getComputedStyle(nav);
        if (nav.classList.contains('dp-nav--bottom') && isPageNav(nav)) {
            measureTabBar(nav, style);
        }
        if (nav !== pageBar()) {
            return;
        }
        // Where the stuck bar ends (the gap above it plus its height), and room under
        // it that grows with the text. Safari lines up a focused field by its text,
        // not its edge, so the field's own padding has to fit in that room too.
        const end = (parseFloat(style.top) || 0) + nav.offsetHeight;
        // A tab bar sits at the bottom, so it takes nothing from the top (nav.css makes its room)
        const coversTop = style.position === 'sticky' && !nav.classList.contains('dp-nav--bottom');
        document.documentElement.style.setProperty('--dp-nav-space', coversTop ? `calc(${end}px + 2rem)` : '1rem');
    }).observe(nav);

    const follow = makeSectionMarker(nav);
    markers.set(nav, follow);
    follow();
}
