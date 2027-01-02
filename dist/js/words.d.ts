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
export declare function pickWords(option: unknown, facts: unknown[], useNext: () => string, { name, of, outcome, objectHelp }: {
    name: string;
    of: string;
    outcome: string;
    objectHelp?: string;
}): string;
/**
 * One of the library's words: the site's own from setWords(), else English.
 * @param {string} name - Such as 'close' or 'panel.title'.
 * @param {...unknown} facts - What the word is about, such as a count.
 * @returns {string} Plain text, never to be read as HTML.
 * @example sayWord('charactersLeft', 3) // '3 characters left'
 */
export declare function sayWord(name: string, ...facts: unknown[]): string;
export type PanelWords = {
    /**
     * - The panel's heading and the button's name: 'Accessibility and colors'. The panel's own title option wins.
     */
    title?: string | (() => string);
    /**
     * - 'Colors'. The names of the themes come from the panel's themes option.
     */
    theme?: string | (() => string);
    /**
     * - 'Version'.
     */
    version?: string | (() => string);
    /**
     * - 'Light or dark'.
     */
    look?: string | (() => string);
    /**
     * - 'Text size'.
     */
    text?: string | (() => string);
    /**
     * - 'Motion'.
     */
    motion?: string | (() => string);
    /**
     * - 'Messages'.
     */
    toasts?: string | (() => string);
    /**
     * - 'Stronger contrast'.
     */
    contrast?: string | (() => string);
    /**
     * - 'Underline links'.
     */
    links?: string | (() => string);
    /**
     * - 'Wider text spacing'.
     */
    spacing?: string | (() => string);
    /**
     * - 'Basic'.
     */
    basic?: string | (() => string);
    /**
     * - 'Rendered'.
     */
    rendered?: string | (() => string);
    /**
     * - 'Light'.
     */
    light?: string | (() => string);
    /**
     * - 'Dark'.
     */
    dark?: string | (() => string);
    /**
     * - 'Normal', the usual text size.
     */
    normal?: string | (() => string);
    /**
     * - 'Stop motion'.
     */
    stop?: string | (() => string);
    /**
     * - 'Stay until closed'.
     */
    stay?: string | (() => string);
    /**
     * - 'Close by themselves'.
     */
    timed?: string | (() => string);
    /**
     * - 'Reset everything'.
     */
    reset?: string | (() => string);
    /**
     * - 'Match my device'. It stands under Light or dark and under Motion, and a function gets which, for languages where the words differ.
     */
    device?: string | ((setting: 'look' | 'motion') => string);
};
export type Words = {
    /**
     * - The name of the region the toasts are in: 'Messages'.
     */
    messages?: string | (() => string);
    /**
     * - The close button of a toast and of the panel: 'Close'.
     */
    close?: string | (() => string);
    /**
     * - 'Done', heard before an ok toast and before a finished step. Text only, as CSS writes it too.
     */
    done?: string;
    /**
     * - 'Error', heard before a danger toast.
     */
    error?: string | (() => string);
    /**
     * - 'Loading the menu', from the name given to fill().
     */
    loading?: string | ((name: string) => string);
    /**
     * - 'Finished loading the menu, 8 items'. The English leaves out a count under 2.
     */
    loaded?: string | ((name: string, count: number) => string);
    /**
     * - "Couldn't load the menu. Use the Try again button." button holds the words of the region's retry button, and is undefined without one.
     */
    loadFailed?: string | ((name: string, button: string | undefined) => string);
    /**
     * - 'Nothing to show in the menu'.
     */
    nothing?: string | ((name: string) => string);
    /**
     * - 'this part', the name of a load without one.
     */
    thisPart?: string | (() => string);
    /**
     * - 'Please fill this in.' data-dp-missing on the element wins.
     */
    missing?: string | ((control: import('./field-parts.js').Control) => string);
    /**
     * - A wrong answer. Without it, the browser's own message, in the visitor's language. data-dp-wrong and setCustomValidity() win.
     */
    wrong?: string | ((control: import('./field-parts.js').Control) => string);
    /**
     * - '3 answers need a look: Name, Phone, Size.' count is all that are wrong, names holds the first three. The count follows down to 1, as each answer is put right.
     */
    answersLeft?: string | ((count: number, names: string[]) => string);
    /**
     * - 'a question', for a field without a name in answersLeft.
     */
    aQuestion?: string | (() => string);
    /**
     * - 'Sending'.
     */
    sending?: string | (() => string);
    /**
     * - 'Sent. Thank you.' The sent option of enhanceForm() wins.
     */
    sent?: string | ((answer: any, data: FormData) => string);
    /**
     * - 'That did not go through. Your answers are still here, so please try again.' The failed option of enhanceForm() wins.
     */
    failed?: string | ((error: any) => string);
    /**
     * - '3 characters left', and with 0 'No characters left'.
     */
    charactersLeft?: string | ((count: number) => string);
    /**
     * - '3 characters over the limit'.
     */
    charactersOver?: string | ((count: number) => string);
    /**
     * - 'Sorted by Price, ascending'. direction is already your word for it.
     */
    sortedBy?: string | ((column: string, direction: string) => string);
    /**
     * - 'ascending'.
     */
    ascending?: string | (() => string);
    /**
     * - 'descending'.
     */
    descending?: string | (() => string);
    /**
     * - 'Message dismissed'.
     */
    dismissed?: string | (() => string);
    /**
     * - 'Apples removed', when a chip goes.
     */
    removed?: string | ((name: string) => string);
    /**
     * - 'On', beside a switch. Text only.
     */
    on?: string;
    /**
     * - 'Off', beside a switch. Text only.
     */
    off?: string;
    /**
     * - 'Problem', heard before a step that went wrong. Text only.
     */
    problem?: string;
    /**
     * - The accessibility panel's words.
     */
    panel?: PanelWords;
};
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
 * @property {string | ((count: number, names: string[]) => string)} [answersLeft] - '3 answers need a look: Name, Phone, Size.' count is all that are wrong, names holds the first three. The count follows down to 1, as each answer is put right.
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
 * names. undefined, null or an empty string gives a word back its English, and
 * setWords(null) gives all of them back. A function that throws, or gives something other than text, says so in the
 * console, and the English is used. A name there is no word for is named in the
 * console. The words go in as text, never as HTML.
 *
 * on, off, done and problem are also written by CSS, so this sets
 * --dp-switch-on-label, --dp-switch-off-label, --dp-steps-done-label and
 * --dp-steps-error-label on <html>, the last two with ': ' after the word. A
 * value set on the steps or switches themselves still wins. A word given back
 * its English takes off only what this function wrote.
 *
 * After dp.start(), what is said later uses the new words, and switches and
 * steps change at once. Toasts on screen keep their words. The panel is built
 * by then and keeps its own, which the console says.
 *
 * Your words don't change the language of the page: once they are in another
 * one, say so in the lang attribute of <html>.
 * @param {Words | null} words - Only the words you change, as a plain object,
 *   such as one from JSON. null goes back to English for all of them.
 * @returns {void}
 * @throws {TypeError} When words is neither null nor a plain object: a promise
 *   (await it first), an array, a Map or an instance of a class.
 * @example dp.setWords({ close: 'Cerrar', loading: (name) => `Cargando ${name}` }); dp.start();
 * @example dp.setWords({ close: '' }) // 'Close' again
 * @example dp.setWords(null) // everything in English again
 */
export declare function setWords(words: Words | null): void;
