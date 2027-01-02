import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage, build } from './dom.js';

let document = fakePage();
const { fill, showState, html } = await import('../../src/js/loading.js');

/** @type {unknown[][]} */
let errors = [];
console.error = (...parts) => errors.push(parts);

/** A region like the one in docs/loading.html */
function makeRegion() {
    const region = build(document, [
        'section',
        { 'data-dp-region': '' },
        ['div', { 'data-dp-content': '' }],
        ['div', { class: 'dp-state', 'data-dp-when': 'empty', hidden: '' }, 'Nothing here'],
        ['div', { class: 'dp-state', 'data-dp-when': 'error', hidden: '' }, ['button', { 'data-dp-retry': '' }, 'Try again']]
    ]);
    document.body.append(region);
    return { region, box: region.querySelector('[data-dp-content]') };
}

const status = () => document.getElementById('dp-status')?.textContent;
/** What screen readers hear: announce() may wait a moment before it speaks */
const spoken = async () => {
    await new Promise((resolve) => setTimeout(resolve, 150));
    return status();
};
const give = (data) => async () => data;

beforeEach(() => {
    document = fakePage();
    errors = [];
});

/* ---------- Bad arguments ---------- */

for (const [label, value] of [
    ['null', null],
    ['undefined', undefined],
    ['a selector', '#menu'],
    ['a plain object', {}],
    ['a number', 7]
]) {
    test(`fill rejects ${label} instead of an element`, async () => {
        await assert.rejects(fill(/** @type {any} */ (value), { source: give([]) }), { name: 'TypeError', message: /fill\(\) needs an element/ });
    });
}

test('fill rejects missing options and a source that is not a function', async () => {
    const { region } = makeRegion();
    await assert.rejects(fill(region, undefined), /source to be a function, and got undefined/);
    await assert.rejects(fill(region, /** @type {any} */ ({ source: 'menu.json' })), /source to be a function, and got string/);
    await assert.rejects(fill(region, /** @type {any} */ ('menu.json')), /source to be a function/);
    assert.equal(region.dataset.dpRegion, '', 'nothing changed on the region');
});

for (const key of ['skeleton', 'render', 'isEmpty', 'count']) {
    test(`fill rejects a ${key} that is not a function`, async () => {
        const { region } = makeRegion();
        await assert.rejects(fill(region, { source: give([1]), [key]: '<b>x</b>' }), { name: 'TypeError', message: new RegExp(`${key} to be a function`) });
        await assert.rejects(fill(region, { source: give([1]), [key]: null }), { message: /got null/ });
    });
}

test('fill uses "this part" when the name is not usable text', async () => {
    const { region } = makeRegion();
    for (const name of [42, {}, '   ', '']) {
        await fill(region, {
            name: /** @type {any} */ (name),
            source: async () => {
                throw new Error('down');
            }
        });
        assert.equal(await spoken(), "Couldn't load this part. Use the Try again button.");
    }
});

/* ---------- What render gives back ---------- */

const ATTACKS = [
    '<img src=x onerror=alert(1)>',
    '<script>alert(1)</script>',
    '"><svg onload=alert(1)>',
    'javascript:alert(1)',
    '../../etc/passwd',
    '&lt;b&gt; already escaped &amp;'
];

for (const text of ATTACKS) {
    test(`render text stays text: ${text}`, async () => {
        const { region, box } = makeRegion();
        await fill(region, { source: give([1]), render: () => text });
        assert.equal(region.dataset.dpRegion, 'ready');
        assert.equal(box.textContent, text);
        assert.equal(box.children.length, 0, 'no element was made from the text');
        assert.deepEqual(box.innerHTMLWrites, [], 'innerHTML was never used');
    });
}

test('render text keeps emoji, other scripts and spaces as they are', async () => {
    const { region, box } = makeRegion();
    const text = '  ☕ Café 抹茶 مرحبا \n\t ✨  ';
    await fill(region, { source: give([1]), render: () => text });
    assert.equal(box.textContent, text);
});

