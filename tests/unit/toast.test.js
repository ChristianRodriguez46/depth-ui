/* toast(): what it puts on the page, when it closes by itself, where focus goes
   and what it does with bad input. */
import { test, beforeEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fakePage, build } from './dom.js';

const page = fakePage();

/* The stand-in page's observer never fires. This one does, when an element
   inside the watched one gets hidden, which is what toast.js waits for. */
const watchers = [];
globalThis.MutationObserver = class {
    constructor(callback) {
        this.callback = callback;
    }

    disconnect() {}

    observe(target) {
        watchers.push(this);
        // the page has no attributes of its own, so its elements' setAttribute is the one to hear
        const prototype = Object.getPrototypeOf(target === page ? page.body : target);
        const { setAttribute } = prototype;
        const { callback } = this;
        prototype.setAttribute = function (name, value) {
            setAttribute.call(this, name, value);
            if (name === 'hidden' && target.contains(this)) queueMicrotask(() => callback([])); // the browser always passes a list
        };
    }
};
const { toast, setToastTime } = await import('../../src/js/toast.js');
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
    toast('Between tests'); // words a test left waiting go with it, not into the next one
    await settle();
    for (const item of toasts()) await hide(item);
    for (const item of toasts()) item.remove();
    page.documentElement.removeAttribute('data-dp-toasts');
    page.hidden = false;
    setToastTime(null);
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
    await new Promise((resolve) => setTimeout(resolve, 300));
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

const cameIn = (from) => region().dispatchEvent(Object.assign(new Event('focusin'), { relatedTarget: from }));

for (const [what, press1] of [
    ['its close button', (item) => press(closeOf(item))],
    ['its action', (item) => press(item.querySelector('.dp-toast-action'))]
]) {
    test(`from a message, ${what} gives focus back to where it was, also with another message showing`, async () => {
        const opener = build(page, ['button']);
        page.body.append(opener);
        const first = toast('One', { action: { label: 'Undo', onClick() {} } });
        toast('Two');
        cameIn(opener);
        closeOf(first).focus();
        await press1(first);
        assert.equal(page.activeElement, opener);
        opener.remove();
    });
}

test('when where it was is gone, focus goes to what held it', async () => {
    const opener = build(page, ['button']);
    const box = build(page, ['section']);
    box.append(opener);
    page.body.append(box);
    const item = toast('One');
    cameIn(opener);
    opener.remove();
    closeOf(item).focus();
    await press(closeOf(item));
    assert.equal(page.activeElement, box);
    box.remove();
});

test('with nowhere to go back to, focus moves to the next toast', async () => {
    const [first, second] = [toast('One'), toast('Two')];
    cameIn(null);
    closeOf(first).focus();
    await press(closeOf(first));
    assert.equal(page.activeElement, closeOf(second));
});

test('focus outside the message is never moved', async () => {
    const [opener, typing] = [build(page, ['button']), build(page, ['input'])];
    page.body.append(opener, typing);
    const item = toast('One');
    cameIn(opener);
    typing.focus();
    await press(closeOf(item));
    assert.equal(page.activeElement, typing);
    opener.remove();
    typing.remove();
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
    const item = toast('Saved', { timed: true });
    const send = (type) => item.dispatchEvent(new Event(type));
    t.mock.timers.tick(29000);
    send('pointerenter');
    send('focusin');
    t.mock.timers.tick(60000);
    send('pointerleave');
    t.mock.timers.tick(60000);
    assert.notEqual(item.parentNode, null, 'focus is still on it');
    send('focusout');
    t.mock.timers.tick(900);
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
    t.mock.timers.tick(29999);
    assert.equal(item.hasAttribute('data-dp-leaving'), false);
    t.mock.timers.tick(1);
    await settle();
    assert.equal(item.parentNode, null);
});

test('options that are not an object are ignored', () => {
    assert.equal(toast('Saved', 'danger').className, 'dp-toast');
});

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
    page.documentElement.setAttribute('data-dp-toasts', 'stay'); // by hand, so with no event
    t.mock.timers.tick(600000);
    assert.equal(item.hasAttribute('data-dp-leaving'), false);
});

