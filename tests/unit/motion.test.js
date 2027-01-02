import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build, fakePage } from './dom.js';

const document = fakePage();
const { settled, hide } = await import('../../src/js/motion.js');

/** A stand-in for one running animation: it ends when finish() is called, and cancel() replaces nothing. */
function running({ endTime = 200, timeline = document.timeline, playState = 'running', playbackRate = 1 } = {}) {
    let finish;
    let fail;
    const finished = new Promise((resolve, reject) => ((finish = resolve), (fail = reject)));
    const animation = { timeline, playState, playbackRate, currentTime: 0, effect: { getComputedTiming: () => ({ endTime }) }, finished };
    animation.finish = () => ((animation.playState = 'finished'), finish());
    animation.cancel = () => ((animation.playState = 'idle'), fail(new DOMException('cancelled', 'AbortError')));
    return animation;
}

/* The leaving motion of an element: it starts once data-dp-leaving is set */
function leavesWith(element, motion, already = []) {
    element.getAnimations = () => [...already, ...(element.hasAttribute('data-dp-leaving') ? [motion] : [])];
}

const pending = (promise) => Promise.race([promise.then(() => 'settled'), new Promise((resolve) => setTimeout(() => resolve('pending'), 20))]);

test('settled ends at once when nothing moves', async () => {
    assert.equal(await pending(settled(document.createElement('div'))), 'settled');
});

test('settled waits for a motion that ends, and only that one', async () => {
    const part = document.createElement('div');
    const closing = running();
    part.animations = [closing, running({ endTime: Infinity }), running({ timeline: { scroll: true } })];
    const done = settled(part);
    assert.equal(await pending(done), 'pending', 'waits for the closing motion');
    closing.finish();
    assert.equal(await pending(done), 'settled', 'a loop and a scroll-driven animation are not waited for');
});

test('settled does not reject when a motion is cancelled', async () => {
    const part = document.createElement('div');
    const motion = running();
    part.animations = [motion];
    const done = settled(part);
    motion.cancel();
    await assert.doesNotReject(done);
});

test('settled waits for the motion that replaces a cancelled one', async () => {
    const part = document.createElement('div');
    const first = running();
    const second = running();
    part.animations = [first];
    const done = settled(part);
    part.animations = [second];
    first.cancel();
    assert.equal(await pending(done), 'pending');
    second.finish();
    assert.equal(await pending(done), 'settled');
});

test('settled does not wait for paused or stopped motion', async () => {
    const part = document.createElement('div');
    part.animations = [running({ playState: 'paused' }), running({ playbackRate: 0 })];
    assert.equal(await pending(settled(part)), 'settled');
});

test('settled gives up on motion paused on the way', async () => {
    const part = document.createElement('div');
    const countdown = running({ endTime: 10 });
    part.animations = [countdown];
    const done = settled(part);
    countdown.playState = 'paused';
    await done;
});

test('settled ends when the tab is hidden on the way', async () => {
    const part = document.createElement('div');
    part.animations = [running()];
    const done = settled(part);
    document.hidden = true;
    try {
        document.dispatchEvent(new Event('visibilitychange'));
        assert.equal(await pending(done), 'settled');
    } finally {
        document.hidden = false;
    }
});

test('settled ends at once in a hidden tab', async () => {
    const part = document.createElement('div');
    part.animations = [running()];
    document.hidden = true;
    try {
        assert.equal(await pending(settled(part)), 'settled');
    } finally {
        document.hidden = false;
    }
});

for (const wrong of [undefined, null, '', 'div', 42, {}, [], () => {}]) {
    test(`settled and hide refuse ${JSON.stringify(wrong) ?? String(wrong)}`, async () => {
        await assert.rejects(settled(/** @type {any} */ (wrong)), TypeError);
        await assert.rejects(hide(/** @type {any} */ (wrong)), TypeError);
    });
}

