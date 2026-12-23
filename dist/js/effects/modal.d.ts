/**
 * Whether element sits behind the open modal dialog on top.
 * @param {Element} element
 * @returns {boolean}
 */
export declare function behindModal(element: Element): boolean;
/**
 * Calls listener whenever a dialog or popover opens or closes.
 * toggle and close don't bubble, so it listens in the capture phase.
 * @param {() => void} listener
 * @returns {() => void} A function that stops listening.
 */
export declare function watchModals(listener: () => void): () => void;
