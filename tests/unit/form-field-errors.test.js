/* A server's messages at the fields: what fieldErrors gives, and where each
   word ends up. The browser tests check focus and what is read out. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';
import { build, fakePage } from './dom.js';
import { enhanceForm } from '../../src/js/form.js';

const OWN_FAILED = 'That did not go through. Your answers are still here, so please try again.';

const field = (name, label, attributes = {}) => [
    'div',
    { class: 'dp-field' },
    ['label', { class: 'dp-field-label' }, label],
    ['input', { name, ...attributes }]
];
const ORDER = [field('name', 'Name'), field('quantity', 'How many')];
const BOTH = { quantity: 'Order 1 to 6 at a time.', name: 'Tell us whose order it is.' };
const SUMMARY = '2 answers need a look: Name, How many.';

/** Gives a control what a browser would: a name, a type and its checks. One with data-wrong fails them. */
function dress(control) {
    const isValid = () => !control.hasAttribute('data-wrong');
    Object.defineProperty(control, 'validity', { get: () => ({ valid: isValid(), valueMissing: !isValid() }), configurable: true });
    Object.assign(control, {
        value: '',
        willValidate: true,
        type: control.getAttribute('type') ?? 'text',
        labels: [],
        name: control.getAttribute('name') ?? ''
    });
    return control;
}

/**
 * A form that sends to a server which answers when the test says so.
 * @param {import('node:test').TestContext} t
 * @param {object} [settings]
 * @param {any[]} [settings.fields] - The trees of the form's content.
 * @param {object} [settings.options] - More options of enhanceForm().
 * @param {(page: any) => void} [settings.sending] - What send() does before it waits for the server.
 */
function refusingPage(t, { fields = ORDER, options = {}, sending } = {}) {
    const errors = t.mock.method(console, 'error', () => {});
    const warnings = t.mock.method(console, 'warn', () => {});
    const document = fakePage();
    const form = build(document, ['form', {}, ...fields, ['button', { id: 'send' }, 'Send']]);
    document.body.append(form);
    globalThis.FormData = class {};
    const list = () => document.body.querySelectorAll('input, select, textarea, button').filter((one) => form.contains(one) || one.hasAttribute('form'));
    list().forEach(dress);
    Object.defineProperty(form, 'elements', { get: list });
    form.reset = () => {};
    const page = { document, form };
    let answer;
    enhanceForm(form, {
        send: () => {
            sending?.(page);
            return new Promise((resolve, reject) => (answer = { resolve, reject }));
        },
        fieldErrors: (error) => error.cause?.errors,
        failed: (error) => error.cause?.message,
        ...options
    });
    const find = (selector) => document.body.querySelector(selector);
    const control = (name) => find(`[name="${name}"]`);
    const line = (name) => control(name).closest('.dp-field').querySelector('.dp-field-error')?.textContent ?? '';
    const said = (mock) => mock.mock.calls.map((call) => call.arguments.map(String).join(' '));
    Object.assign(page, {
        find,
        control,
        line,
        status: () => find('.dp-form-status').textContent,
        heard: async () => (await wait(150), document.getElementById('dp-status').textContent),
        warnings: () => said(warnings),
        errors: () => said(errors),
        press: () => form.dispatchEvent(Object.assign(new Event('submit', { cancelable: true }), { submitter: find('#send') })),
        /** The server refuses: cause is the body of its answer. */
        refuse: async (cause) => {
            answer.reject(new Error('Refused', { cause }));
            await wait(0);
        },
        send: async (cause) => {
            page.press();
            await page.refuse(cause);
        },
        /** What the visitor does to an answer: typing is "input", leaving or choosing is "change". */
        act: (name, ...events) => events.forEach((type) => heardFrom(control(name), type))
    });
    return page;
}

/** An event of a control, which the fake page does not carry up to the form. */
function heardFrom(control, type) {
    const event = new Event(type);
    Object.defineProperty(event, 'target', { value: control });
    (control.closest('form') ?? control).dispatchEvent(event);
}

