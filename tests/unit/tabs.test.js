/* The tabs' roles, keyboard, address and history on the small fake page. What
   the browser does itself (find in page, scrolling) is left to the tabs part of
   tests/check.py. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build, fakePage } from './dom.js';
import { startTabs } from '../../src/js/tabs.js';

const tab = (name, ...more) => ['a', { class: 'dp-tabs-tab', href: `#${name}`, ...more[0] }, name];
const panel = (name, ...content) => ['div', { class: 'dp-tabs-panel', id: name }, ...content];

let page;
let events;
let written;

/** A fresh page with one set of tabs, started. The listeners are added once, so every test shares the page's events. */
function makeTabs(names = ['hours', 'menu', 'map'], { hash = '', extra = [], contents = {} } = {}) {
    if (!page) {
        page = fakePage();
        events = new EventTarget();
        globalThis.addEventListener = events.addEventListener.bind(events);
    }
    written = [];
    globalThis.location = { hash };
    // Only writes that change the address are listed; the state is kept either way
    const write = (how) => (state, _title, address) => {
        history.state = state;
        if (address) {
            written.push([how, address]);
        }
    };
    globalThis.history = { state: null, pushState: write('push'), replaceState: write('replace') };
    const set = build(page, [
        'div',
        { class: 'dp-tabs' },
        ['div', { class: 'dp-tabs-list' }, ...names.map((name) => tab(name))],
        ...names.map((name) => panel(name, contents[name] ?? name)),
        ...extra
    ]);
    page.body.replaceChildren(set);
    for (const part of [set, ...set.descendants()]) {
        part.scrollIntoView = () => {};
    }
    startTabs(set);
    return { set, tabs: set.querySelectorAll('.dp-tabs-tab'), panels: set.querySelectorAll('.dp-tabs-panel') };
}

function send(target, type, fields = {}) {
    const event = new Event(type, { cancelable: true });
    Object.defineProperty(event, 'target', { value: target });
    Object.assign(event, { button: 0 }, fields);
    page.dispatchEvent(event);
    return event;
}

/** Back, Forward or a link, to a step with this history state. */
function step(state) {
    history.state = state;
    events.dispatchEvent(Object.assign(new Event('popstate'), { state }));
}

const chosen = (tabs) => tabs.map((one) => one.getAttribute('aria-selected')).indexOf('true');
const shown = (panels) => panels.filter((one) => !one.hasAttribute('hidden')).map((one) => one.id);

test('the links and sections get the tab roles, one tab stop and one panel shown', () => {
    const { set, tabs, panels } = makeTabs();
    assert.equal(set.querySelector('.dp-tabs-list').getAttribute('role'), 'tablist');
    assert.deepEqual(
        tabs.map((one) => [one.getAttribute('role'), one.getAttribute('tabindex'), one.getAttribute('aria-controls')]),
        [
            ['tab', '0', 'hours'],
            ['tab', '-1', 'menu'],
            ['tab', '-1', 'map']
        ]
    );
    assert.deepEqual(
        panels.map((one) => [one.getAttribute('role'), one.getAttribute('aria-labelledby')]),
        tabs.map((one) => ['tabpanel', one.id])
    );
    assert.equal(panels[0].getAttribute('tabindex'), '0', 'nothing inside takes focus, so the panel does');
    assert.deepEqual(shown(panels), ['hours']);
});

test('a tab written outside the row stays a link, and its section shows', () => {
    const { tabs, panels } = makeTabs(['hours', 'menu'], { extra: [tab('map'), panel('map')] });
    assert.deepEqual(
        tabs.map((one) => one.getAttribute('role')),
        ['tab', 'tab', null]
    );
    assert.equal(panels[2].hasAttribute('hidden'), false);
    assert.equal(send(tabs[2], 'click').defaultPrevented, false);
});

test('Tab reaches the panel that shows, and passes the hidden ones by', () => {
    const { tabs, panels } = makeTabs();
    const stops = () => panels.map((one) => one.getAttribute('tabindex'));
    assert.deepEqual(stops(), ['0', '-1', '-1']);
    send(tabs[2], 'click');
    assert.deepEqual(stops(), ['-1', '-1', '0']);
});

