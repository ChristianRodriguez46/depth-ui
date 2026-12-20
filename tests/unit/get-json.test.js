import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeBrowser, fakeFetch, hangingFetch } from './browser.js';

fakeBrowser();
const { getJson } = await import('../../src/js/loading.js');

const json = (body, status = 200) => new Response(body, { status, headers: { 'content-type': 'application/json' } });

test('getJson returns the data in the file', async () => {
    fakeFetch(() => json('[{"name":"Flat white"}]'));
    assert.deepEqual(await getJson('menu.json'), [{ name: 'Flat white' }]);
});

test('getJson keeps unusual text as it is', async () => {
    const text = { name: '☕ Café 抹茶 ✨', note: '   ', html: '<img src=x onerror=alert(1)>' };
    fakeFetch(() => json(JSON.stringify(text)));
    assert.deepEqual(await getJson('menu.json'), text);
});

for (const status of [404, 500, 503]) {
    test(`getJson fails clearly when the server answers ${status}`, async () => {
        fakeFetch(() => json('{"error":"nope"}', status));
        await assert.rejects(getJson('menu.json'), { message: `menu.json answered ${status}` });
    });
}

test('getJson fails when the answer is not JSON', async () => {
    fakeFetch(() => new Response('<!DOCTYPE html><p>Not found</p>'));
    await assert.rejects(getJson('menu.json'), SyntaxError);
});

test('getJson fails when the answer is empty', async () => {
    fakeFetch(() => new Response(''));
    await assert.rejects(getJson('menu.json'), SyntaxError);
});

test('getJson passes on a network failure', async () => {
    fakeFetch(() => new TypeError('Failed to fetch'));
    await assert.rejects(getJson('menu.json'), { name: 'TypeError', message: 'Failed to fetch' });
});

test('getJson stops when its signal does, such as after a timeout', async () => {
    hangingFetch();
    await assert.rejects(getJson('menu.json', AbortSignal.timeout(20)), { name: 'TimeoutError' });
});

test('getJson accepts JSON that is null or a number', async () => {
    fakeFetch(() => json('null'));
    assert.equal(await getJson('menu.json'), null);
    fakeFetch(() => json('1e308'));
    assert.equal(await getJson('menu.json'), 1e308);
});
