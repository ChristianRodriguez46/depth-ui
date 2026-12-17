/* Navigation: closes the phone menu after a choice, and marks the section in
   view when the links point at parts of the same page. The menu itself opens
   and closes without this file. */
import { closeWhenLeft } from './popover.js';

export function startNav(nav = document.querySelector('.dp-nav')) {
    if (!nav || 'dpReady' in nav.dataset) {
        return;
    }
    nav.dataset.dpReady = '';

    const menu = nav.querySelector('.dp-nav__menu');
    menu?.addEventListener('click', (event) => {
        if (event.target.closest('a') && menu.matches(':popover-open')) {
            menu.hidePopover();
        }
    });
    if (menu?.popover) {
        closeWhenLeft(menu);
    }

    // How much of the window the bar covers, so nothing you jump to hides under it
    new ResizeObserver(() => {
        const sticky = getComputedStyle(nav).position === 'sticky';
        document.documentElement.style.setProperty('--dp-nav-space', `${sticky ? nav.offsetHeight + 32 : 16}px`);
    }).observe(nav);

    const sections = new Map();
    for (const link of nav.querySelectorAll('.dp-nav__links a[href^="#"]')) {
        const section = document.getElementById(link.hash.slice(1));
        if (section) {
            sections.set(section, link);
        }
    }
    const watcher = new IntersectionObserver((entries) => {
        for (const entry of entries) {
            const link = sections.get(entry.target);
            if (entry.isIntersecting) {
                link.setAttribute('aria-current', 'true');
            } else {
                link.removeAttribute('aria-current');
            }
        }
    }, { rootMargin: '-45% 0px -54% 0px' });   // a thin line across the middle of the window
    sections.forEach((link, section) => watcher.observe(section));
}
