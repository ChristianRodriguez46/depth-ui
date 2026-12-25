/* The order of the cascade layers, read from the built style files. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const read = (path) => readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const ORDER = '@layer depth.tokens, depth.base, depth.components, depth.rendered, depth.utilities;';

test('both style files set the same layer order before anything else', () => {
    for (const file of ['dist/depth-ui.css', 'dist/depth-ui-rendered.css']) {
        assert.equal(read(file).trim().split('\n')[0].trim(), ORDER, file);
    }
});

test('every utility file is inside the utilities layer', () => {
    const css = read('dist/depth-ui.css');
    const start = css.indexOf('@layer depth.utilities {');
    assert.ok(start > css.indexOf('@layer depth.components {'), 'the utilities block comes after the components');
    for (const file of readdirSync(new URL('../../src/css/utilities/', import.meta.url))) {
        assert.ok(css.slice(start).includes(read(`src/css/utilities/${file}`).trim()), `${file} is missing from the layer`);
    }
});