for (const options of [null, 'subtree', 42]) {
    test(`settled and hide take ${JSON.stringify(options)} as no options`, async () => {
        const notice = document.createElement('div');
        const close = document.createElement('button');
        notice.append(close);
        document.body.append(notice);
        close.focus();
        await assert.doesNotReject(settled(notice, /** @type {any} */ (options)));
        await hide(notice, /** @type {any} */ (options));
        assert.equal(notice.hidden, true);
        assert.equal(document.activeElement.textContent, '');
    });
}

test('hide marks the element as leaving and inert, then hides it', async () => {
    const notice = document.createElement('div');
    document.body.append(notice);
    const leaving = running();
    leavesWith(notice, leaving);
    const done = hide(notice);
    assert.equal(notice.hasAttribute('data-dp-leaving'), true);
    assert.equal(notice.inert, true);
    assert.equal(notice.hidden, false, 'still shown while it leaves');
    leaving.finish();
    await done;
    assert.equal(notice.hidden, true);
    assert.equal(notice.hasAttribute('data-dp-leaving'), false);
    assert.equal(notice.inert, false, 'usable again once shown again');
    assert.equal(notice.isConnected, true, "the author's element stays in the page");
});

test('hide moves focus to a spot where the element was, which goes once focus moves on', async () => {
    const notice = document.createElement('div');
    const close = document.createElement('button');
    const after = document.createElement('p');
    notice.append(close);
    document.body.append(notice, after);
    close.focus();
    await hide(notice, { said: 'Message dismissed' });
    const stand = document.activeElement;
    assert.notEqual(stand, close);
    assert.equal(stand.textContent, 'Message dismissed');
    assert.equal(stand.tabIndex, -1);
    assert.equal(stand.parentNode.childNodes.indexOf(stand), stand.parentNode.childNodes.indexOf(notice) + 1, 'right after the element');
    stand.dispatchEvent(new Event('blur'));
    assert.equal(stand.isConnected, true, 'stays when only the window lost focus');
    document.body.focus();
    stand.dispatchEvent(new Event('blur'));
    assert.equal(stand.isConnected, false);
});

test('hide does not wait for motion that was already running', async () => {
    const toast = document.createElement('div');
    leavesWith(toast, running({ playState: 'paused' }), [running({ endTime: 8000 })]);
    document.body.append(toast);
    assert.equal(await pending(hide(toast)), 'settled');
    assert.equal(toast.hidden, true);
});

test('hide twice waits once, for the same motion', async () => {
    const notice = document.createElement('div');
    const motion = running();
    leavesWith(notice, motion);
    const first = hide(notice);
    const second = hide(notice);
    assert.equal(await pending(second), 'pending');
    motion.finish();
    await Promise.all([first, second]);
    assert.equal(notice.hidden, true);
});

test('removing data-dp-leaving calls hide off, and inert goes back to what it was', async () => {
    for (const inert of [false, true]) {
        const notice = document.createElement('div');
        notice.inert = inert;
        const motion = running();
        leavesWith(notice, motion);
        const done = hide(notice);
        notice.removeAttribute('data-dp-leaving');
        motion.cancel();
        await done;
        assert.equal(notice.hidden, false);
        assert.equal(notice.inert, inert);
    }
});

test('hide called off and started again hides once, when the later motion ends', async () => {
    const notice = document.createElement('div');
    const first = running();
    leavesWith(notice, first);
    const called = hide(notice);
    notice.removeAttribute('data-dp-leaving');
    const second = running();
    leavesWith(notice, second);
    const again = hide(notice);
    first.cancel();
    await called;
    assert.equal(notice.hidden, false);
    second.finish();
    await again;
    assert.equal(notice.hidden, true);
    assert.equal(notice.inert, false);
});

