/**
 * Starts listening for data-dp-dialog and data-dp-dismiss buttons and for Escape on a dialog, once.
 * @example startDialogs();
 * @returns {void}
 */
export declare function startDialogs(): void;
/**
 * Shows a dismiss button. It ships hidden, since it can't work without the script.
 * @example revealDismiss(document.querySelector('[data-dp-dismiss]'));
 * @param {Element} button - An element with data-dp-dismiss.
 * @returns {void}
 */
export declare function revealDismiss(button: Element): void;
