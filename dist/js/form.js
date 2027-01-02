/* Forms: checks the answers, shows each problem next to its field, and keeps
   everything the visitor typed when sending fails.

     dp.enhanceForm(element, { send: async (data) => { ... }, sent: 'Thanks. We will write back.' });

   "sent" and "failed" are text, or a function that picks it from the server's answer.
   "fieldErrors" picks a server's message for each field from it.
   A submit button with data-dp-keep-answers, such as Save draft, leaves the form filled in.

   Without "send" the form goes to its own action the normal way, after the
   same checks. <form data-dp-form> gets that from start() and refresh()
   without any script of yours. Own wording: data-dp-missing and data-dp-wrong
   on a control. */
import { warnUnknownOptions } from './dev-messages.js';
import { describeField, findControls, findField, findOwn, giveId, setDescribed } from './field-parts.js';
import {
    failsOwnCheck,
    findChosen,
    findRefusal,
    forgetServerMessage,
    isChoice,
    isWrong,
    controlsByName,
    noteRefusal,
    readFieldErrors,
    readServerMessage,
    forgetRefusal
} from './server-messages.js';
import { afterPress, watchMouse } from './after-press.js';
import { announce } from './status.js';
import { describeValue } from './describe-value.js';

/** @typedef {import('./field-parts.js').Control} Control */

/** @type {WeakMap<HTMLFormElement, FormOptions>} */
const forms = new WeakMap(); // form -> its newest options; the listeners go on once

/** What a form says when the site has no words of its own. */
const OWN_WORDS = {
    sent: 'Sent. Thank you.',
    failed: 'That did not go through. Your answers are still here, so please try again.'
};

/**
 * The words a form shows after sending, or after failing to.
 * @param {'sent' | 'failed'} name - The option they come from.
 * @param {unknown} option - What the site set: text, a function that gives it, or nothing.
 * @param {string} ownWords - Ours, for a site that has none.
 * @param {...unknown} given - What the function gets.
 * @returns {string} The site's words, or ownWords where it has none to give.
 */
function pickWords(name, option, ownWords, ...given) {
    if (option === undefined) {
        return ownWords;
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
            const forFields = name === 'failed' && typeof words === 'object' ? ' For messages at the fields, use fieldErrors.' : '';
            const given = describeValue(words, { withArticle: true });
            console.warn(`[depth-ui] The "${name}" function of enhanceForm() gave ${given}, not text, so the form uses its own words.${forFields}`);
        }
    } catch (error) {
        console.error(`[depth-ui] The "${name}" function of enhanceForm() failed, so the form uses its own words.`, error);
    }
    return ownWords;
}

/**
 * The controls of a form that the browser checks, without its submit buttons.
 * @param {HTMLFormElement} form
 * @returns {Control[]}
 */
const controlsOf = (form) =>
    /** @type {Control[]} */ ([...form.elements]).filter((control) => control.willValidate && !['submit', 'image'].includes(control.type));