test('a panel takes focus itself when nothing in it can', () => {
    const contents = {
        words: ['p', {}, 'Words'],
        off: ['button', { disabled: '' }, 'Off'],
        held: ['input', { type: 'hidden' }],
        group: ['fieldset', { disabled: '' }, ['input', {}]],
        passed: ['a', { href: '#x', tabindex: '-1' }, 'Passed by'],
        unseen: ['a', { href: '#x', hidden: '' }, 'Not shown'],
        link: ['a', { href: '#x' }, 'Link'],
        box: ['input', {}]
    };
    const { set } = makeTabs(Object.keys(contents), { contents });
    const takers = set.querySelectorAll('.dp-tabs-panel').filter((one) => one.hasAttribute('tabindex'));
    assert.deepEqual(
        takers.map((one) => one.id),
        ['words', 'off', 'held', 'group', 'passed', 'unseen']
    );
});

test('a tabindex the page wrote on a panel stays', () => {
    const { set, tabs, panels } = makeTabs(['hours', 'menu']);
    for (const one of panels) {
        one.remove();
    }
    const own = build(page, ['div', { class: 'dp-tabs-panel', id: 'hours', tabindex: '-1' }, 'hours']);
    set.append(own, build(page, panel('menu', 'menu')));
    startTabs(set);
    send(tabs[1], 'click');
    send(tabs[0], 'click');
    assert.equal(own.getAttribute('tabindex'), '-1');
});

test('arrows, Home and End move and go round, and replace the address', () => {
    const { tabs, panels } = makeTabs();
    const press = (key) => send(tabs[chosen(tabs)], 'keydown', { key });
    const seen = ['ArrowLeft', 'ArrowRight', 'End', 'Home', 'ArrowRight'].map((key) => (press(key), chosen(tabs)));
    assert.deepEqual(seen, [2, 0, 2, 0, 1]);
    assert.deepEqual(shown(panels), ['menu']);
    assert.equal(page.activeElement, tabs[1]);
    assert.ok(written.every(([how]) => how === 'replace'));
    assert.equal(press('ArrowDown').defaultPrevented, false, 'Down still scrolls the page');
});

test('right to left, the arrows go the other way', () => {
    const { tabs } = makeTabs();
    const style = globalThis.getComputedStyle;
    globalThis.getComputedStyle = () => ({ direction: 'rtl' });
    send(tabs[0], 'keydown', { key: 'ArrowLeft' });
    globalThis.getComputedStyle = style;
    assert.equal(chosen(tabs), 1);
});

test('a click chooses a tab and adds to Back; a click that opens a new window is left alone', () => {
    const { tabs, panels } = makeTabs();
    assert.equal(send(tabs[2], 'click', { ctrlKey: true }).defaultPrevented, false);
    assert.equal(chosen(tabs), 0);
    assert.equal(send(tabs[2], 'click').defaultPrevented, true);
    send(tabs[2], 'click');
    assert.deepEqual(written, [['push', '#map']], 'choosing the chosen tab adds nothing');
    assert.deepEqual(shown(panels), ['map']);
});

test('the address opens a tab, also by something inside its panel', () => {
    const inside = makeTabs(['hours', 'menu'], { hash: '#menu' });
    assert.equal(chosen(inside.tabs), 1);
    const deep = makeTabs(['hours', 'menu'], { extra: [panel('more', ['p', { id: 'vegan' }, 'Vegan'])] });
    deep.set.querySelector('.dp-tabs-list').append(build(page, tab('more')));
    startTabs(deep.set);
    location.hash = '#vegan';
    step(null);
    assert.deepEqual(shown(deep.panels), ['more']);
    location.hash = '';
    step(null);
    assert.deepEqual(shown(deep.panels), ['more'], 'a link to no place leaves the tabs alone');
});

test('Back and Forward show what each step showed, and keep the state of the page', () => {
    const { tabs, panels } = makeTabs();
    history.state = { ...history.state, page: 1 };
    const before = history.state;
    send(tabs[2], 'click');
    assert.deepEqual(history.state, { dpTabs: ['map'], page: 1 });
    step(before);
    assert.deepEqual(shown(panels), ['hours']);
});

