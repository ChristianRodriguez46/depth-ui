/* Open modal dialogs, for the effects that loop. The page behind a modal is
   inert and dimmed, so a loop there only costs battery, and a still page reads
   as further away. A loop inside the dialog keeps going. */

/**
 * Whether element sits behind the open modal dialog on top.
 * @param {Element} element
 * @returns {boolean}
 */
export function behindModal(element) {
    const top = [...document.querySelectorAll('dialog:modal')].at(-1);
    return Boolean(top) && !top.contains(element);
}

/**
 * Calls listener whenever a dialog or popover opens or closes.
 * toggle and close don't bubble, so it listens in the capture phase.
 * @param {() => void} listener
 * @returns {() => void} A function that stops listening.
 */
export function watchModals(listener) {
    document.addEventListener('toggle', listener, true);
    document.addEventListener('close', listener, true);
    return () => {
        document.removeEventListener('toggle', listener, true);
        document.removeEventListener('close', listener, true);
    };
}