test('a timed message stays 30 seconds, however long its text', (t) => {
    const short = showOnClock(t);
    const long = toast('x'.repeat(1000), { timed: true });
    assertClosesAfter(t, short, DEFAULT_MS);
    assert.equal(isLeaving(long), true);
});

/** Shows a toast with the clock stopped */
function showOnClock(t, message = 'Saved', options = { timed: true }) {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    return toast(message, options);
}

const isLeaving = (item) => item.hasAttribute('data-dp-leaving') || !item.parentNode;

/* Call with no time passed since the toast was shown */
function assertClosesAfter(t, item, ms) {
    t.mock.timers.tick(ms - 1);
    assert.equal(isLeaving(item), false, `still there just before ${ms} ms`);
    t.mock.timers.tick(1);
    assert.equal(isLeaving(item), true, `closing at ${ms} ms`);
}

const DEFAULT_MS = 30000;

test('a number times that message, also where the page asks for none', (t) => {
    assertClosesAfter(t, showOnClock(t, 'Saved', { timed: 8000 }), 8000);
});

for (const timed of [undefined, null]) {
    test(`timed: ${timed} is the same as leaving it out`, (t) => {
        const warn = t.mock.method(console, 'warn', () => {});
        const kept = showOnClock(t, 'Saved', { timed });
        t.mock.timers.tick(600000);
        assert.equal(isLeaving(kept), false);
        page.documentElement.setAttribute('data-dp-toasts', 'timed');
        assertClosesAfter(t, toast('Saved', { timed }), DEFAULT_MS);
        assert.equal(warn.mock.callCount(), 0);
    });
}

const BAD_TIMES = ['8000', 'yes', '', 0, -1, NaN, Infinity, {}, Object.create(null), () => 100, 10n, Symbol('time')];

/** Shows a toast with a wrong time and checks that it warns once and stays */
function assertStaysWithWarning(t, timed) {
    const warn = t.mock.method(console, 'warn', () => {});
    const item = showOnClock(t, 'Saved', { timed });
    assert.equal(warn.mock.callCount(), 1);
    const [message, value, outcome] = warn.mock.calls[0].arguments;
    assert.match(message, new RegExp(`true, false or a positive number of milliseconds, not this ${typeof timed}:$`));
    assert.match(outcome, /stays until it is closed/);
    assert.ok(Object.is(value, timed), 'the warning carries the value');
    t.mock.timers.tick(600000);
    assert.equal(isLeaving(item), false);
}

for (const timed of BAD_TIMES) {
    test(`timed as a bad ${typeof timed} (${typeof timed === 'object' ? 'object' : String(timed)}) warns once and stays on a timed page`, (t) => {
        page.documentElement.setAttribute('data-dp-toasts', 'timed');
        assertStaysWithWarning(t, timed);
    });
}

test('a bad time on a message keeps it, also when a time is set for the site', (t) => {
    setToastTime(12000);
    assertStaysWithWarning(t, '8000');
});

test('setToastTime changes what true and a timed page use, not a message with its own number', (t) => {
    setToastTime(12000);
    assertClosesAfter(t, showOnClock(t), 12000);
    page.documentElement.setAttribute('data-dp-toasts', 'timed');
    assertClosesAfter(t, toast('Saved'), 12000);
    assertClosesAfter(t, toast('Saved', { timed: 2000 }), 2000);
});

test('setToastTime does not time a message by itself', async (t) => {
    setToastTime(1000);
    assert.equal(await stays(t), true);
});

test('setToastTime between two messages, and while one shows', (t) => {
    const first = showOnClock(t);
    setToastTime(9000);
    assertClosesAfter(t, toast('Saved', { timed: true }), 9000);
    assert.equal(isLeaving(first), false, 'it keeps the time it had');
    t.mock.timers.tick(DEFAULT_MS - 9000);
    assert.equal(isLeaving(first), true);
    setToastTime(null);
    assertClosesAfter(t, toast('Saved', { timed: true }), DEFAULT_MS);
});

test('setToastTime before the first toast of a page', async (t) => {
    const fresh = await import('../../src/js/toast.js?before-first');
    fresh.setToastTime(7000);
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    const item = fresh.toast('Saved', { timed: true });
    assertClosesAfter(t, item, 7000);
    await settle();
    item.parentNode?.remove();
});

