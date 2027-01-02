/* The public names, checked in plain Node with no page at all, the way a
   server or a build tool imports the library. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const NAMES = [
    'addSettingsPanel',
    'announce',
    'enhanceForm',
    'fetchHtml',
    'fetchJson',
    'fill',
    'hide',
    'html',
    'isDark',
    'prefersReducedMotion',
    'refresh',
    'setToastTime',
    'setWords',
    'settings',
    'settled',
    'showState',
    'skeletons',
    'start',
    'toast',
    'version'
];
const OLD = ['load', 'setState', 'getJson', 'getPart', 'form', 'panel', 'say', 'get', 'set', 'reset', 'isStill'];

assert.equal(typeof document, 'undefined', 'this file runs without a page');
const dp = await import('../../dist/js/depth-ui.js');

test('importing does not need a page', () => {
    assert.equal(typeof window, 'undefined');
    assert.equal(typeof document, 'undefined');
});

test('the library has exactly the approved names', () => {
    assert.deepEqual(Object.keys(dp).sort(), NAMES);
});

for (const name of OLD) {
    test(`the old name ${name} is gone`, () => {
        assert.equal(name in dp, false);
    });
}

test('settings and skeletons are real module namespaces', () => {
    for (const group of [dp.settings, dp.skeletons]) {
        assert.equal(Object.prototype.toString.call(group), '[object Module]');
        assert.equal(Object.isFrozen(group) || Object.isSealed(group), true, 'nobody can add to them');
    }
    assert.deepEqual(Object.keys(dp.settings).sort(), ['get', 'reset', 'set']);
    assert.deepEqual(Object.keys(dp.skeletons).sort(), ['cards', 'form', 'gallery', 'hero', 'list', 'nav', 'table']);
});

test('the named imports are the same functions as the dp ones', async () => {
    const { fill, settings } = await import('../../dist/js/depth-ui.js');
    assert.equal(fill, dp.fill);
    assert.equal(settings.get, dp.settings.get);
});

test('isDark, prefersReducedMotion and settings.get are safe without a page', () => {
    assert.equal(dp.isDark(), false);
    assert.equal(dp.prefersReducedMotion(), false);
    assert.equal(dp.settings.get('theme'), '');
});

test('version is the number in package.json', () => {
    const { version } = JSON.parse(readFileSync(new URL('../../package.json', import.meta.url), 'utf8'));
    assert.equal(dp.version, version);
    assert.match(dp.version, /^\d+\.\d+\.\d+/);
});
