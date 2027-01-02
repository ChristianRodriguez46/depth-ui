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
        Object.assign(control, {
            value: '',
            willValidate: true,
            type: control.getAttribute('type') ?? 'text',
            labels: [],
            name: control.getAttribute('name') ?? ''
        });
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

test('a hidden hint or error is not tied, is tied once shown, and untied once hidden again', () => {
    const page = formPage(field(['input', {}], ['p', { class: 'dp-field-error', hidden: '' }, 'That address is taken.']));
    startFields(page.document);
    const [input, line] = [page.find('input'), page.find('.dp-field-error')];
    assert.deepEqual(described(input), []);
    line.hidden = false;
    startFields(page.document);
    assert.deepEqual(described(input), [line.id]);
    line.hidden = true;
    startFields(page.document);
    assert.deepEqual(described(input), []);
});

test('a comment in a label is not part of the name', () => {
    const page = formPage(field(label('Name '), ['input', { 'data-wrong': '' }]), field(label('Phone'), ['input', { 'data-wrong': '' }]));
    const comment = { nodeType: 8, textContent: 'v-if', remove() {} };
    page.find('.dp-field-label').childNodes.push(comment);
    enhanceForm(page.form);
    page.submit();
    assert.equal(page.find('.dp-form-status').textContent, '2 answers need a look: Name, Phone.');
});

test('one unticked required box in a plain field marks only its own group', () => {
    const box = (attributes) => ['input', { type: 'checkbox', ...attributes }];
    const page = formPage(field(box({ name: 'terms', 'data-wrong': '' }), box({ name: 'news' }), box({})));
    enhanceForm(page.form);
    page.submit();
    assert.deepEqual(
        page.findAll('input').map((one) => one.getAttribute('aria-invalid')),
        ['true', null, null]
    );
});

test('a required control in a popover inside a field still gets its message', () => {
    const page = formPage(field(label('Size'), ['div', { popover: '' }, ['input', { 'data-wrong': '' }]]));
    enhanceForm(page.form);
    page.submit();
    assert.equal(page.find('.dp-field-error').textContent, 'Please fill this in.');
    assert.deepEqual(described(page.find('input')), [page.find('.dp-field-error').id]);
});

test('a copied row gets ids of its own and points at its own hint', () => {
    const row = () => field(['input', {}], hint());
    const page = formPage(row());
    startFields(page.document);
    const copy = build(page.document, row());
    const [hintId] = described(page.find('input'));
    copy.children[1].id = hintId;
    copy.children[0].setAttribute('aria-describedby', hintId);
    page.form.append(copy);
    startFields(copy);
    assert.notEqual(copy.children[1].id, hintId);
    assert.deepEqual(described(copy.children[0]), [copy.children[1].id]);
    assert.deepEqual(described(page.find('input')), [hintId]);
});

test('an id saved in the page is not made again', () => {
    const saved = Array.from({ length: 40 }, (_, at) => ['p', { id: `dp-part-${at + 1}` }, 'Saved']);
    const page = formPage(...saved, field(['input', {}], hint()));
    startFields(page.document);
    const [id] = described(page.find('input'));
    assert.equal(page.findAll(`#${id}`).length, 1);
});

test('a written error of two controls goes to the wrong one, or to neither', () => {
    const line = ['p', { class: 'dp-field-error' }, 'Check the dates.'];
    const known = formPage(field(['input', { name: 'from' }], ['input', { name: 'to', 'aria-invalid': 'true' }], line));
    startFields(known.document);
    assert.deepEqual(
        known.findAll('input').map((one) => described(one).length),
        [0, 1]
    );
    const unknown = formPage(field(['input', { name: 'from' }], ['input', { name: 'to' }], line));
    startFields(unknown.document);
    assert.deepEqual(
        unknown.findAll('input').map((one) => described(one).length),
        [0, 0]
    );
});

