/* The show password button and the character counter, with their bad input. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';
import { build, fakePage } from './dom.js';
import { startFields } from '../../src/js/field.js';

/** A page with one field, started. The control gets the given value and type. */
function fieldPage({ control = { maxlength: '60' }, value = '', counter = true, dir = '' } = {}) {
    const document = fakePage();
    const field = build(document, [
        'div',
        { class: 'dp-field' },
        ['input', control],
        ...(counter ? [['p', { class: 'dp-field-count' }, 'Up to 60 characters']] : [])
    ]);
    if (dir) {
        document.documentElement.setAttribute('dir', dir);
    }
    document.body.append(field);
    const [input, count] = field.children;
    input.value = value;
    input.type = control.type ?? 'text';
    startFields(document);
    return { document, input, count };
}

/* The stand-in page does not bubble, so events go to the page with their target set */
function send(element, type) {
    const event = new Event(type, { cancelable: true });
    Object.defineProperty(event, 'target', { value: element });
    element.ownerDocument.dispatchEvent(event);
    return event;
}

/** The last thing read out, once the status line has had time to get its text. */
async function heard(document) {
    await wait(150);
    return document.getElementById('dp-status')?.textContent ?? '';
}

async function type(input, value) {
    input.value = value;
    send(input, 'input');
}

test('the counter starts with the count and says nothing', async () => {
    const { document, count } = fieldPage({ value: 'Hello' });
    assert.equal(count.textContent, '5 / 60');
    assert.equal(await heard(document), '');
});

test('it speaks only when a threshold is newly reached', async () => {
    const { document, input, count } = fieldPage();
    await type(input, 'x'.repeat(30));
    assert.equal(count.textContent, '30 / 60');
    assert.equal(await heard(document), '');
    await type(input, 'x'.repeat(50));
    assert.equal(await heard(document), '10 characters left');
    document.getElementById('dp-status').textContent = '';
    await type(input, 'x'.repeat(55));
    assert.equal(await heard(document), '', 'not again on the next key');
    await type(input, 'x'.repeat(59));
    await type(input, 'x'.repeat(60));
    assert.equal(await heard(document), 'No characters left');
});

test('pasted text that jumps past the thresholds is said once', async () => {
    const { document, input, count } = fieldPage();
    await type(input, 'x'.repeat(75));
    assert.equal(count.textContent, '75 / 60');
    assert.equal(count.hasAttribute('data-dp-over'), true);
    assert.equal(await heard(document), '15 characters over the limit');
});

test('a value already over the limit is marked from the start, quietly', async () => {
    const { document, input, count } = fieldPage({ value: 'x'.repeat(61) });
    assert.equal(count.textContent, '61 / 60');
    assert.equal(count.hasAttribute('data-dp-over'), true);
    assert.equal(await heard(document), '');
    await type(input, 'x');
    assert.equal(count.hasAttribute('data-dp-over'), false);
});

test('without a usable maxlength the text in the page stays', () => {
    for (const control of [{}, { maxlength: '' }, { maxlength: 'many' }, { maxlength: '-4' }, { maxlength: '2.5' }]) {
        const { input, count } = fieldPage({ control, value: 'abc' });
        send(input, 'input');
        assert.equal(count.textContent, 'Up to 60 characters', JSON.stringify(control));
    }
});

test('a maxlength without a counter does nothing and breaks nothing', () => {
    const { input } = fieldPage({ counter: false });
    assert.doesNotThrow(() => send(input, 'input'));
});

test('a counter outside a field does nothing', () => {
    const document = fakePage();
    const count = build(document, ['p', { class: 'dp-field-count' }, 'Alone']);
    document.body.append(count);
    startFields(count);
    assert.equal(count.textContent, 'Alone');
});

test('the count stays in the same order on a right to left page', () => {
    const { count } = fieldPage({ value: 'שלום', dir: 'rtl' });
    assert.equal(count.textContent, '4 / 60');
    assert.equal(count.getAttribute('dir'), 'ltr');
});

test('markup in the value is counted and never written as HTML', () => {
    const { count } = fieldPage({ value: '<img src=x onerror=alert(1)>' });
    assert.equal(count.textContent, '28 / 60');
    assert.deepEqual(count.innerHTMLWrites, []);
});

test('reset counts again', async () => {
    const { input, count } = fieldPage({ value: 'abcdef' });
    const form = input.ownerDocument.createElement('form');
    input.ownerDocument.body.append(form);
    form.append(input.parentNode);
    input.value = '';
    send(form, 'reset');
    await wait(10);
    assert.equal(count.textContent, '0 / 60');
});

