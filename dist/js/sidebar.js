/* Sidebar: the collapse button. The rest of the sidebar is CSS alone. */

/** @param {Event} event - A click anywhere on the page. */
function toggleSidebar(event) {
    const button = /** @type {Element} */ (event.target).closest?.('[data-dp-sidebar-toggle]');
    const sidebar = button?.closest('.dp-sidebar');
    if (!button || !sidebar || event.defaultPrevented) {
        return;
    }
    button.setAttribute('aria-expanded', String(!sidebar.toggleAttribute('data-dp-collapsed')));
}

/**
 * Makes every button with data-dp-sidebar-toggle collapse and expand the
 * .dp-sidebar around it. One listener covers buttons added later too.
 * @returns {void}
 */
export function startSidebar() {
    document.addEventListener('click', toggleSidebar);
}