test('render dp.html() is inserted as HTML', async () => {
    const { region, box } = makeRegion();
    await fill(region, { source: give([1]), render: () => html('<p>Our <b>own</b> words</p>') });
    assert.equal(region.dataset.dpRegion, 'ready');
    assert.deepEqual(box.innerHTMLWrites, ['<p>Our <b>own</b> words</p>']);
});

test('fetched JSON shaped like { html } is never inserted as HTML', async () => {
    const { region, box } = makeRegion();
    const fromServer = JSON.parse('{"html":"<img src=x onerror=alert(1)>"}');
    await fill(region, { name: 'the menu', source: give(fromServer) });
    assert.equal(region.dataset.dpRegion, 'error');
    assert.deepEqual(box.innerHTMLWrites ?? [], []);
    assert.match(
        errors
            .flat()
            .map((part) => part?.message ?? String(part))
            .join(' '),
        /dp\.html/,
        'the console says what to use instead'
    );
});

test('html() needs a string', () => {
    for (const value of [5, null, undefined, { html: 'x' }]) {
        assert.throws(() => html(value), TypeError);
    }
});

test('render elements and a list of elements and text are put in order', async () => {
    const { region, box } = makeRegion();
    const one = document.createElement('li');
    one.textContent = 'Flat white';
    await fill(region, { source: give([1]), render: () => [one, ' and <i>more</i>', 3] });
    assert.equal(box.childNodes[0], one);
    assert.equal(box.textContent, 'Flat white and <i>more</i>3');
    assert.equal(box.children.length, 1);
});

for (const value of [null, undefined]) {
    test(`render giving back ${value} shows nothing, and the skeleton goes`, async () => {
        const { region, box } = makeRegion();
        await fill(region, { source: give([1]), skeleton: () => 'shapes', render: () => value });
        assert.equal(region.dataset.dpRegion, 'ready');
        assert.equal(box.childNodes.length, 0);
    });
}

for (const value of [0, -1.5, Number.NaN, 1e308]) {
    test(`render giving back the number ${value} shows it as text`, async () => {
        const { region, box } = makeRegion();
        await fill(region, { source: give([1]), render: () => value });
        assert.equal(box.textContent, String(value));
    });
}

