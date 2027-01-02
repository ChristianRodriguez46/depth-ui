/**
 * Waits until the transitions and animations running on an element end. It
 * settles at once when nothing runs: motion is off, the tab is hidden, or
 * nothing changed. Paused motion, loops (a spinner, the skeleton shimmer) and
 * scroll-driven animations are not waited for.
 * @example await dp.settled(sheet); // its closing motion is over
 * @example await dp.settled(card, { subtree: true }); // the card's parts too
 * @param {Element} element - The element whose motion to wait for.
 * @param {object} [options] - All optional.
 * @param {boolean} [options.subtree] - Also wait for the elements inside it and for its pseudo-elements, such as ::before. Off if left out.
 * @returns {Promise<void>} Settles when the motion is over. Never rejects, also when a motion is cancelled.
 * @throws {TypeError} When element is not an element.
 */
export declare function settled(element: Element, options?: {
    subtree?: boolean;
}): Promise<void>;
/**
 * Hides an element with its leaving motion, then sets hidden. A dialog is
 * closed with close() and a popover with hidePopover() instead, so it can be
 * opened again; a modal dialog inside the element is closed too. While it
 * leaves it carries data-dp-leaving, for your CSS to move it out, and it is
 * inert, so nothing in it can be clicked or focused. Remove data-dp-leaving to
 * call it off. If focus was inside it, focus moves on. From a list item, a
 * table row or anything in a dp-tiles, dp-grid or dp-chips it goes to the same control in
 * the next one, else the previous one, else to the heading over the list, else
 * to the list itself. From anything else it goes to a spot where the element
 * was, so the next Tab goes on from there. Focus elsewhere is left alone.
 * The element stays in the page: remove hidden to show it again. Once it is
 * hidden it sends dp:close, with detail.reason 'code'. A dialog, a popover and
 * a message of toast() don't, and nor does an element that was hidden already.
 * @example await dp.hide(notice);
 * @example await dp.hide(notice, { said: 'Message dismissed' });
 * @param {HTMLElement} element - What to hide.
 * @param {object} [options] - All optional.
 * @param {string} [options.said] - What a screen reader hears when focus was inside, or the visitor just pressed a button in it. In Safari, which gives a pressed button no focus, the press counts only after dp.start(). Nothing if left out. Always used as text, never as HTML.
 * @returns {Promise<void>} Settles once the element is hidden or closed, or the hiding is called off.
 * @throws {TypeError} When element is not an element.
 */
export declare function hide(element: HTMLElement, options?: {
    said?: string;
}): Promise<void>;
/**
 * hide(), for the library's own buttons: dp:close says who asked.
 * @param {HTMLElement} element - What to hide.
 * @param {'close' | 'code'} reason - 'close' for the visitor, 'code' for the page's script.
 * @param {{ said?: string }} [options] - As for hide().
 * @returns {Promise<void>} As for hide().
 */
export declare function hideBecause(element: HTMLElement, reason: 'close' | 'code', options?: {
    said?: string;
}): Promise<void>;
