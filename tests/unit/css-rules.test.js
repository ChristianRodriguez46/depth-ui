/* Rules every stylesheet in src/css keeps, read from the files themselves. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

const folder = new URL('../../src/css/', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const sheets = readdirSync(folder, { recursive: true })
    .filter((name) => String(name).endsWith('.css'))
    .map((name) => ({ name: String(name), css: readFileSync(join(folder, String(name)), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '') }));

test('the stylesheets are found', () => {
    assert.ok(sheets.some((sheet) => sheet.name === 'tokens.css'));
});

test('stacking uses the --dp-layer tokens, never a bare number', () => {
    // -1, 0 and auto stay local to their own stacking context, so they need no name
    const named = /^(-1|0|auto|var\(--dp-layer-[a-z]+\))$/;
    const wrong = sheets.flatMap(({ name, css }) =>
        [...css.matchAll(/z-index:\s*([^;}]+)/g)]
            .map((match) => match[1].trim())
            .filter((value) => !named.test(value))
            .map((value) => `${name}: ${value}`)
    );
    assert.deepEqual(wrong, []);
});

test('every --dp-layer token used is defined in tokens.css', () => {
    const defined = new Set([...sheets.find((sheet) => sheet.name === 'tokens.css').css.matchAll(/(--dp-layer-[a-z]+):/g)].map((match) => match[1]));
    const used = sheets.flatMap(({ css }) => [...css.matchAll(/var\((--dp-layer-[a-z]+)\)/g)].map((match) => match[1]));
    assert.deepEqual(
        used.filter((name) => !defined.has(name)),
        []
    );
});
