/* Finds the element that a link or an attribute names. Internal. */

/**
 * The element with an id. An empty id finds nothing, and isn't looked up, as
 * Firefox warns about that in the site's console.
 * @param {string | null} id
 * @param {Document} [page]
 * @returns {HTMLElement | null}
 */
export const findById = (id, page = document) => (id ? page.getElementById(id) : null);

/** A name from an address with its letters back: caf%C3%A9 is café. A % that stands for itself stays. @param {string} name */
const decode = (name) =>
    name.replace(/(?:%[\da-f]{2})+/gi, (part) => {
        try {
            return decodeURIComponent(part);
        } catch {
            return part;
        }
    });

/**
 * The element an address points at: by its name as written, then decoded, as a browser looks.
 * @template {Element} T
 * @param {string} hash - Such as "#menu" or "#caf%C3%A9". "#" and '' point at nothing.
 * @param {(id: string) => T | null | undefined} [find] - How to look for an id. In the whole page if left out.
 * @returns {T | null}
 */
export function findTarget(hash, find = /** @type {(id: string) => any} */ (findById)) {
    const name = hash.slice(1);
    return (name && (find(name) ?? find(decode(name)))) || null;
}