/** @param {Control} control @returns {string} The message, ours before the server's, or '' when the answer is fine. */
function problem(control) {
    if (!failsOwnCheck(control)) {
        return readServerMessage(control);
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

/**
 * Opens a fold without its motion, and closes another of the same name the same
 * way. Until the motion ends, what is inside counts as hidden and takes no
 * focus, and a visitor sent to a problem shouldn't wait. No browser lists the
 * motion, to end it, so the folds are not drawn while they change: then there is
 * nothing to move from.
 * @param {HTMLDetailsElement} fold
 * @returns {void}
 */
function openAtOnce(fold) {
    const name = fold.getAttribute('name');
    const closing = name ? [...fold.ownerDocument.querySelectorAll(`details[name="${CSS.escape(name)}"][open]`)] : [];
    const folds = /** @type {HTMLElement[]} */ ([fold, ...closing]);
    const displays = folds.map((one) => one.style.display);
    folds.forEach((one) => (one.style.display = 'none'));
    getComputedStyle(fold).getPropertyValue('display'); // the browser has to take it in before the fold opens
    fold.open = true;
    folds.forEach((one, at) => (one.style.display = displays[at]));
}

/**
 * Opens what keeps a control out of sight: the tabs, asked as find in page asks
 * them, and every closed fold around it, at once.
 * @param {Control} control
 * @returns {void}
 */
function openAround(control) {
    if (control.closest('.dp-tabs-panel[hidden]')) {
        control.dispatchEvent(new Event('beforematch', { bubbles: true }));
    }
    let hasOpened = false;
    for (let fold = control.closest('details'); fold; fold = fold.parentElement?.closest('details')) {
        if (!fold.open) {
            openAtOnce(fold);
            hasOpened = true;
        }
    }
    if (hasOpened) {
        control.getBoundingClientRect(); // WebKit's focus() scrolls by the layout from before, unless it is made anew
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
    const reached = wrong.find(isReached);
    if (!reached) {
        openAround(wrong[0]); // none can be shown, so the page ends on the tab of the first one
    }
    return reached ?? wrong[0];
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
        // A server's word marks it too, though it has no line to say it
        if (readServerMessage(control)) {
            control.setAttribute('aria-invalid', 'true');
        }
        return message;
    }
    const controls = /** @type {Control[]} */ (findControls(field));
    const line = findErrorLine(field);
    // One message at a time, and our own comes first
    const wrong = controls.find(failsOwnCheck) ?? controls.find(isWrong);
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

/** @param {HTMLFormElement} form Takes the server's messages off, and leaves any line the site wrote over one. */
function clearServerMessages(form) {
    for (const { control, text } of forgetRefusal(form)) {
        const field = findField(control);
        if (field && findOwn(field, '.dp-field-error')[0]?.textContent === text) {
            check(control);
        }
    }
}

/**
 * @param {Element} form
 * @param {Element | null} pressedAt - What had focus when the form was sent.
 * @param {Element | undefined} button - The button that shows as busy.
 * @returns {boolean} Is focus still where the visitor left it, in a form still open to them?
 */
function isStillWaiting(form, pressedAt, button) {
    const focused = document.activeElement;
    // A site that disables its button, or a framework that draws anew, drops focus on the page
    const isThere = focused === pressedAt || focused === button || focused === document.body;
    // A dialog on its way out is still open, but inert already
    return isThere && !form.closest('dialog:not([open]), [inert]');
}

/**
 * The line of the whole form. A framework may draw the inside of a form anew, so
 * it is looked for at each use, not remembered.
 * @param {HTMLFormElement} form
 * @returns {Element} The line, made at the end of the form when there is none.
 */
function findStatus(form) {
    let status = form.querySelector('.dp-form-status');
    if (!status) {
        status = document.createElement('p');
        status.className = 'dp-form-status';
        form.append(status);
    }
    return status;
}

/**
 * Ends the busy look, also on a button drawn anew from the busy one.
 * @param {HTMLFormElement} form
 * @param {Element | undefined} pressed - The button that was marked.
 */
function clearBusy(form, pressed) {
    const drawn = [...form.elements].filter((one) => /** @type {HTMLButtonElement} */ (one).type === 'submit' && one.hasAttribute('data-dp-busy'));
    for (const button of [pressed, ...drawn]) {
        button?.removeAttribute('data-dp-busy');
        button?.removeAttribute('aria-disabled');
    }
}

/**
 * @param {Control[]} named - What the server named.
 * @returns {Control[]} Those still wrong, and still there to answer.
 */
const listWrong = (named) => named.filter((control) => isWrong(control) && control.isConnected && !control.matches(':disabled'));

/**
 * @param {string[]} texts - A server's words may end without a full stop.
 * @returns {string} One after the other, each that is followed closed with a mark.
 */
function joinSentences(texts) {
    const said = texts.filter(Boolean);
    // a mark of any script, also one inside a closing quote or bracket
    const isClosed = (text) => /[\p{Sentence_Terminal}…:;]["'”’)\]]*$/u.test(text);
    return said.map((text, at) => (at === said.length - 1 || isClosed(text) ? text : `${text}.`)).join(' ');
}

/**
 * The line of the whole form after a server's answer: its general words, the
 * texts that have no field line to stand at, and the summary.
 * @param {import('./server-messages.js').Refusal} refusal
 * @returns {string}
 */
function composeLine({ general, strays, named, hasSummary }) {
    const wrong = listWrong(named);
    const lineless = wrong.filter((control) => !findField(control)).map(readServerMessage);
    const { count, text } = summary(wrong);
    // once each: failed may give a text that also came under a name of its own
    return joinSentences([...new Set([general, ...strays, ...lineless]), hasSummary && count ? text : '']);
}

/** @param {Element} status @param {import('./server-messages.js').Refusal} refusal Writes the form's line, and notes what it was given. */
function writeLine(status, refusal) {
    // nothing marked and nothing to say would leave a failed send without a word
    refusal.written = composeLine(refusal) || (refusal.named.length ? '' : OWN_WORDS.failed);
    status.textContent = refusal.written;
}

/**
 * What to read out after a server's answer: the form's line, and the message of
 * a lone field that is not read by getting focus.
 * @param {string} line
 * @param {Control[]} wrong
 * @param {boolean} isFocusMoving
 * @returns {string}
 */
function pickSpoken(line, wrong, isFocusMoving) {
    const unreadField = !isFocusMoving && summary(wrong).count === 1 && findField(wrong[0]);
    return joinSentences([line, unreadField ? problem(wrong[0]) : '']);
}

/**
 * Writes the server's messages at their fields and the form's line, and takes
 * a visitor who still waits to the first wrong field.
 * @param {Element} status - The form's line.
 * @param {import('./server-messages.js').Refusal} refusal
 * @param {boolean} isWaiting - Is the visitor still where they pressed?
 * @returns {string} What to read out.
 */
function showRefusal(status, refusal, isWaiting) {
    refusal.named.forEach(check);
    const wrong = listWrong(refusal.named);
    const first = isWaiting && wrong.length ? findChosen(reachFirst(wrong), wrong) : undefined;
    const isFocusMoving = Boolean(first) && first !== document.activeElement && (first.checkVisibility?.() ?? true);
    // A visitor who isn't taken to the field has to be told which it is, also when there is only one
    refusal.hasSummary = !isFocusMoving || summary(wrong).count > 1;
    writeLine(status, refusal);
    first?.focus();
    return pickSpoken(refusal.written, wrong, isFocusMoving);
}

/**
 * @template [Answer=unknown] What send() gives back, such as an order.
 * @template {{ [Name in keyof Errors]: string | readonly string[] | null | undefined }} [Errors=any] The messages by name, as a type or an interface.
 * @typedef {object} FormOptions
 * @property {(data: FormData) => Promise<Answer>} [send] - Sends the answers, with the pressed button's name and value. Throw or reject when sending fails. Without it, the form goes to its own action after the checks.
 * @property {string | ((answer: Answer, data: FormData) => string | null | undefined)} [sent] - The message after sending, as text or as a function of what send() gave back and the FormData it got. 'Sent. Thank you.' if left out, or if the function gives no text.
 * @property {string | ((error: any) => string | null | undefined)} [failed] - The message when sending fails, as text or as a function of what send() threw. Our own sentence if left out, or if the function gives no text. The answers always stay.
 * @property {(error: any) => Errors | null | undefined} [fieldErrors] - A server's message for each field, as a function of what send() threw: the field's name, and its message or a list whose first text shows.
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
 * With fieldErrors, each message stands at its field like our own, and the first
 * wrong field gets focus, unless the visitor has moved on meanwhile. The line of
 * the form shows the words of failed, then a summary when two or more fields are
 * wrong, or when the field isn't given focus. A message goes when its answer changes. A name that is no field of the
 * form shows in that line when another name is one, and stays off the page when
 * none is. The console names it both times. The state is "error".
 * @template [Answer=unknown] What send() gives back.
 * @template {{ [Name in keyof Errors]: string | readonly string[] | null | undefined }} [Errors=any] What fieldErrors gives.
 * @param {HTMLFormElement} element - The form to check and send.
 * @param {FormOptions<Answer, Errors>} [options] - How it sends, and what it says afterwards.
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
 *     failed: (error) => error.cause?.message, // a lost connection has none, so our sentence shows
 *     fieldErrors: (error) => error.cause?.errors // { quantity: 'Order 1 to 6 at a time.' }
 * })
 */
export function enhanceForm(element, options = {}) {
    const { send, sent, failed } = options;
    let { fieldErrors } = options;
    if (!(element instanceof Element) || element.localName !== 'form') {
        const kind = element instanceof Element ? `<${element.localName}>` : describeValue(element, { listAs: 'object' });
        throw new TypeError(`[depth-ui] enhanceForm() needs a <form>, and got ${kind}.`);
    }
    warnUnknownOptions('enhanceForm', options, ['send', 'sent', 'failed', 'fieldErrors']);
    // Said now: a server may not refuse anything until the site is live
    if (fieldErrors !== undefined && fieldErrors !== null && typeof fieldErrors !== 'function') {
        const given = describeValue(fieldErrors, { withArticle: true });
        console.warn(`[depth-ui] "fieldErrors" of enhanceForm() has to be a function of what send() threw, and got ${given}.`);
        fieldErrors = undefined;
    }
    const already = forms.has(element);
    forms.set(element, { send, sent, failed, fieldErrors });
    if (already) {
        return;
    }
    findStatus(element);
    element.noValidate = true; // the messages here replace the browser's bubbles
    element.querySelectorAll('.dp-field').forEach(describeField);

    // After the first try, a message goes as soon as its answer is right
    let showsKeptWords = false; // the words are about answers still in the form, and a change makes them untrue
    const changedNames = new Set(); // of the answers given since the last send began
    // A control outside a form keeps its listeners when another form takes its place
    const isOfAnotherForm = (control) => Boolean(control.form) && control.form !== element;
    const followAnswer = (event) => {
        const target = /** @type {Control} */ (event.target);
        if (isOfAnotherForm(target)) {
            return;
        }
        changedNames.add(target.name);
        const status = findStatus(element);
        // "Draft saved." beside words that were never saved would mislead
        if (showsKeptWords && element.dataset.dpState === 'sent') {
            status.textContent = '';
            delete element.dataset.dpState;
        }
        const field = findField(target);
        if (field && findOwn(field, '.dp-field-error')[0]?.textContent) {
            check(target);
        }
        // The summary follows the fields the server named, unless the line has other words by now
        const refusal = findRefusal(element);
        if (refusal?.named.length && status.textContent === refusal.written) {
            writeLine(status, refusal);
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
    // A server's message stays while its answer is typed anew, and goes once it has changed
    const followChange = (event) => {
        const target = /** @type {Control} */ (event.target);
        if (isOfAnotherForm(target)) {
            return;
        }
        changedNames.add(target.name);
        if (readServerMessage(target)) {
            afterPress(target, () => {
                // the press may have sent the form again, and then the old message is gone already
                const had = forgetServerMessage(target);
                if (had.length) {
                    had.forEach(check);
                    followAnswer({ target });
                }
            });
        }
    };
    // A mask that writes the value itself keeps change from firing in WebKit, so leaving the field counts too
    const followLeaving = (event) => {
        if (changedNames.has(/** @type {Control} */ (event.target).name)) {
            followChange(event);
        }
    };
    watchMouse(element.ownerDocument);
    const listenTo = (control) => {
        control.addEventListener('input', followAnswer); // added again, the browser still keeps one
        control.addEventListener('change', followChange);
        control.addEventListener('focusout', followLeaving);
    };
    listenTo(element);
    // A control outside the form, with form="id", is heard on its own: its events never reach the form
    const followOutside = () => [...element.elements].filter((control) => !element.contains(control)).forEach(listenTo);

    const isSending = () => element.dataset.dpState === 'sending';
    /** Takes back what a failed try left */
    const startOver = () => {
        clearServerMessages(element);
        clearProblems(element);
        findStatus(element).textContent = '';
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
        clearServerMessages(element);
        findStatus(element).textContent = '';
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
                findStatus(element).textContent = asked.text;
                announce(asked.text);
            }
            const first = reachFirst(wrong);
            // Focus that doesn't move is not read again, so a lone problem is spoken here
            if (asked.count === 1 && document.activeElement === first) {
                announce(problem(first));
            }
            first.focus();
            return;
        }
        const { send, sent, failed, fieldErrors } = forms.get(element);
        if (!send) {
            return;
        }
        event.preventDefault();
        const pressedAt = /** @type {Element | null} */ (document.activeElement);
        element.dataset.dpState = 'sending';
        // A script's requestSubmit() presses none, so the first one stands in. A form may have none at all.
        const button = pressed ?? [...element.elements].find((one) => /** @type {HTMLButtonElement} */ (one).type === 'submit');
        button?.setAttribute('data-dp-busy', '');
        button?.setAttribute('aria-disabled', 'true');
        announce('Sending');
        followOutside(); // a change out there counts too
        changedNames.clear();
        const namesAtPress = new Set(controlsByName(element).keys()); // before send() may disable them
        let state = 'sent';
        let words = '';
        let refusal;
        // It stays 'sending' until the site's own functions are done, so a reset() in one
        // clears no words, and a requestSubmit() in one doesn't send again
        try {
            const data = new FormData(element, pressed); // with the pressed button's name and value
            const answer = await send(data);
            if (!keepsAnswers) {
                element.reset();
            }
            words = pickWords('sent', sent, OWN_WORDS.sent, answer, data);
        } catch (error) {
            console.error('[depth-ui] Sending the form failed.', error);
            state = 'error';
            // With fieldErrors, our sentence waits until the fields are known to have nothing either
            const general = pickWords('failed', failed, fieldErrors ? '' : OWN_WORDS.failed, error);
            refusal = fieldErrors && noteRefusal(element, readFieldErrors(fieldErrors, error), { namesAtPress, changedNames, general });
            words = fieldErrors ? general || OWN_WORDS.failed : general;
        }
        showsKeptWords = keepsAnswers && state === 'sent';
        if (showsKeptWords && changedNames.size) {
            // Someone typed on while the draft was sent: the words are read out, but don't stay beside newer answers
            delete element.dataset.dpState;
        } else {
            element.dataset.dpState = state;
            findStatus(element).textContent = refusal ? '' : words;
        }
        element.querySelectorAll('.dp-field').forEach(describeField); // send() may have shown an error of its own
        clearBusy(element, button);
        // Taken off the page while it sent: nobody is left to tell, or to move
        if (!element.isConnected) {
            return;
        }
        if (refusal) {
            followOutside(); // a framework may have drawn new ones
            // Somebody who has answered anything since the press is busy, also in the field they pressed Enter in
            const isWaiting = !changedNames.size && isStillWaiting(element, pressedAt, button);
            words = showRefusal(findStatus(element), refusal, isWaiting);
        }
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
