export type SidebarState = 'collapsed' | 'open';
/**
 * Puts a sidebar with data-dp-remember back as the visitor left it, with no
 * motion and no dp:state, and makes its button's aria-expanded match. It reads
 * the saved choice once for each sidebar.
 * @param {Element} sidebar - A .dp-sidebar with data-dp-remember.
 * @returns {void}
 * @example restoreSidebar(document.querySelector('.dp-sidebar[data-dp-remember]'));
 */
export declare function restoreSidebar(sidebar: Element): void;
/**
 * Makes every button with data-dp-sidebar-toggle collapse and expand the
 * .dp-sidebar around it. One listener covers buttons added later too. The
 * sidebar sends dp:state, and its choice is kept when it has data-dp-remember.
 * A page the Back button brings back takes the choice made since.
 * @returns {() => void} Stops both.
 * @example const stop = startSidebar();
 */
export declare function startSidebar(): () => void;
