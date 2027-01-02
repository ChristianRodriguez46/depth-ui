/* Forms: checks the answers, shows each problem next to its field, and keeps
   everything the visitor typed when sending fails.

     dp.enhanceForm(element, { send: async (data) => { ... }, sent: 'Thanks. We will write back.' });

   "sent" and "failed" are text, or a function that picks it from the server's answer.
   A submit button with data-dp-keep-answers, such as Save draft, leaves the form filled in.

   Without "send" the form goes to its own action the normal way, after the
   same checks. <form data-dp-form> gets that from start() and refresh()
   without any script of yours. Own wording: data-dp-missing and data-dp-wrong
   on a control. */
import { describeField, findControls, findField, findOwn, giveId, setDescribed } from './field-parts.js';
import { announce } from './status.js';

/** @typedef {import('./field-parts.js').Control} Control */

/** @type {WeakMap<HTMLFormElement, FormOptions>} */
const forms = new WeakMap(); // form -> its newest options; the listeners go on once

/** What a form says when the site has no words of its own. */
const OWN_WORDS = {
    sent: 'Sent. Thank you.',
    failed: 'That did not go through. Your answers are still here, so please try again.'
};

/** @param {unknown} value @returns {string} What a value is, such as "a number". */
function kindOf(value) {
    if (Array.isArray(value)) {
        return 'an array';
    }
    if (value instanceof Promise) {
        return 'a promise';
    }
    return typeof value === 'object' ? 'an object' : `a ${typeof value}`;
}

/**
 * The words a form shows after sending, or after failing to.
 * @param {'sent' | 'failed'} name - The option they come from.
 * @param {unknown} option - What the site set: text, a function that gives it, or nothing.
 * @param {...unknown} given - What the function gets.
 * @returns {string} The site's words, or our own sentence where it has none to give.
 */
function pickWords(name, option, ...given) {
    if (option === undefined) {
        return OWN_WORDS[name];
    }
    if (typeof option !== 'function') {
        return /** @type {string} */ (option);
    }
    try {
        const words = option(...given);
        if (typeof words === 'string' && words.trim()) {
            return words;
        }
        // Nothing, or an empty string, is how a site says it has no words for this one
        if (words !== undefined && words !== null && typeof words !== 'string') {
            console.warn(`[depth-ui] The "${name}" function of enhanceForm() gave ${kindOf(words)}, not text, so the form uses its own words.`);
        }
    } catch (error) {
        console.error(`[depth-ui] The "${name}" function of enhanceForm() failed, so the form uses its own words.`, error);
    }
    return OWN_WORDS[name];
}

/**
 * The controls of a form that the browser checks, without its submit buttons.
 * @param {HTMLFormElement} form
 * @returns {Control[]}
 */
const controlsOf = (form) =>
    /** @type {Control[]} */ ([...form.elements]).filter((control) => control.willValidate && !['submit', 'image'].includes(control.type));

/** @param {Control} control @returns {string} The message, or '' when the answer is fine. */
function problem(control) {
    if (control.validity.valid) {
        return '';
    }
    // In a group of choices any of them may carry the wording
    const field = findField(control);
    const wording = control.dataset.dpMissing || (field?.matches('fieldset') ? findOwn(field, '[data-dp-missing]')[0]?.dataset.dpMissing : '');
    return control.validity.valueMissing ? wording || 'Please fill this in.' : control.dataset.dpWrong || control.validationMessage;
}

/** @param {Element | undefined | null} label @returns {string} Its words, without a mark such as (optional) in a hint. */
function readName(label) {
    // text and elements only, or a comment in the label would be read as words
    const words = [...(label?.childNodes ?? [])].filter(
        (node) => node.nodeType === 3 || (node.nodeType === 1 && !(/** @type {Element} */ (node).matches('.dp-field-hint')))
    );
    return words
        .map((node) => node.textContent)
        .join('')
        .trim();
}

/** The question a control belongs to, in the words the visitor sees: the label, or the legend of a group.
    @param {Control} control @returns {string} */
function questionName(control) {
    const field = findField(control);
    const label = field && findOwn(field, field.matches('fieldset') ? 'legend' : '.dp-field-label')[0];
    return (readName(label) || control.labels?.[0]?.textContent || control.name || 'a question')
        .replace(/\s+/g, ' ')
        .trim()
        .replace(/[.:?!]+$/, ''); // it goes in a list that ends with its own full stop
}

