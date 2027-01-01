import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build, fakePage } from './dom.js';

const document = fakePage();
const { startDialogs, revealDismiss } = await import('../../src/js/dialog.js');
startDialogs();
startDialogs();

const warnings = [];
console.warn = (message) => warnings.push(message);

const add = (tree) => {
    const element = build(document, tree);
    document.body.append(element);
    return element;
};

/** Clicks an element, as the browser would tell the page. */
function click(element, { prevented = false } = {}) {
    const event = new Event('click', { cancelable: true });
    Object.defineProperty(event, 'target', { value: element });
    if (prevented) {
        event.preventDefault();
    }
    document.dispatchEvent(event);
    return event;
}

const done = () => new Promise((resolve) => setTimeout(resolve, 20));

function fresh() {
    document.body.replaceChildren();
    document.activeElement = document.body;
    warnings.length = 0;
}

test('one listener of each kind, however often it is started', () => {
    assert.equal(document.listening.click, 1);
    assert.equal(document.listening.cancel, 1);
});

test('a button opens its dialog and keeps focus on record for the way back', () => {
    fresh();
    const button = add(['button', { 'data-dp-dialog': 'hours' }]);
    const dialog = add(['dialog', { id: 'hours' }]);
    const event = click(button);
    assert.equal(dialog.open, true);
    assert.equal(dialog.modal, true);
    assert.equal(document.activeElement, button, 'focused before showModal(), for Safari');
    assert.equal(event.defaultPrevented, true);
});

test('a second click on the opener leaves the open dialog alone', () => {
    fresh();
    const button = add(['button', { 'data-dp-dialog': 'hours' }]);
    const dialog = add(['dialog', { id: 'hours' }]);
    let opened = 0;
    const open = dialog.showModal.bind(dialog);
    dialog.showModal = () => ((opened += 1), open());
    click(button);
    click(button);
    assert.equal(opened, 1);
});

test('the same attribute inside the dialog closes it, from the text inside a button too', async () => {
    fresh();
    const dialog = add(['dialog', { id: 'hours' }, ['button', { 'data-dp-dialog': 'hours' }, ['span']]]);
    dialog.showModal();
    click(dialog.querySelector('span'));
    await done();
    assert.equal(dialog.open, false);
    assert.equal(dialog.hasAttribute('data-dp-leaving'), false);
});

for (const [name, id] of [
    ['a missing id', 'nowhere'],
    ['an empty value', ''],
    ['markup as the id', '<img src=x onerror=alert(1)>'],
    ['a target that is not a dialog', 'box']
]) {
    test(`data-dp-dialog with ${name} warns and does nothing`, () => {
        fresh();
        add(['div', { id: 'box' }]);
        const button = add(['button', { 'data-dp-dialog': id }]);
        const event = click(button);
        assert.equal(warnings.length, 1);
        assert.equal(event.defaultPrevented, false);
    });
}

test('a click the page already answered is left alone', () => {
    fresh();
    const button = add(['button', { 'data-dp-dialog': 'hours' }]);
    const dialog = add(['dialog', { id: 'hours' }]);
    click(button, { prevented: true });
    assert.equal(dialog.open, false);
});

test('a dialog removed while open is no longer found, and a new one opens', () => {
    fresh();
    const button = add(['button', { 'data-dp-dialog': 'hours' }]);
    const gone = add(['dialog', { id: 'hours' }]);
    click(button);
    gone.remove();
    click(button);
    assert.equal(warnings.length, 1);
    const next = add(['dialog', { id: 'hours' }]);
    click(button);
    assert.equal(next.open, true);
});

test('dismiss sends dp:dismiss and hides the element with that id', async () => {
    fresh();
    const note = add(['div', { id: 'note' }]);
    const button = add(['button', { 'data-dp-dismiss': 'note' }]);
    let heard = 0;
    note.addEventListener('dp:dismiss', (event) => {
        assert.equal(event.cancelable, true);
        assert.equal(event.bubbles, true);
        heard += 1;
    });
    click(button);
    click(button);
    await done();
    click(button);
    assert.equal(heard, 1, 'once, also when pressed again');
    assert.equal(note.hidden, true);
});

test('with no value, dismiss hides the alert around the button and leaves a spot with focus', async () => {
    fresh();
    const alert = add(['div', { class: 'dp-alert' }, ['button', { 'data-dp-dismiss': '' }]]);
    const button = alert.querySelector('button');
    button.focus();
    click(button);
    await done();
    assert.equal(alert.hidden, true);
    assert.equal(document.activeElement.textContent, 'Message dismissed');
});

test('with no value, dismiss hides the chip around the button and says which one went', async () => {
    fresh();
    const chip = add(['span', { class: 'dp-chip' }, ['span', {}], ['button', { 'data-dp-dismiss': '' }]]);
    chip.querySelector('span').textContent = ' Sourdough ';
    const button = chip.querySelector('button');
    button.focus();
    click(button);
    await done();
    assert.equal(chip.hidden, true);
    assert.equal(document.activeElement.textContent, 'Sourdough removed');
});

test("what a removed chip says is its name, without initials or the button's words", async () => {
    fresh();
    const chip = add(['span', { class: 'dp-chip' }, ['span', { 'aria-hidden': 'true' }], ['span', {}], ['button', { 'data-dp-dismiss': '' }]]);
    const [initials, name, button] = chip.children;
    initials.textContent = 'SP';
    name.textContent = ' Sample Person ';
    button.textContent = 'Remove Sample Person';
    button.focus();
    click(button);
    await done();
    assert.equal(document.activeElement.textContent, 'Sample Person removed');
});

