import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage } from './dom.js';

const document = fakePage();
const { announce, startStatus } = await import('../../src/js/status.js');

const line = () => document.getElementById('dp-status');
const wait = () => new Promise((resolve) => setTimeout(resolve, 150));

test('the first message waits until the new line is on the page', async () => {
    announce('Loading the menu');
    assert.equal(line().textContent, '', 'empty at first, so screen readers notice the change');
    await wait();
    assert.equal(line().textContent, 'Loading the menu');
});

test('a new message is said at once', () => {
    startStatus();
    announce('Saved');
    announce('Sent');
    assert.equal(line().textContent, 'Sent');
});

test('the same message twice is said twice', async () => {
    announce('Saved');
    assert.equal(line().textContent, 'Saved');
    announce('Saved');
    assert.equal(line().textContent, '', 'emptied, so the repeat counts as a change');
    await wait();
    assert.equal(line().textContent, 'Saved');
});

test('a message waiting to be said is replaced by a newer one', async () => {
    announce('Sent');
    announce('Sent');
    announce('Failed');
    await wait();
    assert.equal(line().textContent, 'Failed');
});

/** A modal dialog with a button in it, open and focused, as showModal() leaves it. */
function openDialog() {
    const dialog = document.createElement('dialog');
    const button = document.createElement('button');
    dialog.append(button);
    document.body.append(dialog);
    dialog.showModal();
    button.focus();
    return dialog;
}

const lineOf = (host) => host.children.find((child) => child.getAttribute('role') === 'status');

test('an open modal dialog gets its own line as it opens', () => {
    startStatus();
    const dialog = openDialog();
    assert.ok(lineOf(dialog), 'the dialog has a status line before any message');
    dialog.close();
    dialog.remove();
});

test('while a modal dialog is open, messages are read from inside it', async () => {
    announce('Before');
    const dialog = openDialog();
    announce('Saved');
    assert.equal(lineOf(dialog).textContent, 'Saved', 'the dialog line was ready, so the message goes in at once');
    assert.equal(line().textContent, 'Before', 'the line in <body>, which is inert now, is left alone');
    dialog.close();
    dialog.remove();
    await wait();
});

test('a message said just before its dialog closes is said again in <body>', async () => {
    const dialog = openDialog();
    announce('Sent');
    dialog.close();
    dialog.remove();
    document.body.focus();
    await wait();
    assert.equal(line().textContent, 'Sent');
    assert.equal(lineOf(dialog).textContent, '', 'the closed dialog keeps no old message');
});

test('after the dialog closes, messages go back to <body>', () => {
    announce('Back');
    assert.equal(line().textContent, 'Back');
});
