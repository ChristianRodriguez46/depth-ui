/* Navigation: closes the phone menu after a choice, and marks the section in
   view when the links point at parts of the same page. The menu itself opens
   and closes without this file. */
import { closeWhenLeft } from './popover.js';

const IN_CONTENT = 'main, article, aside, dialog, .dp-card, .dp-hero'; // nav.css has the same list

/**
 * The page's own bar: the first .dp-nav that isn't inside content such as a
 * card or an article. A bar in content is part of that content.
 * @returns {HTMLElement | null}
 */
export const pageBar = () =>
    /** @type {HTMLElement | null} */ ([...document.querySelectorAll('.dp-nav')].find((nav) => !nav.parentElement?.closest(IN_CONTENT)) ?? null);

/* What the page's tab bar takes from the end of the window. Its tabs wrap into
   rows with large text, so nav.css's guess is only for pages without script. The
   1rem is the gap kept above it. */
function keepTabBarSpace(nav, style) {
    const end = (parseFloat(style.bottom) || 0) + nav.offsetHeight;
    const space = style.position === 'sticky' && nav.offsetHeight ? `calc(${end}px + 1rem)` : '0px';
    document.documentElement.style.setProperty('--dp-nav-tabs-space', space);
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
        if (nav.classList.contains('dp-nav--bottom') && !nav.parentElement?.closest(IN_CONTENT)) {
            keepTabBarSpace(nav, style);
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

    /** @type {Map<Element, HTMLAnchorElement>} */
    const sections = new Map();
    for (const link of /** @type {NodeListOf<HTMLAnchorElement>} */ (nav.querySelectorAll('.dp-nav-links a[href^="#"]'))) {
        const section = document.getElementById(link.hash.slice(1));
        if (section) {
            sections.set(section, link);
        }
    }
    const watcher = new IntersectionObserver(
        (entries) => {
            for (const entry of entries) {
                const link = sections.get(entry.target);
                if (entry.isIntersecting) {
                    link.setAttribute('aria-current', 'location'); // a place on this page
                } else {
                    link.removeAttribute('aria-current');
                }
            }
        },
        { rootMargin: '-45% 0px -54% 0px' }
    ); // a thin line across the middle of the window
    sections.forEach((_link, section) => watcher.observe(section));
}
