/**
 * How long the last frame took, to move something by time instead of by frames.
 * Never above 0.05, so a hidden tab causes no jump.
 * @param {number} stamp - The time of this frame, as requestAnimationFrame gives it.
 * @param {number} last - The time of the frame before, or 0 for the first one, which counts as 1/60.
 * @returns {number} Seconds.
 */
export declare const secondsBetween: (stamp: number, last: number) => number;
/**
 * How much of the way to a goal to move in one frame, when something follows
 * it and slows down as it gets close. It never passes the goal.
 * @param {number} seconds - How long the frame took.
 * @param {number} speed - How quickly it follows. Higher is quicker.
 * @returns {number} From 0, no movement, toward 1, all the way.
 */
export declare const shareOfWay: (seconds: number, speed: number) => number;
