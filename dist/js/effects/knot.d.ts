/**
 * Draws a slowly turning knot with WebGL in the theme's colors, over the
 * picture inside the holder. The picture stays when WebGL is missing.
 * @param {HTMLElement} holder - A .dp-object with data-dp-knot.
 * @returns {() => void} A function that takes the drawing off again.
 */
export declare function knot(holder: HTMLElement): () => void;
