/* describeValue(): how an error or a warning names a wrong value. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { describeValue } from '../../src/js/describe-value.js';

test('names the kind, with null and a list told apart from other objects', () => {
    const named = [null, undefined, [], {}, 'x', 7, () => {}].map((value) => describeValue(value));
    assert.deepEqual(named, ['null', 'undefined', 'a list', 'object', 'string', 'number', 'function']);
});

test('takes the word a message has for a list', () => {
    assert.equal(describeValue([], { listAs: 'object' }), 'object');
});

test('words it with its article for a sentence', () => {
    const values = [[], {}, Promise.resolve(), 7, true, () => {}];
    const named = values.map((value) => describeValue(value, { withArticle: true, listAs: 'an array' }));
    assert.deepEqual(named, ['an array', 'an object', 'a promise', 'a number', 'a boolean', 'a function']);
});