test('two fields: each gets its message and mark, the line sums up, and the first in page order gets focus', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: BOTH });
    assert.deepEqual([page.line('name'), page.line('quantity')], [BOTH.name, BOTH.quantity]);
    for (const name of ['name', 'quantity']) {
        const control = page.control(name);
        assert.equal(control.getAttribute('aria-invalid'), 'true');
        assert.equal(page.document.getElementById(control.getAttribute('aria-describedby')).textContent, BOTH[name]);
    }
    assert.equal(page.status(), SUMMARY);
    assert.equal(page.document.activeElement, page.control('name'));
    assert.equal(page.form.dataset.dpState, 'error');
    assert.equal(await page.heard(), SUMMARY);
    assert.deepEqual(page.warnings(), []);
});

test('one field: the line stays empty, focus goes there, and nothing more is read out', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: { quantity: BOTH.quantity } });
    assert.deepEqual([page.status(), page.line('quantity'), page.form.dataset.dpState], ['', BOTH.quantity, 'error']);
    assert.equal(page.document.activeElement, page.control('quantity'));
    assert.equal(await page.heard(), '');
});

test('with a text from failed: the text, then the summary for two fields, the text alone for one', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: BOTH, message: 'Sold out.' });
    assert.equal(page.status(), `Sold out. ${SUMMARY}`);
    await page.send({ errors: { quantity: BOTH.quantity }, message: 'Sold out.' });
    assert.equal(page.status(), 'Sold out.');
    assert.equal(page.document.activeElement, page.control('quantity'));
    assert.equal(await page.heard(), 'Sold out.');
});

test('a text and no fields stays where it is, and nothing usable is our own sentence', async (t) => {
    const page = refusingPage(t);
    await page.send({ message: 'Sold out.' });
    assert.deepEqual([page.status(), page.document.activeElement], ['Sold out.', page.document.body]);
    for (const errors of [undefined, null, {}, { name: null }, { name: '' }, { name: '  ' }, { name: [] }]) {
        await page.send({ errors });
        assert.deepEqual([page.status(), page.line('name'), page.document.activeElement], [OWN_FAILED, '', page.document.body], JSON.stringify(errors));
    }
    assert.deepEqual(page.warnings(), []);
});

test('the first text of a list shows, and HTML goes in as text', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: { name: ['<b>Taken</b>', 'Too short.'] } });
    assert.equal(page.line('name'), '<b>Taken</b>');
    assert.equal(page.control('name').closest('.dp-field').querySelector('.dp-field-error').children.length, 0);
});

test('the same wrong answer sent twice gives the message again, and it is read out again', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: { name: BOTH.name } });
    assert.equal(page.document.activeElement, page.control('name'));
    for (let round = 0; round < 2; round++) {
        page.press();
        assert.equal(page.line('name'), '', 'sending again clears it');
        await page.refuse({ errors: { name: BOTH.name } });
        assert.equal(page.line('name'), BOTH.name);
        assert.equal(page.status(), '1 answer needs a look: Name.', 'focus does not move, so the line names the field');
        assert.equal(await page.heard(), `1 answer needs a look: Name. ${BOTH.name}`);
    }
});

test('a message goes on change, not at the first key, and the summary follows without speaking', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: BOTH, message: 'Sold out.' });
    const heard = await page.heard();
    page.act('quantity', 'input');
    assert.deepEqual([page.line('quantity'), page.status(), page.form.dataset.dpState], [BOTH.quantity, `Sold out. ${SUMMARY}`, 'error']);
    page.act('quantity', 'change');
    assert.deepEqual([page.line('quantity'), page.control('quantity').getAttribute('aria-invalid')], ['', null]);
    assert.equal(page.status(), 'Sold out. 1 answer needs a look: Name.');
    page.act('name', 'input', 'change');
    assert.deepEqual([page.line('name'), page.status(), page.form.dataset.dpState], ['', 'Sold out.', 'error']);
    assert.equal(await page.heard(), heard);
});

test('without a text from failed, the summary goes with the fields it counted', async (t) => {
    const page = refusingPage(t, { fields: [...ORDER, field('phone', 'Phone')] });
    await page.send({ errors: { ...BOTH, phone: 'Taken.' } });
    page.act('phone', 'input', 'change');
    assert.equal(page.status(), SUMMARY);
    page.act('name', 'input', 'change');
    assert.equal(page.status(), '1 answer needs a look: How many.');
    page.act('quantity', 'input', 'change');
    assert.equal(page.status(), '');
});