/** A password input with its button, inside a form. */
function passwordPage({ disabled = false } = {}) {
    const document = fakePage();
    const form = build(document, [
        'form',
        {},
        ['div', { class: 'dp-input-group' }, ['input', {}], ['button', { 'data-dp-password-toggle': '', 'aria-pressed': 'false' }, 'Show']]
    ]);
    document.body.append(form);
    const [input, button] = form.children[0].children;
    Object.assign(input, { type: 'password', value: 'sample-pass', disabled });
    startFields(document);
    return { document, form, input, button };
}

test('the button shows the password and hides it again', () => {
    const { input, button } = passwordPage();
    assert.equal(send(button, 'click').defaultPrevented, true, 'a button without type does not send the form');
    assert.equal(input.type, 'text');
    assert.equal(button.getAttribute('aria-pressed'), 'true');
    send(button, 'click');
    assert.equal(input.type, 'password');
    assert.equal(button.getAttribute('aria-pressed'), 'false');
});

test('sending or resetting the form hides the password', () => {
    for (const end of ['submit', 'reset']) {
        const { form, input, button } = passwordPage();
        send(button, 'click');
        send(form, end);
        assert.equal(input.type, 'password', end);
        assert.equal(button.getAttribute('aria-pressed'), 'false', end);
    }
});

test('a disabled password stays hidden, and a button with no input does nothing', () => {
    const { input, button } = passwordPage({ disabled: true });
    send(button, 'click');
    assert.equal(input.type, 'password');
    input.remove();
    assert.doesNotThrow(() => send(button, 'click'));
    assert.equal(button.getAttribute('aria-pressed'), 'false');
});

test('the listeners go on once, and the page is marked so the buttons show', () => {
    const { document } = passwordPage();
    startFields(document);
    const once = { ...document.listening };
    assert.equal(once.click, 1);
    startFields(document.body);
    assert.deepEqual({ ...document.listening }, once);
    assert.equal(document.documentElement.hasAttribute('data-dp-field-ready'), true);
});

test('a zero limit, only spaces, emoji and huge numbers are counted as the browser counts them', () => {
    assert.equal(fieldPage({ control: { maxlength: '0' } }).count.textContent, '0 / 0');
    assert.equal(fieldPage({ value: '   ' }).count.textContent, '3 / 60');
    assert.equal(fieldPage({ value: '👍' }).count.textContent, '2 / 60');
    assert.equal(fieldPage({ control: { maxlength: '1000000000' }, value: 'a' }).count.textContent, '1 / 1000000000');
});

test('a short limit warns later, at a fifth of it', async () => {
    const { document, input } = fieldPage({ control: { maxlength: '10' } });
    await type(input, 'x'.repeat(7));
    assert.equal(await heard(document), '');
    await type(input, 'x'.repeat(9));
    assert.equal(await heard(document), '1 character left');
});

test('a toggle on a field with no password changes nothing', () => {
    const { input, button } = passwordPage();
    input.type = 'email';
    send(button, 'click');
    assert.equal(input.type, 'email');
    assert.equal(button.getAttribute('aria-pressed'), 'false');
});

/** A started code field of six digits. */
function codePage(control = { maxlength: '6' }) {
    const document = fakePage();
    const input = build(document, ['input', { class: 'dp-one-time-code-input', ...control }]);
    document.body.append(input);
    input.value = '';
    startFields(document);
    return input;
}

test('the script takes the length over from maxlength, so a paste is not cut first', () => {
    const input = codePage();
    assert.equal(input.getAttribute('maxlength'), null);
    assert.equal(input.getAttribute('data-dp-code-length'), '6');
});

for (const [name, typed, kept] of [
    ['a pasted code with a dash', '123-456', '123456'],
    ['a pasted code with spaces', ' 123 456 ', '123456'],
    ['pasted letters', 'abc', ''],
    ['typing past the end', '1234567', '123456']
]) {
    test(`${name} leaves ${JSON.stringify(kept)}`, async () => {
        const input = codePage();
        await type(input, typed);
        assert.equal(input.value, kept);
    });
}

test('a code without a usable length is left alone', async () => {
    for (const control of [{}, { maxlength: '' }, { maxlength: 'six' }, { maxlength: '0' }]) {
        const input = codePage(control);
        await type(input, '12-34');
        assert.equal(input.value, '12-34', JSON.stringify(control));
    }
});
