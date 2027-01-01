/* Time for the effects that move frame by frame, so they look the same on
   every screen, whether it draws 30 or 240 frames a second. */

const LONGEST = 50; // milliseconds: after a pause, movement carries on instead of jumping

/**
 * How long the last frame took, to move something by time instead of by frames.
 * Never below 0, and never above 0.05, so a hidden tab causes no jump.
 * @param {number} stamp - The time of this frame, as requestAnimationFrame gives it.
 * @param {number} last - The time of the frame before.
 * @returns {number} Seconds.
 */
export const secondsBetween = (stamp, last) => Math.min(LONGEST, Math.max(0, stamp - last)) / 1000;

/**
 * How much of the way to a goal to move in one frame, when something follows
 * it and slows down as it gets close. It never passes the goal.
 * @param {number} seconds - How long the frame took.
 * @param {number} speed - How quickly it follows. Higher is quicker.
 * @returns {number} From 0, no movement, toward 1, all the way.
 */
export const shareOfWay = (seconds, speed) => 1 - Math.exp(-speed * seconds);
