/**
 * The order that sorts the texts of one column: by size when every one is a
 * number, else by the alphabet of the language. Empty ones stay last.
 * @example findOrder(['$40', '-$2'], 'ascending') // [1, 0]
 * @param {string[]} texts - One for each row, in the order they are now.
 * @param {'ascending' | 'descending'} direction
 * @param {string} [language] - Such as 'sv'. The visitor's own if left out.
 * @returns {number[]} The places of the texts, in their new order.
 */
export declare function findOrder(texts: string[], direction: 'ascending' | 'descending', language?: string): number[];
/**
 * Sets up the tables in a part of the page: listens once for the whole page,
 * adds the sort buttons, names the parts of stacking tables and sorts new rows
 * as the visitor chose. start() and refresh() use it.
 * @example startTables(document)
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export declare function startTables(part: Document | Element | DocumentFragment): void;
