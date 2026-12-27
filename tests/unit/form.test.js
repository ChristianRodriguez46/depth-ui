/* One structure for every field: what is tied to each control, and the one
   error line of a field, however the field is filled. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';
import { build, fakePage } from './dom.js';
import { enhanceForm } from '../../src/js/form.js';
import { startFields } from '../../src/js/field.js';

/** A form holding the given fields, with what the browser's checks would say. A control is wrong when it has `data-wrong`. */
function formPage(...fields) {
    const document = fakePage();
    const form = build(document, ['form', {}, ...fields]);
    document.body.append(form);
    const controls = form.querySelectorAll('input, select, textarea');
    for (const control of controls) {
        const isValid = () => !control.hasAttribute('data-wrong');
        Object.defineProperty(control, 'validity', {
            get: () => ({ valid: isValid(), valueMissing: !isValid() })
        });
        Object.assign(control, { value: '', willValidate: true, type: control.getAttribute('type') ?? 'text', labels: [] });
    }
    form.elements = controls;
    const submit = () => form.dispatchEvent(new Event('submit', { cancelable: true }));
    return { document, form, submit, find: (selector) => form.querySelector(selector), findAll: (selector) => form.querySelectorAll(selector) };
}

const hint = (id, text = 'Sample hint') => ['p', { class: 'dp-field-hint', ...(id && { id }) }, text];
const label = (text) => ['label', { class: 'dp-field-label' }, text];
const field = (...children) => ['div', { class: 'dp-field' }, ...children];
const described = (element) => (element.getAttribute('aria-describedby') ?? '').split(' ').filter(Boolean);

test('a unit, a hint and a count are tied to the control, in page order', () => {
    const page = formPage(
        field(
            label('Weight'),
            ['span', { class: 'dp-input-group-text', id: 'unit' }, 'kg'],
            ['input', { maxlength: '6' }],
            ['p', { class: 'dp-field-count', id: 'count' }, 'Up to 6'],
            hint('tip')
        )
    );
    startFields(page.document);
    startFields(page.document);
    assert.deepEqual(described(page.find('input')), ['unit', 'count', 'tip']);
});

test('a hint without an id gets one', () => {
    const page = formPage(field(['input', {}], hint()));
    enhanceForm(page.form);
    const [id] = described(page.find('input'));
    assert.equal(page.find('.dp-field-hint').id, id);
    assert.ok(id);
});

test('what the page ties already is not tied twice, and nothing it says is taken away', () => {
    const page = formPage(['fieldset', { class: 'dp-field' }, ['input', { type: 'radio', 'aria-describedby': 'tip' }], hint('tip')]);
    startFields(page.document);
    assert.deepEqual(described(page.find('fieldset')), []);
    assert.deepEqual(described(page.find('input')), ['tip']);
});

test('a hint of a group is tied to the group', () => {
    const page = formPage(['fieldset', { class: 'dp-field' }, ['input', { type: 'radio' }], hint('tip')]);
    startFields(page.document);
    assert.deepEqual(described(page.find('fieldset')), ['tip']);
    assert.deepEqual(described(page.find('input')), []);
});

test('a mark in the label, an empty part and what sits in a popover or a nested field are left alone', () => {
    const page = formPage(
        field(
            ['label', { class: 'dp-field-label' }, 'Note', ['span', { class: 'dp-field-hint', id: 'mark' }, '(optional)']],
            ['input', { id: 'outer' }],
            ['p', { class: 'dp-field-error', id: 'empty' }],
            ['div', { popover: '' }, hint('help'), ['input', { id: 'search' }]],
            field(['input', { id: 'inner' }], hint('inner-tip'))
        )
    );
    startFields(page.document);
    assert.deepEqual(described(page.find('#outer')), []);
    assert.deepEqual(described(page.find('#search')), []);
    assert.deepEqual(described(page.find('#inner')), ['inner-tip']);
});

test('a second control that is right keeps the message of the first', () => {
    const page = formPage(field(label('Dates'), ['input', { 'data-wrong': '' }], ['input', {}]));
    enhanceForm(page.form);
    page.submit();
    const [from, to] = page.findAll('input');
    const line = page.find('.dp-field-error');
    assert.equal(line.textContent, 'Please fill this in.');
    assert.equal(from.getAttribute('aria-invalid'), 'true');
    assert.deepEqual(described(from), [line.id]);
    assert.equal(to.getAttribute('aria-invalid'), null);
    assert.deepEqual(described(to), []);
});

test('a field inside another keeps its own line, after its own parts', () => {
    const page = formPage(['fieldset', { class: 'dp-field' }, field(['input', { 'data-wrong': '' }], hint('tip')), ['input', { type: 'radio' }]]);
    enhanceForm(page.form);
    page.submit();
    const [inner, outer] = page.findAll('.dp-field-error');
    assert.equal(inner.textContent, 'Please fill this in.');
    assert.equal(inner.parentNode.matches('div.dp-field'), true);
    assert.equal(inner.parentNode.children.at(-1), inner);
    assert.equal(outer.textContent, '');
    assert.equal(page.find('input[type="radio"]').getAttribute('aria-invalid'), null);
});

test('a missing choice marks every choice, and the group points to the message', () => {
    const page = formPage([
        'fieldset',
        { class: 'dp-field' },
        ['input', { type: 'checkbox', 'data-wrong': '', 'data-dp-missing': 'Pick one.' }],
        ['input', { type: 'checkbox' }]
    ]);
    enhanceForm(page.form);
    page.submit();
    assert.equal(page.find('.dp-field-error').textContent, 'Pick one.');
    assert.deepEqual(
        page.findAll('input').map((one) => one.getAttribute('aria-invalid')),
        ['true', 'true']
    );
    assert.deepEqual(described(page.find('fieldset')), [page.find('.dp-field-error').id]);
});

test('the summary names a question without the mark in its label', () => {
    const marked = (text) =>
        field(['label', { class: 'dp-field-label' }, text, ['span', { class: 'dp-field-hint' }, ' (required)']], ['input', { 'data-wrong': '' }]);
    const page = formPage(marked('Name'), marked('Phone'));
    enhanceForm(page.form);
    page.submit();
    assert.equal(page.find('.dp-form-status').textContent, '2 answers need a look: Name, Phone.');
});

test('a lone problem where focus already is gets spoken, and one focus moves to does not', async () => {
    for (const [isFocused, spoken] of [
        [true, 'Please fill this in.'],
        [false, '']
    ]) {
        const page = formPage(field(label('Name'), ['input', { 'data-wrong': '' }]));
        enhanceForm(page.form);
        page.document.activeElement = isFocused ? page.find('input') : page.document.body;
        page.submit();
        await wait(150);
        assert.equal(page.document.getElementById('dp-status')?.textContent ?? '', spoken);
    }
});
