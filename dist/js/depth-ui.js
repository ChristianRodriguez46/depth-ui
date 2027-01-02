/* Depth UI: everything in one import.

     import * as dp from './depth-ui/js/depth-ui.js';
     dp.start();

   Named imports work too: import { start, fill } from '...'.

   Nothing runs until you call it, so importing is safe on a server too. A page
   without scripts of its own can load auto.js instead. */
import { startSettings } from './settings.js';
import { startStatus } from './status.js';
import { startNav, followSections } from './nav.js';
import { startTabs } from './tabs.js';
import { startMenu, markMenuButton } from './menu.js';
import { startTooltip } from './tooltip.js';
import { startPopovers } from './popover.js';
import { startRendered, refreshRendered } from './rendered.js';
import { watchPicture } from './effects/object.js';
import { startForm } from './form.js';
import { startFields } from './field.js';
import { startTables } from './table.js';
import { addSettingsPanel } from './panel.js';
import { startDialogs, revealDismiss } from './dialog.js';
import { startPresses } from './last-press.js';
import { startSidebar, restoreSidebar } from './sidebar.js';
import { startTabFocus } from './tab-focus.js';
import { describeValue } from './describe-value.js';
import { rememberSetUp } from './content-setup.js';

export * as skeletons from './skeletons.js';
export { fill, showState, fetchJson, fetchHtml, html } from './loading.js';
export { enhanceForm } from './form.js';
export { addSettingsPanel } from './panel.js';
export { announce } from './status.js';
export { settled, hide } from './motion.js';
export { toast, setToastTime } from './toast.js';
export { setWords } from './words.js';
export * as settings from './settings-api.js';
export { isDark, prefersReducedMotion } from './settings.js';
export { version } from './version.js';

/** @typedef {import('./toast.js').CloseReason} CloseReason Why something went away: the word onClose and dp:close give. */
/** @typedef {import('./loading.js').RegionState} RegionState What a loading region shows. */
/** @typedef {import('./sidebar.js').SidebarState} SidebarState Whether a sidebar is collapsed or open. */
/** @typedef {import('./words.js').Words} Words What setWords() takes: every word the library says. */
/** @typedef {import('./words.js').PanelWords} PanelWords The accessibility panel's words. */
/** @typedef {import('./settings.js').Choices} Choices The settings dp.settings.set() takes, each with its values. */
/** @typedef {keyof Choices} Setting The name of one setting, such as 'theme' or 'look'. */
/** @typedef {import('./events.js').DpEventName} DpEventName The names of the events Depth UI sends, such as 'dp:settings' or 'dp:state'. */

let started = false;

/* Sets up everything in part that needs a script. Each step marks what it
   did, so running it again skips what is already set up. */
function setUp(part) {
    const all = (selector) => [...(part instanceof Element && part.matches(selector) ? [part] : []), ...part.querySelectorAll(selector)];
    all('.dp-nav').forEach((nav) => startNav(nav));
    followSections(); // a section may arrive far from the bar that links to it
    // A tab added to a set that was already there is picked up with its set
    const around = part instanceof Element ? part.parentElement?.closest('.dp-tabs') : null;
    [...(around ? [around] : []), ...all('.dp-tabs')].forEach(startTabs);
    all('form[data-dp-form]').forEach(startForm);
    all('.dp-object').forEach(watchPicture);
    all('.dp-sidebar[data-dp-remember]').forEach(restoreSidebar);
    all('[data-dp-dismiss]').forEach(revealDismiss);
    all('[popovertarget]').forEach(markMenuButton);
    startFields(part);
    startTables(part);
    refreshRendered(part);
}

/**
 * Starts everything on the page once: saved settings, the status line for
 * screen readers, the navigation, tabs, tooltips,
 * popovers, forms with data-dp-form, 3D objects, the
 * accessibility panel and Rendered. Calling it again does nothing; use
 * refresh() for content that comes later.
 * @example dp.start()
 * @example dp.start({ panel: false })            // no accessibility panel
 * @example dp.start({ panel: { versions: true } }) // the panel also offers Basic and Rendered
 * @example dp.start({ panel: { controls: ['look', 'text', 'motion'] } }) // the panel holds only these
 * @param {object} [options] - All optional.
 * @param {false | import('./panel.js').PanelOptions} [options.panel] - Settings for the accessibility and colors panel, or false to leave it out. The panel is on if left out. Without the panel, visitors lose the built-in way to stop the moving effects, so a site that turns it off should offer its own motion switch (dp.settings.set({ motion: 'off' })) or keep motion off.
 * @returns {void}
 */
export function start(options = {}) {
    if (started || typeof document === 'undefined') {
        return; // on a server there is no page yet; the browser starts it later
    }
    started = true;
    startSettings();
    startStatus();
    startPresses();
    startDialogs();
    startSidebar();
    startMenu();
    startTooltip();
    startPopovers();
    startTabFocus();
    setUp(document);
    rememberSetUp(setUp);
    if (options.panel !== false) {
        addSettingsPanel(options.panel || {});
    }
    startRendered();
}

/**
 * Sets up Depth UI in content added after start(), except what dp.fill() puts
 * in, which is set up by itself: navigation, tabs, menu buttons,
 * forms with data-dp-form, fields, tables, remembered sidebars, data-dp-dismiss buttons, 3D objects
 * and the Rendered effects. Safe to call as often as you like: what is set up
 * already is left as it is. Call it once the content is on the page; effects
 * skip content that is not. It also stops the effects of parts you took off
 * the page.
 * @example list.append(newCards); dp.refresh(list);
 * @param {Document | Element | DocumentFragment} [part] - Where the new content is. The whole page if left out.
 * @returns {void}
 * @throws {TypeError} When part is not an element, a fragment or the document.
 */
export function refresh(part = document) {
    if (!(part instanceof Node) || typeof (/** @type {any} */ (part).querySelectorAll) !== 'function') {
        throw new TypeError(`[depth-ui] refresh() needs an element or the document, and got ${describeValue(part, { listAs: 'object' })}.`);
    }
    setUp(part);
}
