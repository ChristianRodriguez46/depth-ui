import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { fakeBrowser } from './browser.js';

const { root, storage, media } = fakeBrowser();
root.setAttribute('data-dp-theme', 'fig');   // what the page's own HTML says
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
    document.addEventListener('dp:settings', () => { told += 1; }, { once: true });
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

test('isStill follows the motion choice', () => {
    assert.equal(settings.isStill(), false);
    settings.set({ motion: 'off' });
    assert.equal(settings.isStill(), true);
});

test('themed fills the theme and the look in an address', () => {
    assert.equal(settings.themed('cup/{theme}-{look}.webp'), 'cup/fig-light.webp');
    settings.set({ theme: 'harbor', look: 'dark' });
    assert.equal(settings.themed('cup/{theme}-{look}.webp'), 'cup/harbor-dark.webp');
    assert.equal(settings.themed('cup.webp'), 'cup.webp');
    assert.equal(settings.themed(''), '');
});