test('Back returns to the right tab after the page has written its own state', () => {
    const { tabs, panels } = makeTabs();
    history.state = { page: 1 };
    let before;
    const push = history.pushState;
    history.pushState = (...step) => {
        before = history.state;
        push(...step);
    };
    send(tabs[2], 'click');
    step(before);
    assert.deepEqual(shown(panels), ['hours']);
});

test('history is written only when it changes, and a browser that refuses still opens the tab', () => {
    const { set, tabs, panels } = makeTabs();
    history.replaceState = () => {
        throw new Error('too many');
    };
    startTabs(set);
    send(tabs[0], 'keydown', { key: 'End' });
    assert.deepEqual(shown(panels), ['map']);
});

test('history state that is not a plain object is left as it is', () => {
    const { tabs } = makeTabs();
    history.state = 'mine';
    send(tabs[1], 'click');
    assert.equal(history.state, 'mine');
});

test('a panel says dp:select when it is shown, however its tab was chosen, and only then', async () => {
    const { set, tabs, panels } = makeTabs();
    const said = [];
    for (const one of panels) {
        one.addEventListener('dp:select', (event) => said.push([one.id, event.bubbles, written.at(-1)?.[1]]));
    }
    const steps = [
        () => startTabs(set),
        () => send(tabs[0], 'click'),
        () => send(tabs[0], 'keydown', { key: 'ArrowRight' }),
        () => send(tabs[2], 'click'),
        () => (send(panels[1], 'beforematch'), send(panels[0], 'beforematch')),
        () => (send(panels[1], 'beforematch'), send(panels[0], 'beforematch')) // away and back, as a form's check may do
    ];
    for (const one of steps) {
        one();
        await null;
    }
    assert.deepEqual(said, [
        ['hours', true, undefined],
        ['menu', true, '#menu'],
        ['map', true, '#map'],
        ['hours', true, '#map']
    ]);
});

test('find in page opens the panel it found', () => {
    const { panels } = makeTabs();
    send(panels[2], 'beforematch');
    assert.deepEqual(shown(panels), ['map']);
});

test('setting up again picks up a new tab and keeps the chosen one', () => {
    const { set, tabs } = makeTabs();
    send(tabs[1], 'click');
    set.querySelector('.dp-tabs-list').append(build(page, tab('news')));
    const news = build(page, panel('news', 'news'));
    set.append(news);
    startTabs(set);
    assert.equal(chosen(set.querySelectorAll('.dp-tabs-tab')), 1);
    assert.equal(news.hasAttribute('hidden'), true);
});

test('a nested set keeps its own tabs', () => {
    const nested = ['div', { class: 'dp-tabs' }, ['div', { class: 'dp-tabs-list' }, tab('a'), tab('b')], panel('a'), panel('b')];
    const { set, tabs } = makeTabs(['hours', 'menu'], { extra: [] });
    set.querySelector('.dp-tabs-panel').append(build(page, nested));
    startTabs(set);
    assert.equal(set.querySelectorAll('.dp-tabs-tab').filter((one) => one.getAttribute('role') === 'tab').length, 2);
    assert.equal(chosen(tabs), 0);
});

test('links with no section, a bad address and empty sets change nothing', () => {
    for (const hash of ['#%E0%A4%A', '#<img onerror=1>', '#']) {
        assert.equal(chosen(makeTabs(['hours', 'menu'], { hash }).tabs), 0, hash);
    }
    const lost = build(page, ['div', { class: 'dp-tabs' }, ['div', { class: 'dp-tabs-list' }, tab('nowhere'), ['a', { class: 'dp-tabs-tab', href: '/shop' }]]]);
    page.body.replaceChildren(lost);
    startTabs(lost);
    assert.equal(lost.querySelector('.dp-tabs-list').getAttribute('role'), null);
});

test('a link to # does not take a section that has no id', () => {
    const unnamed = ['div', { class: 'dp-tabs-panel' }, 'No id'];
    const { tabs, panels } = makeTabs(['', 'hours'], { extra: [unnamed] });
    assert.deepEqual(
        tabs.map((one) => one.getAttribute('role')),
        [null, 'tab']
    );
    assert.equal(panels.at(-1).getAttribute('role'), null);
});
