/* Ready-made skeletons for whole sections. They are the real components with
   empty slots, so they always match them. Each returns an element; show it
   inside something with data-dp-state="loading" (load() does that). */
const make = (html) => {
    const template = document.createElement('template');
    template.innerHTML = html;
    return template.content.firstElementChild;
};
const times = (count, html) => Array.from({ length: count }, (_, i) => (typeof html === 'function' ? html(i) : html)).join('');

export const cards = (count = 3, { media = true, meta = false, action = true, lines = 2 } = {}) => make(`<ul class="dp-cards">${times(count, `
    <li><article class="dp-card">
        ${media ? '<div class="dp-card__media"></div>' : ''}
        <h3 class="dp-card__title"></h3>
        <p class="dp-card__text" data-dp-lines="${lines}"></p>
        ${meta ? '<p class="dp-card__meta"></p>' : ''}
        ${action ? '<p class="dp-card__action"><span class="dp-link"></span></p>' : ''}
    </article></li>`)}</ul>`);

export const list = (count = 6, { text = true, end = true, columns = false, lines = 1 } = {}) => make(`<ul class="dp-list${columns ? ' dp-list--columns' : ''}">${times(count, (i) => `
    <li class="dp-list__item">
        <h3 class="dp-list__title" style="--dp-last-line: ${[46, 62, 38, 54][i % 4]}%"></h3>
        ${text ? `<p class="dp-list__text" data-dp-lines="${lines}"></p>` : ''}
        ${end ? '<p class="dp-list__end"></p>' : ''}
    </li>`)}</ul>`);

export const table = (rows = 5, columns = 4) => make(`<table class="dp-table"><tbody>${times(rows, `
    <tr>${times(columns, (i) => `<td><div data-dp-lines="1" style="--dp-last-line: ${i ? 55 : 80}%"></div></td>`)}</tr>`)}</tbody></table>`);

export const form = (fields = 3) => make(`<div class="dp-form">${times(fields, `
    <div class="dp-field"><div class="dp-field__label"></div><div class="dp-input"></div></div>`)}
    <div class="dp-actions"><span class="dp-button"></span></div></div>`);

export const gallery = (count = 6) => make(`<ul class="dp-gallery">${times(count, '<li class="dp-gallery__item"></li>')}</ul>`);

export const nav = (links = 4) => make(`<div class="dp-nav"><span class="dp-nav__brand"></span>
    <ul class="dp-nav__links">${times(links, '<li><a></a></li>')}</ul></div>`);

export const hero = ({ stage = true } = {}) => make(`<div class="dp-hero"><div class="dp-hero__copy">
    <div class="dp-hero__title"></div><div class="dp-hero__text"></div>
    <div class="dp-actions"><span class="dp-button"></span><span class="dp-button"></span></div></div>
    ${stage ? '<div class="dp-hero__stage"><div class="dp-object"></div></div>' : ''}</div>`);
