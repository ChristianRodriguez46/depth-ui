export type TextControl = HTMLInputElement | HTMLTextAreaElement;
/**
 * The field an element belongs to.
 * @example findField(input)?.matches('fieldset')
 * @param {Element} element
 * @returns {HTMLElement | null}
 */
export declare function findField(element: Element): HTMLElement | null;
/**
 * What matches inside a field and belongs to it, not to a field nested in it.
 * @example findOwn(field, '.dp-field-error')[0]
 * @param {Element} field
 * @param {string} selector
 * @returns {HTMLElement[]}
 */
export declare function findOwn(field: Element, selector: string): HTMLElement[];
/**
 * The controls of a field that hold an answer.
 * @example findControls(field).length
 * @param {Element} field
 * @returns {HTMLInputElement[]}
 */
export declare function findControls(field: Element): HTMLInputElement[];
/**
 * Adds an id to an element's description, or takes it out. Other ids stay.
 * @example setDescribed(input, 'email-hint', true)
 * @param {Element} element
 * @param {string} id
 * @param {boolean} isDescribing
 * @returns {void}
 */
export declare function setDescribed(element: Element, id: string, isDescribing: boolean): void;
/**
 * Ties a field's units, hints, count and written error to what they describe:
 * the group of a fieldset, or each control. What the page already ties stays.
 * @example describeField(document.querySelector('.dp-field'))
 * @param {Element} field
 * @returns {void}
 */
export declare function describeField(field: Element): void;
/**
 * Sets up the fields in a part of the page: listens once for the whole page,
 * fills the counters in that part and ties each field's hints to its controls.
 * start() and refresh() use it.
 * @example startFields(document)
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export declare function startFields(part: Document | Element | DocumentFragment): void;
