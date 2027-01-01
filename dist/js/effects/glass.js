/* Glass: makes the glass parts bend what is behind them near the rim, like a
   lens. Chromium browsers only (Chrome, Edge, Opera): Safari and Firefox don't
   draw SVG filters in backdrop-filter (checked December 2026), so they keep
   the frosted glass from rendered.css. Phones and tablets keep it too: the
   lens is worked out again behind the sticky bar on every scroll. */
const PARTS = '.dp-nav, .dp-hero-note, .dp-panel-button';
const BEZEL = 24; // how far in from the rim the bend reaches, in px
const SVG = 'http://www.w3.org/2000/svg';

const supported = () =>
    Boolean(navigator.userAgentData?.brands.some(({ brand }) => brand === 'Chromium')) &&
    CSS.supports('backdrop-filter', 'url(#x)') &&
    matchMedia('(hover: hover) and (pointer: fine)').matches &&
    !matchMedia('(prefers-reduced-transparency: reduce)').matches;

/* A picture of a rounded rectangle in which red and green say how far to push
   each pixel sideways and up or down. The middle stays flat (128, 128). */
function lens(w, h, radius, bezel) {
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const context = canvas.getContext('2d');
    const image = context.createImageData(w, h);
    const distance = (x, y) => {
        const qx = Math.abs(x - w / 2) - (w / 2 - radius);
        const qy = Math.abs(y - h / 2) - (h / 2 - radius);
        return Math.min(Math.max(qx, qy), 0) + Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) - radius;
    };
    for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
            const inside = -distance(x + 0.5, y + 0.5);
            let dx = 0;
            let dy = 0;
            if (inside > 0 && inside < bezel) {
                const nx = distance(x + 1.5, y + 0.5) - distance(x - 0.5, y + 0.5);
                const ny = distance(x + 0.5, y + 1.5) - distance(x + 0.5, y - 0.5);
                const length = Math.hypot(nx, ny) || 1;
                const t = 1 - inside / bezel;
                const push = t * t * (3 - 2 * t);
                dx = (nx / length) * push;
                dy = (ny / length) * push;
            }
            image.data.set([128 + dx * 127, 128 + dy * 127, 128, 255], (y * w + x) * 4);
        }
    }
    context.putImageData(image, 0, 0);
    return canvas.toDataURL();
}

function make(tag, attributes, parent) {
    const element = document.createElementNS(SVG, tag);
    for (const [name, value] of Object.entries(attributes)) {
        element.setAttribute(name, value);
    }
    parent.append(element);
    return element;
}

/**
 * Makes the glass parts bend what is behind them near the rim, like a lens.
 * Chromium browsers only; others keep the frosted glass.
 * @returns {() => void} A function that takes the effect off again.
 */
export function glass() {
    if (!supported()) {
        return () => {};
    }
    const defs = make('svg', { width: 0, height: 0, 'aria-hidden': 'true' }, document.body);
    defs.style.position = 'absolute'; // set on the object: a style attribute would need 'unsafe-inline'
    const sizes = new Map();

    const build = (part, id) => {
        const w = part.offsetWidth;
        const h = part.offsetHeight;
        if (!w || !h || sizes.get(part) === `${w}x${h}`) {
            return;
        }
        sizes.set(part, `${w}x${h}`);
        const radius = Math.min(parseFloat(getComputedStyle(part).borderTopLeftRadius) || 0, h / 2, w / 2);
        const bezel = Math.min(BEZEL, h / 2.2, w / 2.2);
        defs.querySelector(`#${id}`)?.remove();
        const filter = make(
            'filter',
            {
                id,
                x: 0,
                y: 0,
                width: w,
                height: h,
                filterUnits: 'userSpaceOnUse',
                primitiveUnits: 'userSpaceOnUse',
                'color-interpolation-filters': 'sRGB'
            },
            defs
        );
        make('feImage', { href: lens(w, h, radius, bezel), x: 0, y: 0, width: w, height: h, result: 'map', preserveAspectRatio: 'none' }, filter);
        make('feDisplacementMap', { in: 'SourceGraphic', in2: 'map', scale: Math.round(bezel * 1.7), xChannelSelector: 'R', yChannelSelector: 'G' }, filter);
        part.style.setProperty('--dp-bend', `blur(6px) url(#${id}) saturate(170%)`);
        part.classList.add('dp-bend');
    };

    const parts = /** @type {HTMLElement[]} */ ([...document.querySelectorAll(PARTS)]);
    const watchers = parts.map((part, i) => {
        const watcher = new ResizeObserver(() => build(part, `dp-glass-${i}`));
        watcher.observe(part);
        return watcher;
    });
    return () => {
        watchers.forEach((watcher) => watcher.disconnect());
        parts.forEach((part) => {
            part.classList.remove('dp-bend');
            part.style.removeProperty('--dp-bend');
        });
        defs.remove();
    };
}
