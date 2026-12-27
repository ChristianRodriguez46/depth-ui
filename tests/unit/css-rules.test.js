/* Rules every stylesheet in src/css keeps, read from the files themselves. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const folder = fileURLToPath(new URL('../../src/css/', import.meta.url));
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

/* In Firefox's own high contrast colors Highlight is 2.94:1 on Canvas, under
   the 3:1 a mark needs. CanvasText and Canvas read in every palette. A browser
   test can't see this: Chrome's Highlight is darker. */
test('nothing is marked with Highlight', () => {
    assert.deepEqual(
        sheets.filter(({ css }) => /\bHighlight\b/.test(css)).map(({ name }) => name),
        []
    );
});

/* The declarations of a stylesheet, each with the rules and at-rules around
   it. A "motion exception (property):" comment right before a declaration or a
   rule waives the list of properties that may move; "motion exception (gate):"
   waives the two motion gates. Each says its reason in the CSS. */
function declarations(css) {
    const text = css.replace(/\/\*\s*motion exception \((property|gate)\):[\s\S]*?\*\//g, ' @exception-$1 ').replace(/\/\*[\s\S]*?\*\//g, '');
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
const unmarked = (text) => text.replace(/@exception-(property|gate)/g, '').trim();
const isExcepted = (kind, { declaration, around }) => [declaration, ...around].some((text) => text.includes(`@exception-${kind}`));
const splitList = (text) => text.split(/,(?![^()]*(?:\([^()]*\)[^()]*)*\))/).map((item) => item.trim());

// the gate is on the root (or on the rule around, as &), in every selector of a list
const STOP_MOTION = /(:root|&)[^\s>+~]*:not\(\[data-dp-motion="off"\]\)/;
const isStopGate = (rule) => !rule.startsWith('@') && splitList(unmarked(rule)).every((selector) => STOP_MOTION.test(selector));
const isDeviceGate = (rule) => {
    const query = unmarked(rule);
    return (
        query.startsWith('@media') &&
        !/\b(not|or)\b/.test(query) &&
        splitList(query).every((branch) => branch.includes('prefers-reduced-motion: no-preference'))
    );
};

/* What starts motion: any transition or animation property (pausing starts
   none), and a custom property that holds a loop. A loop is never waived. */
function findUngated(found) {
    return found.filter((one) => {
        const declaration = unmarked(one.declaration);
        const isLoop = /\binfinite\b/.test(declaration);
        const starts =
            (/^(-webkit-)?(transition|animation)(-[a-z-]+)?\s*:/.test(declaration) && !/^(-webkit-)?animation-play-state/.test(declaration)) ||
            (declaration.startsWith('--') && isLoop);
        if (!starts || /:\s*none$/.test(declaration) || (!isLoop && isExcepted('gate', one))) return false;
        return !(one.around.some(isDeviceGate) && one.around.some(isStopGate));
    });
}

test('every transition and animation waits for both motion gates', () => {
    assert.deepEqual(
        findUngated(all).map(({ name, declaration }) => `${name}: ${declaration}`),
        []
    );
});

test('transitions move only opacity, translate, scale and rotate, or fade a color', () => {
    const wrong = all
        .filter((found) => /^(-webkit-)?transition(-property)?\s*:/.test(unmarked(found.declaration)) && !isExcepted('property', found))
        .flatMap(({ name, declaration }) =>
            splitList(unmarked(declaration).replace(/^[a-z-]+\s*:/, ''))
                .map((item) => item.split(/\s+/)[0])
                .filter((property) => property !== 'none' && !MOVING.includes(property) && !FADING.includes(property))
                .map((property) => `${name}: ${property}`)
        );
    assert.deepEqual(wrong, []);
});

test('keyframes move only opacity, translate, scale and rotate', () => {
    const wrong = all
        .filter(({ around }) => around.some((rule) => rule.includes('@keyframes')))
        .filter((found) => !isExcepted('property', found))
        .map(({ name, declaration }) => [name, unmarked(declaration).split(':')[0].trim()])
        .filter(([, property]) => !MOVING.includes(property))
        .map(([name, property]) => `${name}: ${property}`);
    assert.deepEqual(wrong, []);
});

test('every motion exception says which rule it waives', () => {
    const wrong = sheets
        .flatMap(({ name, raw }) => [...raw.matchAll(/motion exception[^:]*:/g)].map((match) => `${name}: ${match[0]}`))
        .filter((found) => !/motion exception \((property|gate)\):$/.test(found));
    assert.deepEqual(wrong, []);
});

const DEVICE = '@media (prefers-reduced-motion: no-preference)';
const STOP = ':root:not([data-dp-motion="off"])';

for (const [what, css] of [
    ['both gates, nested', `${DEVICE} { ${STOP} { & .a, & .b { transition: opacity 1s } } }`],
    ['both gates in every selector of a list', `${DEVICE} { ${STOP} .a, ${STOP} :is(.b, .c) { transition: opacity 1s } }`],
    ['a paused loop', '.a { animation-play-state: paused }'],
    ['motion taken away', '.a { transition: none }'],
    ['a waived gate', '.a { /* motion exception (gate): why */ animation: x 1s }']
]) {
    test(`the gate check passes ${what}`, () => assert.deepEqual(findUngated(declarations(css)), []));
}

for (const [what, css] of [
    ['no device gate', `${STOP} .a { transition: opacity 1s }`],
    ['no Stop motion gate', `${DEVICE} { .a { transition: opacity 1s } }`],
    ['one selector of a list ungated', `${DEVICE} { ${STOP} .a, .b { transition: opacity 1s } }`],
    ['the gate on a part, not the root', `${DEVICE} { .a:not([data-dp-motion="off"]) { transition: opacity 1s } }`],
    ['a longhand', '.c { transition-duration: 1s }'],
    ['a prefixed property', '.c { -webkit-transition: opacity 1s }'],
    ['a negated query', `@media not all and (prefers-reduced-motion: no-preference) { ${STOP} .a { transition: opacity 1s } }`],
    ['a query with another way in', `@media screen, (prefers-reduced-motion: no-preference) { ${STOP} .a { transition: opacity 1s } }`],
    ['a loop in a custom property', `${DEVICE} { :root { --x: spin 1s linear infinite } }`],
    ['a property exception', '.a { /* motion exception (property): why */ transition: transform 1s }'],
    ['a waived gate around a loop', '.a { /* motion exception (gate): why */ animation: spin 1s infinite }']
]) {
    test(`the gate check finds ${what}`, () => assert.equal(findUngated(declarations(css)).length, 1));
}

/* A browser without :has() drops the whole selector list, and with it the look
   of the parts that needed no :has(). */
test('in the field styles, :has() never shares a list with a selector that does without it', () => {
    const wrong = sheets
        .filter(({ name }) => /(form|field)\.css$/.test(name))
        .flatMap(({ css }) => [...css.matchAll(/([^{};]+)\{/g)].map(([, prelude]) => prelude.trim()))
        .filter((prelude) => {
            const parts = prelude.split(/,(?![^(]*\))/);
            const needing = parts.filter((part) => part.includes(':has(')).length;
            return needing > 0 && needing < parts.length;
        });
    assert.deepEqual(wrong, []);
});
