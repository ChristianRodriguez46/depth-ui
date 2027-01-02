/* Every word the library says, in English, and the site's own in its place.
   Each script takes its words from here, so a site translates them in one call.
   Words on an element or in a function's options win over these. */
import { warnUnknownOptions } from './dev-messages.js';
import { describeValue } from './describe-value.js';

const ENGLISH = {
    messages: 'Messages',
    close: 'Close',
    done: 'Done',
    error: 'Error',
    loading: (name) => `Loading ${name}`,
    loaded: (name, count) => `Finished loading ${name}${count > 1 ? `, ${count} items` : ''}`,
    loadFailed: (name, button) => (button ? `Couldn't load ${name}. Use the ${button} button.` : `Couldn't load ${name}.`),
    nothing: (name) => `Nothing to show in ${name}`,
    thisPart: 'this part',
    missing: 'Please fill this in.',
    wrong: (control) => control.validationMessage,
    answersLeft: (count, names) => {
        const more = count > names.length ? ` and ${count - names.length} more` : '';
        return `${count} ${count === 1 ? 'answer needs' : 'answers need'} a look: ${names.join(', ')}${more}.`;
    },
    aQuestion: 'a question',
    sending: 'Sending',
    sent: 'Sent. Thank you.',
    failed: 'That did not go through. Your answers are still here, so please try again.',
    charactersLeft: (count) => (count === 0 ? 'No characters left' : `${count} ${count === 1 ? 'character' : 'characters'} left`),
    charactersOver: (count) => `${count} ${count === 1 ? 'character' : 'characters'} over the limit`,
    sortedBy: (column, direction) => `Sorted by ${column}, ${direction}`,
    ascending: 'ascending',
    descending: 'descending',
    dismissed: 'Message dismissed',
    removed: (name) => `${name} removed`,
    on: 'On',
    off: 'Off',
    problem: 'Problem',
    panel: {
        title: 'Accessibility and colors',
        theme: 'Colors',
        version: 'Version',
        look: 'Light or dark',
        text: 'Text size',
        motion: 'Motion',
        toasts: 'Messages',
        contrast: 'Stronger contrast',
        links: 'Underline links',
        spacing: 'Wider text spacing',
        basic: 'Basic',
        rendered: 'Rendered',
        light: 'Light',
        dark: 'Dark',
        normal: 'Normal',
        stop: 'Stop motion',
        stay: 'Stay until closed',
        timed: 'Close by themselves',
        reset: 'Reset everything',
        device: () => 'Match my device'
    }
};

/** The words CSS writes: the property each goes in, and what the library puts after the word */
const CSS_WORDS = {
    on: ['--dp-switch-on-label', ''],
    off: ['--dp-switch-off-label', ''],
    done: ['--dp-steps-done-label', ': '],
    problem: ['--dp-steps-error-label', ': ']
};

/** @param {object} words @returns {[string, unknown][]} Names and words, those of the panel as 'panel.title'. */
const listEntries = (words) =>
    Object.entries(words).flatMap(([name, word]) =>
        name === 'panel' && word !== null && typeof word === 'object'
            ? Object.entries(word).map(([inner, innerWord]) => /** @type {[string, unknown]} */ ([`panel.${inner}`, innerWord]))
            : [/** @type {[string, unknown]} */ ([name, word])]
    );

const DEFAULTS = new Map(listEntries(ENGLISH));
/** @type {Map<string, unknown>} The site's own words */
const chosen = new Map();

/**
 * The words a site gave in one place, or else the next ones in line.
 * @param {unknown} option - Text, a function of the facts that gives it, or undefined.
 * @param {unknown[]} facts - What a function gets.
 * @param {() => string} useNext - The words when there are none here.
 * @param {object} source - How the console names a function that doesn't give text.
 * @param {string} source.name - Such as 'sent'.
 * @param {string} source.of - Such as 'enhanceForm()'.
 * @param {string} source.outcome - Such as 'so the form uses its own words'.
 * @param {string} [source.objectHelp] - Added when the function gave an object.
 * @returns {string}
 * @example pickWords(options.sent, [answer], () => sayWord('sent'), { name: 'sent', of: 'enhanceForm()', outcome: 'so the form uses its own words' })
 */
export function pickWords(option, facts, useNext, { name, of, outcome, objectHelp = '' }) {
    if (option === undefined) {
        return useNext();
    }
    if (typeof option !== 'function') {
        return /** @type {string} */ (option);
    }
    try {
        const words = option(...facts);
        if (typeof words === 'string' && words.trim()) {
            return words;
        }
        // Nothing, or an empty string, is how a site says it has no words for this one
        if (words !== undefined && words !== null && typeof words !== 'string') {
            const help = typeof words === 'object' ? objectHelp : '';
            console.warn(`[depth-ui] The "${name}" function of ${of} gave ${describeValue(words, { withArticle: true })}, not text, ${outcome}.${help}`);
        }
    } catch (error) {
        console.error(`[depth-ui] The "${name}" function of ${of} failed, ${outcome}.`, error);
    }
    return useNext();
}

