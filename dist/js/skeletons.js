/* Ready-made skeletons for whole sections. They are the real components, so
   they always match them. Each returns an element; show it inside something
   with data-dp-state="loading" (load() does that).

   Nobody knows beforehand what the content will be, so each slot has a set
   number of lines for the width it gets: more on a narrow screen or with large
   text. The numbers are in skeleton.css. "lines" picks your own. */
const make = (html) => {
    const template = document.createElement('template');
    template.innerHTML = html;
    return template.content.firstElementChild;
};
const times = (count, html) => Array.from({ length: count }, (_, i) => (typeof html === 'function' ? html(i) : html)).join('');

export const cards = (count = 3, { media = true, meta = false, action = true, lines } = {}) => make(`<ul class="dp-cards">${times(count, `
    <li><article class="dp-card">
        ${media ? '<div class="dp-card__media"></div>' : ''}
        <h3 class="dp-card__title">&nbsp;</h3>
        <p class="dp-card__text"${lines ? ` data-dp-lines="${lines}"` : ''}>&nbsp;</p>
        ${meta ? '<p class="dp-card__meta">&nbsp;</p>' : ''}
        ${action ? '<p class="dp-card__action"><span class="dp-link">&nbsp;</span></p>' : ''}
    </article></li>`)}</ul>`);

export const list = (count = 6, { text = true, end = true, columns = false, lines } = {}) => make(`<ul class="dp-list${columns ? ' dp-list--columns' : ''}">${times(count, (i) => `
    <li class="dp-list__item">
        <h3 class="dp-list__title" style="--dp-last-line: ${[46, 62, 38, 54][i % 4]}%">&nbsp;</h3>
        ${text ? `<p class="dp-list__text"${lines ? ` data-dp-lines="${lines}"` : ''}>&nbsp;</p>` : ''}
        ${end ? '<p class="dp-list__end">&nbsp;</p>' : ''}
    </li>`)}</ul>`);

export const table = (rows = 5, columns = 4) => make(`<table class="dp-table"><tbody>${times(rows, `
    <tr>${times(columns, (i) => `<td><div data-dp-lines="1" style="--dp-last-line: ${i ? 55 : 80}%">&nbsp;</div></td>`)}</tr>`)}</tbody></table>`);

export const form = (fields = 3) => make(`<div class="dp-form">${times(fields, `
    <div class="dp-field"><div class="dp-field__label">&nbsp;</div><div class="dp-input"></div></div>`)}
    <div class="dp-actions"><span class="dp-button"></span></div></div>`);

export const gallery = (count = 6) => make(`<ul class="dp-gallery">${times(count, '<li class="dp-gallery__item"></li>')}</ul>`);

export const nav = (links = 4) => make(`<div class="dp-nav"><span class="dp-nav__brand">&nbsp;</span>
    <ul class="dp-nav__links">${times(links, '<li><a>&nbsp;</a></li>')}</ul></div>`);

export const hero = ({ stage = true } = {}) => make(`<div class="dp-hero"><div class="dp-hero__copy">
    <div class="dp-hero__title"></div><div class="dp-hero__text"></div>
    <div class="dp-actions"><span class="dp-button"></span><span class="dp-button"></span></div></div>
    ${stage ? '<div class="dp-hero__stage"><div class="dp-object"></div></div>' : ''}</div>`);
