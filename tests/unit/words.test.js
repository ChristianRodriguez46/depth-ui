/* setWords(): which words win, and what the console says about one it can't use. */
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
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
    const said = listMessages(() => setWords({ close: 7, on: () => 'Sí', done: ['Listo'], panel: 'Ajustes' }));
    assert.deepEqual(said, [
        `[depth-ui] setWords() takes "panel" as an object of words, such as { title: 'Accesibilidad' }.`,
        '[depth-ui] setWords() takes "close" as text or a function, and got a number.',
        '[depth-ui] setWords() takes "on" as text, and got a function.',
        '[depth-ui] setWords() takes "done" as text, and got an array.'
    ]);
    assert.deepEqual([sayWord('close'), sayWord('on'), sayWord('done')], ['Cerrar', 'On', 'Done']);
});

test('setWords() needs an object', () => {
    for (const wrong of [undefined, null, 'Cerrar', ['Cerrar']]) {
        assert.throws(() => setWords(wrong), { name: 'TypeError', message: /^\[depth-ui\] setWords\(\) needs an object of words/ });
    }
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
