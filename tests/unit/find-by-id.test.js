/* findTarget(): the element an address points at, however its id is written. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { findById, findTarget } from '../../src/js/find-by-id.js';

/** A page with these ids, which notes each one it is asked for. */
function pageWith(...ids) {
    const asked = [];
    return { asked, getElementById: (id) => (asked.push(id), ids.includes(id) ? id : null) };
}

const cases = [
    ['plain letters', '#menu', ['menu'], 'menu'],
    ['an accent, as a browser writes the address', '#caf%C3%A9', ['café'], 'café'],
    ['a space', '#opening%20hours', ['opening hours'], 'opening hours'],
    ['a lone percent sign', '#50%', ['50%'], '50%'],
    ['a percent sign before other letters', '#100%-wool', ['100%-wool'], '100%-wool'],
    ['a lone percent sign and an accent', '#100%-caf%C3%A9', ['100%-café'], '100%-café'],
    ['bytes that are no letter', '#%E0%A4%A', ['%E0%A4%A'], '%E0%A4%A'],
    ['%20 written in the id itself', '#a%20b', ['a%20b'], 'a%20b'],
    ['the name as written before the decoded one', '#a%20b', ['a b', 'a%20b'], 'a%20b'],
    ['a name nothing has', '#50%-off', ['menu'], null],
    ['nothing after the #', '#', ['', 'menu'], null],
    ['no address', '', ['', 'menu'], null]
];
for (const [name, hash, ids, found] of cases) {
    test(`an address finds its element: ${name}`, () => {
        const page = pageWith(...ids);
        assert.equal(
            findTarget(hash, (id) => findById(id, page)),
            found
        );
        assert.ok(!page.asked.includes(''), 'no empty id is asked for');
    });
}