test('the function gets the message text and is called once for each timed message', (t) => {
    const work = t.mock.fn((message) => message.length * 1000);
    setToastTime(work);
    const item = showOnClock(t, 'Saved', { tone: 'ok', timed: true });
    assert.deepEqual(
        work.mock.calls.map((call) => call.arguments),
        [['Saved']]
    );
    assertClosesAfter(t, item, 5000);
});

test('the function is not asked about a message that stays or brings its own time', (t) => {
    const work = t.mock.fn(() => 1000);
    setToastTime(work);
    toast('Saved');
    toast('Saved', { timed: false });
    toast('Saved', { timed: 2000 });
    toast('Failed', { timed: true, tone: 'danger' });
    toast('Removed', { timed: true, action: { label: 'Undo', onClick() {} } });
    page.documentElement.setAttribute('data-dp-toasts', 'stay');
    toast('Saved', { timed: true });
    assert.equal(work.mock.callCount(), 0);
});

for (const [what, work] of [
    [
        'throws',
        () => {
            throw new Error('sample');
        }
    ],
    ['gives text', () => '8000'],
    ['gives nothing', () => undefined],
    ['gives 0', () => 0],
    ['gives Infinity', () => Infinity],
    ['gives a promise', async () => 8000]
]) {
    test(`a function that ${what} warns once and it stays 30 seconds`, (t) => {
        const warn = t.mock.method(console, 'warn', () => {});
        setToastTime(work);
        const item = showOnClock(t);
        assert.equal(warn.mock.callCount(), 1);
        assertClosesAfter(t, item, DEFAULT_MS);
    });
}

for (const time of [undefined, '8000', 0, -5, NaN, Infinity, {}]) {
    test(`setToastTime(${typeof time === 'object' ? 'object' : String(time)}) warns and sets 30 seconds back`, (t) => {
        const warn = t.mock.method(console, 'warn', () => {});
        setToastTime(9000);
        setToastTime(time);
        assert.equal(warn.mock.callCount(), 1);
        assertClosesAfter(t, showOnClock(t), DEFAULT_MS);
    });
}

for (const [what, set, timed] of [
    ['a message', null, 2147483648],
    ['the site', 1e12, true],
    ['the function', () => Number.MAX_VALUE, true]
]) {
    test(`a time from ${what} too long for a timer keeps the message, with no warning`, async (t) => {
        const warn = t.mock.method(console, 'warn', () => {});
        setToastTime(set);
        const scheduled = t.mock.method(globalThis, 'setTimeout');
        const item = toast('Saved', { timed });
        assert.equal(scheduled.mock.calls.filter((call) => call.arguments[1] > 1000).length, 0, 'no timer');
        assert.equal(isLeaving(item), false);
        assert.equal(warn.mock.callCount(), 0);
    });
}

test('the longest time a timer holds is still counted', (t) => {
    assertClosesAfter(t, showOnClock(t, 'Saved', { timed: 2147483647 }), 2147483647);
});

test('setToastTime inside its own function leaves this message its time', (t) => {
    setToastTime(() => {
        setToastTime(20000);
        return 3000;
    });
    assertClosesAfter(t, showOnClock(t), 3000);
    assertClosesAfter(t, toast('Saved', { timed: true }), 20000);
});

test('a toast the function shows itself gets 30 seconds, and does not ask it again', (t) => {
    let inner;
    const work = t.mock.fn(() => {
        inner = toast('Working out', { timed: true });
        return 1000;
    });
    setToastTime(work);
    const outer = showOnClock(t);
    assert.equal(work.mock.callCount(), 1);
    assertClosesAfter(t, outer, 1000);
    t.mock.timers.tick(DEFAULT_MS - 1001);
    assert.equal(isLeaving(inner), false);
    t.mock.timers.tick(1);
    assert.equal(isLeaving(inner), true);
    toast('Saved', { timed: true });
    assert.equal(work.mock.callCount(), 2, 'the next message asks again');
});

