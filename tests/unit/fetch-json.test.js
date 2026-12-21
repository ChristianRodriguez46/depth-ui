import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeBrowser, fakeFetch, hangingFetch } from './browser.js';

fakeBrowser();
const { fetchJson } = await import('../../src/js/loading.js');

const json = (body, status = 200) => new Response(body, { status, headers: { 'content-type': 'application/json' } });

test('fetchJson returns the data in the file', async () => {
    fakeFetch(() => json('[{"name":"Flat white"}]'));
    assert.deepEqual(await fetchJson('menu.json'), [{ name: 'Flat white' }]);
});

test('fetchJson keeps unusual text as it is', async () => {
    const text = { name: '☕ Café 抹茶 ✨', note: '   ', html: '<img src=x onerror=alert(1)>' };
    fakeFetch(() => json(JSON.stringify(text)));
    assert.deepEqual(await fetchJson('menu.json'), text);
});

for (const status of [404, 500, 503]) {
    test(`fetchJson fails clearly when the server answers ${status}`, async () => {
        fakeFetch(() => json('{"error":"nope"}', status));
        await assert.rejects(fetchJson('menu.json'), { message: `menu.json answered ${status}` });
    });
}

test('fetchJson fails when the answer is not JSON', async () => {
    fakeFetch(() => new Response('<!DOCTYPE html><p>Not found</p>'));
    await assert.rejects(fetchJson('menu.json'), SyntaxError);
});

test('fetchJson fails when the answer is empty', async () => {
    fakeFetch(() => new Response(''));
    await assert.rejects(fetchJson('menu.json'), SyntaxError);
});

test('fetchJson passes on a network failure', async () => {
    fakeFetch(() => new TypeError('Failed to fetch'));
    await assert.rejects(fetchJson('menu.json'), { name: 'TypeError', message: 'Failed to fetch' });
});

test('fetchJson stops when its signal does, such as after a timeout', async () => {
    hangingFetch();
    await assert.rejects(fetchJson('menu.json', AbortSignal.timeout(20)), { name: 'TimeoutError' });
});

test('fetchJson accepts JSON that is null or a number', async () => {
    fakeFetch(() => json('null'));
    assert.equal(await fetchJson('menu.json'), null);
    fakeFetch(() => json('1e308'));
    assert.equal(await fetchJson('menu.json'), 1e308);
});

test('fetchJson reads the address against the page, not against a base the page has', async () => {
    const { document } = fakeBrowser({ origin: 'https://shop.example', path: '/menu/index.html' });
    document.baseURI = 'https://evil.example/';
    const asked = fakeFetch(() => json('[]'));
    await fetchJson('menu.json');
    await fetchJson('/api/menu.json');
    assert.deepEqual(asked, ['https://shop.example/menu/menu.json', 'https://shop.example/api/menu.json']);
});

test('fetchJson fails when a file of this site was redirected to another site', async () => {
    for (const url of ['https://evil.example/menu.json', 'http://shop.example/menu.json', 'data:application/json,[]']) {
        fakeFetch(() => Object.defineProperty(json('[]'), 'url', { value: url }));
        await assert.rejects(fetchJson('menu.json'), /only reads pages of this site/, url);
    }
});

test('fetchJson follows a redirect inside the site and leaves other sites alone', async () => {
    fakeFetch(() => Object.defineProperty(json('[1]'), 'url', { value: 'https://shop.example/v2/menu.json' }));
    assert.deepEqual(await fetchJson('menu.json'), [1]);
    const asked = fakeFetch(() => Object.defineProperty(json('[2]'), 'url', { value: 'https://cdn.example/other.json' }));
    assert.deepEqual(await fetchJson('https://api.example/menu.json'), [2]);
    assert.deepEqual(asked, ['https://api.example/menu.json']);
});
