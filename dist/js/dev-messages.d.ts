/** @param {unknown} value @returns {string} What a value is, such as "a number". */
export declare function kindOf(value: unknown): string;
/**
 * Warns about each option a function doesn't have, so a typo isn't silent.
 * @param {string} functionName - Such as 'enhanceForm'.
 * @param {object} options - What the site passed.
 * @param {string[]} known - The options the function has.
 * @returns {void}
 * @example warnUnknownOptions('enhanceForm', { fieldErors }, ['send', 'fieldErrors'])
 */
export declare function warnUnknownOptions(functionName: string, options: object, known: string[]): void;
