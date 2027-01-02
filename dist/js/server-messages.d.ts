export type Control = import('./field-parts.js').Control;
export type Refusal = {
    /**
     * - The words of "failed" for the whole form, or ''.
     */
    general: string;
    /**
     * - Texts whose name is no field of the form now.
     */
    strays: string[];
    /**
     * - The controls the server named, in page order.
     */
    marked: Control[];
    /**
     * - Did the line start with a summary? It then counts down to the last one.
     */
    hasSummary: boolean;
    /**
     * - What the form's line was given.
     */
    written: string;
};
/** @param {Control} control @returns {boolean} Is it wrong by the browser's own checks? */
export declare const failsOwnCheck: (control: Control) => boolean;
/** @param {Control} control @returns {string} The server's message about this answer, or ''. */
export declare const readServerMessage: (control: Control) => string;
/** @param {Control} control @returns {boolean} By the browser's checks, or by the server's word. */
export declare const isWrong: (control: Control) => boolean;
/** @param {Control} control @returns {boolean} A radio button or checkbox. */
export declare const isChoice: (control: Control) => boolean;
/**
 * The control to focus in a refused question: its chosen choice, if it has one.
 * @param {Control} first - The first wrong control.
 * @param {Control[]} wrong
 * @returns {Control}
 */
export declare const findChosen: (first: Control, wrong: Control[]) => Control;
/**
 * The line of the whole form after a server's answer: its general words, the
 * texts that have no field line to stand at, and the summary.
 * @param {Refusal} refusal
 * @param {(wrong: Control[]) => { count: number, text: string }} summarise - Names the questions still wrong.
 * @returns {string}
 */
export declare function composeLine({ general, strays, marked, hasSummary }: Refusal, summarise: (wrong: Control[]) => {
    count: number;
    text: string;
}): string;
/** @param {HTMLFormElement} form @returns {Refusal | undefined} */
export declare const findRefusal: (form: HTMLFormElement) => Refusal | undefined;
/**
 * Forgets the message of a control, and of the others with its name: one answer.
 * @param {Control} control
 * @returns {Control[]} Those that had it.
 */
export declare function forgetServerMessage(control: Control): Control[];
/**
 * Forgets everything the server said about a form.
 * @param {HTMLFormElement} form
 * @returns {{ control: Control, text: string }[]} The messages that were still there.
 */
export declare function takeBackRefusal(form: HTMLFormElement): {
    control: Control;
    text: string;
}[];
/**
 * The fields of a form by their exact name, with those outside it that have form="id".
 * @param {HTMLFormElement} form
 * @returns {Map<string, Control[]>} In page order.
 */
export declare function listFields(form: HTMLFormElement): Map<string, Control[]>;
/**
 * The messages for the fields, from what send() threw.
 * @param {(error: any) => unknown} fieldErrors - The site's option.
 * @param {unknown} error
 * @returns {Map<string, string>} By name. Empty when there is nothing usable.
 */
export declare function readFieldErrors(fieldErrors: (error: any) => unknown, error: unknown): Map<string, string>;
/**
 * Notes what the server said about a form's fields. The fields are looked up
 * now, for a framework may have drawn the form again since the press.
 * @param {HTMLFormElement} form
 * @param {Map<string, string>} errors - Messages by name.
 * @param {object} since
 * @param {Set<string>} since.namesAtPress - The fields the form had when it was sent.
 * @param {Set<string>} since.changedNames - Those answered anew since then, which get no message.
 * @param {string} since.general - The words of "failed" for the whole form, or ''.
 * @returns {Refusal | undefined} Nothing when no name is a field: then the messages are not for this form.
 */
export declare function noteRefusal(form: HTMLFormElement, errors: Map<string, string>, { namesAtPress, changedNames, general }: {
    namesAtPress: Set<string>;
    changedNames: Set<string>;
    general: string;
}): Refusal | undefined;
