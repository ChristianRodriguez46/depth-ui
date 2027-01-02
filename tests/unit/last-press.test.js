import { beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';

/** What the page would tell the library, by the name of the event */
const tell = {};
globalThis.document = { addEventListener: (type, listener) => (tell[type] = listener) };
const { forgetPress, isVisitorIn, startPresses } = await import('../../src/js/last-press.js');
startPresses();

const page = { activeElement: null };
const button = { closest: () => button };
const text = { closest: () => null };
/** A note with the button in it, and one beside it */
const note = { ownerDocument: page, contains: (node) => node === button };
const other = { ownerDocument: page, contains: () => false };
const press = (target, isTrusted = true) => tell.click({ target, isTrusted });

beforeEach(() => press(text));

test('a pressed button counts for what holds it, also without focus', () => {
    assert.equal(isVisitorIn(note), false);
    press(button);
    assert.equal(isVisitorIn(note), true);
    assert.equal(isVisitorIn(other), false);
});

test('focus that moves on ends it', () => {
    press(button);
    tell.focusin();
    assert.equal(isVisitorIn(note), false);
});

test('a press on something else ends it', () => {
    press(button);
    press(text);
    assert.equal(isVisitorIn(note), false);
});

test("a script's own click counts for nothing", () => {
    press(button, false);
    assert.equal(isVisitorIn(note), false);
});

test('a press counts once, and only what it closed forgets it', () => {
    press(button);
    forgetPress(other);
    assert.equal(isVisitorIn(note), true);
    forgetPress(note);
    assert.equal(isVisitorIn(note), false);
});

test('focus counts as before', () => {
    page.activeElement = button;
    assert.equal(isVisitorIn(note), true);
    page.activeElement = null;
});
