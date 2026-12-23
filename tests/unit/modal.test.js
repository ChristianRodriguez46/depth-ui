import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage } from './dom.js';

const document = fakePage();
const { behindModal, watchModals } = await import('../../src/js/effects/modal.js');

test('a loop rests only behind an open modal dialog, never inside it', () => {
    const outside = document.createElement('div');
    const dialog = document.createElement('dialog');
    const inside = document.createElement('div');
    dialog.append(inside);
    document.body.append(outside, dialog);

    assert.equal(behindModal(outside), false, 'no dialog open');
    dialog.showModal();
    assert.equal(behindModal(outside), true);
    assert.equal(behindModal(inside), false, 'a loop inside the dialog goes on');
    dialog.close();
    assert.equal(behindModal(outside), false, 'goes on after the dialog closes');
});

test('watchModals hears a dialog open and close, and stops when asked', () => {
    const dialog = document.createElement('dialog');
    document.body.append(dialog);
    let heard = 0;
    const stop = watchModals(() => (heard += 1));
    dialog.showModal();
    dialog.close();
    assert.equal(heard, 2);
    stop();
    dialog.showModal();
    assert.equal(heard, 2, 'nothing after stop()');
});