test('a wrong field in a hidden tab panel is shown before it is focused, and one hidden in another way is passed over', () => {
    const panel = (name, ...content) => ['div', { class: 'dp-tabs-panel', ...(name && { hidden: name }) }, ...content];
    const page = formPage(['input', { id: 'gone', 'data-wrong': '' }], panel('until-found', field(['input', { id: 'tabbed', 'data-wrong': '' }])), panel(''));
    const [gone, tabbed] = page.findAll('input');
    const asked = [];
    gone.checkVisibility = () => false;
    tabbed.checkVisibility = () => !tabbed.closest('[hidden]');
    for (const control of [gone, tabbed]) {
        control.addEventListener('beforematch', (event) => {
            asked.push([control.id, event.bubbles, page.document.activeElement === control]);
            control.closest('.dp-tabs-panel').removeAttribute('hidden');
        });
    }
    enhanceForm(page.form);
    page.submit();
    assert.deepEqual(asked, [['tabbed', true, false]], 'only the hidden panel is asked to open, before focus moves');
    assert.equal(page.document.activeElement, tabbed);
});

test('every closed fold around the first wrong field is opened before focus moves, and no other', () => {
    const fold = (id, ...content) => ['details', { id }, ...content];
    const page = formPage(
        fold('outer', fold('inner', field(['input', { id: 'first', 'data-wrong': '' }]))),
        fold('later', field(['input', { 'data-wrong': '' }]))
    );
    const first = page.find('#first');
    const isOpen = () => ['outer', 'inner', 'later'].map((id) => page.find(`#${id}`).open);
    first.checkVisibility = () => isOpen()[0] && isOpen()[1];
    let openAtFocus;
    first.focus = () => (openAtFocus = isOpen());
    enhanceForm(page.form);
    page.submit();
    assert.deepEqual(openAtFocus, [true, true, false]);
});

/** A form that sends, holding a text box and the given buttons, and what send() was given. */
function sendingPage(...buttons) {
    const page = formPage(field(['input', {}]), ...buttons);
    const sends = [];
    // the real one reads a real form; this one notes which button was pressed
    globalThis.FormData = class {
        constructor(_form, submitter) {
            this.submitter = submitter;
        }
    };
    page.form.elements = page.findAll('input, button');
    page.form.elements
        .filter((one) => one.localName === 'button')
        .forEach((one) => Object.assign(one, { type: 'submit', willValidate: true, validity: { valid: true } }));
    page.form.reset = () => {};
    enhanceForm(page.form, { send: async (data) => void sends.push(data) });
    /** Sends the form as a press of this button does. */
    const press = (submitter = null) => page.form.dispatchEvent(Object.assign(new Event('submit', { cancelable: true }), { submitter }));
    return { ...page, sends, press };
}
const button = (id) => ['button', { id }, id];
const isBusy = (element) => element.hasAttribute('data-dp-busy');

test('a form with no submit button of its own still sends', async () => {
    const page = sendingPage();
    page.press();
    page.press();
    assert.equal(page.sends.length, 1, 'once');
    await wait(0);
    assert.equal(page.form.dataset.dpState, 'sent');
});

test('the button that was pressed shows busy, also one outside the form', async () => {
    const page = sendingPage();
    const outside = build(page.document, button('outside'));
    page.document.body.append(outside);
    page.press(outside);
    assert.equal(isBusy(outside), true);
    await wait(0);
    assert.equal(isBusy(outside), false);
});

test("the pressed button's name and value go along, and it alone is busy", async () => {
    const page = sendingPage(button('draft'), button('publish'));
    const [draft, publish] = page.findAll('button');
    page.press(publish);
    assert.equal(page.sends[0].submitter, publish);
    assert.deepEqual([isBusy(draft), isBusy(publish)], [false, true]);
    await wait(0);
});

/** What a failed check leaves on a form of two fields, and what is left of it. */
const leftovers = (page) => ({
    lines: page.findAll('.dp-field-error').map((line) => line.textContent),
    marks: page.findAll('[aria-invalid]').length,
    described: page.findAll('input').flatMap(described),
    summary: page.find('.dp-form-status').textContent,
    state: page.form.getAttribute('data-dp-state')
});
const emptyTwice = () => formPage(field(label('Name'), ['input', { 'data-wrong': '' }]), field(label('Phone'), ['input', { 'data-wrong': '' }]));

