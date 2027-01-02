/* Naming a wrong value, for the library's errors and warnings. Internal. */

/**
 * What a wrong value is, as a message names it.
 * @param {unknown} value
 * @param {object} [wording] - How this message words it. All optional.
 * @param {boolean} [wording.withArticle] - As it reads in a sentence: "a number", "an object", "a promise".
 * @param {string} [wording.listAs] - The word for an array. "a list" if left out, or "an array" with an article.
 * @returns {string} Such as "null", "a list" or "string".
 * @example describeValue([]); // 'a list'
 * @example describeValue(7, { withArticle: true }); // 'a number'
 */
export function describeValue(value, { withArticle = false, listAs = withArticle ? 'an array' : 'a list' } = {}) {
    if (value === null) {
        return 'null';
    }
    if (Array.isArray(value)) {
        return listAs;
    }
    if (!withArticle) {
        return typeof value;
    }
    if (value instanceof Promise) {
        return 'a promise';
    }
    return typeof value === 'object' ? 'an object' : `a ${typeof value}`;
}