test('sending again clears every message, also on a field readonly by now, and keeps a line send() wrote', async (t) => {
    let isSecond = false;
    const page = refusingPage(t, {
        fields: [...ORDER, field('phone', 'Phone')],
        sending: ({ find }) => isSecond && (find('[name="phone"]').closest('.dp-field').querySelector('.dp-field-error').textContent = 'From send().')
    });
    await page.send({ errors: { ...BOTH, phone: 'Taken.' } });
    page.control('quantity').willValidate = false; // as a readonly control
    isSecond = true;
    page.press();
    assert.deepEqual([page.line('name'), page.line('quantity'), page.line('phone'), page.status()], ['', '', 'From send().', '']);
    assert.equal(page.control('quantity').getAttribute('aria-invalid'), null);
    assert.equal(page.control('quantity').getAttribute('aria-describedby'), null);
    await page.refuse({});
    assert.equal(page.line('phone'), 'From send().');
});

test('a reset takes the messages back', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: BOTH });
    page.form.dispatchEvent(new Event('reset', { cancelable: true }));
    await wait(0);
    page.act('name', 'input', 'change');
    assert.deepEqual([page.line('name'), page.line('quantity'), page.status()], ['', '', '']);
    assert.equal(page.control('quantity').getAttribute('aria-invalid'), null);
});

test('a visitor who went elsewhere keeps their place, and the line names the field for them', async (t) => {
    const page = refusingPage(t);
    const elsewhere = build(page.document, ['button', { type: 'button' }, 'Elsewhere']);
    page.document.body.append(elsewhere);
    const late = async (cause) => {
        page.find('#send').focus();
        page.press();
        elsewhere.focus();
        await page.refuse(cause);
        assert.equal(page.document.activeElement, elsewhere);
    };
    const line = 'Sold out. 1 answer needs a look: Name.';
    await late({ errors: { name: BOTH.name }, message: 'Sold out.' });
    assert.equal(page.status(), line);
    assert.equal(await page.heard(), `${line} ${BOTH.name}`, 'one announcement, the line and then the message');
    page.act('name', 'input', 'change');
    assert.equal(page.status(), 'Sold out.', 'the summary goes with the answer, what failed gave stays');
    await late({ errors: { name: BOTH.name } });
    assert.equal(page.status(), '1 answer needs a look: Name.');
    page.act('name', 'input', 'change');
    assert.equal(page.status(), '');
    await late({ errors: BOTH });
    assert.deepEqual([page.status(), await page.heard()], [SUMMARY, SUMMARY]);
});

test('a field whose answer changed since the press gets no mark and no message', async (t) => {
    const page = refusingPage(t);
    page.press();
    page.act('quantity', 'input');
    await page.refuse({ errors: BOTH });
    // the visitor is busy, so the other field is named and not focused
    assert.deepEqual([page.line('name'), page.line('quantity'), page.status()], [BOTH.name, '', '1 answer needs a look: Name.']);
    assert.equal(page.control('quantity').getAttribute('aria-invalid'), null);
    page.press();
    page.act('name', 'input');
    await page.refuse({ errors: { name: BOTH.name } });
    assert.deepEqual([page.line('name'), page.status()], ['', OWN_FAILED]);
});

test('a field drawn again is found, and the text of one gone or disabled goes to the line', async (t) => {
    const page = refusingPage(t);
    page.press();
    const drawn = dress(build(page.document, ['input', { name: 'name' }]));
    page.control('name').before(drawn);
    drawn.after();
    page.form.querySelectorAll('input')[1].remove();
    page.control('quantity').setAttribute('disabled', '');
    await page.refuse({ errors: BOTH });
    assert.equal(page.line('name'), BOTH.name);
    assert.equal(drawn.getAttribute('aria-invalid'), 'true');
    assert.equal(page.status(), BOTH.quantity);
    page.control('quantity').removeAttribute('disabled');
    page.press();
    page.control('quantity').closest('.dp-field').remove();
    await page.refuse({ errors: { quantity: BOTH.quantity } });
    assert.equal(page.status(), BOTH.quantity);
    assert.deepEqual(page.warnings(), []);
});

