export type TextControl = HTMLInputElement | HTMLTextAreaElement;
/**
 * Sets up the fields in a part of the page: listens once for the whole page,
 * fills the counters in that part, shows the clear button of each search that
 * has text and ties each field's hints to its controls.
 * start() and refresh() use it.
 * @example startFields(document)
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export declare function startFields(part: Document | Element | DocumentFragment): void;
