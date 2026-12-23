export type TextControl = HTMLInputElement | HTMLTextAreaElement;
/**
 * Sets up the field extras in a part of the page: listens once for the whole
 * page, and fills the counters in that part. start() and refresh() use it.
 * @example startFields(document)
 * @param {Document | Element | DocumentFragment} part
 * @returns {void}
 */
export declare function startFields(part: Document | Element | DocumentFragment): void;
