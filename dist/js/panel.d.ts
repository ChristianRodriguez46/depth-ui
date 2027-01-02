export type PanelOptions = {
    /**
     * - The controls the panel holds, by their names in dp.settings. Left out, it holds all of them, and Version only with versions. The order is always the panel's own. A visitor's saved choice that differs from the page's HTML brings its control too, so they can change it back; the theme choice only when themes offers the page's own theme. A list with no known name makes no panel and no button.
     */
    controls?: ReadonlyArray<keyof import('./settings.js').Choices>;
    /**
     * - The panel's heading and the button's name. If left out, the word panel.title of setWords(), which is 'Accessibility and colors' in English.
     */
    title?: string;
    /**
     * - Themes to offer, as value and name, such as { fig: 'Fig' }. Values are lowercase letters, numbers and dashes; others are left out. One or none hides the choice.
     */
    themes?: Record<string, string>;
    /**
     * - Also offer Basic and Rendered. With controls, the list decides instead: name 'version' there.
     */
    versions?: boolean;
    /**
     * - Add the round button, and a line in the phone menu. Without it, open the panel with popovertarget="dp-panel".
     */
    button?: boolean;
};
/**
 * @typedef {object} PanelOptions
 * @property {ReadonlyArray<keyof import('./settings.js').Choices>} [controls] - The controls the panel holds, by their names in dp.settings. Left out, it holds all of them, and Version only with versions. The order is always the panel's own. A visitor's saved choice that differs from the page's HTML brings its control too, so they can change it back; the theme choice only when themes offers the page's own theme. A list with no known name makes no panel and no button.
 * @property {string} [title] - The panel's heading and the button's name. If left out, the word panel.title of setWords(), which is 'Accessibility and colors' in English.
 * @property {Record<string, string>} [themes] - Themes to offer, as value and name, such as { fig: 'Fig' }. Values are lowercase letters, numbers and dashes; others are left out. One or none hides the choice.
 * @property {boolean} [versions] - Also offer Basic and Rendered. With controls, the list decides instead: name 'version' there.
 * @property {boolean} [button] - Add the round button, and a line in the phone menu. Without it, open the panel with popovertarget="dp-panel".
 */
/**
 * Adds the accessibility panel: colors, light or dark, text size, motion, how
 * messages close, contrast, underlined links and text spacing. Choices are saved.
 * Use controls to leave some of them out. Saved choices keep working either way.
 * @example dp.addSettingsPanel({ themes: { fig: 'Fig', orchard: 'Orchard' } })
 * @example dp.addSettingsPanel({ controls: ['look', 'text', 'motion'] }) // only these three
 * @param {PanelOptions} [options] - What the panel offers. Everything has a default.
 * @returns {HTMLElement | null} The panel, or null when it is already there, the browser has no popovers, or there is no control to put in it.
 */
export declare function addSettingsPanel({ title, themes, versions, button, controls }?: PanelOptions): HTMLElement | null;
