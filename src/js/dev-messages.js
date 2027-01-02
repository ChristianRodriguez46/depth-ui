/* Tells a developer in the console about an option a function doesn't have. Internal. */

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
        // the nearest of them: none more than two letters away, and none with every letter of a short name changed
        const meant = known.filter((one) => countTo(one) <= 2 && countTo(one) < name.length).sort((one, other) => countTo(one) - countTo(other))[0];
        const help = meant ? `Did you mean ${meant}?` : `It has: ${known.join(', ')}.`;
        console.warn(`[depth-ui] ${functionName}() has no option "${name}". ${help}`);
    }
}