for (const [kind, open, isOpen] of [
    ['dialog', (part) => part.showModal(), (part) => part.open],
    ['popover', (part) => part.showPopover(), (part) => part.popoverOpen]
]) {
    test(`hide closes a ${kind} and never sets hidden on it`, async () => {
        const part = document.createElement(kind === 'dialog' ? 'dialog' : 'div');
        if (kind === 'popover') part.setAttribute('popover', '');
        const close = document.createElement('button');
        part.append(close);
        document.body.append(part);
        open(part);
        close.focus();
        await hide(part, { said: 'Closed' });
        assert.equal(Boolean(isOpen(part)), false);
        assert.equal(part.hidden, false);
        assert.equal(part.inert, false);
        assert.equal(part.hasAttribute('data-dp-leaving'), false);
        assert.equal(document.activeElement.textContent, 'Closed', 'the fake browser returns no focus, so the spot takes it');
        await hide(part);
        assert.equal(part.hidden, false, 'already closed: left alone');
    });
}

test('hide closes a modal dialog inside the element, so the page stays usable, then places the focus spot', async () => {
    const section = build(document, ['div', {}, ['dialog', {}, ['button']]]);
    document.body.append(section);
    const dialog = section.querySelector('dialog');
    dialog.showModal();
    section.querySelector('button').focus();
    const motion = running();
    leavesWith(section, motion);
    const done = hide(section, { said: 'Closed' });
    assert.equal(dialog.open, true, 'leaves with its content');
    assert.equal(document.activeElement.localName, 'button', 'outside a modal nothing can take focus yet');
    motion.finish();
    await done;
    assert.equal(dialog.open, false);
    assert.equal(section.hidden, true);
    assert.equal(document.activeElement.textContent, 'Closed');
});

for (const [what, tree, item, after] of [
    ['a table cell', ['div', {}, ['table', {}, ['tbody', {}, ['tr', {}, ['td', { id: 'x' }, ['button']]]]]], 'x', 'table'],
    ['a term in a wrapped list', ['div', {}, ['dl', {}, ['div', {}, ['dt', { id: 'x' }, ['button']]]]], 'x', 'dl']
]) {
    test(`hide puts the focus spot where a span is allowed, for ${what}`, async () => {
        const root = build(document, tree);
        document.body.append(root);
        const part = root.querySelector(`#${item}`);
        part.querySelector('button').focus();
        await hide(part);
        const spot = document.activeElement;
        const siblings = spot.parentNode.childNodes;
        assert.equal(siblings[siblings.indexOf(spot) - 1].localName, after);
    });
}

test('hide leaves focus alone when it was somewhere else', async () => {
    const notice = document.createElement('div');
    const elsewhere = document.createElement('button');
    document.body.append(notice, elsewhere);
    elsewhere.focus();
    await hide(notice, { said: 'Message dismissed' });
    assert.equal(document.activeElement, elsewhere);
});

for (const said of ['<img src=x onerror=alert(1)>', 'javascript:alert(1)', '😀 مرحبا', ' ', 'x'.repeat(5000), 7, null]) {
    test(`hide says ${JSON.stringify(said).slice(0, 40)} as plain text`, async () => {
        const notice = document.createElement('div');
        const close = document.createElement('button');
        notice.append(close);
        document.body.append(notice);
        close.focus();
        await hide(notice, { said: /** @type {any} */ (said) });
        assert.equal(document.activeElement.textContent, String(said ?? ''));
        assert.deepEqual(document.activeElement.innerHTMLWrites, []);
    });
}

/* The focused element after the item marked x is hidden with its button focused */
async function focusAfterHiding(tree) {
    const root = build(document, tree);
    document.body.replaceChildren(root);
    const item = root.querySelector('#x');
    (item.querySelector('#held') ?? item.querySelector('button')).focus();
    await hide(item);
    return { root, now: document.activeElement };
}

const row = (name, ...more) => ['li', { id: name }, ['button', { id: `${name}-edit` }], ['button', { id: `${name}-remove` }], ...more];

