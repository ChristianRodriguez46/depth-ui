import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import config, { TYPES } from '../../commitlint.config.js';

const contributing = readFileSync(new URL('../../CONTRIBUTING.md', import.meta.url), 'utf8');

test('the commit check allows exactly the types CONTRIBUTING.md lists', () => {
    const commits = contributing.slice(contributing.indexOf('## Commits'), contributing.indexOf('## Tests'));
    const listed = [...commits.matchAll(/^\| `([a-z0-9]+)` \|/gm)].map(([, type]) => type);
    assert.equal(listed.length, 16);
    assert.deepEqual([...TYPES].sort(), [...listed].sort());
    assert.deepEqual(config.rules['type-enum'], [2, 'always', TYPES]);
});

test('the commit check keeps first lines under 72 characters', () => {
    assert.deepEqual(config.rules['header-max-length'], [2, 'always', 72]);
});
