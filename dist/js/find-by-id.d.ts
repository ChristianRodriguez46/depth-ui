/**
 * The element with an id. An empty id finds nothing, and isn't looked up, as
 * Firefox warns about that in the site's console.
 * @param {string | null} id
 * @param {Document} [page]
 * @returns {HTMLElement | null}
 */
export declare const findById: (id: string | null, page?: Document) => HTMLElement | null;
/**
 * The element an address points at: by its name as written, then decoded, as a browser looks.
 * @template {Element} T
 * @param {string} hash - Such as "#menu" or "#caf%C3%A9". "#" and '' point at nothing.
 * @param {(id: string) => T | null | undefined} [find] - How to look for an id. In the whole page if left out.
 * @returns {T | null}
 */
export declare function findTarget<T extends Element>(hash: string, find?: (id: string) => T | null | undefined): T | null;