for (const [what, tree, wanted] of [
    ['the next item', ['ul', {}, row('a'), row('x'), row('c')], 'c-edit'],
    ['the previous item when it was the last in the list', ['ul', {}, row('a'), row('x')], 'a-edit'],
    ['past a hidden item', ['ul', {}, row('x'), ['li', { hidden: '' }, ['button']], row('c')], 'c-edit'],
    [
        'the next table row',
        ['table', {}, ['tbody', {}, ['tr', { id: 'x' }, ['td', {}, ['button']]]], ['tbody', {}, ['tr', {}, ['td', {}, ['button', { id: 'n' }]]]]],
        'n'
    ],
    ['the next card of a grid', ['div', { class: 'dp-grid' }, ['div', { id: 'x' }, ['button']], ['div', {}, ['a', { id: 'n', href: '#' }]]], 'n'],
    ['the next chip of a row', ['div', { class: 'dp-chips' }, ['span', { id: 'x' }, ['button']], ['span', {}, ['button', { id: 'n' }]]], 'n'],
    [
        "the next chip's remove button, not its link",
        [
            'ul',
            { class: 'dp-chips' },
            ['li', { id: 'x' }, ['button', { 'data-dp-dismiss': '' }]],
            ['li', {}, ['a', { href: '#' }], ['button', { id: 'n', 'data-dp-dismiss': '' }]]
        ],
        'n'
    ],
    [
        "the field's input after its last chip",
        ['div', { class: 'dp-field' }, ['h2'], ['ul', { class: 'dp-chips' }, ['li', { id: 'x' }, ['button']]], ['input', { id: 'n' }]],
        'n'
    ],
    ['what holds a row of chips that is left empty', ['section', { id: 'n' }, ['ul', { class: 'dp-chips' }, ['li', { id: 'x' }, ['button']]], ['p']], 'n'],
    ['a neighbor with nothing to press', ['ul', {}, ['li', { id: 'x' }, ['button']], ['li', { id: 'n' }]], 'n'],
    ['the heading above the list after the last one', ['section', {}, ['h2', { id: 'n' }], ['ul', {}, row('x')]], 'n'],
    ['the list itself with no heading', ['section', {}, ['ul', { id: 'n' }, row('x')]], 'n'],
    ['no heading from outside the section', ['div', {}, ['h2'], ['section', {}, ['ul', { id: 'n' }, row('x')]]], 'n']
]) {
    test(`hide moves focus to ${what}`, async () => {
        const { now } = await focusAfterHiding(tree);
        assert.equal(now.id, wanted);
    });
}

test('hide picks the same control in the next item', async () => {
    const list = build(document, ['ul', {}, row('x'), row('b')]);
    document.body.replaceChildren(list);
    list.querySelector('#x-remove').focus();
    await hide(list.querySelector('#x'));
    assert.equal(document.activeElement.id, 'b-remove');
});

const dismissButton = (id) => ['button', { id, 'data-dp-dismiss': 'x' }];
for (const [what, item, next] of [
    ["the next item's, though a link stands in its place", [dismissButton('held')], [['a', { href: '#' }], dismissButton('n')]],
    ['the control in the same place if the next item has none', [['button'], dismissButton('held')], [['button'], ['button', { id: 'n' }]]],
    ['the second from the second', [dismissButton('first'), dismissButton('held')], [dismissButton('other'), dismissButton('n')]]
]) {
    test(`hide goes from a dismiss button to ${what}`, async () => {
        const list = build(document, ['ul', {}, ['li', { id: 'x' }, ...item], ['li', {}, ...next]]);
        document.body.replaceChildren(list);
        list.querySelector('#held').focus();
        await hide(list.querySelector('#x'));
        assert.equal(document.activeElement.id, 'n');
    });
}

