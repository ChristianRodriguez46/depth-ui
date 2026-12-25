/* The sort order of a table column, with its bad input. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { findOrder } from '../../src/js/table.js';

/** The texts in the order findOrder puts them. */
const sort = (texts, direction = 'ascending', language = 'en') => findOrder(texts, direction, language).map((i) => texts[i]);

test('money sorts by size, with signs, brackets and thousands', () => {
    const amounts = ['$1,248,300.00', '-$320', '$840.50', '(€1,000)', '\u2212$5', '0', '$-7'];
    assert.deepEqual(sort(amounts), ['(€1,000)', '-$320', '$-7', '\u2212$5', '0', '$840.50', '$1,248,300.00']);
    assert.deepEqual(sort(amounts, 'descending').at(0), '$1,248,300.00');
});

test('percents, direction marks and huge numbers', () => {
    assert.deepEqual(sort(['+9%', '-12%', '\u200f31%']), ['-12%', '+9%', '\u200f31%']);
    assert.deepEqual(sort(['99999999999999999999', '2', '100']), ['2', '100', '99999999999999999999']);
});

test('words sort by the alphabet, with numbers inside them by size', () => {
    assert.deepEqual(sort(['Item 10', 'item 2', 'Apple']), ['Apple', 'item 2', 'Item 10']);
    assert.deepEqual(sort(['ö', 'z', 'a'], 'ascending', 'sv'), ['a', 'z', 'ö']);
});

test('one word in a column of numbers sorts the column as text', () => {
    assert.deepEqual(sort(['10', 'Closed', '9']), ['9', '10', 'Closed']);
    assert.deepEqual(sort(['(5', '5)', '4']).length, 3);
});

test('empty cells stay at the bottom both ways', () => {
    assert.deepEqual(sort(['', '2', '   ', '1']), ['1', '2', '', '   ']);
    assert.deepEqual(sort(['', '2', '1'], 'descending'), ['2', '1', '']);
});

test('nothing, one row, attack strings and a bad language tag are all fine', () => {
    assert.deepEqual(findOrder([], 'ascending'), []);
    assert.deepEqual(findOrder(['only'], 'descending'), [0]);
    assert.deepEqual(sort(['<script>', '<img onerror=x>', '../', '😀']).length, 4);
    assert.deepEqual(sort(['b', 'a'], 'ascending', 'not a tag!'), ['a', 'b']);
});