/**
 * The summary line for the questions still wrong, such as "3 answers need a look: Name, Phone, Group size."
 * A group of choices is one question.
 * @param {Control[]} wrong
 * @returns {{ count: number, text: string }}
 */
function summary(wrong) {
    const names = [...new Map(wrong.map((control) => [findField(control) ?? control, questionName(control)])).values()];
    const shown = names.length > 3 ? `${names.slice(0, 3).join(', ')} and ${names.length - 3} more` : names.join(', ');
    return { count: names.length, text: `${names.length} ${names.length === 1 ? 'answer needs' : 'answers need'} a look: ${shown}.` };
}

/** @param {Control} control @returns {boolean} */
const isWrong = (control) => control.willValidate && !control.validity.valid;
/** @param {Control} control @returns {boolean} A radio button or checkbox. */
const isChoice = (control) => control.type === 'radio' || control.type === 'checkbox';

/**
 * Opens what keeps a control out of sight: every closed fold around it, and the
 * tabs, asked as find in page asks them.
 * @param {Control} control
 * @returns {void}
 */
function openAround(control) {
    for (let fold = control.closest('details'); fold; fold = fold.parentElement?.closest('details')) {
        fold.open = true;
    }
    if (control.closest('.dp-tabs-panel[hidden]')) {
        control.dispatchEvent(new Event('beforematch', { bubbles: true }));
    }
}

/**
 * Opens the way to the first wrong control. One that the page hides in some
 * other way can't take focus, so the next one is tried.
 * @param {Control[]} wrong
 * @returns {Control}
 */
function reachFirst(wrong) {
    const isReached = (control) => {
        openAround(control);
        return control.checkVisibility?.() ?? true;
    };
    return wrong.find(isReached) ?? wrong[0];
}

/** @param {HTMLElement} field @returns {HTMLElement} The field's one message line, made as its last part if it has none. */
function findErrorLine(field) {
    let line = findOwn(field, '.dp-field-error')[0];
    if (!line) {
        line = document.createElement('p');
        line.className = 'dp-field-error';
        field.append(line);
    }
    giveId(field, line, 'error');
    return line;
}

/**
 * Sets aria-invalid on the wrong controls. A missing choice is its group's
 * problem: it marks the other choices of a fieldset, or those sharing its name.
 * @param {HTMLElement} field
 * @param {Control[]} controls - The controls of that field.
 * @returns {Control[]} The marked ones.
 */
function markWrong(field, controls) {
    const isGroup = field.matches('fieldset');
    const missing = controls.filter((one) => isChoice(one) && isWrong(one));
    const isWithMissing = (one) => isChoice(one) && missing.some((other) => isGroup || (other.name && other.name === one.name));
    return controls.filter((one) => {
        const isMarked = isWrong(one) || isWithMissing(one);
        if (isMarked) {
            one.setAttribute('aria-invalid', 'true');
        } else {
            one.removeAttribute('aria-invalid');
        }
        return isMarked;
    });
}

/* Writes or clears the message of a control's field and ties it to what is
   wrong. Returns this control's own problem. */
/** @param {Control} control @returns {string} */
function check(control) {
    const message = problem(control);
    const field = findField(control);
    if (!field) {
        return message;
    }
    const controls = /** @type {Control[]} */ (findControls(field));
    const line = findErrorLine(field);
    const wrong = controls.find(isWrong);
    line.textContent = wrong ? problem(wrong) : '';
    const marked = markWrong(field, controls);
    // A group points to its message itself; otherwise each wrong control does
    if (field.matches('fieldset')) {
        setDescribed(field, line.id, Boolean(wrong));
    } else {
        controls.forEach((one) => setDescribed(one, line.id, marked.includes(one)));
    }
    describeField(field);
    return message;
}

/** @param {HTMLFormElement} form Takes off every message and red mark, as for answers nobody has checked. */
function clearProblems(form) {
    for (const control of /** @type {Control[]} */ ([...form.elements])) {
        control.removeAttribute('aria-invalid');
        const field = findField(control);
        const line = field && findOwn(field, '.dp-field-error')[0];
        if (line) {
            line.textContent = '';
            // a group points to its message itself
            setDescribed(field.matches('fieldset') ? field : control, line.id, false);
        }
    }
}

