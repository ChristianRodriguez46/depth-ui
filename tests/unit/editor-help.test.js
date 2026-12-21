import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

const src = new URL('../../src/', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const help = JSON.parse(readFileSync(join(src, 'editor-help.json'), 'utf8'));

/** Every file under a folder with one of the given endings. */
function listFiles(folder, endings) {
    return readdirSync(folder, { withFileTypes: true, recursive: true })
        .filter((entry) => entry.isFile() && endings.some((ending) => entry.name.endsWith(ending)))
        .map((entry) => join(entry.parentPath, entry.name));
}

/** The names in src that match a pattern, from CSS and JS with their comments removed. */
function findNames(pattern, endings) {
    const found = new Set();
    for (const file of listFiles(src, endings)) {
        const text = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
        for (const match of text.matchAll(pattern)) found.add(match[1] ?? match[0]);
        // dataset.dpMissing is the attribute data-dp-missing
        const fromDataset = pattern.source.startsWith('data') ? text.matchAll(/dataset\.(dp[A-Z]\w*)/g) : [];
        for (const match of fromDataset) {
            found.add(match[1].replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`).replace(/^dp/, 'data-dp'));
        }
    }
    return found;
}

/** The names that are in the found set but in neither list. */
const missing = (found, listed, internal) => [...found].filter((name) => !(name in listed) && !internal.includes(name));
/** The names listed that no longer exist in src. */
const stale = (found, listed, internal) => [...Object.keys(listed), ...internal].filter((name) => !found.has(name));

test('every dp- class in the CSS is described for the editor', () => {
    const found = findNames(/\.(dp-[\w-]+)/g, ['.css']);
    assert.deepEqual(missing(found, help.classes, help.internal.classes), []);
    assert.deepEqual(stale(found, help.classes, help.internal.classes), []);
});

test('every data-dp- attribute in the CSS and scripts is described for the editor', () => {
    const found = findNames(/data-dp-[a-z-]+/g, ['.css', '.js']);
    assert.deepEqual(missing(found, help.attributes, help.internal.attributes), []);
    assert.deepEqual(stale(found, help.attributes, help.internal.attributes), []);
});

test('every --dp- token in the CSS and scripts is described for the editor', () => {
    const found = findNames(/--dp-[\w-]+/g, ['.css', '.js']);
    assert.deepEqual(missing(found, help.tokens, help.internal.tokens), []);
    assert.deepEqual(stale(found, help.tokens, help.internal.tokens), []);
});

test('every description is a plain sentence', () => {
    const texts = [
        ...Object.values(help.classes),
        ...Object.values(help.tokens),
        ...Object.values(help.attributes).flatMap((entry) => [entry.description, ...Object.values(entry.values ?? {})])
    ];
    for (const text of texts) assert.match(text, /^[A-Z0-9'].*\.$/, text);
});
