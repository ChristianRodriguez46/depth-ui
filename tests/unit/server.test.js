import { test } from 'node:test';
import assert from 'node:assert/strict';

/* On a server (Next, Astro, any render in Node) there is no window or document.
   Importing the library there, auto.js included, must not throw. This file runs
   in its own process, with no fake browser. */
test('importing auto.js on a server throws nothing', async () => {
    assert.equal(typeof document, 'undefined');
    await assert.doesNotReject(import('../../src/js/auto.js'));
});

test('start() on a server does nothing, so the browser can still start it later', async () => {
    const dp = await import('../../src/js/depth-ui.js');
    assert.doesNotThrow(() => dp.start());
});
