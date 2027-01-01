import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { fakeBrowser } from './browser.js';

const { root, storage, media } = fakeBrowser();
root.setAttribute('data-dp-theme', 'fig'); // what the page's own HTML says
const settings = await import('../../src/js/settings.js');
settings.startSettings();

const saved = () => JSON.parse(storage.getItem('depth-ui'));
/** Saves raw text as the visitor's choices, then makes the page read them again. */
const store = (text) => {
    storage.items.set('depth-ui', text);
    settings.set({});
};

beforeEach(() => {
    storage.blocked = false;
    media.dark = false;
    settings.reset();
});

test('get reads a setting from <html>, or gives an empty string', () => {
    assert.equal(settings.get('theme'), 'fig');
    assert.equal(settings.get('look'), '');
    assert.equal(settings.get('no-such-setting'), '');
});

test('set puts choices on <html>, saves them and tells the page', () => {
    let told = 0;
    document.addEventListener(
        'dp:settings',
        () => {
            told += 1;
        },
        { once: true }
    );
    settings.set({ theme: 'orchard', look: 'dark' });
    assert.equal(root.getAttribute('data-dp-theme'), 'orchard');
    assert.equal(root.getAttribute('data-dp-look'), 'dark');
    assert.deepEqual(saved(), { theme: 'orchard', look: 'dark' });
    assert.equal(told, 1);
});

test('an empty choice means nothing chosen, even over the page', () => {
    settings.set({ theme: 'harbor', text: '150' });
    settings.set({ theme: '', text: '' });
    assert.equal(root.hasAttribute('data-dp-theme'), false);
    assert.equal(root.hasAttribute('data-dp-text'), false);
    assert.deepEqual(saved(), { theme: '', text: '' });
});

test('reset forgets every choice', () => {
    settings.set({ theme: 'orchard', motion: 'off', contrast: 'more' });
    settings.reset();
    assert.deepEqual(saved(), {});
    assert.equal(root.getAttribute('data-dp-theme'), 'fig');
    assert.equal(root.hasAttribute('data-dp-motion'), false);
});

test('saved choices that are not JSON are ignored', () => {
    for (const text of ['{', 'undefined', '<script>alert(1)</script>', '\u0000']) {
        assert.doesNotThrow(() => store(text));
        assert.equal(settings.get('theme'), 'fig');
    }
});

test('saved choices that are null or empty are ignored', () => {
    for (const text of ['null', '""', '0', 'false']) {
        assert.doesNotThrow(() => store(text));
        assert.equal(settings.get('theme'), 'fig');
    }
});

test('blocked storage keeps every choice, until reset', () => {
    storage.blocked = true;
    settings.set({ text: '150' });
    settings.set({ look: 'dark' });
    assert.equal(root.getAttribute('data-dp-text'), '150');
    assert.equal(root.getAttribute('data-dp-look'), 'dark');
    assert.deepEqual(settings.findChangedSettings(), ['look', 'text']);
    settings.reset();
    settings.set({ look: 'light' });
    assert.equal(root.hasAttribute('data-dp-text'), false);
});

test('storage that fills up does not bring back what it held before', () => {
    settings.set({ text: '115' });
    storage.blocked = 'writing';
    settings.set({ text: '150' });
    settings.set({ look: 'dark' });
    assert.equal(root.getAttribute('data-dp-text'), '150');
});

test('blocked storage keeps the choice until the page closes', () => {
    storage.blocked = true;
    assert.doesNotThrow(() => settings.set({ look: 'dark' }));
    assert.equal(root.getAttribute('data-dp-look'), 'dark');
});

test('isDark follows the choice, then the device', () => {
    assert.equal(settings.isDark(), false);
    media.dark = true;
    assert.equal(settings.isDark(), true);
    settings.set({ look: 'light' });
    assert.equal(settings.isDark(), false);
});

test('prefersReducedMotion follows the motion choice', () => {
    assert.equal(settings.prefersReducedMotion(), false);
    settings.set({ motion: 'off' });
    assert.equal(settings.prefersReducedMotion(), true);
});

test('themed fills the theme and the look in an address', () => {
    assert.equal(settings.themed('cup/{theme}-{look}.webp'), 'cup/fig-light.webp');
    settings.set({ theme: 'harbor', look: 'dark' });
    assert.equal(settings.themed('cup/{theme}-{look}.webp'), 'cup/harbor-dark.webp');
    assert.equal(settings.themed('cup.webp'), 'cup.webp');
    assert.equal(settings.themed(''), '');
});

test('set and reset work before startSettings and keep what the page says', async () => {
    const early = await import('../../src/js/settings.js?not-started');
    assert.doesNotThrow(() => early.set({ look: 'dark' }));
    assert.equal(root.getAttribute('data-dp-look'), 'dark');
    assert.equal(root.getAttribute('data-dp-theme'), 'fig');
    assert.doesNotThrow(() => early.reset());
    assert.equal(root.getAttribute('data-dp-look'), null);
    assert.equal(root.getAttribute('data-dp-theme'), 'fig');
});

test('set and reset do nothing on a server, with no page', () => {
    const page = { window: globalThis.window, document: globalThis.document };
    delete globalThis.window;
    delete globalThis.document;
    try {
        assert.doesNotThrow(() => settings.set({ look: 'dark' }));
        assert.doesNotThrow(() => settings.reset());
    } finally {
        Object.assign(globalThis, page);
    }
    assert.equal(root.getAttribute('data-dp-look'), null);
    assert.equal(storage.getItem('depth-ui'), '{}');
});