test('a button that only closes the dialog around the form, without the checks, sends nothing', async () => {
    for (const [method, formMethod, sent] of [
        ['dialog', '', 0],
        ['post', 'dialog', 0],
        ['dialog', 'post', 1]
    ]) {
        const page = sendingPage();
        page.form.setAttribute('method', method);
        const submitter = { formMethod, formNoValidate: true, hasAttribute: () => false, setAttribute() {}, removeAttribute() {} };
        const event = Object.assign(new Event('submit', { cancelable: true }), { submitter });
        page.form.dispatchEvent(event);
        assert.equal(page.sends.length, sent, `${method} ${formMethod}`);
        assert.equal(event.defaultPrevented, Boolean(sent), 'the browser closes the dialog');
        await wait(0);
    }
});

test('a button with formnovalidate sends without the checks, and takes back what a failed try left', () => {
    for (const send of [undefined, async () => {}]) {
        const page = emptyTwice();
        enhanceForm(page.form, { send });
        page.submit();
        assert.equal(leftovers(page).marks, 2);
        const event = Object.assign(new Event('submit', { cancelable: true }), {
            submitter: { formNoValidate: true, hasAttribute: () => false, setAttribute() {}, removeAttribute() {} }
        });
        page.form.dispatchEvent(event);
        assert.equal(event.defaultPrevented, Boolean(send), 'without send it goes to its own action');
        assert.deepEqual(leftovers(page), { lines: ['', ''], marks: 0, described: [], summary: '', state: send ? 'sending' : null });
    }
});

test('reset takes back the messages, the red marks, the summary and the state', async () => {
    const page = emptyTwice();
    enhanceForm(page.form);
    page.submit();
    page.form.dispatchEvent(new Event('reset', { cancelable: true }));
    await wait(0);
    assert.deepEqual(leftovers(page), { lines: ['', ''], marks: 0, described: [], summary: '', state: null });
});

test('a reset the page stops changes nothing, also when its listener comes last', async () => {
    const page = emptyTwice();
    enhanceForm(page.form);
    page.form.addEventListener('reset', (event) => event.preventDefault());
    page.submit();
    page.form.dispatchEvent(new Event('reset', { cancelable: true }));
    await wait(0);
    assert.equal(leftovers(page).state, 'invalid');
    assert.equal(leftovers(page).marks, 2);
});

test('the form emptying itself keeps its sent words, and a later reset takes them back', async () => {
    const page = sendingPage();
    page.form.reset = () => page.form.dispatchEvent(new Event('reset', { cancelable: true }));
    page.press();
    await wait(0);
    assert.equal(page.form.dataset.dpState, 'sent');
    assert.equal(page.find('.dp-form-status').textContent, 'Sent. Thank you.');
    page.form.reset();
    await wait(0);
    assert.equal(page.form.getAttribute('data-dp-state'), null);
    assert.equal(page.find('.dp-form-status').textContent, '');
});

test('an error line that send() wrote is still there after sending', async () => {
    const page = sendingPage();
    page.form.reset = () => page.form.dispatchEvent(new Event('reset', { cancelable: true }));
    enhanceForm(page.form, { send: async () => void (page.find('.dp-field-error').textContent = 'Only 2 left') });
    page.press();
    await wait(0);
    assert.equal(page.form.dataset.dpState, 'sent');
    assert.equal(page.find('.dp-field-error').textContent, 'Only 2 left');
});

test('a reset while it sends, or just before, does not let it be sent twice', async () => {
    const page = sendingPage();
    enhanceForm(page.form, { send: (data) => new Promise(() => page.sends.push(data)) });
    page.form.dispatchEvent(new Event('reset', { cancelable: true }));
    page.press();
    page.form.dispatchEvent(new Event('reset', { cancelable: true }));
    await wait(0);
    page.press();
    assert.equal(page.sends.length, 1);
});

const OWN_SENT = 'Sent. Thank you.';
const OWN_FAILED = 'That did not go through. Your answers are still here, so please try again.';

/** Sends a form once with these options, waits for it to finish and gives back what it shows. */
async function answered(t, options) {
    const errors = t.mock.method(console, 'error', () => {});
    const warnings = t.mock.method(console, 'warn', () => {});
    const page = sendingPage(button('go'));
    let resets = 0;
    page.form.reset = () => resets++;
    enhanceForm(page.form, { send: async () => {}, ...options });
    page.press(page.find('button'));
    await wait(0);
    const status = page.find('.dp-form-status');
    const said = (calls) => calls.mock.calls.map((call) => call.arguments.map(String).join(' '));
    const shown = { words: status.textContent, state: page.form.dataset.dpState, errors: said(errors), warnings: said(warnings) };
    return { ...page, status, shown, resets, busy: isBusy(page.find('button')) };
}
const refusing = (error) => async () => {
    throw error;
};