test('hide says where it went through the status line', async () => {
    const list = build(document, ['ul', {}, row('x'), row('b')]);
    document.body.replaceChildren(list);
    list.querySelector('#x-edit').focus();
    await hide(list.querySelector('#x'), { said: 'Item removed' });
    await new Promise((resolve) => setTimeout(resolve, 150));
    assert.equal(document.getElementById('dp-status').textContent, 'Item removed');
});

test('hide leaves focus alone in a list when it was outside the item', async () => {
    const list = build(document, ['ul', {}, row('x'), row('b')]);
    document.body.replaceChildren(list);
    list.querySelector('#b-edit').focus();
    await hide(list.querySelector('#x'));
    assert.equal(document.activeElement.id, 'b-edit');
});

for (const show of ['show', 'showModal']) {
    test(`hide leaves an item holding a dialog opened with ${show}() for the next one`, async () => {
        const list = build(document, ['ul', {}, ['li', { id: 'x' }, ['button'], ['dialog', {}, ['button', { id: 'held' }]]], row('b')]);
        document.body.replaceChildren(list);
        const dialog = list.querySelector('dialog');
        dialog[show]?.call(dialog);
        list.querySelector('#held').focus();
        await hide(list.querySelector('#x'));
        assert.match(document.activeElement.id, /^b-/);
    });
}

/* dp:close: an element that was hidden says so */
function watchClose(element) {
    const heard = [];
    element.addEventListener('dp:close', (event) =>
        heard.push({
            reason: event.detail.reason,
            bubbles: event.bubbles,
            cancelable: event.cancelable,
            hidden: element.hidden,
            leaving: element.hasAttribute('data-dp-leaving'),
            focus: document.activeElement.textContent
        })
    );
    return heard;
}

function addPart(attributes = {}, tag = 'div') {
    const part = build(document, [tag, attributes, ['button', {}, 'Close']]);
    document.body.replaceChildren(part);
    return part;
}

test('an element that was hidden sends dp:close, once it is hidden and focus has moved on', async () => {
    const part = addPart();
    part.querySelector('button').focus();
    const heard = watchClose(part);
    await hide(part, { said: 'Gone' });
    assert.deepEqual(heard, [{ reason: 'code', bubbles: true, cancelable: false, hidden: true, leaving: false, focus: 'Gone' }]);
});

test('hide() twice, and again once it is hidden, sends one dp:close', async () => {
    const part = addPart();
    const heard = watchClose(part);
    await Promise.all([hide(part), hide(part)]);
    await hide(part);
    assert.equal(heard.length, 1);
});

test('no dp:close for an element that was hidden before', async () => {
    const part = addPart({ hidden: '' });
    const heard = watchClose(part);
    await hide(part);
    assert.equal(heard.length, 0);
});

test('no dp:close when the hiding is called off', async () => {
    const part = addPart();
    const motion = running();
    leavesWith(part, motion);
    const heard = watchClose(part);
    const done = hide(part);
    part.removeAttribute('data-dp-leaving');
    motion.finish();
    await done;
    assert.equal(heard.length, 0);
});

for (const [what, attributes, tag] of [
    ['a dialog, which has close', { open: '' }, 'dialog'],
    ['a popover, which has toggle', { popover: '' }, 'div'],
    ['a message of dp.toast(), which tells its own call', { class: 'dp-toasts' }, 'section']
]) {
    test(`no dp:close from ${what}`, async () => {
        const wrapper = addPart(attributes, tag);
        // dp.toast() puts its messages in a region, so the one hidden is inside it
        const part = wrapper.classList.contains('dp-toasts') ? build(document, ['div', { class: 'dp-toast' }]) : wrapper;
        if (part !== wrapper) wrapper.append(part);
        const heard = watchClose(part);
        await hide(part);
        assert.equal(heard.length, 0);
    });
}

test('a toast written as HTML sends dp:close, as any element does', async () => {
    const part = addPart({ class: 'dp-toast' });
    const heard = watchClose(part);
    await hide(part);
    assert.equal(heard.length, 1);
});
