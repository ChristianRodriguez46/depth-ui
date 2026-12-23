import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { FakeElement, FakeStorage } from './browser.js';

const script = readFileSync(new URL('../../src/js/head.js', import.meta.url), 'utf8');

/**
 * Runs head.js on a page whose <html> has `page` attributes and whose storage
 * holds `text`, and returns the attributes it ends up with.
 */
function run(text, page = { 'data-dp-theme': 'fig' }) {
    const root = new FakeElement('html');
    for (const [name, value] of Object.entries(page)) {
        root.setAttribute(name, value);
    }
    const localStorage = new FakeStorage();
    if (text === 'blocked') {
        localStorage.blocked = true;
    } else if (text != null) {
        localStorage.setItem('depth-ui', text);
    }
    const window = {};
    vm.runInNewContext(script, { window, localStorage, document: { documentElement: root } });
    return { attributes: Object.fromEntries(root.attributeMap), defaults: window.depthDefaults };
}

test('head.js can be pasted into a page between script tags', () => {
    // An HTML parser ends a script at the first </script, even inside a comment
    assert.doesNotMatch(script, /<\/script|<!--/i);
});

test("head.js puts saved choices on <html> and keeps the page's own", () => {
    const { attributes, defaults } = run('{"theme":"orchard","look":"dark","text":"150"}');
    assert.deepEqual(attributes, { 'data-dp-theme': 'orchard', 'data-dp-look': 'dark', 'data-dp-text': '150' });
    assert.equal(defaults.theme, 'fig');
    assert.equal(defaults.look, '');
});

test('head.js treats an empty choice as nothing chosen', () => {
    assert.deepEqual(run('{"theme":""}').attributes, {});
});

test('head.js leaves the page as it is when storage is empty, blocked or broken', () => {
    for (const text of [null, 'blocked', '', '{', 'null', '42', '"dark"', '[]', '<script>alert(1)</script>']) {
        assert.deepEqual(run(text).attributes, { 'data-dp-theme': 'fig' }, String(text));
    }
});

test('head.js ignores values that are not on the lists', () => {
    const bad = {
        theme: '../../x',
        look: 'javascript:alert(1)',
        version: { basic: true },
        text: 150,
        motion: ['off'],
        contrast: 'less',
        links: null,
        spacing: 'w'.repeat(100000),
        colour: 'red'
    };
    assert.deepEqual(run(JSON.stringify(bad)).attributes, { 'data-dp-theme': 'fig' });
    assert.deepEqual(run('{"__proto__": {"look": "dark"}}').attributes, { 'data-dp-theme': 'fig' });
});

test('head.js and settings.js accept the same values', async () => {
    const { fakeBrowser } = await import('./browser.js');
    const { root, storage } = fakeBrowser();
    const settings = await import('../../src/js/settings.js');
    settings.startSettings();
    const tries = [
        '',
        'fig',
        'ocean',
        'light',
        'dark',
        'basic',
        'rendered',
        '115',
        '130',
        '150',
        '200',
        'off',
        'on',
        'more',
        'underline',
        'wide',
        'Dark',
        '../x',
        ' dark',
        'a'.repeat(33),
        0,
        true,
        null,
        {},
        []
    ];
    for (const name of settings.NAMES) {
        for (const value of tries) {
            const text = JSON.stringify({ [name]: value });
            storage.items.set('depth-ui', text);
            root.attributeMap.clear();
            settings.set({});
            const fromSettings = root.getAttribute(`data-dp-${name}`);
            const fromHead = run(text, {}).attributes[`data-dp-${name}`] ?? null;
            assert.equal(fromHead, fromSettings, text);
        }
    }
});

test("head.js keeps a site's own theme with a plain name, and Depth UI's themes", () => {
    for (const theme of ['espresso', 'night-2', 'fig', 'orchard', 'harbor']) {
        assert.equal(run(JSON.stringify({ theme })).attributes['data-dp-theme'], theme);
    }
    for (const theme of ['Espresso', 'night 2', '2night', 'espresso/../x', 'a'.repeat(33), '☕']) {
        assert.equal(run(JSON.stringify({ theme })).attributes['data-dp-theme'], 'fig', theme);
    }
});
