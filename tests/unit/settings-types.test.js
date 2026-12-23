import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

/* settings.js keeps the allowed values twice: in VALUES, which set() checks,
   and in the Choices type, which editors show. This keeps the two the same. */
const source = readFileSync(new URL('../../src/js/settings.js', import.meta.url), 'utf8');

const values = Object.fromEntries(
    [...source.slice(source.indexOf('const VALUES = {'), source.indexOf('};', source.indexOf('const VALUES = {'))).matchAll(/(\w+): \[([^\]]*)\]/g)].map(
        ([, name, list]) => [name, [...list.matchAll(/'([^']*)'/g)].map(([, value]) => value)]
    )
);
const typed = Object.fromEntries(
    [...source.matchAll(/@property \{'' \| ([^}]*)\} \[(\w+)\]/g)].map(([, list, name]) => [name, [...list.matchAll(/'([^']*)'/g)].map(([, value]) => value)])
);

test('the Choices type lists the same values as VALUES', () => {
    assert.ok(Object.keys(values).length > 0, 'VALUES was found');
    assert.deepEqual(typed, values);
});
