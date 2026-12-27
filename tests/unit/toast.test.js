/* toast(): what it puts on the page, when it closes by itself, where focus goes
   and what it does with bad input. */
import { test, beforeEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fakePage, build } from './dom.js';

const page = fakePage();

/* The stand-in page's observer never fires. This one does, when an element
   inside the watched one gets hidden, which is what toast.js waits for. */
globalThis.MutationObserver = class {
    constructor(callback) {
        this.callback = callback;
    }

    observe(target) {
        const prototype = Object.getPrototypeOf(target);
        const { setAttribute } = prototype;
        const { callback } = this;
        prototype.setAttribute = function (name, value) {
            setAttribute.call(this, name, value);
            if (name === 'hidden' && target.contains(this)) queueMicrotask(() => callback([])); // the browser always passes a list
        };
    }
};
const { toast } = await import('../../src/js/toast.js');
const { hide } = await import('../../src/js/motion.js');

const settle = () => new Promise((resolve) => setImmediate(resolve));
const region = () => page.querySelector('.dp-toasts');
const toasts = () => page.querySelectorAll('.dp-toast');
const press = async (element) => {
    element.dispatchEvent(new Event('click'));
    await settle();
};
const closeOf = (item) => item.querySelector('.dp-close');

beforeEach(async () => {
    for (const item of toasts()) await hide(item);
    for (const item of toasts()) item.remove();
    page.documentElement.removeAttribute('data-dp-toasts');
    page.activeElement = page.body;
});

test('shows one open region with the message and a named close button', () => {
    const item = toast('Saved');
    assert.equal(region().parentNode, page.body);
    assert.equal(region().popoverOpen, true);
    assert.equal(region().getAttribute('aria-label'), 'Messages');
    assert.equal(item.querySelector('.dp-toast-text').textContent, 'Saved');
    assert.equal(closeOf(item).getAttribute('aria-label'), 'Close');
    assert.equal(region().hasAttribute('aria-live'), false, 'the status line reads it, so the region must not');
});

test('markup in the message and the label stays text', () => {
    const attack = '<img src=x onerror=alert(1)>';
    const item = toast(attack, { action: { label: attack, onClick() {} } });
    assert.equal(item.querySelector('.dp-toast-text').textContent, attack);
    assert.equal(item.querySelector('.dp-toast-action').textContent, attack);
    assert.equal(page.querySelector('img'), null);
    assert.deepEqual(item.innerHTMLWrites, []);
});

for (const [what, message] of [
    ['nothing', undefined],
    ['null', null],
    ['a number', 7],
    ['an object', { text: 'x' }],
    ['only spaces', '   ']
]) {
    test(`refuses ${what} as the message`, () => {
        assert.throws(() => toast(message), TypeError);
        assert.equal(toasts().length, 0);
    });
}

test('takes null options', () => {
    assert.equal(toast('Saved', null).className, 'dp-toast');
});

for (const tone of ['warn', 'constructor', '__proto__', 5]) {
    test(`an unknown tone (${tone}) is neutral, with a warning`, (t) => {
        const warn = t.mock.method(console, 'warn', () => {});
        assert.equal(toast('Saved', { tone }).className, 'dp-toast');
        assert.equal(warn.mock.callCount(), 1);
    });
}

test('a tone adds its class and a word for screen readers', async () => {
    const item = toast('No connection', { tone: 'danger' });
    assert.equal(item.className, 'dp-toast dp-toast--danger');
    assert.equal(item.querySelector('.dp-toast-text').textContent, 'Error: No connection');
});

for (const action of [{}, { label: 'Undo' }, { label: '', onClick() {} }, { label: 5, onClick() {} }, 'Undo']) {
    test(`refuses the action ${JSON.stringify(action)}`, () => {
        assert.throws(() => toast('Saved', { action }), TypeError);
        assert.equal(toasts().length, 0);
    });
}

test('keeps a huge message whole', () => {
    const message = 'word '.repeat(20000);
    assert.equal(toast(message).querySelector('.dp-toast-text').textContent, message);
});

test('many toasts at once share one region and are all read out', async () => {
    for (let i = 0; i < 50; i += 1) toast(`Message ${i}`);
    assert.equal(toasts().length, 50);
    assert.equal(page.querySelectorAll('.dp-toasts').length, 1);
    await new Promise((resolve) => setTimeout(resolve, 150));
    const said = page.querySelector('[role="status"]').textContent;
    assert.ok(said.includes('Message 0\n') && said.endsWith('Message 49'), said);
});

test('the close button removes the toast and closes the empty region', async () => {
    const item = toast('Saved');
    await press(closeOf(item));
    assert.equal(item.parentNode, null);
    assert.equal(region().popoverOpen, false);
    toast('Again');
    assert.equal(region().popoverOpen, true);
});

test('closing while it still enters waits for the leaving motion only', async () => {
    const item = toast('Saved');
    const entering = { playState: 'running', playbackRate: 1, timeline: page.timeline, effect: { getComputedTiming: () => ({ endTime: 60000 }) } };
    item.animations = [entering];
    await press(closeOf(item));
    assert.equal(item.parentNode, null);
});

test('closing twice does no harm', async () => {
    const item = toast('Saved');
    closeOf(item).dispatchEvent(new Event('click'));
    await press(closeOf(item));
    assert.equal(toasts().length, 0);
});

test('hiding the last toast with dp.hide() removes it and closes the region', async () => {
    const [first, second] = [toast('One'), toast('Two')];
    await hide(first);
    await settle();
    assert.equal(first.parentNode, null);
    assert.equal(region().popoverOpen, true, 'one toast is still there');
    await hide(second);
    await settle();
    assert.equal(second.parentNode, null);
    assert.equal(region().popoverOpen, false);
});

