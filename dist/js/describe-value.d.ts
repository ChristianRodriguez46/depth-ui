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
export declare function describeValue(value: unknown, { withArticle, listAs }?: {
    withArticle?: boolean;
    listAs?: string;
}): string;
/** @param {unknown} value @returns {boolean} An object of names and values, such as parsed JSON. */
export declare function isPlainObject(value: unknown): boolean;