for (const [label, value] of [
    ['a plain object', { name: 'Flat white' }],
    ['{ html } with a string', { html: '<b>x</b>' }],
    ['{ html } with a number', { html: 5 }],
    ['true', true],
    ['a function', () => '<b>x</b>'],
    ['a promise', Promise.resolve('late')],
    ['a list with an object', ['ok', { text: 'no' }]],
    ['a nested list', [['a'], ['b']]]
]) {
    test(`render giving back ${label} shows the error state`, async () => {
        const { region, box } = makeRegion();
        await fill(region, { name: 'the menu', source: give([1]), render: () => value });
        assert.equal(region.dataset.dpRegion, 'error');
        assert.equal(await spoken(), "Couldn't load the menu. Use the Try again button.");
        assert.equal(errors.length, 1, 'the reason is in the console');
        assert.doesNotMatch(box.textContent, /\[object/);
    });
}

test('render that throws shows the error state', async () => {
    const { region } = makeRegion();
    await fill(region, {
        source: give([1]),
        render: () => {
            throw new Error('broken');
        }
    });
    assert.equal(region.dataset.dpRegion, 'error');
});

test('a skeleton that gives back something wrong is skipped, and loading goes on', async () => {
    const { region, box } = makeRegion();
    await fill(region, { source: give(['a']), skeleton: () => /** @type {any} */ ({ nope: 1 }), render: (data) => data });
    assert.equal(errors.length, 1);
    assert.equal(region.dataset.dpRegion, 'ready');
    assert.equal(box.textContent, 'a');
});

/* ---------- The other outcomes ---------- */

for (const data of [[], null, undefined]) {
    test(`fill shows the empty state for ${JSON.stringify(data) ?? 'undefined'}`, async () => {
        const { region } = makeRegion();
        await fill(region, { source: give(data) });
        assert.equal(region.dataset.dpRegion, 'empty');
        assert.equal(region.querySelector('[data-dp-when="empty"]').hidden, false);
        assert.equal(region.querySelector('[data-dp-content]').hidden, true);
    });
}

test('a failing source shows the error state with Try again, which runs it again', async () => {
    const { region } = makeRegion();
    let calls = 0;
    await fill(region, {
        source: async () => {
            calls += 1;
            throw new TypeError('Failed to fetch');
        }
    });
    assert.equal(region.dataset.dpRegion, 'error');
    assert.equal(region.querySelector('[data-dp-when="error"]').hidden, false);
    await region.querySelector('[data-dp-retry]').onclick();
    assert.equal(calls, 2);
});

test('a newer fill wins over an older one that answers later', async () => {
    const { region, box } = makeRegion();
    let answer;
    const first = fill(region, {
        source: () =>
            new Promise((resolve) => {
                answer = resolve;
            }),
        render: () => 'old'
    });
    await fill(region, { source: give([1]), render: () => 'new' });
    answer([1]);
    await first;
    assert.equal(box.textContent, 'new');
});

/* ---------- showState ---------- */

test('showState sets each of the four states', () => {
    const { region, box } = makeRegion();
    for (const state of /** @type {const} */ (['loading', 'ready', 'empty', 'error'])) {
        showState(region, state);
        assert.equal(region.dataset.dpRegion, state);
        assert.equal(region.getAttribute('aria-busy'), String(state === 'loading'));
        assert.equal(box.inert, state === 'loading');
        assert.equal(region.querySelector('[data-dp-when="empty"]').hidden, state !== 'empty');
        assert.equal(region.querySelector('[data-dp-when="error"]').hidden, state !== 'error');
    }
});

test('showState points from the old name loaded to ready', () => {
    const { region } = makeRegion();
    assert.throws(() => showState(region, /** @type {any} */ ('loaded')), { name: 'TypeError', message: /'loaded' is now 'ready'/ });
});

const circular = {};
circular.self = circular;
for (const state of ['', 'Ready', 'done', ' ready', undefined, null, 1, {}, '<img src=x onerror=alert(1)>', 10n, Symbol('ready'), circular, ['ready']]) {
    test(`showState refuses the unknown state ${typeof state === 'string' ? JSON.stringify(state) : typeof state}`, () => {
        const { region } = makeRegion();
        showState(region, 'ready');
        assert.throws(() => showState(region, /** @type {any} */ (state)), { name: 'TypeError', message: /knows loading, ready, empty, error/ });
        assert.equal(region.dataset.dpRegion, 'ready', 'the region keeps its state');
    });
}

for (const value of [null, undefined, '#menu', {}]) {
    test(`showState refuses ${JSON.stringify(value) ?? 'undefined'} instead of an element`, () => {
        assert.throws(() => showState(/** @type {any} */ (value), 'ready'), { name: 'TypeError', message: /showState\(\) needs an element/ });
    });
}

test('showState works on a region that is not on the page yet', () => {
    const { region } = makeRegion();
    region.remove();
    showState(region, 'empty');
    assert.equal(region.dataset.dpRegion, 'empty');
});

test('a failed load without a Try again button still says what happened', async () => {
    const region = build(document, ['section', { 'data-dp-region': '' }, ['div', { 'data-dp-content': '' }]]);
    document.body.append(region);
    await fill(region, {
        name: 'the menu',
        source: async () => {
            throw new Error('down');
        }
    });
    assert.equal(await spoken(), "Couldn't load the menu.");
});

/* ---------- dp:state: what a region says about its load ---------- */

function listen(region) {
    const heard = [];
    region.addEventListener('dp:state', ({ detail, bubbles, cancelable }) => {
        assert.deepEqual([bubbles, cancelable], [true, false]);
        heard.push(detail);
    });
    return heard;
}

test('fill sends loading, then ready with what count gave, once the content is in', async () => {
    const { region, box } = makeRegion();
    const shown = [];
    region.addEventListener('dp:state', () => shown.push([region.dataset.dpRegion, box.textContent]));
    const heard = listen(region);
    await fill(region, { source: give(['a', 'b']) });
    assert.deepEqual(heard, [{ state: 'loading' }, { state: 'ready', count: 2 }]);
    assert.deepEqual(shown.at(-1), ['ready', 'ab']);
});

test('fill sends each of its own, also ready after ready', async () => {
    const { region } = makeRegion();
    await fill(region, { source: give([1]), count: () => 12 });
    const heard = listen(region);
    await fill(region, { source: give([1]), count: () => 12 });
    assert.deepEqual(heard, [{ state: 'loading' }, { state: 'ready', count: 12 }]);
});

test('fill sends empty, and error with what was thrown, also after Try again', async () => {
    const { region } = makeRegion();
    const heard = listen(region);
    const down = new Error('down');
    let isDown = true;
    await fill(region, {
        source: async () => {
            if (isDown) throw down;
            return [];
        }
    });
    isDown = false;
    await region.querySelector('[data-dp-retry]').onclick();
    assert.deepEqual(heard, [{ state: 'loading' }, { state: 'error', error: down }, { state: 'loading' }, { state: 'empty' }]);
});

test('a count that throws shows the error and never ready', async () => {
    const { region } = makeRegion();
    const heard = listen(region);
    await fill(region, {
        source: give([1]),
        count: () => {
            throw new Error('no count');
        }
    });
    assert.deepEqual(
        heard.map((detail) => detail.state),
        ['loading', 'error']
    );
    assert.equal(heard[1].error.message, 'no count');
});

test('an older answer that lost to a newer one sends nothing', async () => {
    const { region } = makeRegion();
    let answerOld;
    const old = fill(region, { source: () => new Promise((resolve) => (answerOld = resolve)) });
    await fill(region, { source: give([1, 2, 3]) });
    const heard = listen(region);
    answerOld([1]);
    await old;
    assert.deepEqual(heard, []);
});

test('a listener that loads again during loading lets the newer load win', async () => {
    const { region, box } = makeRegion();
    const heard = listen(region);
    let again;
    region.addEventListener('dp:state', () => (again ??= fill(region, { source: give(['new']) })), { once: true });
    await fill(region, { source: give(['old']) });
    await again;
    assert.equal(box.textContent, 'new');
    assert.deepEqual(
        heard.map((detail) => detail.state),
        ['loading', 'loading', 'ready']
    );
});

test('showState sends only a real change, so a listener that calls it ends', () => {
    const { region } = makeRegion();
    const heard = listen(region);
    region.addEventListener('dp:state', () => showState(region, 'empty'));
    showState(region, 'empty');
    showState(region, 'empty');
    assert.deepEqual(heard, [{ state: 'empty' }]);
});

test('render runs before count, so a render that filters can keep the number for it', async () => {
    const { region, box } = makeRegion();
    const counts = [];
    region.addEventListener('dp:state', ({ detail }) => counts.push(detail.count));
    let kept = 0;
    await fill(region, {
        source: give(['Sample oat', 'Sold out', 'Sample rye']),
        render: (items) => {
            const shown = items.filter((item) => item !== 'Sold out');
            kept = shown.length;
            return shown;
        },
        count: () => kept
    });
    assert.deepEqual(counts, [undefined, 2]);
    assert.equal(box.textContent, 'Sample oatSample rye');
});

/** The keyboard on Try again, which a browser counts as gone once its state is hidden */
function focusRetry(region) {
    const retry = region.querySelector('[data-dp-retry]');
    retry.checkVisibility = () => false;
    retry.focus();
}

test('the end of a load is told only once focus has moved', async () => {
    const { region } = makeRegion();
    focusRetry(region);
    const heard = [];
    region.addEventListener('dp:state', ({ detail }) => heard.push([detail.state, document.activeElement === region]));
    await fill(region, { source: give(['Sample oat']), render: (items) => items });
    assert.deepEqual(heard, [
        ['loading', false],
        ['ready', true]
    ]);
});

test('a load started again while focus moves sends no end for the older one', async () => {
    const { region } = makeRegion();
    focusRetry(region);
    const heard = [];
    region.addEventListener('dp:state', ({ detail }) => heard.push(detail.state));
    const focus = region.focus.bind(region);
    region.focus = () => {
        focus();
        fill(region, { source: () => new Promise(() => {}) });
    };
    await fill(region, { source: give(['Sample oat']), render: (items) => items });
    assert.deepEqual(heard, ['loading', 'loading']);
});

/* ---------- A load that took over from a slow one ---------- */

/** Every message read out from now on, in order */
function listenToStatus() {
    const said = [];
    const append = document.body.append.bind(document.body);
    document.body.append = (line) => {
        append(line);
        let text = line.textContent;
        Object.defineProperty(line, 'textContent', {
            get: () => text,
            set: (value) => {
                text = value;
                if (value) said.push(value);
            }
        });
    };
    return said;
}

/** A load so slow that "Loading …" has been said, and still on its way */
async function fillSlowly(region) {
    fill(region, { name: 'your orders', source: () => new Promise(() => {}) });
    await new Promise((resolve) => setTimeout(resolve, 350));
}

const failing = async () => {
    throw new Error('down');
};

for (const [how, source, ending] of [
    ['content', give(['a', 'b']), 'Finished loading your orders, 2 items'],
    ['nothing', give([]), 'Nothing to show in your orders'],
    ['a failure', failing, "Couldn't load your orders. Use the Try again button."]
]) {
    test(`a quick load that replaces a slow one that spoke says how it ended, once: ${how}`, async () => {
        const said = listenToStatus();
        const { region } = makeRegion();
        await fillSlowly(region);
        await fill(region, { name: 'your orders', source });
        await spoken();
        await fill(region, { name: 'your orders', source: give(['a', 'b']) });
        await spoken();
        assert.deepEqual(said, ['Loading your orders', ending]);
    });
}

/* ---------- keep: new content without clearing the old ---------- */

/** One row for each name, with an id and a button */
const rows = (names) => names.map((name) => build(document, ['div', {}, name, ['button', { id: `remove-${name}` }, 'Remove']]));

const orders = (data, more = {}) => ({ name: 'your orders', source: give(data), render: rows, keep: true, ...more });

/** A region that shows these already, with a new list of what is read out from now on */
async function makeKept(names) {
    const said = listenToStatus();
    const { region, box } = makeRegion();
    await fill(region, orders(names));
    await spoken();
    said.length = 0;
    return { region, box, said, heard: listen(region) };
}

/** A load that stays on its way until the test answers it */
function wait() {
    let answer, fail;
    const source = () => new Promise((resolve, reject) => ([answer, fail] = [resolve, reject]));
    return { source, answer: (data) => answer(data), fail: (error) => fail(error) };
}

test('keep: the first load, and one after an error, show the skeleton as always', async () => {
    const { region, box } = makeRegion();
    const request = wait();
    const options = orders([], { source: request.source, skeleton: () => 'shapes' });
    const first = fill(region, options);
    assert.deepEqual([region.dataset.dpRegion, box.textContent], ['loading', 'shapes']);
    request.fail(new Error('down'));
    await first;
    const second = fill(region, options);
    assert.deepEqual([region.dataset.dpRegion, box.textContent], ['loading', 'shapes']);
    request.answer(['one']);
    await second;
});

for (const [from, before] of [
    ['ready', ['oat']],
    ['empty', []]
]) {
    test(`keep: from ${from}, what is there stays while the new is on its way, and the region is busy`, async () => {
        const { region, box, said, heard } = await makeKept(before);
        const shown = box.textContent;
        const request = wait();
        const run = fill(region, orders([], { source: request.source, skeleton: () => assert.fail('a skeleton') }));
        await new Promise((resolve) => setTimeout(resolve, 350));
        assert.deepEqual(
            [region.dataset.dpRegion, box.textContent, region.getAttribute('aria-busy'), box.inert, box.hidden],
            [from, shown, 'true', false, from === 'empty']
        );
        assert.deepEqual(said, [], 'nothing says Loading');
        request.answer(['oat', 'rye']);
        await run;
        assert.equal(region.getAttribute('aria-busy'), 'false');
        assert.equal(box.textContent, 'oatRemoveryeRemove');
        assert.deepEqual(heard, [{ state: 'loading' }, { state: 'ready', count: 2 }]);
    });
}

for (const [how, options] of [
    ['the source fails', { source: failing }],
    [
        'render throws',
        {
            render: () => {
                throw new Error('down');
            }
        }
    ],
    ['render gives back something wrong', { render: () => ({ nope: true }) }],
    [
        'count throws',
        {
            count: () => {
                throw new Error('down');
            }
        }
    ]
]) {
    test(`keep: when ${how}, the old stays and only dp:state and the console tell`, async () => {
        const { region, box, said, heard } = await makeKept(['oat']);
        await fill(region, orders(['rye'], options));
        await spoken();
        assert.deepEqual([region.dataset.dpRegion, box.textContent, region.getAttribute('aria-busy'), box.hidden], ['ready', 'oatRemove', 'false', false]);
        assert.deepEqual(
            heard.map((detail) => detail.state),
            ['loading', 'error']
        );
        assert.ok(heard[1].error instanceof Error);
        assert.equal(errors.length, 1);
        assert.deepEqual(said, []);
    });
}

for (const [what, before, after, sentence] of [
    ['more', ['oat'], ['oat', 'rye'], 'Finished loading your orders, 2 items'],
    ['fewer', ['oat', 'rye'], ['rye'], 'Finished loading your orders'],
    ['none left', ['oat'], [], 'Nothing to show in your orders'],
    ['the first ones', [], ['oat', 'rye'], 'Finished loading your orders, 2 items'],
    ['as many', ['oat'], ['rye'], undefined],
    ['none still', [], [], undefined]
]) {
    test(`keep: read out only when the number of items changed: ${what}`, async () => {
        const { region, said } = await makeKept(before);
        await fill(region, orders(after));
        await spoken();
        assert.deepEqual(said, sentence ? [sentence] : []);
    });
}

test('keep: content that fill() did not put there is not counted, so only none is read out', async () => {
    const said = listenToStatus();
    const { region } = makeRegion();
    showState(region, 'ready');
    await fill(region, orders(['oat', 'rye']));
    await spoken();
    assert.deepEqual(said, []);
});

test('keep: focus goes to the element with the same id in the new content', async () => {
    const { region } = await makeKept(['oat', 'rye']);
    region.querySelector('#remove-rye').focus();
    await fill(region, orders(['new', 'oat', 'rye']));
    assert.equal(document.activeElement, region.querySelector('#remove-rye'));
    assert.equal(document.activeElement.isConnected, true);
});

test('keep: focus that came into the list while it loaded is kept too', async () => {
    const { region } = await makeKept(['oat']);
    const request = wait();
    const run = fill(region, orders([], { source: request.source }));
    region.querySelector('#remove-oat').focus();
    request.answer(['oat']);
    await run;
    assert.equal(document.activeElement, region.querySelector('#remove-oat'));
});

test('keep: without an element of that id, focus goes to the region, as always', async () => {
    const { region } = await makeKept(['oat']);
    region.querySelector('#remove-oat').focus();
    await fill(region, orders(['rye']));
    assert.equal(document.activeElement, region);
});

test('keep: focus that left the list while it loaded is not taken back', async () => {
    const { region } = await makeKept(['oat']);
    region.querySelector('#remove-oat').focus();
    const request = wait();
    const run = fill(region, orders([], { source: request.source }));
    document.body.focus();
    request.answer(['rye']);
    await run;
    assert.equal(document.activeElement, document.body);
});

for (const value of [1, 'true', null, {}]) {
    test(`fill rejects keep as ${JSON.stringify(value)}`, async () => {
        const { region } = makeRegion();
        await assert.rejects(fill(region, { source: give([1]), keep: /** @type {any} */ (value) }), { name: 'TypeError', message: /keep to be true or false/ });
        assert.equal(region.dataset.dpRegion, '');
    });
}
