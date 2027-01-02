/** What a visitor can move to or press */
export declare const TAB_STOPS = "a[href], button, input, select, textarea, summary, [tabindex]";
/**
 * How focus is to move on from held. A control that showed no focus ring was
 * clicked, and the page must not scroll under the pointer. Read this while held
 * still has focus.
 * @param {HTMLElement | null} held - The control with focus, if it is inside what is hidden.
 * @returns {FocusOptions}
 */
export declare function chooseFocusOptions(held: HTMLElement | null): FocusOptions;
/**
 * A control and what holds it, the nearest first, up to <body>. Read it while
 * the control is on the page, to give focus back there later.
 * @param {any} node - The control.
 * @returns {HTMLElement[]}
 */
export declare function tracePlace(node: any): HTMLElement[];
/**
 * Gives focus back to a control, or as near to where it was as can be: one
 * that is hidden now passes it on as hide() does, and one that is gone leaves
 * it to what held it.
 * @param {HTMLElement[]} place - From tracePlace().
 * @param {FocusOptions} how - From chooseFocusOptions().
 * @returns {boolean} Whether focus moved.
 */
export declare function returnFocus(place: HTMLElement[], how: FocusOptions): boolean;
/**
 * Focus is about to go away with the element. It goes to a neighbor in the
 * set, else to what holds the set, else to a spot where the element was.
 * Where focus wasn't inside, nothing moves and the words are only read out.
 * @param {Element} element - What is being hidden.
 * @param {HTMLElement | null} held - The control inside it with focus.
 * @param {string} said - What a screen reader hears. Nothing if empty.
 * @param {FocusOptions} how - From chooseFocusOptions().
 * @returns {void}
 */
export declare function moveFocusOn(element: Element, held: HTMLElement | null, said: string, how: FocusOptions): void;
/**
 * A dialog or popover is closed, not hidden: a hidden modal would leave the
 * whole page unusable. The browser gives focus back where it can.
 * @param {any} element - The dialog or popover.
 * @param {HTMLElement | null} held - The control inside it that had focus.
 * @param {string} said - What a screen reader hears. Nothing if empty.
 * @param {FocusOptions} how - From chooseFocusOptions().
 * @returns {void}
 */
export declare function closeOverlay(element: any, held: HTMLElement | null, said: string, how: FocusOptions): void;
