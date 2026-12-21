/* Ready-made skeletons for whole sections. They are the real components, so
   they always match them. Each returns an element; show it inside something
   with data-dp-state="loading" (fill() does that).

   Nobody knows beforehand what the content will be, so each slot has a set
   number of lines for the width it gets: more on a narrow screen or with large
   text. The numbers are in skeleton.css. "lines" picks your own. */
/* Widths go in as data-dp-last="46" and become --dp-last-line here, through
   the style object: an inline style attribute in the HTML would need
   'unsafe-inline' in a page's style-src. */
/** @param {string} html @returns {Element} */
const make = (html) => {
    const template = document.createElement('template');
    template.innerHTML = html;
    for (const slot of /** @type {NodeListOf<HTMLElement>} */ (template.content.querySelectorAll('[data-dp-last]'))) {
        slot.style.setProperty('--dp-last-line', `${Number(slot.dataset.dpLast)}%`);
        slot.removeAttribute('data-dp-last');
    }
    return template.content.firstElementChild;
};
/** @param {number} count @param {string | ((index: number) => string)} html @returns {string} */
const times = (count, html) => Array.from({ length: count }, (_, i) => (typeof html === 'function' ? html(i) : html)).join('');

/**
 * Cards, as in a .dp-cards grid. Use it as the skeleton while the real cards load.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.cards(6, { meta: true }) })
 * @param {number} [count] - How many. 3 if left out.
 * @param {{ media?: boolean, meta?: boolean, action?: boolean, lines?: number }} [options] - media: a picture area (true if left out). meta: a small line such as a price (false). action: a link at the bottom (true). lines: how many lines of text, 1 to 6 (set by the screen width if left out).
 * @returns {Element} A .dp-cards grid of empty cards.
 */
export const cards = (count = 3, { media = true, meta = false, action = true, lines } = {}) =>
    make(
        `<ul class="dp-cards">${times(
            count,
            `
    <li><article class="dp-card">
        ${media ? '<div class="dp-card-media"></div>' : ''}
        <h3 class="dp-card-title">&nbsp;</h3>
        <p class="dp-card-text"${lines ? ` data-dp-lines="${lines}"` : ''}>&nbsp;</p>
        ${meta ? '<p class="dp-card-meta">&nbsp;</p>' : ''}
        ${action ? '<p class="dp-card-action"><span class="dp-link">&nbsp;</span></p>' : ''}
    </article></li>`
        )}</ul>`
    );

/**
 * Rows, as in a .dp-list.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.list(8) })
 * @param {number} [count] - How many. 6 if left out.
 * @param {{ text?: boolean, end?: boolean, columns?: boolean, lines?: number }} [options] - text: a line of text under the title (true if left out). end: something at the right end, such as a price (true). columns: lay the rows out in columns (false). lines: how many lines of text, 1 to 6 (set by the screen width if left out).
 * @returns {Element} A .dp-list of empty rows.
 */
export const list = (count = 6, { text = true, end = true, columns = false, lines } = {}) =>
    make(
        `<ul class="dp-list${columns ? ' dp-list--columns' : ''}">${times(
            count,
            (i) => `
    <li class="dp-list-item">
        <h3 class="dp-list-title" data-dp-last="${[46, 62, 38, 54][i % 4]}">&nbsp;</h3>
        ${text ? `<p class="dp-list-text"${lines ? ` data-dp-lines="${lines}"` : ''}>&nbsp;</p>` : ''}
        ${end ? '<p class="dp-list-end">&nbsp;</p>' : ''}
    </li>`
        )}</ul>`
    );

/**
 * A table.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.table(5, 3) })
 * @param {number} [rows] - 5 if left out.
 * @param {number} [columns] - 4 if left out.
 * @returns {Element} A .dp-table of empty cells.
 */
export const table = (rows = 5, columns = 4) =>
    make(
        `<table class="dp-table"><tbody>${times(
            rows,
            `
    <tr>${times(columns, (i) => `<td><div data-dp-lines="1" data-dp-last="${i ? 55 : 80}">&nbsp;</div></td>`)}</tr>`
        )}</tbody></table>`
    );

/**
 * Form fields and a button.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.form(4) })
 * @param {number} [fields] - How many fields. 3 if left out.
 * @returns {Element} A .dp-form of empty fields and a button.
 */
export const form = (fields = 3) =>
    make(`<div class="dp-form">${times(
        fields,
        `
    <div class="dp-field"><div class="dp-field-label">&nbsp;</div><div class="dp-input"></div></div>`
    )}
    <div class="dp-actions"><span class="dp-button"></span></div></div>`);

/**
 * A grid of pictures.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.gallery(8) })
 * @param {number} [count] - How many pictures. 6 if left out.
 * @returns {Element} A .dp-gallery of empty pictures.
 */
export const gallery = (count = 6) => make(`<ul class="dp-gallery">${times(count, '<li class="dp-gallery-item"></li>')}</ul>`);

/**
 * A navigation bar.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.nav(5) })
 * @param {number} [links] - How many links. 4 if left out.
 * @returns {Element} A .dp-nav with a name and empty links.
 */
export const nav = (links = 4) =>
    make(`<div class="dp-nav"><span class="dp-nav-brand">&nbsp;</span>
    <ul class="dp-nav-links">${times(links, '<li><a>&nbsp;</a></li>')}</ul></div>`);

/**
 * The opening part of a page.
 * @example dp.fill(region, { source, skeleton: () => dp.skeletons.hero({ stage: false }) })
 * @param {{ stage?: boolean }} [options] - stage: false leaves out the space for a picture or 3D object.
 * @returns {Element} A .dp-hero with a title, text and two buttons.
 */
export const hero = ({ stage = true } = {}) =>
    make(`<div class="dp-hero"><div class="dp-hero-copy">
    <div class="dp-hero-title"></div><div class="dp-hero-text"></div>
    <div class="dp-actions"><span class="dp-button"></span><span class="dp-button"></span></div></div>
    ${stage ? '<div class="dp-hero-stage"><div class="dp-object"></div></div>' : ''}</div>`);