test('the time given by a number stands still under the pointer, with focus and in a hidden tab', (t) => {
    const item = showOnClock(t, 'Saved', { timed: 2000 });
    const send = (type) => item.dispatchEvent(new Event(type));
    const setHidden = (hidden) => {
        page.hidden = hidden;
        page.dispatchEvent(new Event('visibilitychange'));
    };
    t.mock.timers.tick(500);
    send('pointerenter');
    send('focusin');
    setHidden(true);
    t.mock.timers.tick(60000);
    send('pointerleave');
    send('focusout');
    t.mock.timers.tick(60000);
    assert.equal(isLeaving(item), false, 'the tab is still hidden');
    setHidden(false);
    assertClosesAfter(t, item, 1500);
});

// One taken away by your own remove() is checked in the browser: this page's observer doesn't see it
test('a message hidden halfway by dp.hide() stops counting', async (t) => {
    const item = showOnClock(t, 'Saved', { timed: 2000 });
    t.mock.timers.tick(1000);
    await hide(item);
    await settle();
    item.removeAttribute('hidden'); // a clock still running would hide it again
    t.mock.timers.tick(5000);
    await settle();
    assert.equal(item.hasAttribute('hidden') || item.hasAttribute('data-dp-leaving'), false);
});

/* onClose. The stand-in observer doesn't see remove(), so tests tell it. */
const takeOut = (item) => {
    item.remove();
    watchers.forEach((watcher) => watcher.callback([{ removedNodes: [item] }]));
};
/** A toast that takes a while to leave, and the reasons its call was told */
function showTold(message = 'Saved', options = {}) {
    const told = [];
    const item = toast(message, { ...options, onClose: (reason) => told.push(reason) });
    return { item, told };
}
const makeSlowToLeave = (item) => {
    const motion = { playState: 'running', playbackRate: 1, timeline: page.timeline, effect: { getComputedTiming: () => ({ endTime: 20 }) } };
    motion.finished = new Promise((resolve) => setTimeout(() => resolve((motion.playState = 'finished')), 20));
    item.getAnimations = () => (item.hasAttribute('data-dp-leaving') ? [motion] : []);
};
const over = () => new Promise((resolve) => setTimeout(resolve, 120));

test('onClose gets close as the message starts to leave, once however often it is pressed', async () => {
    const { item, told } = showTold();
    makeSlowToLeave(item);
    closeOf(item).dispatchEvent(new Event('click'));
    assert.deepEqual([told.join(), isLeaving(item), item.hidden], ['close', true, false]);
    closeOf(item).dispatchEvent(new Event('click'));
    await hide(item);
    await over();
    assert.deepEqual(told, ['close']);
});

test('onClose gets action before the button runs its onClick', async () => {
    const order = [];
    const item = toast('Removed', { action: { label: 'Undo', onClick: () => order.push('undo') }, onClose: (reason) => order.push(reason) });
    await press(item.querySelector('.dp-toast-action'));
    assert.deepEqual(order, ['action', 'undo']);
});

test('onClose gets time as the message starts to leave', (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    const { item, told } = showTold('Saved', { timed: 2000 });
    makeSlowToLeave(item);
    t.mock.timers.tick(2000);
    assert.deepEqual([told.join(), isLeaving(item)], ['time', true]);
});

test('onClose gets code once dp.hide() has hidden it, not before', async () => {
    const { item, told } = showTold();
    makeSlowToLeave(item);
    const done = hide(item);
    hide(item);
    assert.deepEqual(told, []);
    await done;
    await over();
    assert.deepEqual(told, ['code']);
});

test('onClose gets code when the element is taken out', async () => {
    const { item, told } = showTold();
    takeOut(item);
    await settle();
    takeOut(item);
    assert.deepEqual(told, ['code']);
});

test('onClose does not run for a toast your code put elsewhere, until that one is gone', async () => {
    const { item, told } = showTold();
    page.body.append(item);
    watchers.forEach((watcher) => watcher.callback([{ removedNodes: [item] }]));
    await settle();
    assert.deepEqual(told, []);
    await hide(item);
    await settle();
    assert.deepEqual(told, ['code']);
});