test('the action runs once and closes the toast', async () => {
    const onClick = mock.fn();
    const item = toast('Removed', { action: { label: 'Undo', onClick } });
    await press(item.querySelector('.dp-toast-action'));
    assert.equal(onClick.mock.callCount(), 1);
    assert.equal(toasts().length, 0);
});

test('focus moves to the next toast, then back to where it came from', async () => {
    const opener = build(page, ['button']);
    page.body.append(opener);
    const [first, second] = [toast('One'), toast('Two')];
    region().dispatchEvent(Object.assign(new Event('focusin'), { relatedTarget: opener }));
    closeOf(first).focus();
    await press(closeOf(first));
    assert.equal(page.activeElement, closeOf(second));
    await press(closeOf(second));
    assert.equal(page.activeElement, opener);
    opener.remove();
});

test('the toasts follow a modal dialog in and out', () => {
    toast('Saved');
    const dialog = build(page, ['dialog']);
    page.body.append(dialog);
    dialog.showModal();
    assert.equal(region().parentNode, dialog);
    assert.equal(toasts()[0].hasAttribute('data-dp-shown'), true, 'it must not enter again');
    dialog.close();
    assert.equal(region().parentNode, page.body);
    dialog.remove();
});

const stays = async (t, options, ms = 600000) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    const item = toast('Saved', options);
    t.mock.timers.tick(ms);
    await settle();
    return item.parentNode !== null;
};

test('stays by default', async (t) => assert.equal(await stays(t), true));
test('closes by itself when timed', async (t) => assert.equal(await stays(t, { timed: true }), false));
test('an error stays even when timed', async (t) => assert.equal(await stays(t, { timed: true, tone: 'danger' }), true));
test('a toast with an action stays even when timed', async (t) => assert.equal(await stays(t, { timed: true, action: { label: 'Undo', onClick() {} } }), true));
test('closes by itself when the page asks for it', async (t) => {
    page.documentElement.setAttribute('data-dp-toasts', 'timed');
    assert.equal(await stays(t), false);
});
test('timed: false keeps it on a page that asks for timed ones', async (t) => {
    page.documentElement.setAttribute('data-dp-toasts', 'timed');
    assert.equal(await stays(t, { timed: false }), true);
});

test('the time stands still under the pointer and focus, and is counted once', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    const item = toast('Saved', { timed: true }); // 5000 + 5 * 60
    const send = (type) => item.dispatchEvent(new Event(type));
    t.mock.timers.tick(4000);
    send('pointerenter');
    send('focusin');
    t.mock.timers.tick(60000);
    send('pointerleave');
    t.mock.timers.tick(60000);
    assert.notEqual(item.parentNode, null, 'focus is still on it');
    send('focusout');
    t.mock.timers.tick(1200);
    assert.equal(item.hasAttribute('data-dp-leaving'), false);
    t.mock.timers.tick(100);
    await settle();
    assert.equal(item.parentNode, null);
});

test('the time stands still while the tab is hidden', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    page.hidden = true;
    const item = toast('Saved', { timed: true });
    t.mock.timers.tick(600000);
    assert.notEqual(item.parentNode, null);
    page.hidden = false;
    page.dispatchEvent(new Event('visibilitychange'));
    t.mock.timers.tick(5300);
    await settle();
    assert.equal(item.parentNode, null);
});

test('options that are not an object are ignored', () => {
    assert.equal(toast('Saved', 'danger').className, 'dp-toast');
});

for (const timed of ['yes', 1, {}]) {
    test(`timed: ${JSON.stringify(timed)} is not true, so the toast stays`, async (t) => assert.equal(await stays(t, { timed }), true));
}

test('focus does not fall to <body> when the element it came from is gone', async () => {
    const item = toast('Saved');
    closeOf(item).focus();
    await press(closeOf(item));
    assert.notEqual(page.activeElement, page.body);
    page.activeElement.dispatchEvent(new Event('blur'));
});

test('a dialog taken off the page without closing does not take later toasts with it', () => {
    toast('Saved');
    const dialog = build(page, ['dialog']);
    page.body.append(dialog);
    dialog.showModal();
    dialog.remove();
    toast('Next');
    assert.equal(region().parentNode, page.body);
    assert.equal(toasts().length, 2);
});

test('the leaving curve is used only by what leaves', () => {
    for (const name of ['toast', 'dialog']) {
        const css = readFileSync(new URL(`../../src/css/components/${name}.css`, import.meta.url), 'utf8');
        const rules = css.match(/[^{}]*\{[^{}]*var\(--dp-ease-out[^{}]*/g) ?? [];
        assert.ok(rules.length, `${name} has a leaving curve`);
        for (const rule of rules) assert.match(rule, /\[data-dp-leaving\]|transition-duration/, name);
    }
});

test('a choice of stay keeps a toast that asks for time', async (t) => {
    page.documentElement.setAttribute('data-dp-toasts', 'stay');
    assert.equal(await stays(t, { timed: true }), true);
});

test('choosing stay keeps a toast that was counting down', (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    const item = toast('Saved', { timed: true });
    page.documentElement.setAttribute('data-dp-toasts', 'stay');
    page.dispatchEvent(new Event('dp:settings'));
    t.mock.timers.tick(600000);
    assert.equal(item.hasAttribute('data-dp-leaving'), false);
});

test('a long message stays long enough to be read', (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    const item = toast('x'.repeat(1000), { timed: true }); // 5000 + 1000 * 60
    t.mock.timers.tick(64999);
    assert.equal(item.hasAttribute('data-dp-leaving'), false);
    t.mock.timers.tick(1);
    assert.equal(item.hasAttribute('data-dp-leaving'), true);
});
