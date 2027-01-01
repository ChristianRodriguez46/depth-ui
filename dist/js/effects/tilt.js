/* Tilt: cards in a .dp-cards grid turn a little toward the pointer, and lean
   while something in them has keyboard focus. For a mouse or trackpad only;
   the depth of each part of the card is in rendered.css. */
import { prefersReducedMotion } from '../settings.js';
import { secondsBetween, shareOfWay } from './frame.js';

const MOST = 6; // degrees, at the edge of the card
const EASE = 9; // how quickly the card follows: 14% of the way in a frame at 60 Hz

/* Follows the pointer over one card. Gives back a function that levels it at once. */
function add(card, signal) {
    let box = null;
    let goal = [0, 0];
    let now = [0, 0];
    let request = 0;
    let last = 0;

    function frame(stamp) {
        const share = shareOfWay(secondsBetween(stamp, last), EASE);
        last = stamp;
        now = now.map((value, i) => value + (goal[i] - value) * share);
        const settled = now.every((value, i) => Math.abs(goal[i] - value) < 0.02);
        if (settled) {
            now = goal;
        }
        card.style.setProperty('--dp-tilt-x', `${now[0].toFixed(2)}deg`);
        card.style.setProperty('--dp-tilt-y', `${now[1].toFixed(2)}deg`);
        request = settled ? 0 : requestAnimationFrame(frame);
    }

    function turn(x, y) {
        goal = prefersReducedMotion() ? [0, 0] : [x, y];
        if (!request) {
            last = performance.now();
            request = requestAnimationFrame(frame);
        }
    }

    function level() {
        cancelAnimationFrame(request);
        request = 0;
        goal = now = [0, 0];
        card.style.removeProperty('--dp-tilt-x');
        card.style.removeProperty('--dp-tilt-y');
    }

    const on = (name, run) => card.addEventListener(name, run, { signal });
    on('pointerenter', () => {
        // Measured once, because the tilt changes the measurements
        const { left, top, width, height } = card.getBoundingClientRect();
        box = { left: left + scrollX, top: top + scrollY, width, height };
    });
    on('pointermove', (event) => {
        if (box && event.pointerType !== 'touch') {
            turn(-((event.pageY - box.top) / box.height - 0.5) * 2 * MOST, ((event.pageX - box.left) / box.width - 0.5) * 2 * MOST);
        }
    });
    on('pointerleave', () => turn(0, 0));
    on('focusin', (event) => event.target.matches(':focus-visible') && turn(1.5, -3));
    on('focusout', () => turn(0, 0));
    card.classList.add('dp-tilt');
    return level;
}

/**
 * Tilts cards slightly toward the pointer, on devices with a mouse.
 * @returns {() => void} A function that takes the effect off again.
 */
export function tilt() {
    if (!matchMedia('(hover: hover) and (pointer: fine)').matches) {
        return () => {};
    }
    const stop = new AbortController();
    /** @type {WeakMap<Element, () => void>} */
    const levels = new WeakMap();
    const levelAll = () => document.querySelectorAll('.dp-tilt').forEach((card) => levels.get(card)?.());
    const scan = () =>
        document.querySelectorAll('.dp-cards .dp-card:not(.dp-tilt)').forEach((card) => {
            if (!card.closest('[data-dp-state="loading"]')) {
                levels.set(card, add(card, stop.signal));
            }
        });
    // Stop motion, chosen while a card leans, levels it
    document.addEventListener('dp:settings', () => prefersReducedMotion() && levelAll(), { signal: stop.signal });
    scan();
    // Cards that arrive later, after loading
    const watcher = new MutationObserver(scan);
    watcher.observe(document.body, { childList: true, subtree: true, attributeFilter: ['data-dp-state'] });
    return () => {
        stop.abort();
        watcher.disconnect();
        levelAll();
        document.querySelectorAll('.dp-tilt').forEach((card) => card.classList.remove('dp-tilt'));
    };
}