test('in a dialog closed meanwhile the words wait, and focus is not moved', async (t) => {
    const page = refusingPage(t);
    const dialog = build(page.document, ['dialog', { open: '' }]);
    page.form.before(dialog);
    dialog.append(page.form);
    page.press();
    dialog.removeAttribute('open');
    await page.refuse({ errors: BOTH });
    assert.deepEqual([page.line('name'), page.status(), dialog.open], [BOTH.name, SUMMARY, false]);
    assert.equal(page.document.activeElement, page.document.body);
});

test('a field outside .dp-field is marked, and its text goes to the line', async (t) => {
    const page = refusingPage(t, { fields: [...ORDER, ['input', { name: 'code' }]] });
    await page.send({ errors: { code: 'This code has expired.' } });
    assert.equal(page.status(), 'This code has expired.');
    assert.equal(page.control('code').getAttribute('aria-invalid'), 'true');
    assert.equal(page.document.activeElement, page.control('code'));
    page.act('code', 'input', 'change');
    assert.deepEqual([page.status(), page.control('code').getAttribute('aria-invalid')], ['', null]);
});

test('beside a field, a name that is none gives its text to the line, before the summary', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: { ...BOTH, coupon: 'This code has expired.' }, message: 'Sold out.' });
    assert.equal(page.status(), `Sold out. This code has expired. ${SUMMARY}`);
    assert.equal(page.warnings().length, 1);
    assert.match(page.warnings()[0], /"coupon".*no such field.*name, quantity/);
});

test('when no name is a field their text stays off the page, and the console has it', async (t) => {
    const fields = [
        ...ORDER,
        ['input', { name: 'token', type: 'hidden' }],
        ['input', { name: 'off', disabled: '' }],
        ['button', { name: 'action' }, 'Draft'],
        field('', 'By id only', { id: 'only-an-id' })
    ];
    const page = refusingPage(t, { fields });
    const errors = { token: 'a', off: 'b', action: 'c', 'only-an-id': 'd', detail: 'pool exhausted', Name: 'e' };
    await page.send({ errors });
    assert.equal(page.status(), OWN_FAILED);
    assert.equal(page.warnings().length, 1);
    for (const name of Object.keys(errors)) {
        assert.ok(page.warnings()[0].includes(`"${name}"`), name);
    }
    await page.send({ errors, message: 'Try later.' });
    assert.equal(page.status(), 'Try later.');
});

test('a refused radio group is one question: all marked, one message, focus on the chosen one', async (t) => {
    const choice = (value) => ['input', { type: 'radio', name: 'size', value }];
    const page = refusingPage(t, { fields: [['fieldset', { class: 'dp-field' }, ['legend', {}, 'Size'], choice('s'), choice('m'), choice('l')]] });
    const radios = page.form.querySelectorAll('input');
    radios[1].checked = true;
    await page.send({ errors: { size: 'Sold out in that size.' } });
    assert.deepEqual(
        radios.map((one) => one.getAttribute('aria-invalid')),
        ['true', 'true', 'true']
    );
    assert.equal(page.form.querySelectorAll('.dp-field-error').length, 1);
    assert.equal(page.status(), '');
    assert.equal(page.document.activeElement, radios[1]);
    heardFrom(radios[2], 'change');
    assert.deepEqual(
        radios.map((one) => one.getAttribute('aria-invalid')),
        [null, null, null]
    );
});

test('a field outside the form gets its message, and loses it on change', async (t) => {
    const page = refusingPage(t);
    const outside = build(page.document, field('phone', 'Phone', { form: 'order' }));
    page.document.body.append(outside);
    const phone = dress(outside.querySelector('input'));
    await page.send({ errors: { phone: 'Taken.' } });
    assert.equal(page.line('phone'), 'Taken.');
    assert.equal(page.document.activeElement, phone);
    phone.dispatchEvent(new Event('change'));
    assert.equal(page.line('phone'), '');
});

test('our own check comes first where the answer also fails it, and there is one message', async (t) => {
    const page = refusingPage(t, { fields: [field('name', 'Name', { 'data-wrong': '' })] });
    const draft = page.find('#send');
    draft.formNoValidate = true;
    draft.setAttribute('data-dp-keep-answers', '');
    let resets = 0;
    page.form.reset = () => resets++;
    await page.send({ errors: { name: 'The server says no.' } });
    assert.equal(page.line('name'), 'Please fill this in.');
    assert.equal(resets, 0, 'a draft keeps its answers');
});