/**
 * @template [Answer=unknown] What send() gives back, such as an order.
 * @typedef {object} FormOptions
 * @property {(data: FormData) => Promise<Answer>} [send] - Sends the answers, with the pressed button's name and value. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
 * @property {string | ((answer: Answer, data: FormData) => string | null | undefined)} [sent] - The message after sending, as text or as a function of what send() gave back and the FormData it got. 'Sent. Thank you.' if left out, or if the function gives no text.
 * @property {string | ((error: any) => string | null | undefined)} [failed] - The message when sending fails, as text or as a function of what send() threw. Our own sentence if left out, or if the function gives no text. The answers always stay.
 */

/**
 * Makes a form check its answers, show each problem next to its field, and
 * report sending, sent and failed. Own wording: data-dp-missing and data-dp-wrong on a control.
 * A reset takes the messages, the marks and the state back. A button with
 * formnovalidate, such as Save draft, sends without the checks. Where its method
 * is dialog, such as Cancel, it only closes the dialog, unless it keeps the answers.
 * After sending, the form empties. A submit button with data-dp-keep-answers,
 * such as Save draft, leaves the answers in the form, on the screen only. The
 * next change to one takes the sent words and the state away. It only counts
 * with send, and says nothing about the checks: that is formnovalidate's job.
 * Calling it again on the same form changes its options and adds nothing twice.
 * While it sends, the pressed button shows that it is busy. fetch() does not fail
 * on a 404 or 500, so send must check response.ok and throw, or the form says
 * "Sent" when the server refused.
 * What send() gives back or throws never shows by itself. To show the server's
 * own words, make sent or failed a function that returns them. They go in as
 * text, never as HTML. A function that gives undefined, null or an empty string
 * leaves our sentence. One that throws, or gives something other than text, does
 * too, and says so in the console.
 * @template [Answer=unknown] What send() gives back.
 * @param {HTMLFormElement} element - The form to check and send.
 * @param {FormOptions<Answer>} [options] - How it sends, and what it says afterwards.
 * @returns {void}
 * @throws {TypeError} When element is not a form.
 * @example
 * dp.enhanceForm(document.querySelector('form'), {
 *     send: async (data) => {
 *         const response = await fetch('/order', { method: 'POST', body: data });
 *         const answer = await response.json();
 *         if (!response.ok) throw new Error('Refused', { cause: answer });
 *         return answer;
 *     },
 *     sent: (answer) => `Order ${answer.number} received.`,
 *     failed: (error) => error.cause?.message // a lost connection has none, so our sentence shows
 * })
 */
