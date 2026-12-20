import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { THEMES } from '../../src/js/themes.js';

const css = new URL('../../src/css/', import.meta.url);
const read = (name) => readFileSync(new URL(name, css), 'utf8');
const themeFiles = readdirSync(new URL('themes/', css)).filter((name) => name.endsWith('.css'));

/** Runs find_themes() from tools/build.py on some CSS. */
function findThemes(text) {
    const script =
        'import json, sys; sys.path.insert(0, "tools"); import build\n' +
        'try: print(json.dumps(build.find_themes(sys.stdin.read())))\n' +
        'except ValueError as error: print(json.dumps({"error": str(error)}))';
    const run = spawnSync('python', ['-c', script], { input: text, encoding: 'utf8', cwd: new URL('../../', import.meta.url) });
    assert.equal(run.status, 0, run.stderr);
    return JSON.parse(run.stdout);
}

test('the theme list has every theme file in src/css/themes', () => {
    assert.deepEqual([...THEMES].sort(), themeFiles.map((name) => name.replace('.css', '')).sort());
});

test('every theme in the list is defined in the CSS', () => {
    for (const name of THEMES) {
        const file = read(`themes/${name}.css`);
        assert.match(file, new RegExp(`\\[data-dp-theme="${name}"\\]`), name);
    }
});

test('the theme list is the one the build finds, and head.js has the same', () => {
    const all = ['tokens.css', ...themeFiles.map((name) => `themes/${name}`)].map(read).join('\n');
    assert.deepEqual(findThemes(all), THEMES);
    const head = readFileSync(new URL('../../src/js/head.js', import.meta.url), 'utf8');
    const listed = head.match(/var themes = \[([^\]]*)\];/)[1];
    assert.deepEqual(
        listed.split(',').map((name) => name.trim().slice(1, -1)),
        THEMES
    );
});

test('every name in the list is plain', () => {
    for (const name of THEMES) {
        assert.match(name, /^[a-z][a-z0-9-]{0,31}$/);
    }
});

test('the build finds themes however the selector is written', () => {
    const found = findThemes(`
        :root, [data-dp-theme="fig"] { color: red; }
        [data-dp-theme='mint'] .x { color: red; }
        [data-dp-theme=ocean] { color: red; }
        [ data-dp-theme = "night-2" i ] { color: red; }
        [data-dp-theme="fig"]:not([data-dp-fonts]) { color: red; }
        [data-dp-theme] .any-theme { color: red; }
        [data-dp-theme^="part"], [data-dp-theme*="part"] { color: red; }
        /* [data-dp-theme="old"] was taken out */
    `);
    assert.deepEqual(found, ['fig', 'mint', 'ocean', 'night-2']);
});

test('the build refuses a theme name that is not plain', () => {
    for (const name of ['Bad Name', 'Mint', '../x', 'a/b', '<script>', "a'b", 'x'.repeat(40), '', '-x', '2x', 'café', '🌙', 'a b', 'a\\"b']) {
        const found = findThemes(`[data-dp-theme="${name}"] { color: red; }`);
        assert.ok(found.error, `${name} was taken: ${JSON.stringify(found)}`);
        assert.match(found.error, /isn't plain/);
    }
});

test('the build finds nothing in CSS without themes', () => {
    assert.deepEqual(findThemes(''), []);
    assert.deepEqual(findThemes('.dp-card { color: red; }'), []);
});