test('sent and failed as text, or left out, show as before', async (t) => {
    const no = refusing(new Error('no'));
    assert.equal((await answered(t, { sent: 'All done.' })).shown.words, 'All done.');
    assert.equal((await answered(t, {})).shown.words, OWN_SENT);
    assert.equal((await answered(t, { send: no, failed: 'Try later.' })).shown.words, 'Try later.');
    assert.equal((await answered(t, { send: no })).shown.words, OWN_FAILED);
});

test('what send() gives back or throws never shows by itself', async (t) => {
    assert.equal((await answered(t, { send: async () => 'internal 0x1f' })).shown.words, OWN_SENT);
    assert.equal((await answered(t, { send: refusing(new Error('internal 0x1f')) })).shown.words, OWN_FAILED);
});

test('a sent function gets the answer and the same FormData as send()', async (t) => {
    let given;
    let data;
    const page = await answered(t, {
        send: async (sentData) => {
            data = sentData;
            return { number: 1042 };
        },
        sent: (answer, answers) => {
            given = answers;
            return `Order ${answer.number} received.`;
        }
    });
    assert.equal(page.shown.words, 'Order 1042 received.');
    assert.equal(given, data);
    assert.equal(data.submitter, page.find('button'));
});

test('a failed function gets what send() threw, and its words are read out', async (t) => {
    const error = new Error('Refused', { cause: { message: 'The oat cookie is sold out.' } });
    const page = await answered(t, { send: refusing(error), failed: (thrown) => (thrown === error ? thrown.cause.message : 'another') });
    assert.deepEqual([page.shown.words, page.shown.state], ['The oat cookie is sold out.', 'error']);
    await wait(150);
    assert.equal(page.document.getElementById('dp-status').textContent, 'The oat cookie is sold out.');
});

test('words with HTML in them go in as text', async (t) => {
    const page = await answered(t, { sent: () => '<b>Done</b>' });
    assert.equal(page.status.textContent, '<b>Done</b>');
    assert.equal(page.status.children.length, 0);
});

for (const [option, ownWords, send] of [
    ['sent', OWN_SENT, async () => {}],
    ['failed', OWN_FAILED, refusing(new Error('no'))]
]) {
    test(`a ${option} function that gives nothing leaves our sentence, without a warning`, async (t) => {
        for (const nothing of [undefined, null, '', '   \n ']) {
            const page = await answered(t, { send, [option]: () => nothing });
            assert.deepEqual([page.shown.words, page.shown.warnings], [ownWords, []], JSON.stringify(nothing));
            t.mock.restoreAll();
        }
    });

    test(`a ${option} function that gives something else leaves our sentence, with one warning`, async (t) => {
        for (const [other, kind] of [
            [5, 'a number'],
            [false, 'a boolean'],
            [{ message: 'x' }, 'an object'],
            [['x'], 'an array'],
            [Promise.resolve('x'), 'a promise']
        ]) {
            const page = await answered(t, { send, [option]: () => other });
            assert.equal(page.shown.words, ownWords, kind);
            assert.equal(page.shown.warnings.length, 1, kind);
            assert.match(page.shown.warnings[0], new RegExp(`"${option}" .*gave ${kind}`));
            t.mock.restoreAll();
        }
    });

    test(`a ${option} function that throws leaves our sentence, and the error goes to the console`, async (t) => {
        const page = await answered(t, {
            send,
            [option]: () => {
                throw new Error('broken words');
            }
        });
        assert.equal(page.shown.words, ownWords);
        assert.ok(page.shown.errors.some((line) => line.includes('broken words')));
        assert.equal(page.shown.state, option === 'sent' ? 'sent' : 'error', 'a sent form never turns into a failed one');
        assert.equal(page.resets, option === 'sent' ? 1 : 0);
        assert.equal(page.busy, false);
    });
}

