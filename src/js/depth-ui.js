/* Depth UI: everything in one import.

     import { start, load, skeletons, form } from './depth-ui/js/depth-ui.js';
     start();

   Nothing runs until you call it, so importing is safe on a server too. A page
   without scripts of its own can load auto.js instead. */
import { startSettings } from './settings.js';
import { startStatus } from './status.js';
import { startNav } from './nav.js';
import { startRendered } from './rendered.js';
import { watchPicture } from './effects/object.js';
import { panel } from './panel.js';

export * as skeletons from './skeletons.js';
export { load, setState, getJson, getPart } from './loading.js';
export { form } from './form.js';
export { panel } from './panel.js';
export { say } from './status.js';
export { get, set, reset, isDark, isStill } from './settings.js';

let started = false;

/** start({ panel: false }) leaves the accessibility panel out;
    start({ panel: { versions: true } }) passes settings to it. */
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
        panel(options.panel || {});
    }
    startRendered();
}
