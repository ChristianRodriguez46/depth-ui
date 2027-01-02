/* setWords(): which words win, and what the console says about one it can't use. */
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { warnUnknownOptions } from '../../src/js/dev-messages.js';
import { sayWord, setWords } from '../../src/js/words.js';

/** The words these tests set */
const USED = { close: '', loading: '', sending: '', on: '', done: '', panel: { title: '', device: '' } };

beforeEach(() => setWords(USED));

/** Runs action and gives back what the console got. */
function listMessages(action) {
    const said = [];
    const { warn, error } = console;
    console.warn = console.error = (text) => said.push(text);
    try {
        action();
    } finally {
        Object.assign(console, { warn, error });
    }
    return said;
}

test('without setWords() a word is English', () => {
    assert.equal(sayWord('close'), 'Close');
    assert.equal(sayWord('loading', 'the menu'), 'Loading the menu');
    assert.equal(sayWord('loaded', 'the menu', 8), 'Finished loading the menu, 8 items');
    assert.equal(sayWord('loaded', 'the menu', 1), 'Finished loading the menu');
    assert.equal(sayWord('charactersLeft', 1), '1 character left');
    assert.equal(sayWord('answersLeft', 1, ['Name']), '1 answer needs a look: Name.');
    assert.equal(sayWord('answersLeft', 5, ['Name', 'Phone', 'Size']), '5 answers need a look: Name, Phone, Size and 2 more.');
});

test('a word is text, or a function of what it is about', () => {
    setWords({ close: 'Cerrar', loading: (name) => `Cargando ${name}`, panel: { device: (setting) => `device ${setting}` } });
    assert.equal(sayWord('close'), 'Cerrar');
    assert.equal(sayWord('loading', 'el menú'), 'Cargando el menú');
    assert.equal(sayWord('panel.device', 'look'), 'device look');
});

test('a second call changes only the words it names, and an empty one gives the English back', () => {
    setWords({ close: 'Cerrar', panel: { title: 'Ajustes' } });
    setWords({ sending: 'Enviando', panel: { device: 'Como mi aparato' } });
    assert.deepEqual([sayWord('close'), sayWord('sending'), sayWord('panel.title')], ['Cerrar', 'Enviando', 'Ajustes']);
    for (const nothing of ['', '  ', null, undefined]) {
        setWords({ close: 'Cerrar' });
        assert.deepEqual(
            listMessages(() => setWords({ close: nothing })),
            []
        );
        assert.equal(sayWord('close'), 'Close', String(nothing));
    }
    assert.equal(sayWord('sending'), 'Enviando');
});

test('a function that gives nothing leaves the English without a word in the console', () => {
    for (const nothing of ['', undefined, null]) {
        setWords({ loading: () => nothing });
        let said;
        assert.deepEqual(
            listMessages(() => (said = sayWord('loading', 'it'))),
            []
        );
        assert.equal(said, 'Loading it');
    }
});

test('a function that throws or gives no text is named, and the English is used', () => {
    for (const [word, message] of [
        [() => 7, /^\[depth-ui\] The "close" function of setWords\(\) gave a number, not text, so the English is used\.$/],
        [
            () => {
                throw new Error('Sample');
            },
            /^\[depth-ui\] The "close" function of setWords\(\) failed, so the English is used\.$/
        ]
    ]) {
        setWords({ close: word });
        let said;
        const messages = listMessages(() => (said = sayWord('close')));
        assert.equal(said, 'Close');
        assert.equal(messages.length, 1);
        assert.match(messages[0], message);
    }
});

test('an unknown name is named with the nearest one, also inside panel', () => {
    const said = listMessages(() => setWords({ clsoe: 'Cerrar', panel: { titel: 'Ajustes' }, panle: {} }));
    assert.deepEqual(said, [
        '[depth-ui] setWords() has no option "clsoe". Did you mean close?',
        '[depth-ui] setWords() has no option "panel.titel". Did you mean panel.title?',
        '[depth-ui] setWords() has no option "panle". Did you mean panel?'
    ]);
    assert.equal(sayWord('close'), 'Close');
});

test('a value of another kind is named and changes nothing', () => {
    setWords({ close: 'Cerrar' });
    const said = listMessages(() => setWords({ close: 7, on: () => 'Sí', done: ['Listo'], sent: Promise.resolve('Enviado') }));
    assert.deepEqual(said, [
        '[depth-ui] setWords() takes "close" as text or a function, and got a number.',
        '[depth-ui] setWords() takes "on" as text, and got a function.',
        '[depth-ui] setWords() takes "done" as text, and got an array.',
        '[depth-ui] setWords() takes "sent" as text or a function, and got a promise. Await it first.'
    ]);
    assert.deepEqual([sayWord('close'), sayWord('on'), sayWord('done')], ['Cerrar', 'On', 'Done']);
});

