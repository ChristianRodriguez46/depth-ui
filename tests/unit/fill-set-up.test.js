/* What fill() puts in is set up, as refresh() does it, once start() has run.
   The tests run in order: start() runs only once in a file. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fakePage, build } from './dom.js';

const document = fakePage();
const dp = await import('../../src/js/depth-ui.js');

const give = (data) => async () => data;

/** A region to fill, on the page */
function makeRegion() {
    const region = build(document, ['section', { 'data-dp-region': '' }, ['div', { 'data-dp-content': '' }]]);
    document.body.append(region);
    return region;
}

/** What a server's list brings: a button to remove it with, and a sortable table */
const arrivals = () => [
    build(document, ['button', { 'data-dp-dismiss': '', hidden: '' }, 'Remove']),
    build(document, ['table', {}, ['thead', {}, ['tr', {}, ['th', { 'data-dp-sort': '' }, 'Order']]]])
];

const isSetUp = (region) => !region.querySelector('[data-dp-dismiss]').hidden && region.querySelectorAll('.dp-table-sort').length === 1;

test('before start(), fill() leaves what it shows as it is', async () => {
    const region = makeRegion();
    await dp.fill(region, { source: give(arrivals()) });
    assert.equal(region.querySelector('[data-dp-dismiss]').hidden, true);
    assert.equal(region.querySelector('.dp-table-sort'), null);
});

test('after start(), what fill() shows is set up before the region says ready', async () => {
    dp.start({ panel: false });
    const region = makeRegion();
    const heard = [];
    region.addEventListener('dp:state', ({ detail }) => detail.state === 'ready' && heard.push(isSetUp(region)));
    await dp.fill(region, { source: give(arrivals()) });
    assert.deepEqual(heard, [true]);
    dp.refresh(region);
    assert.equal(isSetUp(region), true);
    assert.equal(region.querySelector('.dp-table-sort').querySelectorAll('.dp-table-sort').length, 0, 'nothing twice');
});

test('a part that fails to set up leaves the content showing', async (t) => {
    const error = t.mock.method(console, 'error', () => {});
    const region = makeRegion();
    region.matches = () => {
        throw new Error('broken');
    };
    await dp.fill(region, { source: give(['Sample oat']), render: (items) => items });
    assert.equal(region.dataset.dpRegion, 'ready');
    assert.equal(error.mock.callCount(), 1);
});

test('loading.js alone brings no other part with it', () => {
    const seen = new Set();
    const follow = (file) => {
        if (!seen.has(file)) {
            seen.add(file);
            const source = readFileSync(new URL(`../../src/js/${file}`, import.meta.url), 'utf8');
            [...source.matchAll(/^import [^;]*?from '\.\/([\w-]+\.js)';/gms)].forEach(([, next]) => follow(next));
        }
    };
    follow('loading.js');
    assert.deepEqual(
        [...seen].filter((file) => ['depth-ui.js', 'table.js', 'form.js', 'rendered.js', 'toast.js'].includes(file)),
        []
    );
});
