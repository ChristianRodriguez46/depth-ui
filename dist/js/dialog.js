/* Dialogs and dismiss buttons. One click listener serves the whole page, so
   buttons added later work too.

     <button type="button" data-dp-dialog="hours">    opens <dialog id="hours">
     <button type="button" data-dp-dialog="hours">    inside that dialog, closes it
     <button type="button" data-dp-dismiss="notice" hidden>    hides #notice

   A data-dp-dismiss with no value hides the .dp-alert around the button. */
import { hide } from './motion.js';

let started = false;

function toggleDialog(button, event) {
    const id = button.getAttribute('data-dp-dialog');
    const dialog = /** @type {HTMLDialogElement | null} */ (button.ownerDocument.getElementById(id));
    if (dialog?.localName !== 'dialog') {
        console.warn(`Depth UI: data-dp-dialog="${id}" names no <dialog> on the page.`);
        return;
    }
    event.preventDefault(); // or a form is submitted, or command="show-modal" runs a second time
    if (dialog.contains(button)) {
        hide(dialog);
    } else if (!dialog.open) {
        button.focus(); // Safari doesn't focus a clicked button, and closing returns focus to what had it
        dialog.showModal();
    }
}

function dismiss(button, event) {
    const id = button.getAttribute('data-dp-dismiss');
    const target = id ? button.ownerDocument.getElementById(id) : button.closest('.dp-alert');
    if (!target) {
        console.warn(`Depth UI: data-dp-dismiss="${id}" has nothing to hide.`);
        return;
    }
    event.preventDefault();
    if (target.hidden || target.hasAttribute('data-dp-leaving')) {
        return;
    }
    if (target.dispatchEvent(new CustomEvent('dp:dismiss', { bubbles: true, cancelable: true }))) {
        hide(target, { said: 'Message dismissed' });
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

/**
 * Starts listening for data-dp-dialog and data-dp-dismiss buttons, once.
 * @example startDialogs();
 * @returns {void}
 */
export function startDialogs() {
    if (!started) {
        started = true;
        document.addEventListener('click', handleClick);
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
