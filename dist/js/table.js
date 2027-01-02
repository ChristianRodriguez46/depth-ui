/* Sortable and stacking tables. One click listener on the page serves every
   table, also the ones added later.

     <th scope="col" data-dp-sort>      gets a button that sorts its column
     <td data-dp-value="2026-01-08">    sorts by this instead of the text
     <table class="dp-table dp-table--stack">   keeps its table roles when it stacks */
import { announce } from './status.js';
import { sayWord } from './words.js';

/* One number, with an optional sign, currency, percent or brackets around it:
   -$1,200.50, ($320), 45% */
const NUMBER = /^\(?[+-]?\p{Sc}?[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?[%\p{Sc}]?\)?$/u;
const ROLES = [
    ['thead, tbody, tfoot', 'rowgroup'],
    ['tr', 'row'],
    ['thead th', 'columnheader'],
    ['tbody th, tfoot th', 'rowheader'],
    ['td', 'cell']
];

const listening = new WeakSet();
/** @type {WeakMap<HTMLTableElement, HTMLTableCellElement>} The header each table was last sorted by */
const chosen = new WeakMap();

/** @param {Element} element @param {string} selector @returns {Element[]} The matches in element, itself included. */
const findAll = (element, selector) => [...(element instanceof Element && element.matches(selector) ? [element] : []), ...element.querySelectorAll(selector)];

/** @param {string} text @returns {number | null} The number the text is, or null when it is something else. */
function readNumber(text) {
    // spaces and direction marks may sit between the parts; U+2212 is the minus sign
    const plain = text.replace(/[\s\u200e\u200f\u061c]/g, '').replace(/\u2212/g, '-');
    if (!NUMBER.test(plain) || plain.startsWith('(') !== plain.endsWith(')')) {
        return null;
    }
    const size = Number(plain.replace(/[^\d.]/g, ''));
    return plain.includes('-') || plain.startsWith('(') ? -size : size;
}

/** @param {string} language @returns {Intl.Collator} Sorts "Item 2" before "Item 10". */
function makeCollator(language) {
    const options = { numeric: true, sensitivity: /** @type {const} */ ('base') };
    try {
        return new Intl.Collator(language || undefined, options);
    } catch {
        return new Intl.Collator(undefined, options); // a lang attribute that is not a language tag
    }
}

/**
 * The order that sorts the texts of one column: by size when every one is a
 * number, else by the alphabet of the language. Empty ones stay last.
 * @example findOrder(['$40', '-$2'], 'ascending') // [1, 0]
 * @param {string[]} texts - One for each row, in the order they are now.
 * @param {'ascending' | 'descending'} direction
 * @param {string} [language] - Such as 'sv'. The visitor's own if left out.
 * @returns {number[]} The places of the texts, in their new order.
 */
export function findOrder(texts, direction, language = '') {
    const trimmed = texts.map((text) => text.trim());
    const numbers = trimmed.map(readNumber);
    const numeric = trimmed.every((text, i) => !text || numbers[i] !== null);
    const collator = makeCollator(language);
    const sign = direction === 'descending' ? -1 : 1;
    return trimmed
        .map((_, i) => i)
        .sort((a, b) => {
            if (!trimmed[a] || !trimmed[b]) {
                return Number(!trimmed[a]) - Number(!trimmed[b]);
            }
            return sign * (numeric ? numbers[a] - numbers[b] : collator.compare(trimmed[a], trimmed[b]));
        });
}

/** @param {Element} cell @returns {number} The column a header starts in, counting wide cells before it. */
function findColumn(cell) {
    let column = 0;
    for (let before = /** @type {any} */ (cell.previousElementSibling); before; before = before.previousElementSibling) {
        column += before.colSpan;
    }
    return column;
}

/** @param {HTMLTableRowElement} row @param {number} column @returns {string} What the row sorts by in that column. */
function readCell(row, column) {
    let end = 0;
    for (const cell of row.cells) {
        end += cell.colSpan;
        if (end > column) {
            return cell.getAttribute('data-dp-value') ?? cell.textContent;
        }
    }
    return '';
}

/**
 * Puts the rows of a header's table in the order of its column. Rows already in
 * order are not touched, and the row with focus stays where it is while the
 * others move around it, as a browser takes focus from a row that moves.
 * @param {HTMLTableCellElement} header
 * @param {'ascending' | 'descending'} direction
 */
function orderRows(header, direction) {
    const table = header.closest('table');
    const column = findColumn(header);
    const language = /** @type {HTMLElement | null} */ (table.closest('[lang]'))?.lang;
    for (const body of table.tBodies) {
        const rows = [...body.rows];
        const order = findOrder(
            rows.map((row) => readCell(row, column)),
            direction,
            language
        );
        if (order.every((from, to) => from === to)) {
            continue;
        }
        const sorted = order.map((i) => rows[i]);
        const at = Math.max(
            0,
            sorted.findIndex((row) => row.contains(document.activeElement))
        );
        sorted[at].before(...sorted.slice(0, at));
        sorted[at].after(...sorted.slice(at + 1));
    }
}

/** @param {HTMLTableCellElement} header Sorts its table by this column, the other way when it already is sorted by it. */
function sortBy(header) {
    const table = header.closest('table');
    const direction = header.getAttribute('aria-sort') === 'ascending' ? 'descending' : 'ascending';
    orderRows(header, direction);
    chosen.set(table, header);
    for (const row of table.tHead.rows) {
        for (const cell of row.cells) {
            cell.removeAttribute('aria-sort');
        }
    }
    header.setAttribute('aria-sort', direction);
    announce(sayWord('sortedBy', header.textContent.trim(), sayWord(direction)));
}

/** @param {Element} table Sorts the rows again by the column the visitor chose, as new ones may have come. */
function keepSorted(table) {
    const header = chosen.get(/** @type {HTMLTableElement} */ (table));
    const direction = /** @type {'ascending' | 'descending' | null} */ (header?.getAttribute('aria-sort'));
    // the page may have replaced the header, or taken its order back
    if (direction && table.contains(header)) {
        orderRows(header, direction);
    }
}

/** @param {Event} event */
function sortFromClick(event) {
    const button = /** @type {Element} */ (event.target)?.closest?.('.dp-table-sort');
    const header = /** @type {HTMLTableCellElement | null} */ (button?.closest('th[data-dp-sort]'));
    if (header?.closest('thead')) {
        sortBy(header);
    }
}

/**
 * Moves what a header holds into a button. Without the script the header stays
 * plain text, so there is never a button that does nothing.
 * @param {Element} header
 */
function addSortButton(header) {
    if (header.querySelector('a, button, input, select')) {
        return; // done already, or the header has its own control
    }
    const label = document.createElement('span');
    label.append(...header.childNodes);
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'dp-table-sort';
    button.append(label);
    header.append(button);
}

/** @param {Element} table Names the table's parts, which some browsers forget once CSS stacks them. */
function keepRoles(table) {
    table.setAttribute('role', 'table');
    for (const [selector, role] of ROLES) {
        table.querySelectorAll(selector).forEach((part) => part.setAttribute('role', role));
    }
}

/**
 * Sets up the tables in a part of the page: listens once for the whole page,
 * adds the sort buttons, names the parts of stacking tables and sorts new rows
 * as the visitor chose. start() and refresh() use it.
 * @example startTables(document)
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export function startTables(part) {
    if (!listening.has(document)) {
        listening.add(document);
        document.addEventListener('click', sortFromClick);
    }
    findAll(/** @type {Element} */ (part), 'thead th[data-dp-sort]').forEach(addSortButton);
    findAll(/** @type {Element} */ (part), '.dp-table--stack').forEach(keepRoles);
    // the part may be a whole table, or only some of its rows
    const around = /** @type {Element} */ (part).closest?.('table');
    [...(around ? [around] : []), ...findAll(/** @type {Element} */ (part), 'table')].forEach(keepSorted);
}
