/* The collapse button, in plain Node with a stand-in for the page. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { startSidebar } from '../../src/js/sidebar.js';

/** A sidebar with its button, as far as the script looks at them. */
function fakeSidebar() {
    const attributes = new Set();
    const sidebar = {
        attributes,
        toggleAttribute: (name) => (attributes.delete(name) ? false : Boolean(attributes.add(name)))
    };
    const button = {
        expanded: 'true',
        setAttribute(_name, value) {
            this.expanded = value;
        },
        closest: (selector) => (selector === '.dp-sidebar' ? sidebar : button)
    };
    return { sidebar, button };
}

/** Starts the script and returns what one click on target does. */
function clicker() {
    let listener;
    globalThis.document = /** @type {any} */ ({ addEventListener: (_type, added) => (listener = added) });
    startSidebar();
    delete globalThis.document;
    return (target, defaultPrevented = false) => listener({ target, defaultPrevented });
}

test('a click collapses the sidebar and the next one expands it', () => {
    const click = clicker();
    const { sidebar, button } = fakeSidebar();
    click(button);
    assert.equal(sidebar.attributes.has('data-dp-collapsed'), true);
    assert.equal(button.expanded, 'false');
    click(button);
    assert.equal(sidebar.attributes.has('data-dp-collapsed'), false);
    assert.equal(button.expanded, 'true');
});

test('other clicks, and clicks the page already handled, change nothing', () => {
    const click = clicker();
    const { sidebar, button } = fakeSidebar();
    click({ closest: () => null });
    click({}); // text nodes and the document have no closest()
    click(button, true);
    assert.equal(sidebar.attributes.size, 0);
});
