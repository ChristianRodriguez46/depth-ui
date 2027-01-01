/* The way back to the Colors choice, on a page with a theme of its own. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { openPanelPage } from './panel-page.js';

const { listControls, save } = await openPanelPage({ 'data-dp-theme': 'sand' });
save({ theme: 'ocean' }); // what the site's own switch saved

test('themes without the theme of the page are no way back, so none show', () => {
    assert.deepEqual(listControls({ controls: ['look'] }), ['look']);
    assert.deepEqual(listControls({ controls: ['look'], themes: { ocean: 'Ocean', fig: 'Fig' } }), ['look']);
});

test('themes with the theme of the page bring the Colors choice back', () => {
    assert.deepEqual(listControls({ controls: ['look'], themes: { sand: 'Sand', ocean: 'Ocean' } }), ['theme', 'look']);
});