test('the first reason counts: the time ends while dp.hide() already takes it away', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
    const { item, told } = showTold('Saved', { timed: 2000 });
    item.getAnimations = () => [];
    t.mock.timers.tick(1999);
    const done = hide(item);
    t.mock.timers.tick(1);
    await done;
    await settle();
    assert.deepEqual(told, ['code']);
});

test('a hiding that was called off leaves the reason to what closes it later', async () => {
    const { item, told } = showTold();
    makeSlowToLeave(item);
    const done = hide(item);
    item.removeAttribute('data-dp-leaving');
    await done;
    await press(closeOf(item));
    await over();
    assert.deepEqual(told, ['close']);
});

test('an onClose that throws is logged and the message still closes', async (t) => {
    const error = t.mock.method(console, 'error', () => {});
    const item = toast('Saved', {
        onClose: () => {
            throw new Error('sample');
        }
    });
    await press(closeOf(item));
    assert.equal(item.parentNode, null);
    assert.equal(error.mock.callCount(), 1);
    assert.equal(error.mock.calls[0].arguments.at(-1).message, 'sample');
});

for (const [what, onClose] of [
    ['a string', 'save'],
    ['a number', 0],
    ['false', false],
    ['an object', {}]
]) {
    test(`refuses ${what} as onClose`, () => {
        assert.throws(() => toast('Saved', { onClose }), { name: 'TypeError', message: /onClose to be a function/ });
        assert.equal(toasts().length, 0);
    });
}

for (const onClose of [undefined, null]) {
    test(`onClose ${onClose} is as if left out`, async () => {
        const item = toast('Saved', { onClose });
        await press(closeOf(item));
        assert.equal(item.parentNode, null);
    });
}

test('onClose may show another toast, also when it was the last one', async () => {
    const item = toast('First', { onClose: () => toast('Second') });
    await press(closeOf(item));
    assert.deepEqual([toasts().length, region().popoverOpen], [1, true]);
    const other = toast('Third', { onClose: () => toast('Fourth') });
    takeOut(other);
    await settle();
    assert.equal(toasts().length, 2);
});

test('a message inside something your code removed from the region is heard of too', async () => {
    const { item, told } = showTold();
    const wrapper = build(page, ['div']);
    wrapper.append(item);
    takeOut(wrapper);
    await settle();
    assert.deepEqual(told, ['code']);
});

/* ---------- id: one message that changes ---------- */

const { announce } = await import('../../src/js/status.js');
const words = (item) => item.querySelector('.dp-toast-text').textContent;
const buttonOf = (item) => item.querySelector('.dp-toast-action');
const undo = (onClick = () => {}) => ({ label: 'Undo', onClick });
/** Lets onClose calls be checked: each reason with the name of the message it was given with */
const reasons = () => {
    const heard = [];
    return { heard, as: (name) => (reason) => heard.push(`${name}: ${reason}`) };
};

test('a call with the id of a message on screen changes that message in its place', () => {
    const other = toast('Another');
    const item = toast('Uploading 1 of 3', { id: 'upload', action: { label: 'Stop', onClick() {} } });
    toast('Later');
    const same = toast('Uploaded', { id: 'upload', tone: 'ok' });
    assert.equal(same, item);
    assert.equal(toasts().length, 3);
    assert.deepEqual([...toasts()].map(words), ['Another', 'Done: Uploaded', 'Later']);
    assert.equal(same.className, 'dp-toast dp-toast--ok');
    assert.equal(buttonOf(same), null);
    assert.equal(other.className, 'dp-toast');
    const back = toast('Failed', { id: 'upload', action: undo() });
    assert.equal(back.className, 'dp-toast');
    assert.equal(words(back), 'Failed');
    assert.equal(buttonOf(back).textContent, 'Undo');
    assert.deepEqual(
        back.children.map((child) => child.className.split(' ').at(-1)),
        ['dp-toast-icon', 'dp-toast-text', 'dp-toast-action', 'dp-close']
    );
});

test('without an id every call adds a message, also with undefined or null', () => {
    toast('Saved');
    toast('Saved', { id: undefined });
    toast('Saved', { id: null });
    assert.equal(toasts().length, 3);
});

