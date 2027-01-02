/* Every message the library writes to the console starts the same way, so a
   developer can tell ours apart and filter for them. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';

const SOURCE = new URL('../../src/js/', import.meta.url);
const CALL = /(?<![.\w])console\.(?:debug|info|log|warn|error)\(\s*/g;

/** @returns {string[]} Each call in the file's code, not in its comments, that doesn't open with the prefix. */
function listUnprefixed(name) {
    const code = readFileSync(new URL(name, SOURCE), 'utf8').replace(/^\s*(?:\*|\/\/|\/\*).*$/gm, '');
    return [...code.matchAll(CALL)]
        .map((found) => code.slice(found.index + found[0].length, found.index + found[0].length + 60))
        .filter((opening) => !/^['"`]\[depth-ui\] /.test(opening))
        .map((opening) => `${name}: ${opening.split('\n')[0]}`);
}

test('every console message starts with [depth-ui]', () => {
    const files = readdirSync(SOURCE, { recursive: true }).filter((name) => String(name).endsWith('.js'));
    assert.ok(files.length > 20, 'the scripts were found');
    assert.deepEqual(
        files.flatMap((name) => listUnprefixed(String(name).replaceAll('\\', '/'))),
        []
    );
});
