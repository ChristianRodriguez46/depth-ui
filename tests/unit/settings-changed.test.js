/* What counts as changed on a page whose HTML names no theme and no version. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeBrowser } from './browser.js';

fakeBrowser();
const settings = await import('../../src/js/settings.js');

test('choosing the theme or version the page already shows is no change', () => {
    settings.set({ theme: 'fig', version: 'basic' });
    assert.deepEqual(settings.findChangedSettings(), []);
    settings.set({ theme: '', version: '' });
    assert.deepEqual(settings.findChangedSettings(), []);
    settings.set({ theme: 'harbor', version: 'rendered' });
    assert.deepEqual(settings.findChangedSettings(), ['theme', 'version']);
});
