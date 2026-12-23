/* Rules every stylesheet in src/css keeps, read from the files themselves. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

const folder = new URL('../../src/css/', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const sheets = readdirSync(folder, { recursive: true })
    .filter((name) => String(name).endsWith('.css'))
    .map((name) => {
        const raw = readFileSync(join(folder, String(name)), 'utf8');
        return { name: String(name), raw, css: raw.replace(/\/\*[\s\S]*?\*\//g, '') };
    });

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

/* The declarations of a stylesheet, each with the rules and at-rules around
   it. A "motion exception:" comment right before a declaration or a rule
   carries over as an exception, with its reason written in the CSS. */
function declarations(css) {
    const text = css.replace(/\/\*\s*motion exception:[\s\S]*?\*\//g, ' @exception ').replace(/\/\*[\s\S]*?\*\//g, '');
    const found = [];
    const around = [];
    let start = 0;
    for (let at = 0; at < text.length; at += 1) {
        if (text[at] === '{') {
            around.push(text.slice(start, at).trim());
            start = at + 1;
        } else if (text[at] === ';' || text[at] === '}') {
            const declaration = text.slice(start, at).trim();
            if (declaration) found.push({ declaration, around: [...around] });
            if (text[at] === '}') around.pop();
            start = at + 1;
        }
    }
    return found;
}

const MOVING = ['opacity', 'translate', 'scale', 'rotate'];
const FADING = ['color', 'background-color', 'border-color', 'outline-color', 'overlay', 'display'];
const all = sheets.flatMap(({ name, raw }) => declarations(raw).map((found) => ({ name, ...found })));
const excepted = ({ declaration, around }) => declaration.includes('@exception') || around.some((rule) => rule.includes('@exception'));
const clean = (declaration) => declaration.replace('@exception', '').trim();

test('every transition and animation waits for both motion gates', () => {
    const outside = all
        .filter((found) => /^(transition|animation)(-name|-property)?\s*:/.test(clean(found.declaration)) && !/:\s*none$/.test(found.declaration))
        .filter((found) => !excepted(found))
        .filter(
            ({ around }) =>
                !(
                    around.some((rule) => rule.includes('prefers-reduced-motion: no-preference')) &&
                    around.some((rule) => rule.includes(':not([data-dp-motion="off"])'))
                )
        )
        .map(({ name, declaration }) => `${name}: ${declaration}`);
    assert.deepEqual(outside, []);
});

test('transitions move only opacity, translate, scale and rotate, or fade a color', () => {
    const wrong = all
        .filter((found) => /^transition(-property)?\s*:/.test(clean(found.declaration)) && !excepted(found))
        .flatMap(({ name, declaration }) =>
            declaration
                .replace(/^transition(-property)?\s*:/, '')
                .split(/,(?![^(]*\))/)
                .map((item) => item.trim().split(/\s+/)[0])
                .filter((property) => property !== 'none' && !MOVING.includes(property) && !FADING.includes(property))
                .map((property) => `${name}: ${property}`)
        );
    assert.deepEqual(wrong, []);
});

test('keyframes move only opacity, translate, scale and rotate', () => {
    const wrong = all
        .filter(({ around }) => around.some((rule) => rule.includes('@keyframes')))
        .filter((found) => !excepted(found))
        .map(({ name, declaration }) => [name, declaration.split(':')[0].trim()])
        .filter(([, property]) => !MOVING.includes(property))
        .map(([name, property]) => `${name}: ${property}`);
    assert.deepEqual(wrong, []);
});

test('the motion test finds what it should', () => {
    const sample = declarations(
        '@media (prefers-reduced-motion: no-preference) { :root:not([data-dp-motion="off"]) .a { transition: opacity 1s; } } .b { /* motion exception: why */ animation: x 1s; }'
    );
    assert.deepEqual(sample[0].around, ['@media (prefers-reduced-motion: no-preference)', ':root:not([data-dp-motion="off"]) .a']);
    assert.equal(excepted(sample[1]), true);
});
