export type PanelOptions = {
    /**
     * - The panel's heading and the button's name. 'Accessibility and colors' if left out.
     */
    title?: string;
    /**
     * - Themes to offer, as value and name, such as { fig: 'Fig' }. Values are lowercase letters, numbers and dashes; others are left out. One or none hides the choice.
     */
    themes?: Record<string, string>;
    /**
     * - Also offer Basic and Rendered.
     */
    versions?: boolean;
    /**
     * - Add the round button, and a line in the phone menu. Without it, open the panel with popovertarget="dp-panel".
     */
    button?: boolean;
};
/**
 * @typedef {object} PanelOptions
 * @property {string} [title] - The panel's heading and the button's name. 'Accessibility and colors' if left out.
 * @property {Record<string, string>} [themes] - Themes to offer, as value and name, such as { fig: 'Fig' }. Values are lowercase letters, numbers and dashes; others are left out. One or none hides the choice.
 * @property {boolean} [versions] - Also offer Basic and Rendered.
 * @property {boolean} [button] - Add the round button, and a line in the phone menu. Without it, open the panel with popovertarget="dp-panel".
 */
/**
 * Adds the accessibility panel: colors, light or dark, text size, motion, how
 * messages close, contrast, underlined links and text spacing. Choices are saved.
 * @example dp.addSettingsPanel({ themes: { fig: 'Fig', orchard: 'Orchard' } })
 * @param {PanelOptions} [options] - What the panel offers. Everything has a default.
 * @returns {HTMLElement | null} The panel, or null when it is already there or the browser has no popovers.
 */
export declare function addSettingsPanel({ title, themes, versions, button }?: PanelOptions): HTMLElement | null;
