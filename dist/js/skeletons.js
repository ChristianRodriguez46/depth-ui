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
 * Cards, as in a .dp-cards grid.
 * @param {number} [count] - How many. 3 if left out.
 * @param {{ media?: boolean, meta?: boolean, action?: boolean, lines?: number }} [options] - Which parts each card has, and how many lines of text.
 * @returns {Element}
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
 * @param {number} [count] - How many. 6 if left out.
 * @param {{ text?: boolean, end?: boolean, columns?: boolean, lines?: number }} [options] - Which parts each row has, two columns, and how many lines of text.
 * @returns {Element}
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
 * @param {number} [rows] - 5 if left out.
 * @param {number} [columns] - 4 if left out.
 * @returns {Element}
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
 * @param {number} [fields] - 3 if left out.
 * @returns {Element}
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
 * @param {number} [count] - 6 if left out.
 * @returns {Element}
 */
export const gallery = (count = 6) => make(`<ul class="dp-gallery">${times(count, '<li class="dp-gallery-item"></li>')}</ul>`);

/**
 * A navigation bar.
 * @param {number} [links] - 4 if left out.
 * @returns {Element}
 */
export const nav = (links = 4) =>
    make(`<div class="dp-nav"><span class="dp-nav-brand">&nbsp;</span>
    <ul class="dp-nav-links">${times(links, '<li><a>&nbsp;</a></li>')}</ul></div>`);

/**
 * The opening part of a page.
 * @param {{ stage?: boolean }} [options] - stage: false leaves out the space for a picture or 3D object.
 * @returns {Element}
 */
export const hero = ({ stage = true } = {}) =>
    make(`<div class="dp-hero"><div class="dp-hero-copy">
    <div class="dp-hero-title"></div><div class="dp-hero-text"></div>
    <div class="dp-actions"><span class="dp-button"></span><span class="dp-button"></span></div></div>
    ${stage ? '<div class="dp-hero-stage"><div class="dp-object"></div></div>' : ''}</div>`);
