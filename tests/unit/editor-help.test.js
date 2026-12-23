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

/* The values each attribute lists feed hover help now and, later, the AI rules
   file and framework types. These keep them equal to what the code accepts,
   so nothing made from the file can spread a wrong value. */
const listed = (name) => Object.keys(help.attributes[name]?.values ?? {}).sort();
const read = (file) => readFileSync(join(src, file), 'utf8');
const css = listFiles(join(src, 'css'), ['.css'])
    .map((file) => readFileSync(file, 'utf8'))
    .join('\n');
const quoted = (text) => [...text.matchAll(/'([^']*)'/g)].map(([, value]) => value);

test('the settings list the values settings.js accepts', () => {
    const source = read('js/settings.js');
    const block = source.slice(source.indexOf('const VALUES = {'), source.indexOf('};', source.indexOf('const VALUES = {')));
    const values = Object.fromEntries([...block.matchAll(/(\w+): \[([^\]]*)\]/g)].map(([, name, list]) => [name, quoted(list).sort()]));
    assert.ok(Object.keys(values).length >= 7, 'VALUES was found');
    for (const [name, accepted] of Object.entries(values)) {
        assert.deepEqual(listed(`data-dp-${name}`), accepted, `data-dp-${name}`);
    }
});

test('data-dp-theme lists the themes the build found in the CSS', () => {
    const source = read('js/themes.js');
    const themes = quoted(source.slice(source.indexOf('export const THEMES'))).sort();
    assert.ok(themes.length >= 3, 'THEMES was found');
    assert.deepEqual(listed('data-dp-theme'), themes);
});

test('values the CSS styles by attribute are listed, and nothing listed is missing from the CSS', () => {
    for (const name of ['data-dp-fonts', 'data-dp-lines', 'data-dp-state']) {
        const styled = [...new Set([...css.matchAll(new RegExp(`\\[${name}="([^"]+)"\\]`, 'g'))].map(([, value]) => value))].sort();
        assert.ok(styled.length, `${name} is styled somewhere`);
        assert.deepEqual(listed(name), styled, name);
    }
});

test('every other listed value is used somewhere in src', () => {
    const js = listFiles(join(src, 'js'), ['.js'])
        .map((file) => readFileSync(file, 'utf8'))
        .join('\n');
    const everything = css + js;
    for (const [name, entry] of Object.entries(help.attributes)) {
        for (const value of Object.keys(entry.values ?? {})) {
            assert.ok(everything.includes(`${name}="${value}"`) || everything.includes(`'${value}'`), `${name}="${value}" is not used in src`);
        }
    }
});
