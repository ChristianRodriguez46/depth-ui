/* The navigation marks sections that come later, after refresh(). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build, fakePage } from './dom.js';

const document = fakePage();
/** Every watch of a section, and who watches it now. */
const watched = [];
let report;
globalThis.IntersectionObserver = class {
    constructor(callback) {
        report = (section, isIntersecting) => callback([{ target: section, isIntersecting }]);
    }

    observe(section) {
        watched.push(section);
    }

    unobserve(section) {
        watched.splice(watched.indexOf(section), 1);
    }
};
const dp = await import('../../src/js/depth-ui.js');

test('a section added later is marked after refresh, once, and a removed one is let go', () => {
    const link = (id) => ['a', { href: `#${id}` }, id];
    const nav = build(document, ['nav', { class: 'dp-nav' }, ['div', { class: 'dp-nav-links' }, link('menu'), link('visit')]]);
    const section = (id) => build(document, ['section', { id }]);
    const menu = section('menu');
    document.body.append(nav, menu);
    const [menuLink, visitLink] = nav.querySelectorAll('a');
    [menuLink, visitLink].forEach((one) => (one.hash = one.getAttribute('href')));
    dp.refresh();
    assert.deepEqual(watched, [menu]);

    const visit = section('visit');
    document.body.append(visit);
    dp.refresh(visit);
    dp.refresh();
    assert.deepEqual(watched, [menu, visit], 'each watched once');
    report(visit, true);
    assert.equal(visitLink.getAttribute('aria-current'), 'location');

    const second = build(document, link('visit'));
    second.hash = '#visit';
    nav.querySelector('.dp-nav-links').append(second);
    dp.refresh();
    assert.deepEqual(watched, [menu, visit], 'still once');
    report(visit, true); // as the browser does for one it starts to watch
    report(visit, false);
    assert.equal(nav.querySelectorAll('[aria-current]').length, 0, 'no link stays marked when a new one takes over');
    second.remove();
    dp.refresh();

    visit.remove();
    dp.refresh();
    assert.deepEqual(watched, [menu]);
    assert.equal(visitLink.getAttribute('aria-current'), null);
    report(visit, true); // news that was already on its way
    assert.equal(visitLink.getAttribute('aria-current'), null);
});