test('a list, another kind of value and a function that throws each say so in the console', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: [{ field: 'name', message: 'x' }] });
    assert.match(page.warnings().at(-1), /gave an array.*Object\.fromEntries\(list\.map/);
    await page.send({ errors: 'wrong' });
    assert.match(page.warnings().at(-1), /gave a string/);
    await page.send({ errors: { name: 5, quantity: BOTH.quantity } });
    assert.match(page.warnings().at(-1), /a number for "name"/);
    assert.deepEqual([page.line('name'), page.line('quantity')], ['', BOTH.quantity]);
    assert.equal(page.warnings().length, 3);
    await page.send({ message: { name: 'x' } });
    assert.match(page.warnings().at(-1), /"failed" .*gave an object.*use fieldErrors/);
    assert.equal(page.status(), OWN_FAILED);
});

test('a fieldErrors that throws goes to the console, and failed still has its say', async (t) => {
    const page = refusingPage(t, {
        options: {
            fieldErrors: () => {
                throw new Error('broken fields');
            }
        }
    });
    await page.send({ message: 'Sold out.' });
    assert.equal(page.status(), 'Sold out.');
    assert.ok(page.errors().some((line) => line.includes('broken fields')));
});

test('an option that enhanceForm() does not know is named, with the one that was meant', (t) => {
    const warnings = t.mock.method(console, 'warn', () => {});
    const document = fakePage();
    const form = () => {
        const made = build(document, ['form', {}]);
        made.elements = [];
        return made;
    };
    const said = () => warnings.mock.calls.map((call) => call.arguments[0]);
    enhanceForm(form(), { send: async () => {}, sent: 'a', failed: 'b', fieldErrors: () => ({}) });
    assert.deepEqual(said(), []);
    enhanceForm(form(), { fieldErors: () => ({}) });
    assert.equal(said()[0], '[depth-ui] enhanceForm() has no option "fieldErors". Did you mean fieldErrors?');
    enhanceForm(form(), { onSuccess: () => {} });
    assert.equal(said()[1], '[depth-ui] enhanceForm() has no option "onSuccess". It has: send, sent, failed, fieldErrors.');
});

test('a text that failed gives and a name that is no field also carries shows once', async (t) => {
    const page = refusingPage(t, { options: { failed: (error) => error.cause?.errors.other?.[0] } });
    await page.send({ errors: { ...BOTH, other: ['This code has expired.'] } });
    assert.equal(page.status(), `This code has expired. ${SUMMARY}`);
});

// each place a visitor who is still waiting may be found in, and each reason they are not
for (const [where, isMoved, place] of [
    ['on what had focus at the press', true, () => {}],
    ['on the button that was pressed', true, (page) => page.find('#send').focus()],
    ['on the page itself, as when a site disabled the button', true, (page) => (page.document.activeElement = page.document.body)],
    ['in another field', false, (page) => page.control('quantity').focus()],
    ['where they were, after answering something', false, (page) => page.act('quantity', 'input')],
    ['where they were, after a change without input', false, (page) => page.act('quantity', 'change')]
]) {
    test(`a late answer ${isMoved ? 'moves' : 'leaves'} a visitor ${where}`, async (t) => {
        const page = refusingPage(t);
        const start = build(page.document, ['button', { type: 'button' }, 'Elsewhere']);
        page.document.body.append(start);
        start.focus();
        page.press();
        place(page);
        const before = page.document.activeElement;
        await page.refuse({ errors: { name: BOTH.name } });
        assert.equal(page.document.activeElement, isMoved ? page.control('name') : before);
    });
}

test('a field left after input loses its message, also when no change came', async (t) => {
    const page = refusingPage(t);
    page.press();
    await page.refuse({ errors: BOTH });
    page.act('name', 'focusout');
    assert.equal(page.line('name'), BOTH.name, 'nothing was typed, so the message stays');
    page.act('quantity', 'input', 'focusout');
    assert.deepEqual([page.line('quantity'), page.line('name')], ['', BOTH.name]);
});

/** What a framework does when it draws the inside of the form anew. */
function redraw(page, ...trees) {
    page.form.replaceChildren(...trees.map((tree) => build(page.document, tree)));
    page.form.elements.forEach(dress);
}

