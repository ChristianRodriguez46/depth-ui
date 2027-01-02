/* Accessibility panel: a round button, bottom right, that opens the choices.
   On phones the button is a line in the menu instead.

     addSettingsPanel({ themes: { fig: 'Fig', orchard: 'Orchard' }, versions: false });

   Any other button can open it too: <button popovertarget="dp-panel">. */
import { get, set, reset, isTheme, findChangedSettings, findPageValue, NAMES, USUAL } from './settings.js';
import { closeWhenLeft } from './popover.js';
import { pageBar } from './nav.js';
import { THEMES } from './themes.js';
import { sayWord } from './words.js';

const ICON = `<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="12" cy="4.6" r="1.9" fill="currentColor" stroke="none"/><path d="M4.8 8.6 10 9.8v4.1l-2.1 6.3M19.2 8.6 14 9.8v4.1l2.1 6.3M10 9.8h4M10 13.9h4"/></svg>`;

// Every theme in the CSS, named for people: 'night-sky' becomes 'Night sky'
const THEME_NAMES = Object.fromEntries(THEMES.map((name) => [name, (name[0].toUpperCase() + name.slice(1)).replaceAll('-', ' ')]));
const SWITCHES = [
    ['contrast', 'more'],
    ['links', 'underline'],
    ['spacing', 'wide']
];

// Theme names can come from the page, and the words from the site, so they go in as text, never as HTML
const asText = (text) => String(text).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

const group = ([name, label, options]) =>
    `<fieldset><legend>${asText(label)}</legend><div class="dp-choices">${options
        .map(([value, text]) => `<label class="dp-choice"><input type="radio" name="dp-${name}" value="${value}"><span>${asText(text)}</span></label>`)
        .join('')}</div></fieldset>`;
const toggle = ([name, value]) =>
    `<label class="dp-switch"><span>${asText(sayWord(`panel.${name}`))}</span><input type="checkbox" role="switch" name="dp-${name}" value="${value}"></label>`;

/* Says whether a control belongs in the panel. With a controls list, that is what it
   names, plus the way back to every saved choice that differs from the page. A
   list with no known name asks for no panel, so nothing belongs. */
function chooseControls(controls, versions, offeredThemes) {
    if (!Array.isArray(controls)) {
        if (controls !== undefined) {
            console.warn(`[depth-ui] panel controls takes a list of names, such as ['look', 'text']; the names are ${NAMES.join(', ')}`);
        }
        return (name) => name !== 'version' || versions;
    }
    const unknown = controls.filter((name) => !NAMES.includes(name));
    if (unknown.length) {
        console.warn(`[depth-ui] panel controls does not know ${unknown.map(String).join(', ')}; the names are ${NAMES.join(', ')}`);
    }
    // Colors is a way back only when it offers the page's own theme
    const leadsBack = (name) => name !== 'theme' || offeredThemes.some(([value]) => value === findPageValue('theme'));
    const wanted = new Set(controls.some((name) => NAMES.includes(name)) ? [...controls, ...findChangedSettings().filter(leadsBack)] : []);
    return (name) => wanted.has(name);
}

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
export function addSettingsPanel({ title, themes = THEME_NAMES, versions = false, button = true, controls } = {}) {
    if (document.getElementById('dp-panel') || !('popover' in HTMLElement.prototype)) {
        return null;
    }
    // A theme set() would refuse can't be chosen, so it isn't shown
    const given = themes && typeof themes === 'object' ? themes : {};
    const offered = Object.entries(given).filter(([value]) => isTheme(value));
    const refused = Object.keys(given).filter((value) => !isTheme(value));
    if (refused.length) {
        console.warn(`[depth-ui] these themes are left out of the panel; use lowercase letters, numbers and dashes: ${refused.join(', ')}`);
    }
    const belongs = chooseControls(controls, versions, offered);
    const isShown = (entry) => belongs(entry[0]);
    const word = (name, ...facts) => sayWord(`panel.${name}`, ...facts);
    // each is asked only for a group the panel holds
    /** @type {(false | [string, () => string[][]])[]} */
    const choices = [
        offered.length > 1 && ['theme', () => offered],
        [
            'version',
            () => [
                ['basic', word('basic')],
                ['rendered', word('rendered')]
            ]
        ],
        [
            'look',
            () => [
                ['', word('device', 'look')],
                ['light', word('light')],
                ['dark', word('dark')]
            ]
        ],
        [
            'text',
            () => [
                ['', word('normal')],
                ['115', '115%'],
                ['130', '130%'],
                ['150', '150%']
            ]
        ],
        [
            'motion',
            () => [
                ['', word('device', 'motion')],
                ['off', word('stop')]
            ]
        ],
        // Neither is chosen until the page or the visitor says, as some messages are timed one by one
        [
            'toasts',
            () => [
                ['stay', word('stay')],
                ['timed', word('timed')]
            ]
        ]
    ];
    const held = /** @type {[string, () => string[][]][]} */ (choices.filter((entry) => entry && isShown(entry)));
    const groups = held.map(([name, listOptions]) => [name, word(name), listOptions()]);
    const switches = SWITCHES.filter(isShown);
    if (!groups.length && !switches.length) {
        return null;
    }

    const box = document.createElement('section');
    box.className = 'dp-panel';
    box.id = 'dp-panel';
    box.popover = 'auto';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-labelledby', 'dp-panel-title');
    box.innerHTML = `
        <div class="dp-panel-head">
            <h2 class="dp-panel-title" id="dp-panel-title" tabindex="-1" autofocus></h2>
            <button type="button" class="dp-button dp-button--plain dp-button--small" popovertarget="dp-panel" popovertargetaction="hide">${asText(sayWord('close'))}</button>
        </div>
        ${groups.map(group).join('')}
        ${switches.length ? `<div>${switches.map(toggle).join('')}</div>` : ''}
        <button type="button" class="dp-button dp-button--plain dp-button--small" data-dp-reset>${asText(word('reset'))}</button>`;
    const heading = title ?? word('title');
    box.querySelector('h2').textContent = heading;

    const sync = () => {
        for (const input of box.querySelectorAll('input')) {
            const name = input.name.slice(3);
            input.checked = (get(name) || USUAL[name] || '') === input.value;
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
        opener.title = heading;
        opener.setAttribute('aria-label', heading);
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
            line.lastElementChild.textContent = heading;
            line.addEventListener('click', () => {
                menu.hidePopover(); // focus goes back to the menu button, and returns there later
                box.showPopover();
            });
            menu.append(line);
        }
    }
    return box;
}
