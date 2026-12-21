import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeBrowser, fakeFetch } from './browser.js';

fakeBrowser({ origin: 'https://shop.example', path: '/menu/index.html' });
const { fetchHtml } = await import('../../src/js/loading.js');

const page = (body, status = 200) => new Response(`<!DOCTYPE html><html><body>${body}</body></html>`, { status });
const MENU = '<ul id="items"><li class="dp-list-item">Flat white</li></ul>';

test('fetchHtml reads a part from a page of the same site', async () => {
    const asked = fakeFetch(() => page(MENU));
    const part = await fetchHtml('menu.html', '#items');
    assert.equal(part.tagName, 'UL');
    assert.equal(part.children.length, 1);
    assert.deepEqual(asked, ['https://shop.example/menu/menu.html']);
});

test('fetchHtml allows every address that stays on the same site', async () => {
    const asked = fakeFetch(() => page(MENU));
    for (const address of [
        '../menu.html',
        '/menu.html',
        '../../../../menu.html',
        'https://shop.example/menu.html',
        './menü ☕.html',
        '?page=2',
        '#items',
        'HTTPS://SHOP.EXAMPLE/menu.html'
    ]) {
        assert.ok(await fetchHtml(address, '#items'), address);
    }
    assert.ok(
        asked.every((address) => address.startsWith('https://shop.example/')),
        asked.join(' ')
    );
});

test('fetchHtml refuses addresses on other sites and fetches nothing', async () => {
    const asked = fakeFetch(() => page(MENU));
    for (const address of [
        'https://evil.example/menu.html',
        '//evil.example/menu.html', // protocol-relative
        '\\\\evil.example/menu.html', // browsers read \\ as //
        'https://shop.example@evil.example/menu.html',
        'https://shop.example.evil.example/menu.html',
        'http://shop.example/menu.html', // the same name without https
        'https://shop.example:8443/menu.html',
        'javascript:alert(1)',
        ' JaVaScRiPt:alert(1)',
        'data:text/html,<ul id="items"></ul>',
        'blob:https://evil.example/0b6c',
        'file:///menu.html'
    ]) {
        await assert.rejects(fetchHtml(address, '#items'), /only reads pages of this site/, address);
    }
    assert.deepEqual(asked, []);
});

test('fetchHtml refuses an address that is empty or not text', async () => {
    const asked = fakeFetch(() => page(MENU));
    for (const address of ['', '   ', '\n', null, undefined, 42, {}, ['menu.html'], new URL('https://shop.example/menu.html')]) {
        await assert.rejects(fetchHtml(/** @type {any} */ (address), '#items'), TypeError, String(address));
    }
    assert.deepEqual(asked, []);
});

test('fetchHtml fails when the address cannot be read as one', async () => {
    fakeFetch(() => page(MENU));
    await assert.rejects(fetchHtml('https://[::1', '#items'), TypeError);
});

/* A page that the server sent on to url, as fetch gives it back after a redirect. */
const movedTo = (url, response = page(MENU)) => Object.defineProperty(response, 'url', { value: url });

test('fetchHtml follows a redirect that stays on the same site', async () => {
    for (const url of [
        'https://shop.example/menu/', // GitHub Pages adds the slash to a folder
        'https://shop.example/menu/menu.html',
        'https://shop.example/other/menü ☕.html?page=2#items',
        'HTTPS://SHOP.EXAMPLE/menu.html',
        'https://shop.example:443/menu.html'
    ]) {
        fakeFetch(() => movedTo(url));
        assert.ok(await fetchHtml('menu', '#items'), url);
    }
});

test('fetchHtml reads the page when fetch does not say where it ended up', async () => {
    for (const url of ['', null, undefined]) {
        fakeFetch(() => movedTo(url));
        assert.ok(await fetchHtml('menu.html', '#items'), String(url));
    }
});

test('fetchHtml refuses a page that a redirect took to another site', async () => {
    for (const url of [
        'https://evil.example/menu.html',
        'http://shop.example/menu.html',
        'https://shop.example:8443/menu.html',
        'https://shop.example.evil.example/menu.html',
        'https://shop.example@evil.example/menu.html',
        'data:text/html,<ul id="items"></ul>',
        'blob:https://evil.example/0b6c',
        'about:blank',
        'file:///menu.html',
        'javascript:alert(1)'
    ]) {
        fakeFetch(() => movedTo(url));
        await assert.rejects(fetchHtml('menu.html', '#items'), /only reads pages of this site/, url);
    }
});

test('fetchHtml refuses a page whose final address is not a full one', async () => {
    for (const url of ['//evil.example/menu.html', '\\\\evil.example/menu.html', 'menu.html', '/menu.html', 'not an address', '   ', 'https://[::1']) {
        fakeFetch(() => movedTo(url));
        await assert.rejects(fetchHtml('menu.html', '#items'), /only reads pages of this site/, url);
    }
});

test('fetchHtml refuses another site before it looks at the answer', async () => {
    for (const status of [200, 404, 500]) {
        fakeFetch(() => movedTo('https://evil.example/menu.html', page(MENU, status)));
        await assert.rejects(fetchHtml('menu.html', '#items'), /only reads pages of this site, not https:\/\/evil.example/);
    }
});

test('fetchHtml fails clearly when the page answers with an error', async () => {
    for (const status of [404, 500]) {
        fakeFetch(() => page('<p>Not here</p>', status));
        await assert.rejects(fetchHtml('menu.html', '#items'), { message: `menu.html answered ${status}` });
    }
});

test('fetchHtml passes on a network failure', async () => {
    fakeFetch(() => new TypeError('Failed to fetch'));
    await assert.rejects(fetchHtml('menu.html', '#items'), { message: 'Failed to fetch' });
});

