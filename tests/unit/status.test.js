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