test('preventDefault on dp:dismiss keeps the element', async () => {
    fresh();
    const note = add(['div', { id: 'note' }]);
    note.addEventListener('dp:dismiss', (event) => event.preventDefault());
    click(add(['button', { 'data-dp-dismiss': 'note' }]));
    await done();
    assert.equal(note.hidden, false);
});

for (const [name, id] of [
    ['a missing id', 'nowhere'],
    ['no alert or chip around it', '']
]) {
    test(`dismiss with ${name} warns and does nothing`, () => {
        fresh();
        const event = click(add(['button', { 'data-dp-dismiss': id }]));
        assert.equal(warnings.length, 1);
        assert.equal(event.defaultPrevented, false);
    });
}

test('a dismiss button that ships hidden is shown', () => {
    const button = build(document, ['button', { 'data-dp-dismiss': '', hidden: '' }]);
    revealDismiss(button);
    assert.equal(button.hidden, false);
});

test('a click on anything else, or on the page itself, is left alone', () => {
    fresh();
    for (const target of [add(['button']), document, null]) {
        assert.equal(click(target).defaultPrevented, false);
    }
    assert.equal(warnings.length, 0);
});

/** Presses Escape, as the browser would: the page hears cancel first, then the dialog. */
function escape(dialog, { cancelable = true } = {}) {
    const first = new Event('cancel', { cancelable });
    Object.defineProperty(first, 'target', { value: dialog });
    document.dispatchEvent(first);
    const event = new Event('cancel', { cancelable });
    dialog.dispatchEvent(event);
    return event;
}

function openDialog(attributes = { class: 'dp-dialog' }) {
    fresh();
    const dialog = add(['dialog', attributes]);
    dialog.showModal();
    return dialog;
}

test('Escape closes through the leaving motion', async () => {
    const dialog = openDialog();
    let finish;
    const finished = new Promise((resolve) => (finish = resolve));
    const motion = {
        playState: 'running',
        playbackRate: 1,
        timeline: document.timeline,
        effect: { getComputedTiming: () => ({ endTime: 5000 }) },
        currentTime: 0,
        finished
    };
    dialog.getAnimations = () => (dialog.hasAttribute('data-dp-leaving') ? [motion] : []);
    assert.equal(escape(dialog).defaultPrevented, true);
    await done();
    assert.equal(dialog.open, true, 'still on its way out');
    assert.equal(dialog.hasAttribute('data-dp-leaving'), true);
    motion.playState = 'finished';
    finish();
    await done();
    assert.equal(dialog.open, false);
});

test('a page that prevents cancel keeps its dialog open', async () => {
    const dialog = openDialog();
    dialog.addEventListener('cancel', (event) => event.preventDefault());
    escape(dialog);
    await done();
    assert.equal(dialog.open, true);
    assert.equal(dialog.hasAttribute('data-dp-leaving'), false);
});

for (const [name, attributes, options] of [
    ['a cancel the browser will not let be prevented', { class: 'dp-dialog' }, { cancelable: false }],
    ["a dialog that is not Depth UI's", {}, {}]
]) {
    test(`${name} is left to the browser`, async () => {
        const dialog = openDialog(attributes);
        assert.equal(escape(dialog, options).defaultPrevented, false);
        await done();
        assert.equal(dialog.hasAttribute('data-dp-leaving'), false);
    });
}

test('after a dismiss button, dp:close says the visitor closed it', async () => {
    fresh();
    const note = add(['div', { id: 'note' }]);
    const reasons = [];
    note.addEventListener('dp:close', (event) => reasons.push(event.detail.reason));
    click(add(['button', { 'data-dp-dismiss': 'note' }]));
    await done();
    assert.deepEqual(reasons, ['close']);
});

/* Which button closed it: the button's own value becomes the dialog's answer */
function question(attributes = {}) {
    const dialog = openDialog({ id: 'ask', class: 'dp-dialog', ...attributes });
    dialog.close();
    dialog.returnValue = '';
    const open = add(['button', { 'data-dp-dialog': 'ask', value: 'opener' }]);
    const answer = (more) => {
        const button = build(document, ['button', { 'data-dp-dialog': 'ask', ...more }]);
        dialog.append(button);
        return button;
    };
    return { dialog, open, answer };
}

test('a closing button with a value gives it to the dialog, before close', async () => {
    const { dialog, open, answer } = question();
    let heard;
    const close = dialog.close.bind(dialog);
    dialog.close = () => ((heard = dialog.returnValue), close());
    click(open);
    assert.equal(dialog.returnValue, '', 'the opener gives no answer');
    click(answer({ value: 'delete' }));
    await done();
    assert.equal(heard, 'delete');
});

for (const [what, attributes, expected] of [
    ['no value leaves the answer alone', {}, 'before'],
    ['an empty value counts', { value: '' }, '']
]) {
    test(`a closing button with ${what}`, async () => {
        const { dialog, open, answer } = question();
        click(open);
        dialog.returnValue = 'before';
        click(answer(attributes));
        await done();
        assert.equal(dialog.returnValue, expected);
    });
}

test('opening with our button clears the old answer', () => {
    const { dialog, open } = question();
    dialog.returnValue = 'delete';
    click(open);
    assert.equal(dialog.returnValue, '');
});

for (const [what, options] of [
    ['Escape or a click outside', {}],
    ['a cancel the browser will not let be prevented', { cancelable: false }]
]) {
    test(`leaving by ${what} clears the answer`, async () => {
        const dialog = openDialog();
        dialog.returnValue = 'delete';
        escape(dialog, options);
        await done();
        assert.equal(dialog.returnValue, '');
    });
}

test('a page that keeps its dialog open in cancel keeps the answer too', async () => {
    const dialog = openDialog();
    dialog.returnValue = 'delete';
    dialog.addEventListener('cancel', (event) => event.preventDefault());
    escape(dialog);
    await done();
    assert.equal(dialog.returnValue, 'delete');
});