/**
 * One of the library's words: the site's own from setWords(), else English.
 * @param {string} name - Such as 'close' or 'panel.title'.
 * @param {...unknown} facts - What the word is about, such as a count.
 * @returns {string} Plain text, never to be read as HTML.
 * @example sayWord('charactersLeft', 3) // '3 characters left'
 */
export function sayWord(name, ...facts) {
    const english = DEFAULTS.get(name);
    return pickWords(chosen.get(name), facts, () => (typeof english === 'function' ? english(...facts) : /** @type {string} */ (english)), {
        name,
        of: 'setWords()',
        outcome: 'so the English is used'
    });
}

/** @param {string} text @returns {string} The text as a CSS string. */
const toCssText = (text) => `"${text.replace(/["\\]/g, '\\$&').replace(/\r\n|[\n\r\f]/g, '\\a ')}"`;

/** @param {string[]} names - Puts those CSS writes on <html>, or takes them off again. */
function writeCssWords(names) {
    if (typeof document === 'undefined') {
        return;
    }
    const { style } = document.documentElement;
    for (const name of names.filter((one) => Object.hasOwn(CSS_WORDS, one))) {
        const [property, after] = CSS_WORDS[name];
        if (chosen.has(name)) {
            style.setProperty(property, toCssText(sayWord(name) + after));
        } else {
            style.removeProperty(property);
        }
    }
}

/** @param {string[]} names - The panel is built once, so words that come after it don't reach it. */
function warnBuiltPanel(names) {
    const late = names.filter((name) => name === 'close' || name.startsWith('panel.'));
    if (late.length && typeof document !== 'undefined' && document.getElementById('dp-panel')) {
        console.warn(
            `[depth-ui] The accessibility panel is already built, so it keeps its old words for ${late.join(', ')}. Call setWords() before dp.start().`
        );
    }
}

/** @param {string} name @param {unknown} word @returns {boolean} Is it something the name can take? Warns when not. */
function isUsable(name, word) {
    if (word === undefined || word === null || typeof word === 'string') {
        return true;
    }
    if (typeof word === 'function' && !Object.hasOwn(CSS_WORDS, name)) {
        return true;
    }
    const wanted = Object.hasOwn(CSS_WORDS, name) ? 'text' : 'text or a function';
    console.warn(`[depth-ui] setWords() takes "${name}" as ${wanted}, and got ${describeValue(word, { withArticle: true })}.`);
    return false;
}

/**
 * The accessibility panel's words.
 * @typedef {object} PanelWords
 * @property {string | (() => string)} [title] - The panel's heading and the button's name: 'Accessibility and colors'. The panel's own title option wins.
 * @property {string | (() => string)} [theme] - 'Colors'. The names of the themes come from the panel's themes option.
 * @property {string | (() => string)} [version] - 'Version'.
 * @property {string | (() => string)} [look] - 'Light or dark'.
 * @property {string | (() => string)} [text] - 'Text size'.
 * @property {string | (() => string)} [motion] - 'Motion'.
 * @property {string | (() => string)} [toasts] - 'Messages'.
 * @property {string | (() => string)} [contrast] - 'Stronger contrast'.
 * @property {string | (() => string)} [links] - 'Underline links'.
 * @property {string | (() => string)} [spacing] - 'Wider text spacing'.
 * @property {string | (() => string)} [basic] - 'Basic'.
 * @property {string | (() => string)} [rendered] - 'Rendered'.
 * @property {string | (() => string)} [light] - 'Light'.
 * @property {string | (() => string)} [dark] - 'Dark'.
 * @property {string | (() => string)} [normal] - 'Normal', the usual text size.
 * @property {string | (() => string)} [stop] - 'Stop motion'.
 * @property {string | (() => string)} [stay] - 'Stay until closed'.
 * @property {string | (() => string)} [timed] - 'Close by themselves'.
 * @property {string | (() => string)} [reset] - 'Reset everything'.
 * @property {string | ((setting: 'look' | 'motion') => string)} [device] - 'Match my device'. It stands under Light or dark and under Motion, and a function gets which, for languages where the words differ.
 */

