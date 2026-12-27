/* Accessibility panel: a round button, bottom right, that opens the choices.
   On phones the button is a line in the menu instead.

     addSettingsPanel({ themes: { fig: 'Fig', orchard: 'Orchard' }, versions: false });

   Any other button can open it too: <button popovertarget="dp-panel">. */
import { get, set, reset, isTheme } from './settings.js';
import { closeWhenLeft } from './popover.js';
import { pageBar } from './nav.js';
import { THEMES } from './themes.js';

const ICON = `<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="12" cy="4.6" r="1.9" fill="currentColor" stroke="none"/><path d="M4.8 8.6 10 9.8v4.1l-2.1 6.3M19.2 8.6 14 9.8v4.1l2.1 6.3M10 9.8h4M10 13.9h4"/></svg>`;

// Every theme in the CSS, named for people: 'night-sky' becomes 'Night sky'
const THEME_NAMES = Object.fromEntries(THEMES.map((name) => [name, (name[0].toUpperCase() + name.slice(1)).replaceAll('-', ' ')]));
const SWITCHES = [
    ['contrast', 'more', 'Stronger contrast'],
    ['links', 'underline', 'Underline links'],
    ['spacing', 'wide', 'Wider text spacing']
];

// Theme names can come from the page, so they go in as text, never as HTML
const asText = (text) => String(text).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

const group = ([name, label, options]) =>
    `<fieldset><legend>${label}</legend><div class="dp-choices">${options
        .map(([value, text]) => `<label class="dp-choice"><input type="radio" name="dp-${name}" value="${value}"><span>${asText(text)}</span></label>`)
        .join('')}</div></fieldset>`;
const toggle = ([name, value, label]) =>
    `<label class="dp-switch"><span>${label}</span><input type="checkbox" role="switch" name="dp-${name}" value="${value}"></label>`;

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
export function addSettingsPanel({ title = 'Accessibility and colors', themes = THEME_NAMES, versions = false, button = true } = {}) {
    if (document.getElementById('dp-panel') || !('popover' in HTMLElement.prototype)) {
        return null;
    }
    // A theme set() would refuse can't be chosen, so it isn't shown
    const given = themes && typeof themes === 'object' ? themes : {};
    const offered = Object.entries(given).filter(([value]) => isTheme(value));
    const refused = Object.keys(given).filter((value) => !isTheme(value));
    if (refused.length) {
        console.warn(`Depth UI: these themes are left out of the panel; use lowercase letters, numbers and dashes: ${refused.join(', ')}`);
    }
    const groups = [
        offered.length > 1 && ['theme', 'Colors', offered],
        versions && [
            'version',
            'Version',
            [
                ['basic', 'Basic'],
                ['rendered', 'Rendered']
            ]
        ],
        [
            'look',
            'Light or dark',
            [
                ['', 'Match my device'],
                ['light', 'Light'],
                ['dark', 'Dark']
            ]
        ],
        [
            'text',
            'Text size',
            [
                ['', 'Normal'],
                ['115', '115%'],
                ['130', '130%'],
                ['150', '150%']
            ]
        ],
        [
            'motion',
            'Motion',
            [
                ['', 'Match my device'],
                ['off', 'Stop motion']
            ]
        ],
        // Neither is chosen until the page or the visitor says, as some messages are timed one by one
        [
            'toasts',
            'Messages',
            [
                ['stay', 'Stay until closed'],
                ['timed', 'Close by themselves']
            ]
        ]
    ].filter(Boolean);

    const box = document.createElement('section');
    box.className = 'dp-panel';
    box.id = 'dp-panel';
    box.popover = 'auto';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-labelledby', 'dp-panel-title');
    box.innerHTML = `
        <div class="dp-panel-head">
            <h2 class="dp-panel-title" id="dp-panel-title" tabindex="-1" autofocus></h2>
            <button type="button" class="dp-button dp-button--plain dp-button--small" popovertarget="dp-panel" popovertargetaction="hide">Close</button>
        </div>
        ${groups.map(group).join('')}
        <div>${SWITCHES.map(toggle).join('')}</div>
        <button type="button" class="dp-button dp-button--plain dp-button--small" data-dp-reset>Reset everything</button>`;
    box.querySelector('h2').textContent = title;

    const usual = { theme: 'fig', version: 'basic' }; // when <html> doesn't say
    const sync = () => {
        for (const input of box.querySelectorAll('input')) {
            const name = input.name.slice(3);
            input.checked = (get(name) || usual[name] || '') === input.value;
        }
    };
    box.addEventListener('change', (event) => {
        const target = /** @type {HTMLInputElement} */ (event.target);
        // The inputs carry only values the panel offers; set() checks them again anyway
        set(/** @type {import('./settings.js').Choices} */ ({ [target.name.slice(3)]: target.type === 'checkbox' && !target.checked ? '' : target.value }));
    });
    box.querySelector('[data-dp-reset]').addEventListener('click', reset);
    document.addEventListener('dp:settings', sync);
    document.body.append(box);
    closeWhenLeft(box);
    sync();

    if (button) {
        const opener = document.createElement('button');
        opener.type = 'button';
        opener.className = 'dp-panel-button';
        opener.innerHTML = ICON;
        opener.title = title;
        opener.setAttribute('aria-label', title);
        opener.setAttribute('popovertarget', 'dp-panel');
        // Early in the Tab order, right after the skip link, so nobody walks the whole page to reach it
        const skip = document.querySelector('.dp-skip');
        if (skip) {
            skip.after(opener);
        } else {
            document.body.prepend(opener);
        }

        // The page's own bar gets the line, not a bar inside some content
        const menu = /** @type {HTMLElement | null} */ (pageBar()?.querySelector('.dp-nav-menu[popover]'));
        if (menu) {
            opener.dataset.dpInMenu = '';
            const line = document.createElement('button');
            line.type = 'button';
            line.className = 'dp-panel-line';
            line.innerHTML = `${ICON}<span></span>`;
            line.lastElementChild.textContent = title;
            line.addEventListener('click', () => {
                menu.hidePopover(); // focus goes back to the menu button, and returns there later
                box.showPopover();
            });
            menu.append(line);
        }
    }
    return box;
}
