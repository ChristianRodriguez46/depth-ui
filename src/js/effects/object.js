/* Object: the rendered picture in the hero, in three steps.
     1. A round shape of the same size, while the picture loads (both versions).
     2. The still picture. Basic stops here.
     3. Rendered only: a sheet of frames from the render kit. The object sways
        slowly and leans toward the pointer.

     <div class="dp-object" data-dp-sway="cup/{theme}-{look}-sway.webp">
         <img src="cup/fig-light.webp" data-dp-themed="cup/{theme}-{look}.webp" alt="...">
     </div>

   The frames load only when the object is on screen, the page is done with
   everything else, and the visitor is not saving data. Without motion the
   still picture stays. */
import { prefersReducedMotion, themed } from '../settings.js';
import { secondsBetween, shareOfWay } from './frame.js';
import { behindModal, watchModals } from './modal.js';

// The sheet from render-kit/pack.py: 7 across, 5 down, 480 px each
const ACROSS = 7;
const FRAMES = 35;
const CELL = 480;
const MIDDLE = (FRAMES - 1) / 2; // the 18th frame, which matches the still picture

const IDLE = 0.5; // how far the slow sway goes, as a part of the range
const PERIOD = 9; // seconds for one sway there and back
const EASE = 3.08; // how quickly it follows the pointer: 5% of the way in a frame at 60 Hz

/**
 * Shows the loading shape on a 3D object until its picture is there. Both versions use it.
 * Runs once for each object.
 * @param {HTMLElement} holder - A .dp-object.
 * @returns {void}
 */
export function watchPicture(holder) {
    const image = holder.querySelector('img');
    if (!image || 'dpReady' in holder.dataset) {
        return;
    }
    holder.dataset.dpReady = '';
    const done = () => delete holder.dataset.dpState;
    const wait = () => {
        if (image.complete) {
            done();
        } else {
            holder.dataset.dpState = 'loading';
        }
    };
    image.addEventListener('load', done);
    image.addEventListener('error', done);
    wait();
}

const savesData = () => Boolean(navigator.connection?.saveData) || /2g/.test(navigator.connection?.effectiveType || '');

/**
 * Makes a 3D object sway and follow the pointer, from a sheet of rendered frames.
 * Skipped when the visitor saves data.
 * @param {HTMLElement} holder - A .dp-object with data-dp-sway.
 * @returns {() => void} A function that goes back to the still picture.
 */
export function sway(holder) {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = CELL;
    canvas.setAttribute('aria-hidden', 'true');
    const context = canvas.getContext('2d');
    if (!context || savesData()) {
        return () => {};
    }
    holder.append(canvas);

    let sheet = null;
    let wanted = '';
    let onScreen = false;
    let request = 0;
    let last = 0;
    let time = 0;
    let now = 0; // -1 to 1, where 0 is the still picture
    let pointer = null;
    let stopped = false;

    function draw() {
        const at = MIDDLE + now * MIDDLE;
        const first = Math.min(FRAMES - 2, Math.floor(at));
        const part = at - first;
        // Two neighboring frames mixed, so the turn looks smooth
        context.globalCompositeOperation = 'copy';
        for (const [frame, share] of [
            [first, 1 - part],
            [first + 1, part]
        ]) {
            context.globalAlpha = share;
            context.drawImage(sheet, (frame % ACROSS) * CELL, Math.floor(frame / ACROSS) * CELL, CELL, CELL, 0, 0, CELL, CELL);
            context.globalCompositeOperation = 'lighter';
        }
    }

    function step(stamp) {
        request = 0;
        const passed = secondsBetween(stamp, last);
        last = stamp;
        time += passed;
        const goal = pointer ?? Math.sin((time / PERIOD) * Math.PI * 2) * IDLE;
        now += (goal - now) * shareOfWay(passed, EASE);
        draw();
        run();
    }

    function run() {
        if (!request && sheet && onScreen && !prefersReducedMotion() && !document.hidden && !behindModal(holder)) {
            request = requestAnimationFrame(step);
        }
    }

    async function refresh() {
        if (stopped) {
            return; // asked for before the effect was taken off
        }
        const address = themed(holder.dataset.dpSway);
        if (prefersReducedMotion()) {
            delete holder.dataset.dpLive;
            return;
        }
        if (address !== wanted) {
            wanted = address;
            cancelAnimationFrame(request); // a frame already asked for would draw with no sheet
            request = 0;
            sheet = null;
            delete holder.dataset.dpLive; // the still picture shows meanwhile
            const image = new Image();
            image.src = address;
            try {
                await image.decode();
            } catch {
                return; // no frames for this theme: the still picture stays
            }
            if (stopped || address !== wanted) {
                return;
            }
            sheet = image;
            now = 0;
            time = 0;
        }
        if (sheet) {
            draw();
            holder.dataset.dpLive = '';
            delete holder.dataset.dpState; // the frames can arrive before the still picture
            last = performance.now();
            run();
        }
    }

    const start = () => ('requestIdleCallback' in window ? requestIdleCallback(refresh, { timeout: 2000 }) : setTimeout(refresh, 300));
    const watcher = new IntersectionObserver(([entry]) => {
        onScreen = entry.isIntersecting;
        if (!onScreen) {
            return;
        }
        if (!wanted) {
            start();
        }
        last = performance.now();
        run();
    });
    watcher.observe(holder);

    const stage = holder.closest('.dp-hero') || holder;
    const lean = (event) => {
        if (event.pointerType !== 'touch') {
            const { left, width } = stage.getBoundingClientRect();
            pointer = Math.max(-1, Math.min(1, ((event.clientX - left) / width) * 2 - 1));
        }
    };
    const leave = () => {
        pointer = null;
        time = (Math.asin(Math.max(-1, Math.min(1, now / IDLE))) / (Math.PI * 2)) * PERIOD; // carry on from here
    };
    const changed = () => wanted && refresh();
    stage.addEventListener('pointermove', lean, { passive: true });
    stage.addEventListener('pointerleave', leave);
    document.addEventListener('dp:settings', changed);
    document.addEventListener('visibilitychange', run);
    const unwatch = watchModals(run); // rests behind an open dialog, goes on when it closes

    return () => {
        watcher.disconnect();
        cancelAnimationFrame(request);
        unwatch();
        onScreen = false;
        stopped = true;
        stage.removeEventListener('pointermove', lean);
        stage.removeEventListener('pointerleave', leave);
        document.removeEventListener('dp:settings', changed);
        document.removeEventListener('visibilitychange', run);
        canvas.remove();
        delete holder.dataset.dpLive;
    };
}
