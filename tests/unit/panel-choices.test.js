/* The panel's show option: which controls it holds, and the way back to a
   saved choice whose control was left out. */
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage } from './dom.js';

const document = fakePage();
HTMLElement.prototype.popover = null; // the panel needs a browser with popovers
// What the page's own HTML says
document.documentElement.setAttribute('data-dp-theme', 'fig');
document.documentElement.setAttribute('data-dp-text', '130');

/* The fake page keeps innerHTML as text, so the panel's own heading and reset
   button aren't there to find. A stand-in is enough to set it up. */
const create = document.createElement.bind(document);
document.createElement = (tag) => {
    const element = create(tag);
    if (tag === 'section') {
        element.querySelector = () => create('span');
    }
    return element;
};

document.body.prepend = (node) => document.body.replaceChildren(node, ...document.body.childNodes);

const { addSettingsPanel } = await import('../../src/js/panel.js');
const settings = await import('../../src/js/settings.js');

const save = (choices) => localStorage.setItem('depth-ui', JSON.stringify(choices));

/** Loads a new page's panel and lists its controls in the order they show, or null with no panel. */
function controls(options) {
    document.body.replaceChildren();
    const box = addSettingsPanel(options);
    if (!box) {
        return null;
    }
    return [...new Set([...box.innerHTMLWrites[0].matchAll(/name="dp-([a-z]+)"/g)].map((found) => found[1]))];
}

/** Runs action and gives back what it warned about. */
function warnings(action) {
    const said = [];
    const warn = console.warn;
    console.warn = (text) => said.push(text);
    try {
        action();
    } finally {
        console.warn = warn;
    }
    return said;
}

const ALL = ['theme', 'look', 'text', 'motion', 'toasts', 'contrast', 'links', 'spacing'];
const NAMES = 'theme, look, version, text, motion, contrast, links, spacing, toasts';

beforeEach(() => save({}));

test('with show left out, the panel holds what it always did', () => {
    assert.deepEqual(controls(), ALL);
    assert.deepEqual(controls({ versions: true }), ['theme', 'version', ...ALL.slice(1)]);
    save({ version: 'rendered' });
    assert.deepEqual(controls(), ALL, 'a saved choice adds nothing without show');
});

test('show is the whole list, in the panel order', () => {
    assert.deepEqual(controls({ show: ['motion', 'text', 'look', 'text'] }), ['look', 'text', 'motion']);
    assert.deepEqual(controls({ show: ['spacing'] }), ['spacing']);
    assert.deepEqual(controls({ show: ['toasts', 'links'] }), ['toasts', 'links']);
    assert.deepEqual(controls({ show: NAMES.split(', ') }), ['theme', 'version', ...ALL.slice(1)]);
});

test('a group or the switches with nothing in them leave no markup', () => {
    document.body.replaceChildren();
    const only = (show) => {
        document.body.replaceChildren();
        return addSettingsPanel({ show }).innerHTMLWrites[0];
    };
    assert.doesNotMatch(only(['text']), /<div>\s*<\/div>/);
    assert.doesNotMatch(only(['links']), /<fieldset/);
});

test('show says whether the theme choice is there, themes which ones', () => {
    const themes = { fig: 'Fig', harbor: 'Harbor' };
    assert.deepEqual(controls({ show: ['look'], themes }), ['look']);
    assert.deepEqual(controls({ show: ['look', 'theme'], themes }), ['theme', 'look']);
    assert.deepEqual(controls({ show: ['look', 'theme'], themes: { fig: 'Fig' } }), ['look']);
    assert.deepEqual(controls({ show: ['look', 'theme'], themes: {} }), ['look']);
});

test('show wins over versions', () => {
    assert.deepEqual(controls({ show: ['look'], versions: true }), ['look']);
    assert.deepEqual(controls({ show: ['version'] }), ['version']);
    assert.deepEqual(controls({ show: ['version'], versions: false }), ['version']);
});

test('unknown names get one warning, and the rest works', () => {
    let found;
    const said = warnings(() => (found = controls({ show: ['text', 'Motion', 'size', 7] })));
    assert.deepEqual(found, ['text']);
    assert.deepEqual(said, [`Depth UI: panel show does not know Motion, size, 7; the names are ${NAMES}`]);
});

test('a show that is not a list gets a warning and the usual panel', () => {
    for (const show of ['text', { text: true }, null, true]) {
        let found;
        const said = warnings(() => (found = controls({ show })));
        assert.deepEqual(found, ALL, String(show));
        assert.deepEqual(said, [`Depth UI: panel show takes a list of names, such as ['look', 'text']; the names are ${NAMES}`]);
    }
});

test('an empty list, or nothing left in it, makes no panel and no button', () => {
    save({ text: '150' });
    warnings(() => {
        for (const options of [{ show: [] }, { show: ['size'] }]) {
            assert.equal(controls(options), null);
            assert.equal(document.body.children.length, 0);
        }
    });
    save({});
    assert.equal(controls({ show: ['theme'], themes: {} }), null);
    assert.equal(document.body.children.length, 0);
});

test('a saved choice brings its control, and setting it back takes it away', () => {
    save({ text: '150', contrast: 'more' });
    assert.deepEqual(controls({ show: ['look'] }), ['look', 'text', 'contrast']);
    save({ text: '130', contrast: '' }); // both as the page has them again
    assert.deepEqual(controls({ show: ['look'] }), ['look']);
});

test('a saved choice brings a panel when the listed choice has nothing to offer', () => {
    save({ text: '150' });
    assert.deepEqual(controls({ show: ['theme'], themes: {} }), ['text']);
});

test('a saved version brings its control, and a single theme stays hidden', () => {
    save({ version: 'rendered', theme: 'harbor' });
    assert.deepEqual(controls({ show: ['look'], themes: { fig: 'Fig' } }), ['version', 'look']);
    assert.deepEqual(controls({ show: ['look'] }), ['theme', 'version', 'look']);
});

test('what the page shows without saying is not a change', () => {
    save({ version: 'basic', theme: 'fig', look: '', links: '' });
    assert.deepEqual(controls({ show: ['text'] }), ['text']);
});

test('reset clears a saved choice whose control was left out', () => {
    settings.set({ text: '150', spacing: 'wide' });
    assert.deepEqual(controls({ show: ['look'] }), ['look', 'text', 'spacing']);
    settings.reset();
    assert.equal(localStorage.getItem('depth-ui'), '{}');
    assert.equal(document.documentElement.getAttribute('data-dp-text'), '130');
    assert.equal(document.documentElement.hasAttribute('data-dp-spacing'), false);
    assert.deepEqual(controls({ show: ['look'] }), ['look']);
});

test("what the page's own HTML sets never brings a control", () => {
    assert.deepEqual(controls({ show: ['look'] }), ['look']);
    save({ text: '' }); // the visitor chose the normal size over the page's 130%
    assert.deepEqual(controls({ show: ['look'] }), ['look', 'text']);
});
