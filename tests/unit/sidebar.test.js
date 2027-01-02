/* The collapse button and what the browser remembers of it, in plain Node with a stand-in for the page. */
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { build, fakePage } from './dom.js';

const document = fakePage();
/* The window's events, to send the one the Back button brings */
const shown = new EventTarget();
globalThis.addEventListener = shown.addEventListener.bind(shown);
globalThis.removeEventListener = shown.removeEventListener.bind(shown);
const { startSidebar, restoreSidebar } = await import('../../src/js/sidebar.js');
startSidebar();

const pageshow = (persisted) => shown.dispatchEvent(Object.assign(new Event('pageshow'), { persisted }));

const saved = new Map();
let isBlocked = false;
let isFull = false;
globalThis.localStorage = /** @type {any} */ ({
    getItem(key) {
        if (isBlocked) throw new Error('blocked');
        return saved.has(key) ? saved.get(key) : null;
    },
    setItem(key, value) {
        if (isBlocked || isFull) throw new Error('full');
        saved.set(key, String(value));
    }
});

const warnings = [];
console.warn = (message) => warnings.push(message);

beforeEach(() => {
    document.body.replaceChildren();
    saved.clear();
    warnings.length = 0;
    isBlocked = false;
    isFull = false;
});

/** A sidebar with its button, and what it says when it changes */
function addSidebar(attributes = {}) {
    const sidebar = build(document, ['aside', { class: 'dp-sidebar', ...attributes }, ['button', { 'data-dp-sidebar-toggle': '', 'aria-expanded': 'true' }]]);
    document.body.append(sidebar);
    const heard = [];
    sidebar.addEventListener('dp:state', ({ detail, bubbles, cancelable }) => heard.push([detail.state, bubbles, cancelable]));
    return { sidebar, button: sidebar.querySelector('button'), heard };
}

function click(target, { prevented = false } = {}) {
    const event = new Event('click', { cancelable: true });
    Object.defineProperty(event, 'target', { value: target });
    if (prevented) {
        event.preventDefault();
    }
    document.dispatchEvent(event);
}

const isCollapsed = (sidebar) => sidebar.hasAttribute('data-dp-collapsed');
const looks = ({ sidebar, button }) => [isCollapsed(sidebar), button.getAttribute('aria-expanded')];

test('a click collapses the sidebar, the next one opens it, and it says which', () => {
    const part = addSidebar();
    click(part.button);
    assert.deepEqual(looks(part), [true, 'false']);
    click(part.button);
    assert.deepEqual(looks(part), [false, 'true']);
    assert.deepEqual(part.heard, [
        ['collapsed', true, false],
        ['open', true, false]
    ]);
    assert.equal(saved.size, 0, 'nothing is kept without data-dp-remember');
});

test('other clicks, and clicks the page already handled, change nothing', () => {
    const part = addSidebar();
    click(document.body);
    click(part.button, { prevented: true });
    assert.deepEqual([looks(part), part.heard], [[false, 'true'], []]);
});

test('the choice is kept by name, and put back with the button to match, without a word', () => {
    click(addSidebar({ 'data-dp-remember': 'main' }).button);
    assert.deepEqual([...saved], [['depth-ui-sidebar:main', 'collapsed']]);
    const later = addSidebar({ 'data-dp-remember': 'main' });
    const other = addSidebar({ 'data-dp-remember': 'help' });
    restoreSidebar(later.sidebar);
    restoreSidebar(other.sidebar);
    assert.deepEqual([looks(later), later.heard], [[true, 'false'], []]);
    assert.deepEqual(looks(other), [false, 'true']);
    assert.equal(later.sidebar.hasAttribute('data-dp-restoring'), false, 'motion is back');
});

test("open is a choice too, over the page's own collapsed", () => {
    saved.set('depth-ui-sidebar:main', 'open');
    const part = addSidebar({ 'data-dp-remember': 'main', 'data-dp-collapsed': '' });
    part.button.setAttribute('aria-expanded', 'false');
    restoreSidebar(part.sidebar);
    assert.deepEqual(looks(part), [false, 'true']);
});

