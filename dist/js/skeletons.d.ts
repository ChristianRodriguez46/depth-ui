/**
 * Cards, as in a .dp-cards grid. Use it as the skeleton while the real cards load.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.cards(6, { meta: true }) })
 * @param {number} [count] - How many. 3 if left out.
 * @param {{ media?: boolean, meta?: boolean, action?: boolean, lines?: number }} [options] - media: a picture area (true if left out). meta: a small line such as a price (false). action: a link at the bottom (true). lines: how many lines of text, 1 to 6 (set by the screen width if left out).
 * @returns {Element} A .dp-cards grid of empty cards.
 */
export declare const cards: (count?: number, { media, meta, action, lines }?: {
    media?: boolean;
    meta?: boolean;
    action?: boolean;
    lines?: number;
}) => Element;
/**
 * Rows, as in a .dp-list.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.list(8) })
 * @param {number} [count] - How many. 6 if left out.
 * @param {{ text?: boolean, end?: boolean, columns?: boolean, lines?: number }} [options] - text: a line of text under the title (true if left out). end: something at the right end, such as a price (true). columns: lay the rows out in columns (false). lines: how many lines of text, 1 to 6 (set by the screen width if left out).
 * @returns {Element} A .dp-list of empty rows.
 */
export declare const list: (count?: number, { text, end, columns, lines }?: {
    text?: boolean;
    end?: boolean;
    columns?: boolean;
    lines?: number;
}) => Element;
/**
 * A table.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.table(5, 3) })
 * @param {number} [rows] - 5 if left out.
 * @param {number} [columns] - 4 if left out.
 * @returns {Element} A .dp-table of empty cells.
 */
export declare const table: (rows?: number, columns?: number) => Element;
/**
 * Form fields and a button.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.form(4) })
 * @param {number} [fields] - How many fields. 3 if left out.
 * @returns {Element} A .dp-form of empty fields and a button.
 */
export declare const form: (fields?: number) => Element;
/**
 * A grid of pictures.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.gallery(8) })
 * @param {number} [count] - How many pictures. 6 if left out.
 * @returns {Element} A .dp-gallery of empty pictures.
 */
export declare const gallery: (count?: number) => Element;
/**
 * A navigation bar.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.nav(5) })
 * @param {number} [links] - How many links. 4 if left out.
 * @returns {Element} A .dp-nav with a name and empty links.
 */
export declare const nav: (links?: number) => Element;
/**
 * The opening part of a page.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.hero({ stage: false }) })
 * @param {{ stage?: boolean }} [options] - stage: false leaves out the space for a picture or 3D object.
 * @returns {Element} A .dp-hero with a title, text and two buttons.
 */
export declare const hero: ({ stage }?: {
    stage?: boolean;
}) => Element;
