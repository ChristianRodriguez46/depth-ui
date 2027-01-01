/* set() before startSettings(), on a page without head.js: what the page's own
   HTML said is still read before any saved choice changes it. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeBrowser } from './browser.js';

const { root } = fakeBrowser();
root.setAttribute('data-dp-theme', 'fig');
const settings = await import('../../src/js/settings.js');

test('an early set() keeps the page defaults', () => {
    settings.set({ theme: 'harbor' });
    settings.reset();
    assert.equal(root.getAttribute('data-dp-theme'), 'fig');
});
