/**
 * Cards, as in a .dp-cards grid.
 * @param {number} [count] - How many. 3 if left out.
 * @param {{ media?: boolean, meta?: boolean, action?: boolean, lines?: number }} [options] - Which parts each card has, and how many lines of text.
 * @returns {Element}
 */
export declare const cards: (count?: number, { media, meta, action, lines }?: {
    media?: boolean;
    meta?: boolean;
    action?: boolean;
    lines?: number;
}) => Element;
/**
 * Rows, as in a .dp-list.
 * @param {number} [count] - How many. 6 if left out.
 * @param {{ text?: boolean, end?: boolean, columns?: boolean, lines?: number }} [options] - Which parts each row has, two columns, and how many lines of text.
 * @returns {Element}
 */
export declare const list: (count?: number, { text, end, columns, lines }?: {
    text?: boolean;
    end?: boolean;
    columns?: boolean;
    lines?: number;
}) => Element;
/**
 * A table.
 * @param {number} [rows] - 5 if left out.
 * @param {number} [columns] - 4 if left out.
 * @returns {Element}
 */
export declare const table: (rows?: number, columns?: number) => Element;
/**
 * Form fields and a button.
 * @param {number} [fields] - 3 if left out.
 * @returns {Element}
 */
export declare const form: (fields?: number) => Element;
/**
 * A grid of pictures.
 * @param {number} [count] - 6 if left out.
 * @returns {Element}
 */
export declare const gallery: (count?: number) => Element;
/**
 * A navigation bar.
 * @param {number} [links] - 4 if left out.
 * @returns {Element}
 */
export declare const nav: (links?: number) => Element;
/**
 * The opening part of a page.
 * @param {{ stage?: boolean }} [options] - stage: false leaves out the space for a picture or 3D object.
 * @returns {Element}
 */
export declare const hero: ({ stage }?: {
    stage?: boolean;
}) => Element;