export function enhanceForm(element, { send, sent, failed } = {}) {
    if (!(element instanceof Element) || element.localName !== 'form') {
        const kind = element === null ? 'null' : element instanceof Element ? `<${element.localName}>` : typeof element;
        throw new TypeError(`[depth-ui] enhanceForm() needs a <form>, and got ${kind}.`);
    }
    const already = forms.has(element);
    forms.set(element, { send, sent, failed });
    if (already) {
        return;
    }
    let status = element.querySelector('.dp-form-status');
    if (!status) {
        status = document.createElement('p');
        status.className = 'dp-form-status';
        element.append(status);
    }
    element.noValidate = true; // the messages here replace the browser's bubbles
    element.querySelectorAll('.dp-field').forEach(describeField);

    // After the first try, a message goes as soon as its answer is right
    let showsKeptWords = false; // the words are about answers still in the form, and a change makes them untrue
    let hasChanged = false; // an answer, since the last send began
    const followAnswer = (event) => {
        hasChanged = true;
        // "Draft saved." beside words that were never saved would mislead
        if (showsKeptWords && element.dataset.dpState === 'sent') {
            status.textContent = '';
            delete element.dataset.dpState;
        }
        const target = /** @type {Control} */ (event.target);
        const field = findField(target);
        if (field && findOwn(field, '.dp-field-error')[0]?.textContent) {
            check(target);
        }
        if (element.dataset.dpState !== 'invalid') {
            return;
        }
        // This asks the controls, not the error lines: a control outside .dp-field has no line
        const wrong = controlsOf(element).filter((control) => !control.validity.valid);
        if (!wrong.length) {
            // Every answer is right, so the form stops being invalid and the summary goes
            status.textContent = '';
            delete element.dataset.dpState;
        } else if (status.textContent) {
            status.textContent = summary(wrong).text; // kept true as answers get fixed, without speaking each time
        }
    };
    element.addEventListener('input', followAnswer);
    // A control outside the form, with form="id", is heard on its own: its input never reaches the form
    const followOutside = () => {
        for (const control of element.elements) {
            if (!element.contains(control)) {
                control.addEventListener('input', followAnswer); // added again, the browser still keeps one
            }
        }
    };

    const isSending = () => element.dataset.dpState === 'sending';
    /** Takes back what a failed try left */
    const startOver = () => {
        clearProblems(element);
        status.textContent = '';
        delete element.dataset.dpState;
    };

    element.addEventListener('reset', (event) => {
        // While it sends, the state stays: without it, a second press would send again
        if (isSending()) {
            return;
        }
        // a listener that comes after this one can still stop the reset
        setTimeout(() => event.defaultPrevented || isSending() || startOver());
    });

    element.addEventListener('submit', async (event) => {
        if (isSending()) {
            event.preventDefault();
            return;
        }
        status.textContent = '';
        // A button with formnovalidate, such as Save draft, asks for no checks
        const pressed = /** @type {HTMLButtonElement | null} */ (event.submitter);
        const skipsChecks = pressed?.formNoValidate;
        // The pressed button only, so a script's requestSubmit() empties the form as usual
        const keepsAnswers = Boolean(pressed?.hasAttribute('data-dp-keep-answers'));
        if (skipsChecks) {
            startOver();
            // form.method could be a field with that name
            const method = pressed.formMethod || element.getAttribute('method');
            if (method?.toLowerCase() === 'dialog' && !keepsAnswers) {
                return; // a Cancel: the browser closes the dialog, and nothing is sent
            }
        }
        const wrong = skipsChecks ? [] : controlsOf(element).filter(check);
        if (wrong.length) {
            event.preventDefault();
            element.dataset.dpState = 'invalid';
            followOutside();
            // With more than one problem, name them, so nobody stops after fixing the first
            const asked = summary(wrong);
            if (asked.count > 1) {
                status.textContent = asked.text;
                announce(status.textContent);
            }
            const first = reachFirst(wrong);
            // Focus that doesn't move is not read again, so a lone problem is spoken here
            if (asked.count === 1 && document.activeElement === first) {
                announce(problem(first));
            }
            first.focus();
            return;
        }
        const { send, sent, failed } = forms.get(element);
        if (!send) {
            return;
        }
        event.preventDefault();
        element.dataset.dpState = 'sending';
        // A script's requestSubmit() presses none, so the first one stands in. A form may have none at all.
        const button = pressed ?? [...element.elements].find((one) => /** @type {HTMLButtonElement} */ (one).type === 'submit');
        button?.setAttribute('data-dp-busy', '');
        button?.setAttribute('aria-disabled', 'true');
        announce('Sending');
        if (keepsAnswers) {
            followOutside(); // a change out there makes the words untrue too
        }
        hasChanged = false;
        let state = 'sent';
        let words = '';
        // It stays 'sending' until the site's own functions are done, so a reset() in one
        // clears no words, and a requestSubmit() in one doesn't send again
        try {
            const data = new FormData(element, pressed); // with the pressed button's name and value
            const answer = await send(data);
            if (!keepsAnswers) {
                element.reset();
            }
            words = pickWords('sent', sent, answer, data);
        } catch (error) {
            console.error('[depth-ui] Sending the form failed.', error);
            state = 'error';
            words = pickWords('failed', failed, error);
        }
        showsKeptWords = keepsAnswers && state === 'sent';
        if (showsKeptWords && hasChanged) {
            // Someone typed on while the draft was sent: the words are read out, but don't stay beside newer answers
            delete element.dataset.dpState;
        } else {
            element.dataset.dpState = state;
            status.textContent = words;
        }
        element.querySelectorAll('.dp-field').forEach(describeField); // send() may have shown an error of its own
        button?.removeAttribute('data-dp-busy');
        button?.removeAttribute('aria-disabled');
        announce(words);
    });
}

/**
 * Sets up a <form data-dp-form> with the usual options, unless it already is.
 * start() and refresh() use it.
 * @param {HTMLFormElement} element
 * @returns {void}
 */
export function startForm(element) {
    if (!forms.has(element)) {
        enhanceForm(element);
    }
}