const linesOf = (page) => page.form.querySelectorAll('.dp-form-status');
const SEND_BUTTON = ['button', { id: 'send', type: 'submit' }, 'Send'];

test("a redraw that takes the form's line away while it sends gets one new line", async (t) => {
    const page = refusingPage(t);
    page.press();
    redraw(page, ...ORDER, SEND_BUTTON);
    await page.refuse({ errors: BOTH, message: 'Sold out.' });
    assert.equal(linesOf(page).length, 1);
    assert.equal(page.status(), `Sold out. ${SUMMARY}`);
});

test('a button drawn anew from the busy one is not left busy, and the form sends again', async (t) => {
    let sends = 0;
    const page = refusingPage(t, { sending: () => sends++ });
    page.press();
    redraw(page, ...ORDER, ['button', { id: 'send', type: 'submit', 'data-dp-busy': '', 'aria-disabled': 'true' }, 'Send']);
    await page.refuse({ errors: BOTH });
    assert.deepEqual([page.find('#send').hasAttribute('data-dp-busy'), page.find('#send').hasAttribute('aria-disabled')], [false, false]);
    page.press();
    assert.equal(sends, 2);
});

test("fields drawn anew while the form sends get the server's messages, and still are checked", async (t) => {
    const page = refusingPage(t);
    page.press();
    redraw(page, ...ORDER, SEND_BUTTON);
    const drawn = page.control('name');
    await page.refuse({ errors: BOTH });
    assert.equal(page.control('name'), drawn);
    assert.deepEqual([page.line('name'), page.line('quantity')], [BOTH.name, BOTH.quantity]);
    assert.equal(page.form.noValidate, true);
    page.control('name').setAttribute('data-wrong', '');
    page.press();
    assert.equal(page.form.dataset.dpState, 'invalid');
    assert.notEqual(page.line('name'), '');
});

test('a form taken off the page while it sends is left alone: nothing thrown, read out or focused', async (t) => {
    const page = refusingPage(t);
    page.find('#send').focus();
    page.press();
    await page.heard();
    const before = page.document.activeElement;
    page.form.remove();
    await page.refuse({ errors: BOTH, message: 'Sold out.' });
    assert.equal(await page.heard(), 'Sending');
    assert.equal(page.document.activeElement, before);
    assert.equal(page.form.dataset.dpState, 'error', 'back on the page, it sends again');
});

test("typing after a redraw keeps the summary in the new line, so it doesn't get stuck", async (t) => {
    const page = refusingPage(t);
    page.press();
    redraw(page, ...ORDER, SEND_BUTTON);
    await page.refuse({ errors: BOTH });
    for (const name of ['name', 'quantity']) {
        assert.notEqual(page.status(), '');
        page.act(name, 'input', 'change');
    }
    assert.equal(page.status(), '');
});

test('the summary leaves out a field that is gone or disabled by now', async (t) => {
    const page = refusingPage(t, { fields: [...ORDER, field('phone', 'Phone'), field('town', 'Town')] });
    await page.send({ errors: { ...BOTH, phone: 'Taken.', town: 'Unknown.' } });
    page.control('name').closest('.dp-field').remove();
    page.control('phone').setAttribute('disabled', '');
    page.act('town', 'input', 'change');
    assert.equal(page.status(), '1 answer needs a look: How many.');
});

test("after Save draft, a control without a field line still shows the server's word, though it fails our own check", async (t) => {
    const page = refusingPage(t, { fields: [...ORDER, ['input', { name: 'code', 'data-wrong': '' }]] });
    page.find('#send').formNoValidate = true;
    await page.send({ errors: { code: 'No such code.' } });
    assert.ok(page.status().startsWith('No such code.'), page.status());
    assert.equal(page.control('code').getAttribute('aria-invalid'), 'true');
});

test('a mistyped option is answered with the nearest name, not the first one close to it', (t) => {
    const page = refusingPage(t, { options: { Sent: () => '', fieldErors: () => ({}) } });
    assert.deepEqual(page.warnings(), [
        '[depth-ui] enhanceForm() has no option "Sent". Did you mean sent?',
        '[depth-ui] enhanceForm() has no option "fieldErors". Did you mean fieldErrors?'
    ]);
});

