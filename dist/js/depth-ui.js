/* Depth UI: everything in one import.

     import { start, fill, skeletons, enhanceForm } from './depth-ui/js/depth-ui.js';
     start();

   Nothing runs until you call it, so importing is safe on a server too. A page
   without scripts of its own can load auto.js instead. */
import { startSettings } from './settings.js';
import { startStatus } from './status.js';
import { startNav } from './nav.js';
import { startRendered } from './rendered.js';
import { watchPicture } from './effects/object.js';
import { addSettingsPanel } from './panel.js';

export * as skeletons from './skeletons.js';
export { fill, showState, fetchJson, getPart as fetchHtml } from './loading.js';
export { enhanceForm } from './form.js';
export { addSettingsPanel } from './panel.js';
export { announce } from './status.js';
export * as settings from './settings-api.js';
export { isDark, prefersReducedMotion } from './settings.js';

let started = false;

/**
 * Starts everything on the page once: saved settings, the status line for
 * screen readers, the navigation, 3D objects, the accessibility panel and Rendered.
 * @example start({ panel: false })            // no accessibility panel
 * @example start({ panel: { versions: true } }) // the panel also offers Basic and Rendered
 * @param {object} [options]
 * @param {false | import('./panel.js').PanelOptions} [options.panel] - Settings for the panel, or false to leave it out.
 * @returns {void}
 */
export function start(options = {}) {
    if (started) {
        return;
    }
    started = true;
    startSettings();
    startStatus();
    startNav();
    document.querySelectorAll('.dp-object').forEach(watchPicture);
    if (options.panel !== false) {
        addSettingsPanel(options.panel || {});
    }
    startRendered();
}
