import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as dp from '../../src/js/depth-ui.js';
import * as index from '../../docs/search-index.js';

const read = (file) => readFileSync(new URL(`../../${file}`, import.meta.url), 'utf8');
const reference = read('docs/javascript.html');
const help = JSON.parse(read('src/editor-help.json'));

/** Every name a page can reach through dp, with the groups opened up: toast, skeletons.cards and so on. */
const listPublicNames = () =>
    Object.entries(dp).flatMap(([name, value]) => (typeof value === 'object' ? Object.keys(value).map((part) => `${name}.${part}`) : [name]));

test('every public export is on the JavaScript reference page, with a description', () => {
    for (const name of listPublicNames()) {
        const heading = `id="${name.replace('.', '-')}"><span dir="ltr">dp.${name}`;
        const at = reference.indexOf(heading);
        assert.ok(at >= 0, `dp.${name} is missing`);
        // The description comes right after the signature, before the first "Returns:" or "Value:" line
        const description = /<\/code><\/p>(<p class="doc-prose">(?!<strong>|<\/p>)|<ul class="doc-prose">)/;
        assert.match(reference.slice(at, reference.indexOf('</section>', at)), description, `dp.${name} has no description`);
    }
});

test('every dp: event in events.d.ts is on the JavaScript reference page, with a link to its part', () => {
    const events = [...read('src/js/events.d.ts').matchAll(/'(dp:[\w-]+)':/g)].map(([, name]) => name);
    assert.ok(events.length >= 2, 'the events were found');
    for (const name of events) {
        assert.match(reference, new RegExp(`>${name}</span></h3>(?:(?!</section>)[\\s\\S])*<a href="(?:#|[\\w-]+\\.html)`), name);
    }
});

test('every public name in editor-help.json is in the search index, with its description and a page', () => {
    const names = new Map(index.names.map(([name, description, address]) => [name, { description, address }]));
    const internal = new Set(Object.values(help.internal).flat());
    const described = { ...help.classes, ...help.tokens };
    for (const [name, entry] of Object.entries(help.attributes)) {
        described[name] = entry.description;
    }
    for (const [name, description] of Object.entries(described)) {
        if (internal.has(name)) continue;
        assert.equal(names.get(name)?.description, description, name);
        assert.ok(read(`docs/${names.get(name).address.split('#')[0]}`), name);
    }
});
