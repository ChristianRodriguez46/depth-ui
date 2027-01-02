export type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;
export declare const NON_ANSWER_TYPES: string[];
/** @param {Element} element @returns {HTMLElement | null} The field an element belongs to. */
export declare const findField: (element: Element) => HTMLElement | null;
/**
 * The controls of a field that hold an answer, leaving out those of a field nested in it.
 * @param {Element} field
 * @returns {Control[]}
 */
export declare const findControls: (field: Element) => Control[];
/**
 * What matches among a field's own words and parts, not those of a nested field, popover or dialog.
 * @param {Element} field
 * @param {string} selector
 * @returns {HTMLElement[]}
 */
export declare const findOwn: (field: Element, selector: string) => HTMLElement[];
/**
 * Adds an id to an element's description, or takes it out. Other ids stay.
 * @param {Element} element
 * @param {string} id
 * @param {boolean} isDescribing
 * @returns {void}
 */
export declare function setDescribed(element: Element, id: string, isDescribing: boolean): void;
/**
 * The part's id, made if it has none. A copied row brings the made ids of the
 * original along, so those are replaced, in the copy's descriptions too.
 * @param {Element} field
 * @param {Element} part
 * @param {'part' | 'error'} kind
 * @returns {string}
 */
export declare function giveId(field: Element, part: Element, kind: 'part' | 'error'): string;
/**
 * Ties a field's units, hints, count and written error to what they describe,
 * while they are shown. What the page already ties stays.
 * @param {Element} field
 * @returns {void}
 */
export declare function describeField(field: Element): void;
