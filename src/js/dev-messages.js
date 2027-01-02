/* What the console tells a developer about a value or an option that can't be
   used. Internal. */

/** @param {unknown} value @returns {string} What a value is, such as "a number". */
export function kindOf(value) {
    if (Array.isArray(value)) {
        return 'an array';
    }
    if (value instanceof Promise) {
        return 'a promise';
    }
    return typeof value === 'object' ? 'an object' : `a ${typeof value}`;
}

/** @param {string} one @param {string} other @returns {number} How many letters to add, take out or change to get from one to the other. */
function countEdits(one, other) {
    let row = Array.from({ length: other.length + 1 }, (_, index) => index);
    for (const [at, letter] of [...one].entries()) {
        const next = [at + 1];
        for (const [index, otherLetter] of [...other].entries()) {
            next.push(Math.min(next[index] + 1, row[index + 1] + 1, row[index] + Number(letter !== otherLetter)));
        }
        row = next;
    }
    return row[other.length];
}

/**
 * Warns about each option a function doesn't have, so a typo isn't silent.
 * @param {string} functionName - Such as 'enhanceForm'.
 * @param {object} options - What the site passed.
 * @param {string[]} known - The options the function has.
 * @returns {void}
 * @example warnUnknownOptions('enhanceForm', { fieldErors }, ['send', 'fieldErrors'])
 */
export function warnUnknownOptions(functionName, options, known) {
    for (const name of Object.keys(options ?? {}).filter((one) => !known.includes(one))) {
        const countTo = (one) => countEdits(name.toLowerCase(), one.toLowerCase());
        // the nearest of them, and none that is more than two letters away
        const meant = known.filter((one) => countTo(one) <= 2).sort((one, other) => countTo(one) - countTo(other))[0];
        const help = meant ? `Did you mean ${meant}?` : `It has: ${known.join(', ')}.`;
        console.warn(`[depth-ui] ${functionName}() has no option "${name}". ${help}`);
    }
}