test('fetchHtml gives null when the page has no such part, or is empty', async () => {
    fakeFetch(() => page('<p>Closed today</p>'));
    assert.equal(await fetchHtml('menu.html', '#items'), null);
    fakeFetch(() => new Response(''));
    assert.equal(await fetchHtml('menu.html', '#items'), null);
});

const ATTACK = `<ul id="items" class="dp-list" onclick="steal()" data-note="javascript: is only text here">
    <li class="dp-list-item" onmouseover="steal()" ONERROR="steal()" OnFocus="steal()">
        <img src="cup.webp" alt="A cup" onerror="alert(1)" onload=alert(1)>
        <a href="javascript:alert(1)">one</a>
        <a href=" JaVaScRiPt:alert(1)">two</a>
        <a href="java&#9;script:alert(1)">three</a>
        <a href="java&Tab;script&colon;alert(1)">four</a>
        <a href="&#x6A;avascript:alert(1)">five</a>
        <a href="/menu/tea.html">tea</a>
        <a href="https://shop.example/cake.html">cake</a>
    </li>
    <script>alert(1)</script>
    <li><script src="https://evil.example/steal.js"></script></li>
    <form action="javascript:alert(1)"><button formaction="javascript:alert(1)">Order</button></form>
    <svg><a xlink:href="javascript:alert(1)"><text>x</text></a><animate attributeName="href" to="javascript:alert(1)" values="javascript:alert(1)"/></svg>
    <iframe srcdoc="&lt;script&gt;alert(1)&lt;/script&gt;"></iframe>
    <iframe src="javascript:alert(1)"></iframe>
    <object data="javascript:alert(1)"></object>
</ul>`;

test('fetchHtml takes out scripts, inline handlers and javascript: links', async () => {
    fakeFetch(() => page(ATTACK));
    const part = await fetchHtml('menu.html', '#items');
    const everything = [part, ...part.querySelectorAll('*')];

    assert.equal(part.querySelectorAll('script').length, 0);
    for (const element of everything) {
        for (const { name, value } of element.attributes) {
            assert.ok(!name.startsWith('on'), `${element.tagName} still has ${name}`);
            assert.notEqual(name, 'srcdoc');
            if (name !== 'data-note') {
                assert.doesNotMatch(value.replace(/[\u0000-\u0020]/g, ''), /^javascript:/i, `${element.tagName} ${name}="${value}"`);
            }
        }
    }
});

test('fetchHtml keeps everything that is safe', async () => {
    fakeFetch(() => page(ATTACK));
    const part = await fetchHtml('menu.html', '#items');
    assert.equal(part.getAttribute('class'), 'dp-list');
    assert.equal(part.getAttribute('data-note'), 'javascript: is only text here');
    const image = part.querySelector('img');
    assert.equal(image.getAttribute('src'), 'cup.webp');
    assert.equal(image.getAttribute('alt'), 'A cup');
    const links = part
        .querySelectorAll('a')
        .map((link) => link.getAttribute('href'))
        .filter(Boolean);
    assert.deepEqual(links, ['/menu/tea.html', 'https://shop.example/cake.html']);
    assert.equal(part.querySelectorAll('li').length, 2);
});

/* Every element of a part, with what its templates hold, however deep. */
const inside = (part) => [part, ...part.querySelectorAll('*')].flatMap((element) => [element, ...(element.content ? inside(element.content).slice(1) : [])]);

const HARM = `<img src="cup.webp" alt="A cup" onerror="alert(1)" ONLOAD=alert(1)>
    <script>alert(1)</script>
    <a href="java&#9;script:alert(1)">bad</a>
    <a href="/menu/tea.html">tea</a>
    <iframe srcdoc="&lt;script&gt;alert(1)&lt;/script&gt;"></iframe>`;

test('fetchHtml cleans what templates hold, however deep', async () => {
    const wrap = (depth) => (depth ? `<template onclick="alert(1)">${HARM}${wrap(depth - 1)}</template>` : '');
    for (const depth of [1, 2, 3, 20]) {
        for (const body of [`<div id="items">${wrap(depth)}</div>`, wrap(depth).replace('<template', '<template id="items"')]) {
            fakeFetch(() => page(body));
            const all = inside(await fetchHtml('menu.html', '#items'));
            const tags = all.map((element) => element.tagName);
            assert.equal(tags.filter((tag) => tag === 'TEMPLATE').length, depth);
            assert.equal(tags.filter((tag) => tag === 'IMG').length, depth);
            assert.ok(!tags.includes('SCRIPT'));
            const left = all.flatMap((element) => element.attributes).filter(({ name }) => name !== 'id');
            assert.deepEqual([...new Set(left.map(({ name, value }) => `${name}=${value}`))].sort(), ['alt=A cup', 'href=/menu/tea.html', 'src=cup.webp']);
        }
    }
});

test('fetchHtml keeps a harmless or empty template as it is', async () => {
    fakeFetch(() =>
        page(`<div id="items"><template class="row" data-note="on sale"><li class="dp-list-item"><a href="tea.html">Tea</a></li></template>
        <template></template></div>`)
    );
    const [row, empty] = (await fetchHtml('menu.html', '#items')).querySelectorAll('template');
    assert.deepEqual(row.attributes, [
        { name: 'class', value: 'row' },
        { name: 'data-note', value: 'on sale' }
    ]);
    assert.equal(row.content.children.length, 1);
    assert.equal(row.content.querySelector('li').getAttribute('class'), 'dp-list-item');
    assert.equal(row.content.querySelector('a').getAttribute('href'), 'tea.html');
    assert.equal(empty.content.children.length, 0);
});