/** A sending page with one more control, which stands outside the form, as one with form="id" does. */
function outsidePage() {
    const page = sendingPage(button('go'));
    const outside = build(page.document, ['div', { class: 'dp-field' }, ['input', { 'data-wrong': '' }]]);
    page.document.body.append(outside);
    const control = outside.querySelector('input');
    Object.defineProperty(control, 'validity', {
        get: () => ({ valid: !control.hasAttribute('data-wrong'), valueMissing: control.hasAttribute('data-wrong') })
    });
    Object.assign(control, { value: '', willValidate: true, type: 'text', labels: [] });
    page.form.elements = [...page.form.elements, control];
    /** What typing in the outside control does: its event never reaches the form */
    const type = () => control.dispatchEvent(new Event('input'));
    return { ...page, control, line: () => outside.querySelector('.dp-field-error').textContent, type };
}

test('a field outside the form loses its message as soon as its answer is right, and the summary follows', () => {
    const page = outsidePage();
    const inside = page.find('input');
    inside.setAttribute('data-wrong', '');
    page.press();
    page.press();
    assert.equal(page.line(), 'Please fill this in.');
    assert.equal(page.find('.dp-form-status').textContent.startsWith('2 answers need a look'), true);
    page.control.removeAttribute('data-wrong');
    page.type();
    assert.equal(page.line(), '');
    assert.equal(page.control.getAttribute('aria-invalid'), null);
    assert.equal(page.find('.dp-form-status').textContent.startsWith('1 answer needs a look'), true);
    assert.equal(inside.listening.input, undefined, 'a field inside is still heard on the form, after its own listeners');
});

/** A sending page whose reset() is counted, with a plain button and one that keeps the answers. */
function draftPage(options = {}) {
    const page = outsidePage();
    page.control.removeAttribute('data-wrong');
    const buttons = [button('send'), ['button', { id: 'draft', 'data-dp-keep-answers': '' }, 'Save draft']].map((tree) => build(page.document, tree));
    page.form.append(...buttons);
    buttons.forEach((one) => Object.assign(one, { type: 'submit', willValidate: true, validity: { valid: true } }));
    const [send, draft] = buttons;
    page.form.elements = [send, draft, ...page.form.elements];
    const counted = { resets: 0 };
    page.form.reset = () => counted.resets++;
    enhanceForm(page.form, { send: async () => {}, sent: 'Saved.', ...options });
    const words = () => page.find('.dp-form-status').textContent;
    const state = () => page.form.getAttribute('data-dp-state');
    const sendWith = async (submitter) => {
        page.press(submitter);
        await wait(0);
    };
    /** What typing in the field inside does */
    const typeInside = () => {
        const event = new Event('input');
        Object.defineProperty(event, 'target', { value: page.find('input') });
        page.form.dispatchEvent(event);
    };
    return { ...page, send, draft, counted, words, state, sendWith, typeInside };
}

test('a button with data-dp-keep-answers sends without emptying the form, and says it was sent', async () => {
    const page = draftPage();
    await page.sendWith(page.draft);
    assert.deepEqual([page.counted.resets, page.state(), page.words()], [0, 'sent', 'Saved.']);
});

test('another button, the first one Enter presses, and a script without a button empty the form', async () => {
    const page = draftPage();
    await page.sendWith(page.send);
    page.form.elements = [page.draft, page.send]; // a script's requestSubmit() presses none, also with this one first
    await page.sendWith(null);
    assert.equal(page.counted.resets, 2);
});

test('such a button outside its form keeps the answers too', async () => {
    const page = draftPage();
    page.draft.remove();
    page.document.body.append(page.draft);
    await page.sendWith(page.draft);
    assert.deepEqual([page.counted.resets, page.state()], [0, 'sent']);
});

test('a change after a kept send takes the words and the state away, without a word to a screen reader', async () => {
    for (const change of ['typeInside', 'type']) {
        const page = draftPage();
        await page.sendWith(page.draft);
        await wait(150);
        const said = page.document.getElementById('dp-status').textContent;
        page[change]();
        await wait(150);
        assert.deepEqual([page.words(), page.state()], ['', null], change);
        assert.equal(page.document.getElementById('dp-status').textContent, said, change);
    }
});

test('a change after an ordinary send, also one that follows a kept one, leaves the words', async () => {
    const page = draftPage();
    await page.sendWith(page.draft);
    await page.sendWith(page.send);
    page.typeInside();
    assert.deepEqual([page.words(), page.state()], ['Saved.', 'sent']);
});

