import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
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

/* Runs the real commit check, with this config, on one message. */
const cli = fileURLToPath(import.meta.resolve('@commitlint/cli/cli.js'));
const lint = (message) =>
    new Promise((done) => {
        const run = spawn(process.execPath, [cli], { cwd: fileURLToPath(new URL('../..', import.meta.url)) });
        run.on('close', (code) => done(code === 0));
        run.stdin.end(message);
    });

test('the commit check passes first lines of up to 72 characters, in any script', async () => {
    const at72 = 'fix(loading): ' + 'a'.repeat(58);
    assert.equal(at72.length, 72);
    const messages = [
        at72,
        'fix(loading): refuse fetchHtml redirects to other sites',
        'docs: explain the menü for ☕ and 日本語 pages',
        'feat(forms)!: replace the old form names',
        'security(loading): clean what templates hold\n\n- Removes scripts\n- ' + 'x'.repeat(200)
    ];
    const passed = await Promise.all(messages.map(lint));
    assert.deepEqual(
        passed,
        messages.map(() => true),
        messages.filter((_, at) => !passed[at]).join(' | ')
    );
});

test('the commit check fails long, empty or badly formed first lines', async () => {
    const messages = [
        'fix(loading): ' + 'a'.repeat(59), // 73 characters
        'deps(deps-dev): bump @commitlint/config-conventional from 21.3.0 to 21.3.1',
        '',
        '   ',
        '\n\n',
        'fixed the loading',
        'feature(loading): add a thing',
        'FIX(loading): shout',
        'fix(loading):',
        'fix: ',
        '<script>alert(1)</script>',
        '../../etc/passwd'
    ];
    const passed = await Promise.all(messages.map(lint));
    assert.deepEqual(
        passed,
        messages.map(() => false),
        JSON.stringify(messages.filter((_, at) => passed[at]))
    );
});

/* Dependabot's first lines can't be shortened (see the test above), so the
   workflow skips the check on its pull requests, and only on those. */
test('the workflow skips the commit check for Dependabot and nobody else', () => {
    const workflow = readFileSync(new URL('../../.github/workflows/test.yml', import.meta.url), 'utf8');
    const step = workflow.slice(workflow.indexOf('- name: Commit messages'), workflow.indexOf('- name: Formatting'));
    const condition = step
        .match(/if: >-\n((?: {10}.*\n)+)/)[1]
        .replace(/\s+/g, ' ')
        .trim();
    assert.deepEqual(condition.split(' && '), [
        "github.event_name == 'pull_request'",
        "github.head_ref != 'main'",
        "github.head_ref != 'testing'",
        "github.head_ref != 'development'",
        "github.actor != 'dependabot[bot]'"
    ]);
    assert.doesNotMatch(condition, /\|\|/);
    assert.match(step, /run: npx commitlint --from "\$FROM" --to "\$TO" --verbose/);
});