test('a number and the same text are one id, and it is not written into the page', () => {
    const item = toast('Removed', { id: 7041 });
    assert.equal(toast('Removed again', { id: '7041' }), item);
    const values = [item, ...item.descendants()].flatMap((element) => [...element.attributeMap.values()]);
    assert.equal(
        values.some((value) => value.includes('7041')),
        false
    );
});

for (const id of [{}, [], true, () => {}, Number.NaN, 10n]) {
    test(`refuses the id ${typeof id} ${String(id)}, and changes nothing`, () => {
        assert.throws(() => toast('Saved', { id: /** @type {any} */ (id) }), { name: 'TypeError', message: /toast\(\) needs id to be text or a number/ });
        assert.equal(toasts().length, 0);
    });
}

test('a message that is gone or already leaving is not changed: a new one comes', async () => {
    const first = toast('One', { id: 'upload' });
    await press(closeOf(first));
    const second = toast('Two', { id: 'upload' });
    assert.notEqual(second, first);
    second.setAttribute('data-dp-leaving', '');
    const third = toast('Three', { id: 'upload' });
    assert.notEqual(third, second);
    third.remove(); // your own code, before anything has noticed
    assert.notEqual(toast('Four', { id: 'upload' }), third);
});

test('the older call hears replaced once, after the change, and the newer one its own reason', async () => {
    const { heard, as } = reasons();
    const seen = [];
    const item = toast('Order removed', {
        id: 'removed',
        action: undo(),
        onClose: (reason) => {
            seen.push(words(item));
            as('first')(reason);
        }
    });
    toast('Another order removed', { id: 'removed', action: undo(), onClose: as('second') });
    assert.deepEqual(heard, ['first: replaced']);
    assert.deepEqual(seen, ['Another order removed']);
    await press(closeOf(item));
    assert.deepEqual(heard, ['first: replaced', 'second: close']);
});

test('Undo runs what the newest call gave', async () => {
    const pressed = [];
    const item = toast('One', { id: 'removed', action: undo(() => pressed.push('one')) });
    toast('Two', { id: 'removed', action: undo(() => pressed.push('two')) });
    await press(buttonOf(item));
    assert.deepEqual(pressed, ['two']);
});

test('an onClose that shows a message with its own id loses nothing and does not loop', async () => {
    const { heard, as } = reasons();
    let calls = 0;
    const onClose = (reason) => {
        calls += 1;
        assert.ok(calls < 10, 'an endless loop');
        heard.push(reason);
        if (reason === 'replaced') toast('From onClose', { id: 'upload', onClose });
    };
    const item = toast('One', { id: 'upload', onClose });
    assert.equal(toast('Two', { id: 'upload', onClose: as('two') }), item);
    assert.deepEqual([...toasts()].map(words), ['Two', 'From onClose'], 'the newer words are not written over');
    assert.deepEqual(heard, ['replaced']);
    for (const shown of toasts()) await press(closeOf(shown));
    assert.deepEqual(heard, ['replaced', 'two: close', 'close']);
});

test('after that, the id still names the message it changed', () => {
    const item = toast('One', { id: 'upload', onClose: () => toast('From onClose', { id: 'upload' }) });
    toast('Two', { id: 'upload' });
    assert.equal(toast('Three', { id: 'upload' }), item);
    assert.deepEqual([...toasts()].map(words), ['Three', 'From onClose']);
});

test('focus stays on the button when the new call has one, and goes to close when it has none', () => {
    const item = toast('One', { id: 'removed', action: undo() });
    const button = buttonOf(item);
    button.focus();
    toast('Two', { id: 'removed', action: { label: 'Put back', onClick() {} } });
    assert.equal(buttonOf(item), button);
    assert.equal(page.activeElement, button);
    toast('Three', { id: 'removed' });
    assert.equal(page.activeElement, closeOf(item));
});

/* ---------- id: the time ---------- */

/** A clock that only moves when told to */
const stopClock = (t) => t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 0 });

test('the time comes from the newest call and starts over', (t) => {
    stopClock(t);
    const item = toast('One', { id: 'upload', timed: 1000 });
    t.mock.timers.tick(900);
    toast('Two', { id: 'upload', timed: 2000 });
    t.mock.timers.tick(1900);
    assert.equal(isLeaving(item), false);
    t.mock.timers.tick(100);
    assert.equal(isLeaving(item), true);
});

