/* The README names every part and every function, so it can't fall behind the
   library. The docs' page list says which parts there are. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as dp from '../../dist/js/depth-ui.js';

const read = (path) => readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8');
const readme = read('README.md');
const DOCS = 'https://christianrodriguez46.github.io/depth-ui/docs/';

test('the README links the docs page of every part', () => {
    const pages = JSON.parse(read('docs/pages.json')).groups.flatMap((group) => group.pages);
    const parts = pages.filter((page) => page.about); // the line about a part, which only part pages have
    assert.ok(parts.length, 'docs/pages.json lists parts');
    const missing = parts.filter((page) => !readme.includes(`[${page.title}](${DOCS}${page.file})`)).map((page) => page.title);
    assert.deepEqual(missing, [], 'add these to "The parts" in README.md, in the group the docs have them in');
});

test('the README names every function and value of the script', () => {
    const missing = Object.keys(dp).filter((name) => !new RegExp(`\\bdp\\.${name}\\b`).test(readme));
    assert.deepEqual(missing, [], 'add these to "The JavaScript" in README.md');
});
