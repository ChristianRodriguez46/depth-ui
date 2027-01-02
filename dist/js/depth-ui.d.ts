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
export type CloseReason = import('./toast.js').CloseReason;
export type RegionState = import('./loading.js').RegionState;
export type SidebarState = import('./sidebar.js').SidebarState;
export type Words = import('./words.js').Words;
export type PanelWords = import('./words.js').PanelWords;
export type Choices = import('./settings.js').Choices;
export type Setting = keyof Choices;
export type DpEventName = import('./events.js').DpEventName;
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
export declare function start(options?: {
    panel?: false | import('./panel.js').PanelOptions;
}): void;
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
export declare function refresh(part?: Document | Element | DocumentFragment): void;
