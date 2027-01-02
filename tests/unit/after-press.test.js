/* Waiting for a press to end, however it ends. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';
import { fakePage } from './dom.js';
import { afterPress, watchMouse } from '../../src/js/after-press.js';

for (const end of ['mouseup', 'dragend', 'contextmenu']) {
    test(`what waits for a press runs when it ends with ${end}, each once`, async () => {
        const page = fakePage();
        watchMouse(page);
        watchMouse(page);
        const ran = [];
        const left = { ownerDocument: page };
        page.dispatchEvent(new Event('mousedown'));
        afterPress(left, () => ran.push('first'));
        afterPress(left, () => ran.push('second'));
        assert.deepEqual(ran, []);
        page.dispatchEvent(new Event(end));
        assert.deepEqual(ran, [], 'the click of the press comes first');
        await wait(10);
        assert.deepEqual(ran, ['first', 'second']);
        afterPress(left, () => ran.push('at once'));
        page.dispatchEvent(new Event('mouseup'));
        await wait(10);
        assert.deepEqual(ran, ['first', 'second', 'at once']);
    });
}

test('what still has focus is not waited for, so a native popup cannot hold its message', () => {
    const page = fakePage();
    watchMouse(page);
    const focused = { ownerDocument: page };
    page.activeElement = focused;
    page.dispatchEvent(new Event('mousedown'));
    const ran = [];
    afterPress(focused, () => ran.push('at once'));
    assert.deepEqual(ran, ['at once']);
    page.dispatchEvent(new Event('mouseup'));
});
