/* The dropdown menu's keyboard and choice logic on the small fake page. The
   popover itself (opening, Escape, clicks outside) is the browser's, so the
   menu part of tests/check.py covers it. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build, fakePage } from './dom.js';
import { startMenu, markMenuButton } from '../../src/js/menu.js';

/** Gives a fake element the popover and click methods the menu uses. */
function addPopover(menu, document) {
    menu.shown = false;
    const matches = menu.matches.bind(menu);
    menu.matches = (selector) => (selector === ':popover-open' ? menu.shown : matches(selector));
    const toggle = (open) => {
        menu.shown = open;
        send(document, menu, 'toggle', { newState: open ? 'open' : 'closed' });
    };
    menu.showPopover = () => toggle(true);
    menu.hidePopover = () => toggle(false);
}

/** Sends an event to the page as though it happened on target, the way delegation sees it. */
function send(document, target, type, fields = {}) {
    const event = new Event(type, { cancelable: true });
    Object.defineProperty(event, 'target', { value: target });
    Object.assign(event, fields);
    document.dispatchEvent(event);
    return event;
}

const press = (document, target, key, more = {}) => send(document, target, 'keydown', { key, ...more });
const item = (words, attributes = {}, ...more) => ['button', { class: 'dp-menu-item', role: 'menuitem', ...attributes }, words, ...more];

/** A button and its menu of items, started. */
function makeMenu(...items) {
    const document = fakePage();
    const tree = build(document, [
        'div',
        {},
        ['button', { popovertarget: 'actions' }, 'Actions'],
        ['div', { class: 'dp-menu', id: 'actions', popover: '', role: 'menu' }, ...items]
    ]);
    document.body.append(tree);
    const [button, menu] = tree.children;
    addPopover(menu, document);
    button.click = () => {
        send(document, button, 'click');
        (menu.shown ? menu.hidePopover : menu.showPopover)();
    };
    const choices = menu.querySelectorAll('.dp-menu-item');
    for (const choice of choices) {
        choice.click = () => send(document, choice, 'click');
    }
    startMenu();
    return { document, button, menu, choices };
}

const focused = (document) => document.activeElement.textContent;

test('a menu button is marked closed, and another popover button is left alone', () => {
    const document = fakePage();
    const tree = build(document, [
        'div',
        {},
        ['button', { popovertarget: 'actions' }, 'Actions'],
        ['button', { popovertarget: 'hint' }, 'Hint'],
        ['div', { class: 'dp-menu', id: 'actions', popover: '', role: 'menu' }],
        ['div', { id: 'hint', popover: '' }]
    ]);
    document.body.append(tree);
    const [button, other, menu] = tree.children;
    addPopover(menu, document);
    HTMLElement.prototype.popover = null; // as in a browser that has popovers
    [button, other].forEach(markMenuButton);
    delete HTMLElement.prototype.popover;
    assert.equal(button.getAttribute('aria-expanded'), 'false');
    assert.equal(other.getAttribute('aria-expanded'), null);
});

test('opening puts focus on the first item and says the button is expanded', () => {
    const { document, button } = makeMenu(item('Rename'), item('Share'));
    button.click();
    assert.equal(focused(document), 'Rename');
    assert.equal(button.getAttribute('aria-expanded'), 'true');
});

test('arrows go round at both ends, Home and End jump, disabled and hidden items are skipped', () => {
    const { document, button, menu } = makeMenu(item('One'), item('Two', { disabled: '' }), item('Three', { hidden: '' }), item('Four'));
    button.click();
    const keys = [
        ['ArrowDown', 'Four'],
        ['ArrowDown', 'One'],
        ['ArrowUp', 'Four'],
        ['Home', 'One'],
        ['End', 'Four']
    ];
    for (const [key, expected] of keys) {
        assert.equal(press(document, document.activeElement, key).defaultPrevented, true, key);
        assert.equal(focused(document), expected, key);
    }
    press(document, menu, 'ArrowUp'); // focus on the menu itself
    assert.equal(focused(document), 'Four');
});

test('Arrow Down and Up on the button open the menu at the first and last item', () => {
    const { document, button, menu } = makeMenu(item('One'), item('Two'));
    press(document, button, 'ArrowUp');
    assert.equal(menu.shown, true);
    assert.equal(focused(document), 'Two');
    press(document, button, 'ArrowDown');
    assert.equal(focused(document), 'One');
    assert.equal(menu.shown, true, 'an open menu is not toggled shut');
});

test('typing moves to the matching item, past the shortcut hint and hidden words', () => {
    const { document, button } = makeMenu(
        item('Paste', {}, ['kbd', { class: 'dp-menu-key' }, 'Q']),
        item('', {}, ['span', { 'aria-hidden': 'true' }, 'x '], 'Print'),
        item('Publish'),
        item('Ébauche'),
        item('Zoom', { 'aria-label': 'Quit zoom' })
    );
    button.click();
    press(document, document.activeElement, 'p');
    assert.equal(focused(document), 'x Print');
    press(document, document.activeElement, 'p');
    assert.equal(focused(document), 'Publish', 'the same letter again moves on');
    press(document, document.activeElement, 'p');
    assert.equal(focused(document), 'PasteQ', 'and round to the first');
});

