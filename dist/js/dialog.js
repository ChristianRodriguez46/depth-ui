/* Dialogs and dismiss buttons. The listeners serve the whole page, so dialogs
   and buttons added later work too.

     <button type="button" data-dp-dialog="hours">    opens <dialog id="hours">
     <button type="button" data-dp-dialog="hours">    inside that dialog, closes it,
                                                     and its value is the returnValue
     <button type="button" data-dp-dismiss="notice" hidden>    hides #notice

   A data-dp-dismiss with no value hides the .dp-alert or .dp-chip around the
   button. Once hidden, the element sends dp:close.
   Escape on a .dp-dialog closes it with the same leaving motion as a button. */
import { findById } from './find-by-id.js';
import { hide, hideBecause } from './motion.js';
import { sayWord } from './words.js';

let started = false;

function toggleDialog(button, event) {
    const id = button.getAttribute('data-dp-dialog');
    const dialog = /** @type {HTMLDialogElement | null} */ (findById(id, button.ownerDocument));
    if (dialog?.localName !== 'dialog') {
        console.warn(`[depth-ui] data-dp-dialog="${id}" names no <dialog> on the page.`);
        return;
    }
    event.preventDefault(); // or a form is submitted, or command="show-modal" runs a second time
    if (dialog.contains(button)) {
        // as a form with method="dialog" does, which preventDefault() just stopped
        if (button.hasAttribute('value')) {
            dialog.returnValue = button.getAttribute('value');
        }
        hide(dialog);
    } else if (!dialog.open) {
        button.focus(); // Safari doesn't focus a clicked button, and closing returns focus to what had it
        dialog.returnValue = ''; // the answer from last time
        dialog.showModal();
    }
}

/* A chip's name: its words, without the button's and without what screen readers skip */
function readName(node) {
    if (node.nodeType !== 1) {
        return node.textContent;
    }
    return node.matches('button, [aria-hidden="true"]') ? '' : [...node.childNodes].map(readName).join('');
}

function dismiss(button, event) {
    const id = button.getAttribute('data-dp-dismiss');
    const target = id ? button.ownerDocument.getElementById(id) : button.closest('.dp-alert, .dp-chip');
    if (!target) {
        console.warn(`[depth-ui] data-dp-dismiss="${id}" has nothing to hide.`);
        return;
    }
    event.preventDefault();
    // Safari doesn't focus a clicked button, and a chip's removal is announced as focus moves on
    if (event.detail && target.matches('.dp-chip')) {
        button.focus({ preventScroll: true });
    }
    if (target.hidden || target.hasAttribute('data-dp-leaving')) {
        return;
    }
    if (target.dispatchEvent(new CustomEvent('dp:dismiss', { bubbles: true, cancelable: true }))) {
        // a chip is one of several, so its own words say which went
        const said = target.matches('.dp-chip') ? sayWord('removed', readName(target).replace(/\s+/g, ' ').trim()) : sayWord('dismissed');
        hideBecause(target, 'close', { said });
    }
}

function handleClick(event) {
    if (event.defaultPrevented) {
        return; // the page's own script has already answered this click
    }
    const button = event.target?.closest?.('[data-dp-dialog], [data-dp-dismiss]');
    if (button?.hasAttribute('data-dp-dialog')) {
        toggleDialog(button, event);
    } else if (button) {
        dismiss(button, event);
    }
}

/* Escape, or closedby's click outside. The browser only lets some of these be
   prevented; the others close at once. Either way there is no answer: WebKit
   would keep the last one. A dialog already leaving has its answer, and keeps
   it whatever is pressed next. */
function leaveInstead(event) {
    if (event.defaultPrevented) {
        return;
    }
    const dialog = /** @type {HTMLDialogElement} */ (event.target);
    if (!dialog.hasAttribute('data-dp-leaving')) {
        dialog.returnValue = '';
    }
    if (event.cancelable) {
        event.preventDefault();
        hide(dialog);
    }
}

/* cancel doesn't bubble, so the page hears it in the capture phase. The answer
   waits on the dialog itself, after the page's own listeners there, so one
   that keeps the dialog open is obeyed. A file input's cancel is not a dialog's. */
function handleCancel(event) {
    if (event.target?.matches?.('.dp-dialog')) {
        event.target.addEventListener('cancel', leaveInstead, { once: true });
    }
}

/**
 * Starts listening for data-dp-dialog and data-dp-dismiss buttons and for Escape on a dialog, once.
 * @example startDialogs();
 * @returns {void}
 */
export function startDialogs() {
    if (!started) {
        started = true;
        document.addEventListener('click', handleClick);
        document.addEventListener('cancel', handleCancel, true);
    }
}

/**
 * Shows a dismiss button. It ships hidden, since it can't work without the script.
 * @example revealDismiss(document.querySelector('[data-dp-dismiss]'));
 * @param {Element} button - An element with data-dp-dismiss.
 * @returns {void}
 */
export function revealDismiss(button) {
    button.removeAttribute('hidden');
}
