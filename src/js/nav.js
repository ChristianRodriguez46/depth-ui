/* Navigation: closes the phone menu after a choice, and marks the section in
   view when the links point at parts of the same page. The menu itself opens
   and closes without this file. */
import { closeWhenLeft } from './popover.js';

/**
 * Starts the navigation bar: closes the phone menu after a choice and marks the
 * link of the section in view. Runs once for each bar.
 * @param {HTMLElement | null} [nav] - The .dp-nav element. The first one on the page if left out.
 * @returns {void}
 */
export function startNav(nav = document.querySelector('.dp-nav')) {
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
    // Only the page's first bar counts, as a bar inside the content doesn't cover anything.
    new ResizeObserver(() => {
        if (nav !== document.querySelector('.dp-nav')) {
            return;
        }
        const sticky = getComputedStyle(nav).position === 'sticky';
        document.documentElement.style.setProperty('--dp-nav-space', `${sticky ? nav.offsetHeight + 32 : 16}px`);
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
