import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage } from './dom.js';

const document = fakePage();
const { settled, hide } = await import('../../src/js/motion.js');

/** A stand-in for one running animation: it ends when finish() is called. */
function running({ endTime = 200, timeline = document.timeline } = {}) {
    let finish;
    const finished = new Promise((resolve) => (finish = resolve));
    return { timeline, effect: { getComputedTiming: () => ({ endTime }) }, finished, finish };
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
    part.animations = [{ ...running(), finished: Promise.reject(new DOMException('cancelled', 'AbortError')) }];
    await assert.doesNotReject(settled(part));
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

test('hide marks the element as leaving and inert, then hides it', async () => {
    const notice = document.createElement('div');
    document.body.append(notice);
    const leaving = running();
    notice.animations = [leaving];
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
    assert.equal(stand.isConnected, false);
});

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