test('when no wrong control can be shown, the page ends on the tab of the first one', (t) => {
    const panel = (content) => ['div', { class: 'dp-tabs-panel', hidden: '' }, content];
    const page = refusingPage(t, { fields: ORDER.map(panel) });
    const asked = [];
    for (const name of ['name', 'quantity']) {
        const control = page.control(name);
        control.setAttribute('data-wrong', '');
        control.checkVisibility = () => false;
        control.addEventListener('beforematch', () => asked.push(name));
    }
    page.press();
    assert.deepEqual(asked, ['name', 'quantity', 'name']);
});

test('a form that replaces another sends again, and alone hears a control outside both', async (t) => {
    const page = refusingPage(t);
    const outside = build(page.document, ['input', { name: 'code', form: 'order' }]);
    page.document.body.append(outside);
    dress(outside);
    Object.defineProperty(outside, 'form', { get: () => page.form, configurable: true });
    await page.send({ errors: { code: 'No such code.' } });
    let sends = 0;
    const old = page.form;
    const next = build(page.document, ['form', {}, ['button', {}, 'Send']]);
    old.remove();
    page.document.body.append(next);
    Object.defineProperty(next, 'elements', { get: () => [outside, next.querySelector('button')] });
    next.reset = () => {};
    page.form = next;
    enhanceForm(next, { send: () => sends++ });
    next.dispatchEvent(new Event('submit', { cancelable: true }));
    assert.equal(sends, 1);
    const line = old.querySelector('.dp-form-status').textContent;
    outside.dispatchEvent(new Event('input'));
    assert.equal(old.querySelector('.dp-form-status').textContent, line, 'the old form no longer answers');
});

test('a server text without a full stop gets one when something follows it, unless it ends with a mark', async (t) => {
    const page = refusingPage(t);
    for (const [message, said] of [
        ['Sold out', 'Sold out.'],
        ['Sold out!', 'Sold out!'],
        ['売り切れです。', '売り切れです。'],
        ['We sent “Why?”', 'We sent “Why?”']
    ]) {
        await page.send({ errors: BOTH, message });
        assert.equal(page.status(), `${said} ${SUMMARY}`);
    }
    await page.send({ errors: {}, message: 'Sold out' });
    assert.equal(page.status(), 'Sold out');
});

test('nothing to warn about: a text that failed gives back too, or an empty list for no errors', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: { ...BOTH, non_field_errors: 'Sold out.' }, message: 'Sold out.' });
    assert.equal(page.status(), `Sold out. ${SUMMARY}`);
    await page.send({ errors: [] });
    assert.equal(page.status(), OWN_FAILED);
    assert.deepEqual(page.warnings(), []);
});

test('fixing one of three rows of one name leaves the messages of the others', async (t) => {
    const page = refusingPage(t, { fields: ['A', 'B', 'C'].map((row) => field('qty[]', `Row ${row}`)) });
    await page.send({ errors: { 'qty[]': 'Order 1 to 6 at a time.' } });
    const rows = page.form.querySelectorAll('input');
    heardFrom(rows[0], 'change');
    assert.deepEqual(
        rows.map((row) => row.closest('.dp-field').querySelector('.dp-field-error').textContent),
        ['', 'Order 1 to 6 at a time.', 'Order 1 to 6 at a time.']
    );
});

test('a fieldErrors that is no function is named when the form is enhanced', (t) => {
    const page = refusingPage(t, { options: { fieldErrors: { name: 'Taken.' } } });
    assert.deepEqual(page.warnings(), ['[depth-ui] "fieldErrors" of enhanceForm() has to be a function of what send() threw, and got an object.']);
});

test('the console says what to do about a promise, and about nested names', async (t) => {
    let given = Promise.resolve({});
    const page = refusingPage(t, { options: { fieldErrors: () => given } });
    await page.send({});
    given = { address: { city: 'Unknown.' } };
    await page.send({});
    const [promise, nested] = page.warnings();
    assert.match(promise, /a promise.*Read the answer in send\(\)/);
    assert.match(nested, /for "address".*Names are flat.*"address\.city"/);
});