test('letters typed close together are one word, and a space inside it does not press the item', (context) => {
    context.mock.timers.enable({ apis: ['Date'], now: 1000 });
    const { document, button } = makeMenu(item('Move'), item('Move to bin'), item('Zoom', { 'aria-label': 'Quit zoom' }), item('Ébauche'));
    button.click();
    for (const key of 'move t') {
        press(document, document.activeElement, key);
    }
    assert.equal(focused(document), 'Move to bin');
    context.mock.timers.tick(600);
    press(document, document.activeElement, 'é');
    assert.equal(focused(document), 'Ébauche');
    context.mock.timers.tick(600);
    press(document, document.activeElement, 'q');
    assert.equal(focused(document), 'Zoom', 'aria-label is what gets matched');
    context.mock.timers.tick(600);
    assert.equal(press(document, document.activeElement, ' ').defaultPrevented, false, 'Space presses the item');
});

test('keys that mean nothing here, or come with Ctrl, are left to the browser', () => {
    const { document, button } = makeMenu(item('<img onerror=alert(1)>'), item('\u{1F600}'), item('   '));
    button.click();
    const first = document.activeElement;
    for (const key of ['Escape', 'Enter', 'ArrowLeft', 'F2', 'Shift']) {
        assert.equal(press(document, first, key).defaultPrevented, false, key);
    }
    assert.equal(press(document, first, 'a', { ctrlKey: true }).defaultPrevented, false);
    assert.equal(press(document, first, 'ArrowDown', { isComposing: true }).defaultPrevented, false);
    press(document, first, 'z');
    assert.equal(document.activeElement, first, 'no match keeps focus');
    press(document, document, 'ArrowDown'); // a key with no element under it
});

test('an empty menu takes keys without an error', () => {
    const { document, button, menu } = makeMenu();
    button.click();
    for (const key of ['ArrowDown', 'Home', 'End', 'a', ' ']) {
        press(document, menu, key);
    }
    press(document, button, 'ArrowUp');
});

test('a button for something else, or for nothing, is left alone', () => {
    const { document } = makeMenu(item('One'));
    for (const target of ['', 'missing', 'javascript:alert(1)']) {
        const other = build(document, ['button', { popovertarget: target }, 'Other']);
        document.body.append(other);
        assert.equal(press(document, other, 'ArrowDown').defaultPrevented, false, target);
    }
});

test('Tab closes the menu and hands focus to the button, so the browser moves on from there', () => {
    const { document, button, menu } = makeMenu(item('One'));
    button.click();
    const event = press(document, document.activeElement, 'Tab');
    assert.equal(event.defaultPrevented, false);
    assert.equal(menu.shown, false);
    assert.equal(document.activeElement, button);
    assert.equal(button.getAttribute('aria-expanded'), 'false');
});

test('choosing an item closes the menu and focus goes back to the button', () => {
    const { document, button, menu, choices } = makeMenu(item('One'));
    button.click();
    choices[0].click();
    assert.equal(menu.shown, false);
    assert.equal(document.activeElement, button);
});

test('a choice sends focus home even when the click left it behind the menu', () => {
    const { document, button, choices } = makeMenu(item('One'));
    button.click();
    document.activeElement = document.body;
    choices[0].click();
    assert.equal(document.activeElement, button);
});

test('a disabled item does nothing and keeps the menu open', () => {
    const { document, button, menu, choices } = makeMenu(item('One', { 'aria-disabled': 'true' }));
    button.click();
    document.activeElement = document.body;
    const event = send(document, choices[0], 'click');
    assert.equal(event.defaultPrevented, true);
    assert.equal(document.activeElement, choices[0]);
    assert.equal(menu.shown, true);
});

test('checkbox items flip, radio items pick one of their own group', () => {
    const radio = (words, checked) => item(words, { role: 'menuitemradio', 'aria-checked': checked });
    const { button, choices } = makeMenu(
        ['div', { role: 'group' }, radio('Newest', 'true'), radio('Oldest', 'false')],
        ['div', { role: 'group' }, radio('Small', 'true')],
        item('Grid', { role: 'menuitemcheckbox' })
    );
    const [newest, oldest, small, grid] = choices;
    const states = () => [newest, oldest, small, grid].map((one) => one.getAttribute('aria-checked'));
    button.click();
    oldest.click();
    assert.deepEqual(states(), ['false', 'true', 'true', null]);
    button.click();
    grid.click();
    assert.equal(grid.getAttribute('aria-checked'), 'true');
    button.click();
    grid.click();
    assert.equal(grid.getAttribute('aria-checked'), 'false');
});

test('focus moved elsewhere on the page stays there when the menu closes', () => {
    const { document, button, menu } = makeMenu(item('One'));
    const field = build(document, ['input']);
    document.body.append(field);
    button.click();
    field.focus();
    menu.hidePopover();
    assert.equal(document.activeElement, field);
    for (const around of [document.body, button.parentNode]) {
        button.click();
        document.activeElement = around; // a click on nothing: Safari focuses what is around
        menu.hidePopover();
        assert.equal(document.activeElement, button);
    }
});

test('a toggle from another popover is ignored', () => {
    const { document, button } = makeMenu(item('One'));
    const other = build(document, ['div', { popover: '' }]);
    document.body.append(other);
    send(document, other, 'toggle', { newState: 'open' });
    assert.equal(button.getAttribute('aria-expanded'), null);
});
