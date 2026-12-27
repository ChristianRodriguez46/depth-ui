/* A browser from before popovers: matches(':popover-open') throws there, and
   start() must still set up the rest of the page. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage, build } from './dom.js';

const document = fakePage();
const dp = await import('../../src/js/depth-ui.js');

test('start() works without popover support', () => {
    const tree = build(document, [
        'div',
        {},
        ['button', { popovertarget: 'actions' }, 'Actions'],
        ['div', { class: 'dp-menu', id: 'actions', popover: '', role: 'menu' }],
        ['button', { 'data-dp-dismiss': '', hidden: '' }, 'Close']
    ]);
    document.body.append(tree);
    const [button, menu, dismiss] = tree.children;
    const matches = menu.matches.bind(menu);
    menu.matches = (selector) => {
        if (selector === ':popover-open') {
            throw new SyntaxError("':popover-open' is not a valid selector");
        }
        return matches(selector);
    };
    assert.equal('popover' in HTMLElement.prototype, false);
    assert.doesNotThrow(() => dp.start({ panel: false }));
    assert.equal(button.getAttribute('aria-expanded'), null);
    assert.equal(dismiss.hasAttribute('hidden'), false, 'the steps after the menu ran');
});