test('a newer call that stays takes the time away', (t) => {
    stopClock(t);
    const item = toast('Saving', { id: 'save', timed: 1000 });
    toast('Removed', { id: 'save', action: undo() });
    t.mock.timers.tick(60_000);
    assert.equal(isLeaving(item), false);
});

for (const [held, enter, leave] of [
    ['points at', 'pointerenter', 'pointerleave'],
    ['has focus in', 'focusin', 'focusout']
]) {
    for (const before of [1000, undefined]) {
        test(`the time stays stopped while the visitor ${held} the message (the call before was ${before ? 'timed' : 'not'})`, (t) => {
            stopClock(t);
            const item = toast('One', { id: 'upload', timed: before });
            item.dispatchEvent(new Event(enter));
            toast('Two', { id: 'upload', timed: 1000 });
            t.mock.timers.tick(60_000);
            assert.equal(isLeaving(item), false);
            item.dispatchEvent(Object.assign(new Event(leave), { relatedTarget: null }));
            t.mock.timers.tick(1000);
            assert.equal(isLeaving(item), true);
        });
    }
}

test('a changed message the visitor chose to keep stays when its time is over, also when hovered later', (t) => {
    stopClock(t);
    const item = toast('One', { id: 'upload', timed: 1000 });
    page.documentElement.setAttribute('data-dp-toasts', 'stay');
    t.mock.timers.tick(1000);
    page.documentElement.removeAttribute('data-dp-toasts');
    item.dispatchEvent(new Event('pointerenter'));
    item.dispatchEvent(new Event('pointerleave'));
    t.mock.timers.tick(60_000);
    assert.equal(isLeaving(item), false);
});

/* ---------- id: what is read out ---------- */

/** Every message read out from now on */
function listenForSpeech() {
    announce('ready');
    const line = page.querySelector('[role="status"]');
    const said = [];
    let text = line.textContent;
    Object.defineProperty(line, 'textContent', {
        configurable: true,
        get: () => text,
        set: (value) => {
            text = value;
            if (value && value !== 'ready') said.push(value);
        }
    });
    return said;
}
/** The words of one moment are read together, just after it */
const pass = async (t, ms) => {
    await null;
    t.mock.timers.tick(ms);
    await null;
};

test('300 calls in 10 seconds are read three times at most, and the last words are read', async (t) => {
    stopClock(t);
    const said = listenForSpeech();
    for (let i = 0; i < 299; i += 1) {
        toast(`Uploading ${i + 1} of 300`, { id: 'upload' });
        await pass(t, 33);
    }
    toast('Uploaded', { id: 'upload', tone: 'ok' });
    await pass(t, 30_000);
    assert.ok(said.length <= 3, said.join(' | '));
    assert.equal(said[0], 'Uploading 1 of 300');
    assert.equal(said.at(-1), 'Done: Uploaded');
});

test('new words wait 5 seconds, a new tone does not, and the same words are not read again', async (t) => {
    stopClock(t);
    const said = listenForSpeech();
    toast('Uploading 1 of 3', { id: 'upload' });
    await pass(t, 100);
    toast('Uploading 2 of 3', { id: 'upload' });
    toast('Uploading 3 of 3', { id: 'upload' });
    await pass(t, 4880);
    assert.deepEqual(said, ['Uploading 1 of 3']);
    await pass(t, 200);
    await pass(t, 100); // the waiting words, then the moment in which they are read
    assert.deepEqual(said, ['Uploading 1 of 3', 'Uploading 3 of 3']);
    await pass(t, 6000);
    toast('Uploading 3 of 3', { id: 'upload' });
    await pass(t, 6000);
    assert.equal(said.length, 2);
    toast('No connection', { id: 'upload', tone: 'danger' });
    await pass(t, 200);
    assert.equal(said.at(-1), 'Error: No connection');
});

