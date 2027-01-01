import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakePage, build } from './dom.js';

const document = fakePage({ media: { hover: true } });
/* Nothing is drawn here: sway only needs a context to exist */
Element.prototype['getContext'] = () => ({ drawImage() {} });

/* Animation frames and the clock, run by hand */
const frames = new Map();
let asked = 0;
let clock = 0;
globalThis.requestAnimationFrame = (run) => (frames.set(++asked, run), asked);
globalThis.cancelAnimationFrame = (request) => frames.delete(request);
performance.now = () => clock;
Object.assign(globalThis, { scrollX: 0, scrollY: 0 });

function runFrame(passedMs) {
    clock += passedMs;
    const due = [...frames.values()];
    frames.clear();
    due.forEach((run) => run(clock));
}

const { tilt } = await import('../../src/js/effects/tilt.js');
const { sway } = await import('../../src/js/effects/object.js');
const { startRendered, refreshRendered } = await import('../../src/js/rendered.js');

/** Waits until check() is true, for effects that download their file first */
async function until(check, what) {
    for (let i = 0; i < 200 && !check(); i++) {
        await new Promise((resolve) => setTimeout(resolve, 10));
    }
    assert.ok(check(), what);
}

function setting(name, value) {
    document.documentElement.setAttribute(`data-dp-${name}`, value);
    document.dispatchEvent(new CustomEvent('dp:settings'));
}

/** A card in a grid, with the pointer just over its top right corner */
function hoveredCard() {
    const card = build(document, ['article', { class: 'dp-card' }]);
    document.body.replaceChildren(build(document, ['div', { class: 'dp-cards' }]));
    document.body.querySelector('.dp-cards').append(card);
    card.getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 100, right: 100, bottom: 100 });
    const stop = tilt();
    const point = () => {
        card.dispatchEvent(new Event('pointerenter'));
        card.dispatchEvent(Object.assign(new Event('pointermove'), { pageX: 100, pageY: 0, pointerType: 'mouse' }));
    };
    return { card, stop, point };
}
const leanOf = (card) => parseFloat(card.style['--dp-tilt-y'] ?? '0');

const FULL_LEAN = 6; // degrees, at the edge of the card
const RATE_TOLERANCE = 0.05; // degrees between screen rates after the same time

test('a card tilts as far in the same time at 30, 60, 120 and 240 Hz', () => {
    for (const milliseconds of [100, 200, 500]) {
        const reached = [30, 60, 120, 240].map((rate) => {
            const { card, stop, point } = hoveredCard();
            point();
            for (let i = 0; i < (milliseconds / 1000) * rate; i++) {
                runFrame(1000 / rate);
            }
            const lean = leanOf(card);
            stop();
            return lean;
        });
        assert.ok(Math.max(...reached) - Math.min(...reached) <= RATE_TOLERANCE, `after ${milliseconds} ms: ${reached}`);
    }
});

test('at 60 Hz a card still moves about 14 percent of the way in a frame', () => {
    const { card, stop, point } = hoveredCard();
    point();
    runFrame(1000 / 60);
    assert.ok(Math.abs(leanOf(card) - 0.14 * FULL_LEAN) < 0.02, `${leanOf(card)}`);
    stop();
});

test('a long pause does not make a card jump or overshoot', () => {
    const { card, stop, point } = hoveredCard();
    point();
    runFrame(60000);
    assert.ok(leanOf(card) > 0 && leanOf(card) < FULL_LEAN / 2, `${leanOf(card)}`);
    stop();
});

test('stopping tilt halfway leaves no frame, style or class', () => {
    const { card, stop, point } = hoveredCard();
    point();
    runFrame(16);
    stop();
    assert.equal(frames.size, 0, 'no frame waits');
    assert.equal(card.style['--dp-tilt-x'], undefined);
    assert.equal(card.style['--dp-tilt-y'], undefined);
    assert.equal(card.classList.contains('dp-tilt'), false);
});

test('Stop motion levels a tilting card at once', () => {
    const { card, stop, point } = hoveredCard();
    point();
    runFrame(16);
    setting('motion', 'off');
    assert.equal(frames.size, 0);
    assert.equal(leanOf(card), 0);
    setting('motion', 'on');
    stop();
});

test('a 3D object stopped before its frames load stays the still picture', async () => {
    const seen = [];
    const observer = globalThis.IntersectionObserver;
    globalThis.IntersectionObserver = /** @type {any} */ (
        class {
            constructor(report) {
                seen.push(report);
            }
            observe() {}
            disconnect() {}
        }
    );
    let loaded = 0;
    globalThis.Image = /** @type {any} */ (
        class {
            async decode() {
                loaded += 1;
            }
        }
    );
    let idle = null;
    globalThis.requestIdleCallback = /** @type {any} */ ((run) => (idle = run));
    const holder = build(document, ['div', { class: 'dp-object', 'data-dp-sway': 'cup.webp' }]);
    document.body.replaceChildren(holder);

    const stop = sway(holder);
    seen[0]([{ isIntersecting: true }]);
    stop();
    await idle();
    assert.equal(loaded, 0, 'nothing downloads');
    assert.equal('dpLive' in holder.dataset, false);
    assert.equal(holder.querySelector('canvas'), null);
    globalThis.IntersectionObserver = observer;
});

const swaying = () => build(document, ['div', { class: 'dp-object', 'data-dp-sway': 'cup.webp' }]);
const canvases = (holder) => holder.querySelectorAll('canvas').length;

/** Runs run and gives back what it logged as errors */
async function errorsFrom(run) {
    const logged = [];
    const { error } = console;
    console.error = (...words) => logged.push(words.join(' '));
    try {
        await run();
    } finally {
        console.error = error;
    }
    return logged;
}

test('an effect that fails to stop does not keep the others running', async () => {
    const [first, second] = [swaying(), swaying()];
    document.body.replaceChildren(first, second);
    document.documentElement.setAttribute('data-dp-version', 'rendered');
    startRendered();
    await until(() => canvases(first) + canvases(second) === 2, 'both started');
    const canvas = first.querySelector('canvas');
    const remove = canvas.remove;
    canvas.remove = () => {
        canvas.remove = remove;
        throw new Error('stuck');
    };

    const logged = await errorsFrom(() => setting('version', 'basic'));
    assert.equal(canvases(second), 0, 'the second stopped');
    assert.match(logged.join(), /did not stop/);

    canvas.remove();
    setting('version', 'rendered');
    await until(() => canvases(first) + canvases(second) === 2, 'both started again');
    refreshRendered(document);
    await new Promise((resolve) => setTimeout(resolve, 50));
    assert.deepEqual([canvases(first), canvases(second)], [1, 1]);
    setting('version', 'basic');
});

test('an effect that fails to start leaves the others able to stop', async () => {
    const [first, broken] = [swaying(), swaying()];
    const append = broken.append.bind(broken);
    broken.append = () => {
        throw new Error('no room');
    };
    document.body.replaceChildren(first, broken);

    const logged = await errorsFrom(async () => {
        setting('version', 'rendered');
        await until(() => canvases(first) === 1, 'the first started');
        await new Promise((resolve) => setTimeout(resolve, 50));
    });
    assert.match(logged.join(), /did not start/);
    setting('version', 'basic');
    assert.equal(canvases(first), 0, 'the first stopped');

    broken.append = append;
    setting('version', 'rendered');
    await until(() => canvases(first) + canvases(broken) === 2, 'both start the next time');
    setting('version', 'basic');
});