test('a change after a kept send keeps a message send() wrote', async () => {
    const page = draftPage();
    enhanceForm(page.form, { send: async () => void (page.find('.dp-field-error').textContent = 'Only 2 left') });
    await page.sendWith(page.draft);
    page.type();
    assert.equal(page.find('.dp-field-error').textContent, 'Only 2 left');
});

test('a failed send keeps the answers, and a change leaves its words', async () => {
    const error = console.error;
    console.error = () => {};
    const page = draftPage({ send: refusing(new Error('no')), failed: 'Try later.' });
    await page.sendWith(page.draft);
    page.typeInside();
    console.error = error;
    assert.deepEqual([page.counted.resets, page.words(), page.state()], [0, 'Try later.', 'error']);
});

test('without send the attribute does nothing', async () => {
    const page = formPage(field(['input', {}]));
    enhanceForm(page.form);
    const submitter = build(page.document, ['button', { 'data-dp-keep-answers': '' }]);
    const event = Object.assign(new Event('submit', { cancelable: true }), { submitter });
    page.form.dispatchEvent(event);
    assert.deepEqual([event.defaultPrevented, page.form.getAttribute('data-dp-state')], [false, null]);
});

test('keeping the answers does not skip the checks, and a button may do both', async () => {
    const page = draftPage();
    page.find('input').setAttribute('data-wrong', '');
    await page.sendWith(page.draft);
    assert.equal(page.state(), 'invalid');
    page.draft.formNoValidate = true;
    await page.sendWith(page.draft);
    assert.deepEqual([page.counted.resets, page.state()], [0, 'sent']);
});

test("a site's own function for the words may reset the form or press again: the words stay, and nothing is sent twice", async (t) => {
    for (const option of ['sent', 'failed']) {
        t.mock.method(console, 'error', () => {});
        let sends = 0;
        const page = draftPage({
            send: async () => {
                sends++;
                if (option === 'failed') {
                    throw new Error('no');
                }
            },
            [option]: () => {
                page.form.dispatchEvent(new Event('reset'));
                if (sends === 1) {
                    page.press(page.draft); // once: where it does send again, this would never end
                }
                return 'Its own words.';
            }
        });
        await page.sendWith(page.draft);
        await wait(10);
        assert.deepEqual([sends, page.words(), page.state()], [1, 'Its own words.', option === 'sent' ? 'sent' : 'error'], option);
        assert.equal(page.draft.hasAttribute('data-dp-busy'), false, option);
        t.mock.restoreAll();
    }
});

test('typing while a kept send is on its way: the words are read out, and do not stay beside the newer answers', async () => {
    for (const change of ['typeInside', 'type']) {
        const page = draftPage({ send: async () => page[change]() });
        await page.sendWith(page.draft);
        await wait(150);
        assert.deepEqual([page.words(), page.state()], ['', null], change);
        assert.equal(page.document.getElementById('dp-status').textContent, 'Saved.', change);
        assert.equal(page.draft.hasAttribute('data-dp-busy'), false, change);
    }
});

test('typing while an ordinary send is on its way leaves the words', async () => {
    const page = draftPage({ send: async () => page.typeInside() });
    await page.sendWith(page.send);
    assert.deepEqual([page.words(), page.state()], ['Saved.', 'sent']);
});

test('after a kept send, the summary of a later try stays while its answers get fixed', async () => {
    const page = draftPage();
    await page.sendWith(page.draft);
    page.find('input').setAttribute('data-wrong', '');
    page.control.setAttribute('data-wrong', '');
    await page.sendWith(page.send);
    page.control.removeAttribute('data-wrong');
    page.type();
    assert.deepEqual([page.words().startsWith('1 answer needs a look'), page.state()], [true, 'invalid']);
});

test('in a dialog form, Save draft sends and the dialog stays open', async () => {
    const page = draftPage();
    page.form.setAttribute('method', 'dialog');
    page.draft.formNoValidate = true;
    const event = Object.assign(new Event('submit', { cancelable: true }), { submitter: page.draft });
    page.form.dispatchEvent(event);
    await wait(0);
    assert.deepEqual([event.defaultPrevented, page.words(), page.state()], [true, 'Saved.', 'sent']);
});
