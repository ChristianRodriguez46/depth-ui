/**
 * Makes the glass parts bend what is behind them near the rim, like a lens.
 * Chromium browsers only; others keep the frosted glass.
 * @returns {() => void} A function that takes the effect off again.
 */
export declare function glass(): () => void;