/**
 * What setWords() takes. Each is text, or a function that gives it.
 * @typedef {object} Words
 * @property {string | (() => string)} [messages] - The name of the region the toasts are in: 'Messages'.
 * @property {string | (() => string)} [close] - The close button of a toast and of the panel: 'Close'.
 * @property {string} [done] - 'Done', heard before an ok toast and before a finished step. Text only, as CSS writes it too.
 * @property {string | (() => string)} [error] - 'Error', heard before a danger toast.
 * @property {string | ((name: string) => string)} [loading] - 'Loading the menu', from the name given to fill().
 * @property {string | ((name: string, count: number) => string)} [loaded] - 'Finished loading the menu, 8 items'. The English leaves out a count under 2.
 * @property {string | ((name: string, button: string | undefined) => string)} [loadFailed] - "Couldn't load the menu. Use the Try again button." button holds the words of the region's retry button, and is undefined without one.
 * @property {string | ((name: string) => string)} [nothing] - 'Nothing to show in the menu'.
 * @property {string | (() => string)} [thisPart] - 'this part', the name of a load without one.
 * @property {string | ((control: import('./field-parts.js').Control) => string)} [missing] - 'Please fill this in.' data-dp-missing on the element wins.
 * @property {string | ((control: import('./field-parts.js').Control) => string)} [wrong] - A wrong answer. Without it, the browser's own message, in the visitor's language. data-dp-wrong and setCustomValidity() win.
 * @property {string | ((count: number, names: string[]) => string)} [answersLeft] - '3 answers need a look: Name, Phone, Size.' count is all that are wrong, names holds the first three.
 * @property {string | (() => string)} [aQuestion] - 'a question', for a field without a name in answersLeft.
 * @property {string | (() => string)} [sending] - 'Sending'.
 * @property {string | ((answer: any, data: FormData) => string)} [sent] - 'Sent. Thank you.' The sent option of enhanceForm() wins.
 * @property {string | ((error: any) => string)} [failed] - 'That did not go through. Your answers are still here, so please try again.' The failed option of enhanceForm() wins.
 * @property {string | ((count: number) => string)} [charactersLeft] - '3 characters left', and with 0 'No characters left'.
 * @property {string | ((count: number) => string)} [charactersOver] - '3 characters over the limit'.
 * @property {string | ((column: string, direction: string) => string)} [sortedBy] - 'Sorted by Price, ascending'. direction is already your word for it.
 * @property {string | (() => string)} [ascending] - 'ascending'.
 * @property {string | (() => string)} [descending] - 'descending'.
 * @property {string | (() => string)} [dismissed] - 'Message dismissed'.
 * @property {string | ((name: string) => string)} [removed] - 'Apples removed', when a chip goes.
 * @property {string} [on] - 'On', beside a switch. Text only.
 * @property {string} [off] - 'Off', beside a switch. Text only.
 * @property {string} [problem] - 'Problem', heard before a step that went wrong. Text only.
 * @property {PanelWords} [panel] - The accessibility panel's words.
 */

/**
 * Says everything the library says in your own words, such as another language.
 * Call it before dp.start(). Without it, the words are English.
 *
 * A word is text, or a function that gets what it is about and gives the text.
 * What stands on an element (data-dp-missing, data-dp-wrong) or in a
 * function's options (sent and failed of enhanceForm(), title of the panel)
 * wins over these words. Calls add up: a second call changes only the words it
 * names. undefined, null or an empty string gives a word back its English. A
 * function that throws, or gives something other than text, says so in the
 * console, and the English is used. A name there is no word for is named in the
 * console. The words go in as text, never as HTML.
 *
 * on, off, done and problem are also written by CSS, so this sets
 * --dp-switch-on-label, --dp-switch-off-label, --dp-steps-done-label and
 * --dp-steps-error-label on <html>, the last two with ': ' after the word. A
 * value set on the steps or switches themselves still wins.
 *
 * After dp.start(), what is said later uses the new words, and switches and
 * steps change at once. Toasts on screen keep their words. The panel is built
 * by then and keeps its own, which the console says.
 *
 * Your words don't change the language of the page: once they are in another
 * one, say so in the lang attribute of <html>.
 * @param {Words} words - Only the words you change.
 * @returns {void}
 * @throws {TypeError} When words is not an object.
 * @example dp.setWords({ close: 'Cerrar', loading: (name) => `Cargando ${name}` }); dp.start();
 * @example dp.setWords({ close: '' }) // 'Close' again
 */
export function setWords(words) {
    if (words === null || typeof words !== 'object' || Array.isArray(words)) {
        throw new TypeError(`[depth-ui] setWords() needs an object of words, such as { close: 'Cerrar' }, and got ${describeValue(words)}.`);
    }
    const entries = listEntries(words).filter(([name, word]) => name !== 'panel' || (word !== undefined && word !== null));
    const known = entries.filter(([name]) => DEFAULTS.has(name));
    warnUnknownOptions('setWords', Object.fromEntries(entries), [...DEFAULTS.keys(), 'panel']);
    if (entries.some(([name]) => name === 'panel')) {
        console.warn('[depth-ui] setWords() takes "panel" as an object of words, such as { title: \'Accesibilidad\' }.');
    }
    const taken = known.filter(([name, word]) => isUsable(name, word));
    for (const [name, word] of taken) {
        if (word === undefined || word === null || (typeof word === 'string' && !word.trim())) {
            chosen.delete(name);
        } else {
            chosen.set(name, word);
        }
    }
    const names = taken.map(([name]) => name);
    writeCssWords(names);
    warnBuiltPanel(names);
}
