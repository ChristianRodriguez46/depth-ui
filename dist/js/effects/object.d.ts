/**
 * Shows the loading shape on a 3D object until its picture is there. Both versions use it.
 * Runs once for each object.
 * @param {HTMLElement} holder - A .dp-object.
 * @returns {void}
 */
export declare function watchPicture(holder: HTMLElement): void;
/**
 * Makes a 3D object sway and follow the pointer, from a sheet of rendered frames.
 * Skipped when the visitor saves data.
 * @param {HTMLElement} holder - A .dp-object with data-dp-sway.
 * @returns {() => void} A function that goes back to the still picture.
 */
export declare function sway(holder: HTMLElement): () => void;
