import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { FakeElement, FakeStorage } from './browser.js';
import { build, fakePage } from './dom.js';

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
    const document = { documentElement: root, readyState: 'loading', addEventListener() {}, querySelectorAll: () => [] };
    vm.runInNewContext(script, {
        window,
        localStorage,
        document,
        MutationObserver: class {
            observe() {}
        }
    });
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

/** head.js on a page still being read: parts arrive, the observer hears of it, then the page is done */
function readPage(entries = {}, { blocked = false } = {}) {
    const document = Object.assign(fakePage(), { readyState: 'loading' });
    const storage = new FakeStorage();
    Object.entries(entries).forEach(([key, value]) => storage.setItem(key, value));
    storage.blocked = blocked;
    const watching = { isOn: false };
    class Observer {
        constructor(callback) {
            watching.tell = () => watching.isOn && callback([]);
        }
        observe() {
            watching.isOn = true;
        }
        disconnect() {
            watching.isOn = false;
        }
    }
    vm.runInNewContext(script, { window: {}, localStorage: storage, document, MutationObserver: Observer });
    const arrive = (attributes) => {
        const sidebar = build(document, ['aside', { class: 'dp-sidebar', ...attributes }]);
        document.body.append(sidebar);
        watching.tell();
        return sidebar;
    };
    const addButton = (sidebar) => {
        const button = build(document, ['button', { 'data-dp-sidebar-toggle': '', 'aria-expanded': 'true' }]);
        sidebar.append(button);
        watching.tell();
        return button;
    };
    return { document, watching, arrive, addButton, finish: () => document.dispatchEvent(new Event('DOMContentLoaded')) };
}

test('head.js collapses a remembered sidebar as it comes in, and matches its button', () => {
    const page = readPage({ 'depth-ui-sidebar:main': 'collapsed' });
    const sidebar = page.arrive({ 'data-dp-remember': 'main' });
    assert.equal(sidebar.hasAttribute('data-dp-collapsed'), true);
    assert.equal(page.addButton(sidebar).getAttribute('aria-expanded'), 'false');
    assert.equal(page.watching.isOn, true);
    page.finish();
    assert.equal(page.watching.isOn, false, 'it stops once the page is read');
});

test("head.js opens one the page's HTML has collapsed, and leaves the others alone", () => {
    const page = readPage({ 'depth-ui-sidebar:main': 'open', 'depth-ui-sidebar:odd': 'yes', 'depth-ui-sidebar:': 'collapsed' });
    const collapsed = { 'data-dp-collapsed': '' };
    assert.equal(page.arrive({ ...collapsed, 'data-dp-remember': 'main' }).hasAttribute('data-dp-collapsed'), false);
    for (const attributes of [{ 'data-dp-remember': 'odd' }, { 'data-dp-remember': '' }, { 'data-dp-remember': 'new' }, {}]) {
        assert.equal(page.arrive({ ...attributes, ...collapsed }).hasAttribute('data-dp-collapsed'), true);
        assert.equal(page.arrive(attributes).hasAttribute('data-dp-collapsed'), false);
    }
});

test('head.js works with storage blocked', () => {
    const page = readPage({}, { blocked: true });
    assert.equal(page.arrive({ 'data-dp-remember': 'main' }).hasAttribute('data-dp-collapsed'), false);
});

test('head.js loaded after the page was read puts the sidebars back at once, and watches nothing', () => {
    const document = Object.assign(fakePage(), { readyState: 'complete' });
    const sidebar = build(document, ['aside', { class: 'dp-sidebar', 'data-dp-remember': 'main' }]);
    document.body.append(sidebar);
    const localStorage = new FakeStorage();
    localStorage.setItem('depth-ui-sidebar:main', 'collapsed');
    let watched = 0;
    class Observer {
        observe() {
            watched += 1;
        }
    }
    vm.runInNewContext(script, { window: {}, localStorage, document, MutationObserver: Observer });
    assert.deepEqual([sidebar.hasAttribute('data-dp-collapsed'), watched], [true, 0]);
});

test('head.js does not write over a change the page makes later, while it is still read', () => {
    const page = readPage({ 'depth-ui-sidebar:main': 'collapsed' });
    const sidebar = page.arrive({ 'data-dp-remember': 'main' });
    sidebar.removeAttribute('data-dp-collapsed');
    page.arrive({});
    page.finish();
    assert.equal(sidebar.hasAttribute('data-dp-collapsed'), false);
});