test('words that changed back before their turn are not read', async (t) => {
    stopClock(t);
    const said = listenForSpeech();
    toast('Online', { id: 'net' });
    await pass(t, 100);
    toast('Offline', { id: 'net' });
    toast('Online', { id: 'net' });
    await pass(t, 20_000);
    assert.deepEqual(said, ['Online']);
});

for (const [how, press_] of [
    ['the close button', closeOf],
    ['Undo', buttonOf]
]) {
    test(`words still waiting are not read once the visitor closed the message with ${how}`, async (t) => {
        stopClock(t);
        const said = listenForSpeech();
        const item = toast('One', { id: 'upload', action: undo() });
        await pass(t, 100);
        toast('Two', { id: 'upload', action: undo() });
        press_(item).dispatchEvent(new Event('click'));
        await pass(t, 20_000);
        assert.deepEqual(said, ['One']);
    });
}

test('words still waiting are read when the message closes by its time', async (t) => {
    stopClock(t);
    const said = listenForSpeech();
    toast('One', { id: 'upload' });
    await pass(t, 100);
    toast('Uploaded', { id: 'upload', timed: 1000 });
    await pass(t, 2000);
    await pass(t, 5000);
    await pass(t, 100);
    assert.deepEqual(said, ['One', 'Uploaded']);
});

test('words still waiting are dropped once a newer message has the id, however the older one went', async (t) => {
    stopClock(t);
    const said = listenForSpeech();
    toast('One', { id: 'upload' });
    await pass(t, 100);
    toast('Old', { id: 'upload', timed: 1000 });
    await pass(t, 2000);
    toast('New', { id: 'upload' });
    await pass(t, 200);
    await pass(t, 20_000);
    assert.deepEqual(said, ['One', 'New']);
});

test('words of two ids that wait into the same moment are read together', async (t) => {
    stopClock(t);
    const said = listenForSpeech();
    toast('First 1', { id: 'first' });
    await pass(t, 1);
    toast('Second 1', { id: 'second' });
    await pass(t, 200);
    toast('First done', { id: 'first' });
    toast('Second done', { id: 'second' });
    for (let ms = 0; ms < 6000; ms += 1) {
        await pass(t, 1);
    }
    assert.equal(said.at(-1), 'First done\nSecond done');
});

test('of one message only the newest words of a moment are read', async (t) => {
    stopClock(t);
    const said = listenForSpeech();
    toast('Uploading 1 of 3', { id: 'upload' });
    await pass(t, 10);
    toast('Uploaded', { id: 'upload', tone: 'ok' });
    await pass(t, 200);
    assert.deepEqual(said, ['Done: Uploaded']);
});

test('messages your code moved and then removed leave nothing listening on the page', async (t) => {
    const signals = [];
    const listen = page.addEventListener.bind(page);
    t.mock.method(page, 'addEventListener', (type, listener, options) => {
        if (type === 'visibilitychange') signals.push(options.signal);
        listen(type, listener, options);
    });
    const box = page.createElement('div');
    page.body.append(box);
    for (let i = 0; i < 100; i += 1) {
        const item = toast(`Sample ${i}`, { id: i });
        box.append(item);
        watchers.forEach((watcher) => watcher.callback([{ removedNodes: [item] }]));
        item.remove();
        // the region's observer does not see into the box: only what watches the page hears of it
        watchers.slice(1).forEach((watcher) => watcher.callback([]));
    }
    await settle();
    assert.equal(signals.length, 100);
    assert.equal(signals.filter((signal) => !signal.aborted).length, 0);
    box.remove();
});

test('an empty id is as left out: each call adds its own message', () => {
    assert.notEqual(toast('One thing', { id: '' }), toast('Another thing', { id: '' }));
    assert.equal(toasts().length, 2);
});

test('the error for an id that is NaN says NaN', () => {
    assert.throws(() => toast('Saved', { id: Number.NaN }), { name: 'TypeError', message: /and got NaN$/ });
});

test('a message that closed is not changed again, even when your code shows its element', async () => {
    const item = toast('One', { id: 'upload' });
    await press(closeOf(item));
    item.hidden = false;
    item.removeAttribute('data-dp-leaving');
    region().append(item);
    assert.notEqual(toast('Two', { id: 'upload' }), item);
});