test('the button matches a sidebar that arrives collapsed', () => {
    const part = addSidebar({ 'data-dp-remember': 'main', 'data-dp-collapsed': '' });
    restoreSidebar(part.sidebar);
    assert.deepEqual(looks(part), [true, 'false']);
});

for (const value of ['true', '', 'Collapsed', '{"collapsed":true}', '<img src=x>']) {
    test(`a saved ${JSON.stringify(value)} is as if nothing was saved`, () => {
        saved.set('depth-ui-sidebar:main', value);
        const part = addSidebar({ 'data-dp-remember': 'main' });
        restoreSidebar(part.sidebar);
        assert.deepEqual(looks(part), [false, 'true']);
    });
}

for (const name of ['__proto__', 'constructor', 'a b "c"']) {
    test(`the name ${name} does no harm`, () => {
        click(addSidebar({ 'data-dp-remember': name }).button);
        const later = addSidebar({ 'data-dp-remember': name });
        restoreSidebar(later.sidebar);
        assert.deepEqual(looks(later), [true, 'false']);
        assert.equal({}.collapsed, undefined);
    });
}

test('an empty name remembers nothing and warns once', () => {
    const part = addSidebar({ 'data-dp-remember': '' });
    restoreSidebar(part.sidebar);
    click(part.button);
    click(part.button);
    restoreSidebar(addSidebar({ 'data-dp-remember': '' }).sidebar);
    assert.deepEqual([saved.size, warnings.length], [0, 1]);
});

for (const [what, block] of [
    ['blocked', () => (isBlocked = true)],
    ['full', () => (isFull = true)]
]) {
    test(`with storage ${what} it still works on this page`, () => {
        saved.set('depth-ui-sidebar:main', 'open');
        const part = addSidebar({ 'data-dp-remember': 'main' });
        restoreSidebar(part.sidebar);
        block();
        click(part.button);
        restoreSidebar(part.sidebar); // dp.refresh() must not bring back the old choice
        assert.deepEqual([looks(part), part.heard.length], [[true, 'false'], 1]);
    });
}

test('a page brought back by the Back button takes the choice made since, without a word', () => {
    const part = addSidebar({ 'data-dp-remember': 'main' });
    restoreSidebar(part.sidebar);
    saved.set('depth-ui-sidebar:main', 'collapsed');
    pageshow(false);
    assert.deepEqual(looks(part), [false, 'true'], 'a page just loaded is put back already');
    pageshow(true);
    assert.deepEqual([looks(part), part.heard], [[true, 'false'], []]);
    assert.equal(part.sidebar.hasAttribute('data-dp-restoring'), false);
});

test('what startSidebar() gives back stops it', () => {
    const stop = startSidebar();
    stop();
    const part = addSidebar({ 'data-dp-remember': 'main' });
    saved.set('depth-ui-sidebar:main', 'collapsed');
    click(part.button);
    pageshow(true);
    assert.deepEqual(looks(part), [false, 'true']);
    startSidebar(); // the other tests go on with it
});

test('the sidebar says it changed once its button matches and the choice is kept', () => {
    const part = addSidebar({ 'data-dp-remember': 'main' });
    const found = [];
    part.sidebar.addEventListener('dp:state', () => found.push([part.button.getAttribute('aria-expanded'), saved.get('depth-ui-sidebar:main')]));
    click(part.button);
    assert.deepEqual(found, [['false', 'collapsed']]);
});

test('the button of a sidebar inside a sidebar changes its own sidebar only', () => {
    const outer = addSidebar();
    const inner = addSidebar();
    outer.sidebar.append(inner.sidebar);
    click(inner.button);
    assert.deepEqual([looks(inner), isCollapsed(outer.sidebar), outer.button.getAttribute('aria-expanded')], [[true, 'false'], false, 'true']);
});
