import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fakeBrowser } from './browser.js';

fakeBrowser();

/* Stands in for the markup parser: keeps the HTML it was given and the style
   properties set afterwards, which is what a page with style-src 'self' allows. */
const written = [];
const properties = [];
const mark = (element) => Object.assign(element, { style: { setProperty: (name, value) => properties.push([name, value]) }, removeAttribute() {} });
globalThis.document.createElement = (tag) => {
    const holder = {
        content: {
            querySelectorAll: () => [],
            get firstElementChild() {
                return mark({ querySelectorAll: () => [] });
            }
        },
        set innerHTML(html) {
            written.push(html);
        }
    };
    return tag === 'template' ? holder : mark({});
};
const skeletons = await import('../../src/js/skeletons.js');

test('skeletons write no inline style attribute, so style-src needs no unsafe-inline', () => {
    skeletons.list(4);
    skeletons.table(2, 3);
    skeletons.cards(2);
    assert.equal(written.length, 3);
    for (const html of written) {
        assert.doesNotMatch(html, /\sstyle\s*=/i);
    }
});

test('glass hides its filter holder with the style object, not a style attribute', async () => {
    const attributes = [];
    const svgStyle = {};
    Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { userAgentData: { brands: [{ brand: 'Chromium' }] } } });
    Object.assign(globalThis, {
        CSS: { supports: () => true },
        matchMedia: (query) => ({ matches: query.includes('pointer: fine') }), // a desktop with a mouse
        ResizeObserver: class {
            observe() {}
            disconnect() {}
        }
    });
    globalThis.document.body = { append() {} };
    globalThis.document.querySelectorAll = () => [];
    globalThis.document.createElementNS = () => ({
        style: svgStyle,
        setAttribute: (name) => attributes.push(name),
        append() {},
        remove() {}
    });
    const { glass } = await import('../../src/js/effects/glass.js');
    glass()();
    assert.ok(!attributes.includes('style'));
    assert.equal(svgStyle.position, 'absolute');
});

test('every checkout in the test workflow leaves no token behind', () => {
    const workflow = readFileSync(new URL('../../.github/workflows/test.yml', import.meta.url), 'utf8');
    const checkouts = workflow.split('uses: actions/checkout@').slice(1);
    assert.ok(checkouts.length > 0);
    for (const step of checkouts) {
        assert.match(step.split(/\n\s*-\s/)[0], /persist-credentials: false/);
    }
});