test('themed fills every {theme} and {look}, not just the first', () => {
    settings.set({ theme: 'harbor', look: 'dark' });
    assert.equal(settings.themed('{theme}/{look}/cup-{theme}-{look}.webp'), 'harbor/dark/cup-harbor-dark.webp');
});

/* Saved values that are not on the lists, from a broken save or one edited by hand */
const BAD = [
    ['wrong types', { theme: 42, look: true, text: 150, motion: null, version: ['rendered'], contrast: { value: 'more' } }],
    ['objects', { theme: { toString: 'fig' }, look: { dark: true } }],
    ['paths', { theme: '../../secret', look: 'dark/../../x', version: '/basic' }],
    ['attack strings', { theme: '"><script>alert(1)</script>', look: 'javascript:alert(1)', text: '<img src=x onerror=alert(1)>' }],
    ['very long strings', { theme: 'a'.repeat(100000), text: '1'.repeat(100000) }],
    ['unknown values', { look: 'Dark', version: 'fancy', text: '200', motion: 'on', contrast: 'less', links: 'none', spacing: 'tight' }],
    ['odd text', { theme: 'fig ', look: ' dark', theme2: '☕', text: '１５０' }],
    ['other scripts and emoji', { theme: 'тема', look: '🌙' }]
];

for (const [kind, values] of BAD) {
    test(`saved ${kind} are ignored`, () => {
        store(JSON.stringify(values));
        assert.equal(root.getAttribute('data-dp-theme'), 'fig');
        for (const name of settings.NAMES.filter((name) => name !== 'theme')) {
            assert.equal(root.hasAttribute(`data-dp-${name}`), false, name);
        }
        assert.equal(settings.themed('cup/{theme}-{look}.webp'), 'cup/fig-light.webp');
    });
}

test('saved lists and plain text are ignored', () => {
    for (const text of ['["orchard"]', '"orchard"', '150', 'true']) {
        store(text);
        assert.equal(settings.get('theme'), 'fig', text);
    }
});

test('unknown keys are ignored and not kept', () => {
    store(JSON.stringify({ theme: 'orchard', colour: 'red', constructor: 'x', toString: 'x' }));
    assert.deepEqual(Object.keys(saved()), ['theme']);
    store('{"__proto__": {"look": "dark"}, "look": "light"}');
    assert.equal(root.getAttribute('data-dp-look'), 'light');
    assert.equal(Object.prototype.look, undefined);
    assert.deepEqual(Object.keys(saved()), ['look']);
});

test('good values next to bad ones still apply', () => {
    store(JSON.stringify({ theme: '../x', look: 'dark', text: '130', motion: 'sideways', links: 'underline' }));
    assert.equal(root.getAttribute('data-dp-theme'), 'fig');
    assert.equal(root.getAttribute('data-dp-look'), 'dark');
    assert.equal(root.getAttribute('data-dp-text'), '130');
    assert.equal(root.hasAttribute('data-dp-motion'), false);
    assert.equal(root.getAttribute('data-dp-links'), 'underline');
});

test('a theme of your own is allowed when it is a plain name', () => {
    for (const theme of ['ocean', 'night-2', 'a']) {
        store(JSON.stringify({ theme }));
        assert.equal(settings.get('theme'), theme);
        assert.equal(settings.themed('cup/{theme}.webp'), `cup/${theme}.webp`);
    }
});

test('set ignores unknown settings and values', () => {
    settings.set({ text: '200', look: 'dark', colour: 'red', theme: '../x' });
    assert.equal(root.hasAttribute('data-dp-text'), false);
    assert.equal(root.getAttribute('data-dp-look'), 'dark');
    assert.equal(root.getAttribute('data-dp-theme'), 'fig');
    assert.deepEqual(saved(), { look: 'dark' });
    assert.doesNotThrow(() => settings.set(/** @type {any} */ (null)));
    assert.doesNotThrow(() => settings.set(/** @type {any} */ ('dark')));
});

test('themed keeps the address on its path when <html> has an odd theme', () => {
    for (const theme of ['../../admin', 'https://evil.example/', '?x=1', '#top', 'fig/../..', '', ' ']) {
        root.setAttribute('data-dp-theme', theme);
        assert.equal(settings.themed('cup/{theme}-{look}.webp'), 'cup/fig-light.webp', theme);
    }
    root.setAttribute('data-dp-theme', 'fig');
});

test("a site's own theme is saved and comes back after a reload", () => {
    settings.set({ theme: 'espresso' });
    assert.deepEqual(saved(), { theme: 'espresso' });
    root.setAttribute('data-dp-theme', 'fig'); // a new page load starts from the HTML
    store(storage.getItem('depth-ui'));
    assert.equal(settings.get('theme'), 'espresso');
    assert.equal(settings.themed('cup/{theme}.webp'), 'cup/espresso.webp');
});

test('the themes Depth UI ships are allowed', async () => {
    const { THEMES } = await import('../../src/js/themes.js');
    for (const theme of THEMES) {
        store(JSON.stringify({ theme }));
        assert.equal(settings.get('theme'), theme);
    }
});

test('dp.settings is the same checked get, set and reset', async () => {
    const dp = await import('../../src/js/depth-ui.js');
    assert.equal(dp.settings.get, settings.get);
    assert.equal(dp.settings.set, settings.set);
    assert.equal(dp.settings.reset, settings.reset);
    dp.settings.set({ text: '200', theme: '../x', look: 'dark', spacing: '<b>' });
    assert.equal(dp.settings.get('look'), 'dark');
    assert.equal(dp.settings.get('text'), '');
    assert.equal(dp.settings.get('theme'), 'fig');
    assert.equal(dp.settings.get('spacing'), '');
});
