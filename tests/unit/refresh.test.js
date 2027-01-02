import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage, build, observersMade, until } from './dom.js';

let document = fakePage();
const dp = await import('../../src/js/depth-ui.js');

const settle = () => new Promise((resolve) => setTimeout(resolve, 100));

/** Content like the coffee shop's: a bar, a form and a 3D object */
function content() {
    return build(document, [
        'div',
        {},
        ['nav', { class: 'dp-nav' }, ['div', { class: 'dp-nav-menu' }]],
        [
            'form',
            { 'data-dp-form': '', action: '/order' },
            ['div', { class: 'dp-field' }, ['input', { name: 'email', required: '' }]],
            ['button', { type: 'submit' }, 'Send']
        ],
        ['div', { class: 'dp-object' }, ['img', { src: 'cup.webp', alt: 'A cup' }]]
    ]);
}
const parts = (root) => ({
    nav: root.querySelector('.dp-nav'),
    form: root.querySelector('form'),
    image: root.querySelector('.dp-object img')
});

for (const [label, value] of [
    ['null', null],
    ['a selector', '.dp-nav'],
    ['a plain object', {}],
    ['a number', 1],
    ['a function', () => {}]
]) {
    test(`refresh refuses ${label}`, () => {
        assert.throws(() => dp.refresh(/** @type {any} */ (value)), { name: 'TypeError', message: /refresh\(\) needs an element or the document/ });
    });
}

test('refresh with nothing given sets up the whole page', () => {
    document = fakePage();
    const root = content();
    document.body.append(root);
    dp.refresh();
    const { nav, form, image } = parts(root);
    assert.ok('dpReady' in nav.dataset, 'the bar');
    assert.equal(form.noValidate, true, 'the form');
    assert.equal(form.querySelectorAll('.dp-form-status').length, 1);
    assert.equal(image.listening.load, 1, 'the 3D object');
});

test('refresh twice sets up nothing twice', () => {
    document = fakePage();
    const root = content();
    document.body.append(root);
    dp.refresh(root);
    const observers = observersMade();
    dp.refresh(root);
    dp.refresh(document);
    const { form, image } = parts(root);
    assert.equal(form.listening.submit, 1);
    assert.equal(form.listening.input, 1);
    assert.equal(form.querySelectorAll('.dp-form-status').length, 1);
    assert.equal(image.listening.load, 1);
    assert.equal(observersMade(), observers, 'no second observer for the bar');
});

test('refresh sets up only what is inside the part', () => {
    document = fakePage();
    const inside = content();
    const outside = content();
    document.body.append(inside, outside);
    dp.refresh(inside);
    assert.ok('dpReady' in parts(inside).nav.dataset);
    assert.equal('dpReady' in parts(outside).nav.dataset, false);
    assert.equal(parts(outside).form.listening.submit, undefined);
});

test('refresh accepts the new element itself', () => {
    document = fakePage();
    const form = build(document, ['form', { 'data-dp-form': '' }, ['button', {}, 'Send']]);
    document.body.append(form);
    dp.refresh(form);
    assert.equal(form.listening.submit, 1);
});

test('a form without data-dp-form is left alone', () => {
    document = fakePage();
    const form = build(document, ['form', {}, ['button', {}, 'Send']]);
    document.body.append(form);
    dp.refresh();
    assert.equal(form.listening.submit, undefined);
    assert.equal(form.noValidate, undefined);
});

test('refresh on content not on the page yet, twice, then on the page', () => {
    document = fakePage();
    const root = content();
    dp.refresh(root);
    dp.refresh(root);
    assert.equal(parts(root).form.listening.submit, 1);
    document.body.append(root);
    dp.refresh(root);
    assert.equal(parts(root).form.listening.submit, 1);
    assert.equal(parts(root).image.listening.load, 1);
});

test('refresh after the content was taken off the page does not fail', () => {
    document = fakePage();
    const root = content();
    document.body.append(root);
    dp.refresh(root);
    root.remove();
    assert.doesNotThrow(() => dp.refresh(root));
});

test('enhanceForm after data-dp-form changes the options, not the listeners', () => {
    document = fakePage();
    const root = content();
    document.body.append(root);
    dp.refresh(root);
    const { form } = parts(root);
    dp.enhanceForm(form, { send: async () => {}, sent: 'Thanks' });
    dp.enhanceForm(form, { send: async () => {}, sent: 'Thanks again' });
    dp.refresh(root); // keeps those options
    assert.equal(form.listening.submit, 1);
});

for (const [label, value] of [
    ['null', null],
    ['a <div>', 'div'],
    ['a selector', 'form']
]) {
    test(`enhanceForm refuses ${label}`, () => {
        document = fakePage();
        const element = label === 'a <div>' ? document.createElement('div') : value;
        assert.throws(() => dp.enhanceForm(/** @type {any} */ (element)), { name: 'TypeError', message: /enhanceForm\(\) needs a <form>/ });
    });
}

/* Last, because start() runs only once in this file */
test('in Rendered, start and refresh start each effect once, and only on the page', async () => {
    document = fakePage();
    document.documentElement.setAttribute('data-dp-version', 'rendered');
    const knot = () => build(document, ['div', { class: 'dp-object', 'data-dp-knot': '' }]);
    const first = knot();
    document.body.append(first);

    dp.start({ panel: false });
    dp.start({ panel: false });
    dp.refresh();
    await until(() => document.made.canvas === 1, 'the first knot started');
    await settle();
    assert.equal(document.made.canvas, 1, 'start, start and refresh started it once');

    const later = knot();
    const away = knot();
    document.body.append(later);
    dp.refresh(later);
    dp.refresh(later);
    dp.refresh(away); // not on the page: no effect
    await until(() => document.made.canvas === 2, 'the later knot started');
    await settle();
    assert.equal(document.made.canvas, 2);

    // A knot taken off the page is let go at the next refresh, so it starts again if it comes back
    later.remove();
    dp.refresh();
    await settle();
    document.body.append(later);
    dp.refresh(later);
    await until(() => document.made.canvas === 3, 'the knot started again once back on the page');

    // Basic stops everything; Rendered again starts what is on the page
    dp.settings.set({ version: 'basic' });
    dp.refresh();
    await settle();
    assert.equal(document.made.canvas, 3, 'nothing starts in Basic');
    dp.settings.set({ version: 'rendered' });
    await until(() => document.made.canvas === 5, 'both knots started again');
});

test('refresh() and enhanceForm() name a list as they did in 0.7.1', () => {
    assert.throws(() => dp.refresh(/** @type {any} */ ([])), { message: '[depth-ui] refresh() needs an element or the document, and got object.' });
    assert.throws(() => dp.enhanceForm(/** @type {any} */ ([])), { message: '[depth-ui] enhanceForm() needs a <form>, and got object.' });
});
