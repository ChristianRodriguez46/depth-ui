/* The panel's controls option: which controls it holds, and the way back to a
   saved choice whose control was left out. */
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { openPanelPage } from './panel-page.js';

const { document, listControls, save, addSettingsPanel, settings } = await openPanelPage({ 'data-dp-theme': 'fig', 'data-dp-text': '130' });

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

test('with controls left out, the panel holds what it always did', () => {
    assert.deepEqual(listControls(), ALL);
    assert.deepEqual(listControls({ versions: true }), ['theme', 'version', ...ALL.slice(1)]);
    save({ version: 'rendered' });
    assert.deepEqual(listControls(), ALL, 'a saved choice adds nothing without controls');
});

test('controls is the whole list, in the panel order', () => {
    assert.deepEqual(listControls({ controls: ['motion', 'text', 'look', 'text'] }), ['look', 'text', 'motion']);
    assert.deepEqual(listControls({ controls: ['spacing'] }), ['spacing']);
    assert.deepEqual(listControls({ controls: ['toasts', 'links'] }), ['toasts', 'links']);
    assert.deepEqual(listControls({ controls: NAMES.split(', ') }), ['theme', 'version', ...ALL.slice(1)]);
});

test('a group or the switches with nothing in them leave no markup', () => {
    document.body.replaceChildren();
    const only = (controls) => {
        document.body.replaceChildren();
        return addSettingsPanel({ controls }).innerHTMLWrites[0];
    };
    assert.doesNotMatch(only(['text']), /<div>\s*<\/div>/);
    assert.doesNotMatch(only(['links']), /<fieldset/);
});

test('controls says whether the theme choice is there, themes which ones', () => {
    const themes = { fig: 'Fig', harbor: 'Harbor' };
    assert.deepEqual(listControls({ controls: ['look'], themes }), ['look']);
    assert.deepEqual(listControls({ controls: ['look', 'theme'], themes }), ['theme', 'look']);
    assert.deepEqual(listControls({ controls: ['look', 'theme'], themes: { fig: 'Fig' } }), ['look']);
    assert.deepEqual(listControls({ controls: ['look', 'theme'], themes: {} }), ['look']);
});

test('controls wins over versions', () => {
    assert.deepEqual(listControls({ controls: ['look'], versions: true }), ['look']);
    assert.deepEqual(listControls({ controls: ['version'] }), ['version']);
    assert.deepEqual(listControls({ controls: ['version'], versions: false }), ['version']);
});

test('unknown names get one warning, and the rest works', () => {
    let found;
    const said = warnings(() => (found = listControls({ controls: ['text', 'Motion', 'size', 7] })));
    assert.deepEqual(found, ['text']);
    assert.deepEqual(said, [`[depth-ui] panel controls does not know Motion, size, 7; the names are ${NAMES}`]);
});

test('controls that is not a list gets a warning and the usual panel', () => {
    for (const controls of ['text', { text: true }, null, true]) {
        let found;
        const said = warnings(() => (found = listControls({ controls })));
        assert.deepEqual(found, ALL, String(controls));
        assert.deepEqual(said, [`[depth-ui] panel controls takes a list of names, such as ['look', 'text']; the names are ${NAMES}`]);
    }
});

test('an empty list, or nothing left in it, makes no panel and no button', () => {
    save({ text: '150' });
    warnings(() => {
        for (const options of [{ controls: [] }, { controls: ['size'] }]) {
            assert.equal(listControls(options), null);
            assert.equal(document.body.children.length, 0);
        }
    });
    save({});
    assert.equal(listControls({ controls: ['theme'], themes: {} }), null);
    assert.equal(document.body.children.length, 0);
});

test('a saved choice brings its control, and setting it back takes it away', () => {
    save({ text: '150', contrast: 'more' });
    assert.deepEqual(listControls({ controls: ['look'] }), ['look', 'text', 'contrast']);
    save({ text: '130', contrast: '' }); // both as the page has them again
    assert.deepEqual(listControls({ controls: ['look'] }), ['look']);
});

test('a saved choice brings a panel when the listed choice has nothing to offer', () => {
    save({ text: '150' });
    assert.deepEqual(listControls({ controls: ['theme'], themes: {} }), ['text']);
});

test('a saved version brings its control, and a single theme stays hidden', () => {
    save({ version: 'rendered', theme: 'harbor' });
    assert.deepEqual(listControls({ controls: ['look'], themes: { fig: 'Fig' } }), ['version', 'look']);
    assert.deepEqual(listControls({ controls: ['look'] }), ['theme', 'version', 'look']);
});

test('the Colors choice comes back only when it offers the theme of the page', () => {
    save({ theme: 'harbor' });
    assert.deepEqual(listControls({ controls: ['look'], themes: { orchard: 'Orchard', harbor: 'Harbor' } }), ['look']);
    assert.deepEqual(listControls({ controls: ['look'], themes: { fig: 'Fig', orchard: 'Orchard' } }), ['theme', 'look']);
});

test('what the page shows without saying is not a change', () => {
    save({ version: 'basic', theme: 'fig', look: '', links: '' });
    assert.deepEqual(listControls({ controls: ['text'] }), ['text']);
});

test('reset clears a saved choice whose control was left out', () => {
    settings.set({ text: '150', spacing: 'wide' });
    assert.deepEqual(listControls({ controls: ['look'] }), ['look', 'text', 'spacing']);
    settings.reset();
    assert.equal(localStorage.getItem('depth-ui'), '{}');
    assert.equal(document.documentElement.getAttribute('data-dp-text'), '130');
    assert.equal(document.documentElement.hasAttribute('data-dp-spacing'), false);
    assert.deepEqual(listControls({ controls: ['look'] }), ['look']);
});

test("what the page's own HTML sets never brings a control", () => {
    assert.deepEqual(listControls({ controls: ['look'] }), ['look']);
    save({ text: '' }); // the visitor chose the normal size over the page's 130%
    assert.deepEqual(listControls({ controls: ['look'] }), ['look', 'text']);
});