class Spanish {
    close = 'Cerrar';
}

/** What is not an object of words, and what the console says came */
const NOT_WORDS = [
    [Promise.resolve({ close: 'Cerrar' }), 'a promise. Await it first.'],
    [new Map([['close', 'Cerrar']]), 'an instance of Map.'],
    [new Spanish(), 'an instance of Spanish.'],
    [['Cerrar'], 'an array.'],
    ['Cerrar', 'a string.']
];

test('setWords() needs a plain object, and says what came', () => {
    for (const [wrong, got] of [...NOT_WORDS, [undefined, 'undefined.']]) {
        assert.throws(() => setWords(wrong), {
            name: 'TypeError',
            message: `[depth-ui] setWords() needs an object of words, such as { close: 'Cerrar' }, and got ${got}`
        });
    }
    assert.equal(sayWord('close'), 'Close');
});

test('panel needs a plain object too', () => {
    for (const [wrong, got] of NOT_WORDS) {
        assert.deepEqual(
            listMessages(() => setWords({ panel: wrong })),
            [`[depth-ui] setWords() takes "panel" as an object of words, such as { title: 'Accesibilidad' }, and got ${got}`]
        );
    }
});

test('an object from JSON, a frozen one and one without a prototype are fine', () => {
    for (const words of [
        JSON.parse('{ "close": "Cerrar", "panel": { "title": "Ajustes" } }'),
        Object.freeze({ close: 'Cerrar', panel: Object.freeze({ title: 'Ajustes' }) }),
        Object.assign(Object.create(null), { close: 'Cerrar', panel: Object.assign(Object.create(null), { title: 'Ajustes' }) })
    ]) {
        setWords(null);
        assert.deepEqual(
            listMessages(() => setWords(words)),
            []
        );
        assert.deepEqual([sayWord('close'), sayWord('panel.title')], ['Cerrar', 'Ajustes']);
    }
});

test('setWords(null) gives every word its English back', () => {
    setWords({ close: 'Cerrar', loading: (name) => `Cargando ${name}`, panel: { title: 'Ajustes' } });
    assert.deepEqual(
        listMessages(() => setWords(null)),
        []
    );
    assert.deepEqual([sayWord('close'), sayWord('loading', 'it'), sayWord('panel.title')], ['Close', 'Loading it', 'Accessibility and colors']);
});

test("a panel's word outside panel, or written with a dot, says where it goes", () => {
    const said = listMessages(() => setWords({ title: 'Ajustes', 'panel.look': 'Claro' }));
    assert.deepEqual(said, [
        '[depth-ui] setWords() has no option "title". Did you mean panel: { title: … }?',
        '[depth-ui] setWords() has no option "panel.look". Did you mean panel: { look: … }?'
    ]);
    assert.deepEqual([sayWord('panel.title'), sayWord('panel.look')], ['Accessibility and colors', 'Light or dark']);
});

test('a name with every letter different is no near miss', () => {
    const [short] = listMessages(() => setWords({ es: {} }));
    assert.match(short, /^\[depth-ui\] setWords\(\) has no option "es"\. It has: messages, close, /);
    // the other function that takes options keeps its hints
    const known = ['send', 'sent', 'failed', 'fieldErrors'];
    const said = listMessages(() => warnUnknownOptions('enhanceForm', { snd: 1, Sent_: 1, faild: 1, fielderror: 1 }, known));
    assert.deepEqual(
        said.map((message) => /Did you mean (\w+)\?/.exec(message)?.[1]),
        ['send', 'sent', 'failed', 'fieldErrors']
    );
});

test('an async word function that fails leaves only our message', async () => {
    setWords({
        close: async () => {
            throw new Error('Sample');
        }
    });
    let said;
    const messages = listMessages(() => (said = sayWord('close')));
    // an unhandled rejection would fail this test here
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(said, 'Close');
    assert.deepEqual(messages, ['[depth-ui] The "close" function of setWords() gave a promise, not text, so the English is used.']);
});

test('the docs page lists every word, and shows the English to copy', () => {
    const page = readFileSync(new URL('../../docs/words.html', import.meta.url), 'utf8');
    const listed = [...page.matchAll(/<tr><th scope="row"><code dir="ltr">([\w.]+)<\/code>/g)].map((found) => found[1]);
    const [known] = listMessages(() => setWords({ zzzzzzzzzzzz: '' }));
    const names = /It has: (.*)\.$/.exec(known)[1].split(', ');
    assert.deepEqual(listed.sort(), names.filter((name) => name !== 'panel').sort());
    for (const name of listed) {
        assert.match(page, new RegExp(`\\n +${name.replace('panel.', '')}: `), name);
    }
});
