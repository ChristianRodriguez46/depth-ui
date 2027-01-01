/* A sorted table whose rows are replaced is sorted again by refresh(). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';
import { build, fakePage } from './dom.js';
import { startTables } from '../../src/js/table.js';

const document = fakePage();
const row = (text) => ['tr', {}, ['td', {}, text]];

/** A sortable table of one column, with the parts of a real table that sorting reads. */
function tablePage(...texts) {
    const table = build(document, ['table', {}, ['thead', {}, ['tr', {}, ['th', { 'data-dp-sort': '' }, 'Number']]], ['tbody', {}, ...texts.map(row)]]);
    document.body.append(table);
    const [head, body] = table.children;
    const readRows = (part) => Object.defineProperty(part, 'rows', { get: () => part.children });
    [head, body].forEach(readRows);
    head.children.forEach((one) => Object.defineProperty(one, 'cells', { get: () => one.children }));
    const addCells = () => body.children.forEach((one) => Object.assign(one, { cells: one.children }));
    addCells();
    Object.assign(table, { tHead: head, tBodies: [body] });
    const header = head.children[0].children[0];
    Object.assign(header, { colSpan: 1, previousElementSibling: null });
    startTables(document);
    const pressSort = () => {
        const event = new Event('click');
        Object.defineProperty(event, 'target', { value: header.querySelector('.dp-table-sort') });
        document.dispatchEvent(event);
    };
    const replaceRows = (...next) => {
        body.replaceChildren(...next.map((text) => build(document, row(text))));
        addCells();
        body.children.forEach((one) => one.children.forEach((cell) => (cell.colSpan = 1)));
    };
    body.children.forEach((one) => one.children.forEach((cell) => (cell.colSpan = 1)));
    return { table, body, header, pressSort, replaceRows, read: () => body.children.map((one) => one.textContent) };
}

for (const [label, pick] of [
    ['the page', () => document],
    ['the table', (page) => page.table],
    ['its body', (page) => page.body],
    ['one new row', (page) => page.body.children[0]]
]) {
    test(`new rows are sorted as the visitor chose, without a word, after refreshing ${label}`, async () => {
        const page = tablePage('2', '3', '1');
        page.pressSort();
        page.pressSort();
        assert.deepEqual(page.read(), ['3', '2', '1']);
        await wait(150);
        const status = document.getElementById('dp-status');
        status.textContent = '';
        page.replaceRows('9', '4', '12');
        startTables(pick(page));
        assert.deepEqual(page.read(), ['12', '9', '4']);
        assert.equal(page.header.getAttribute('aria-sort'), 'descending');
        await wait(150);
        assert.equal(status.textContent, '');
        page.table.remove();
    });
}

test('a table nobody sorted keeps the order the page gave it', () => {
    const page = tablePage('2', '1');
    page.header.setAttribute('aria-sort', 'ascending'); // written by the page, over rows it ordered itself
    startTables(document);
    assert.deepEqual(page.read(), ['2', '1']);
    page.table.remove();
});