test('after a refusal the button no longer shows as busy', async (t) => {
    const page = refusingPage(t);
    page.press();
    assert.equal(page.find('#send').hasAttribute('data-dp-busy'), true);
    await page.refuse({ errors: BOTH });
    assert.deepEqual([page.find('#send').hasAttribute('data-dp-busy'), page.find('#send').hasAttribute('aria-disabled')], [false, false]);
});

test('a visitor who has moved on finds no fold opened under them', async (t) => {
    const page = refusingPage(t, { fields: [['details', {}, ...ORDER]] });
    const elsewhere = build(page.document, ['button', { type: 'button' }, 'Elsewhere']);
    page.document.body.append(elsewhere);
    page.find('#send').focus();
    page.press();
    elsewhere.focus();
    await page.refuse({ errors: BOTH });
    assert.equal(Boolean(page.find('details').open), false);
});

test('a change without input while the form sends counts: that field gets no message', async (t) => {
    const page = refusingPage(t);
    page.press();
    page.act('name', 'change');
    await page.refuse({ errors: BOTH });
    assert.deepEqual([page.line('name'), page.line('quantity')], ['', BOTH.quantity]);
});

test('a list that starts with empty texts shows its first real one, and an object may have no prototype', async (t) => {
    const errors = Object.assign(Object.create(null), { name: ['', '  ', 'Taken.'] });
    const page = refusingPage(t, { options: { fieldErrors: () => errors } });
    await page.send({});
    assert.equal(page.line('name'), 'Taken.');
    assert.deepEqual(page.warnings(), []);
});

test('a field drawn outside the form after the press is heard', async (t) => {
    const page = refusingPage(t);
    page.press();
    const outside = build(page.document, ['input', { name: 'code', form: 'order' }]);
    page.document.body.append(outside);
    dress(outside);
    await page.refuse({ errors: { code: 'No such code.' } });
    assert.equal(outside.getAttribute('aria-invalid'), 'true');
    heardFrom(outside, 'change');
    assert.equal(outside.getAttribute('aria-invalid'), null);
});

test("a site's own words in the form's line are not written over as fields get fixed", async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: BOTH });
    page.find('.dp-form-status').textContent = 'Saved on this device.';
    page.act('name', 'input', 'change');
    assert.equal(page.status(), 'Saved on this device.');
});

test('a checked box of another name gets no focus', async (t) => {
    const box = (name) => ['input', { type: 'checkbox', name }];
    const page = refusingPage(t, { fields: [['div', { class: 'dp-field' }, box('terms'), box('news')]] });
    page.control('news').checked = true;
    page.find('#send').focus();
    await page.send({ errors: { terms: 'Please agree.', news: 'Not here yet.' } });
    assert.equal(page.document.activeElement, page.control('terms'));
});

test('our own check comes first for a refused control that fails it later', async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: { name: 'Taken.' } });
    page.control('name').setAttribute('data-wrong', '');
    page.act('name', 'input');
    assert.equal(page.line('name'), 'Please fill this in.');
});

test('our own check comes first in a field whose other control has the server message', async (t) => {
    const pair = ['div', { class: 'dp-field' }, ['input', { name: 'from' }], ['input', { name: 'until' }]];
    const page = refusingPage(t, { fields: [pair] });
    await page.send({ errors: { from: 'Booked.' } });
    page.control('until').setAttribute('data-wrong', '');
    page.act('until', 'input');
    assert.equal(page.find('.dp-field-error').textContent, 'Please fill this in.');
});

test('a refused answer that fails our own check keeps no server message once it is right', async (t) => {
    const page = refusingPage(t);
    page.control('name').setAttribute('data-wrong', '');
    page.find('#send').formNoValidate = true;
    await page.send({ errors: { name: 'Taken.' } });
    page.control('name').removeAttribute('data-wrong');
    page.act('name', 'input');
    assert.equal(page.line('name'), '');
});

test("a site's own words in a field's line stay as the form is sent again", async (t) => {
    const page = refusingPage(t);
    await page.send({ errors: BOTH });
    const line = page.control('name').closest('.dp-field').querySelector('.dp-field-error');
    line.textContent = 'Locked while we look into it.';
    page.control('name').willValidate = false; // as a browser has it once the site makes it readonly
    page.press();
    assert.equal(line.textContent, 'Locked while we look into it.');
});
