/* Knot: a turning 3D ribbon drawn with WebGL, for a page that has no render of
   its own. It takes its colors from the theme.

     <div class="dp-object" data-dp-knot></div>

   In Basic, without motion or without WebGL it is a still drawing or nothing;
   give the holder an <img> if something should always show. */
import { isDark, prefersReducedMotion } from '../settings.js';
import { secondsBetween } from './frame.js';
import { behindModal, watchModals } from './modal.js';

const SEGMENTS = 260; // along the knot
const SIDES = 32; // around the tube
const TUBE = 0.42; // thickness

const minus = (a, b) => a.map((n, i) => n - b[i]);
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => {
    const length = Math.hypot(...a) || 1;
    return a.map((n) => n / length);
};

/* A tube along a trefoil knot: points, and the direction each one faces */
function shape() {
    const curve = (u) => {
        const r = 2 + Math.cos(3 * u);
        return [r * Math.cos(2 * u), r * Math.sin(2 * u), Math.sin(3 * u)];
    };
    const vertices = [];
    const triangles = [];
    for (let i = 0; i < SEGMENTS; i++) {
        const u = (i / SEGMENTS) * Math.PI * 2;
        const here = curve(u);
        const next = curve(u + 0.01);
        const along = minus(next, here);
        const side = unit(
            cross(
                along,
                next.map((n, k) => n + here[k])
            )
        );
        const up = unit(cross(side, along));
        for (let j = 0; j < SIDES; j++) {
            const v = (j / SIDES) * Math.PI * 2;
            const normal = [0, 1, 2].map((k) => -Math.cos(v) * up[k] + Math.sin(v) * side[k]);
            vertices.push(...here.map((n, k) => n + normal[k] * TUBE), ...normal);
            const a = i * SIDES + j;
            const b = ((i + 1) % SEGMENTS) * SIDES + j;
            const c = ((i + 1) % SEGMENTS) * SIDES + ((j + 1) % SIDES);
            const d = i * SIDES + ((j + 1) % SIDES);
            triangles.push(a, b, c, a, c, d);
        }
    }
    return [new Float32Array(vertices), new Uint16Array(triangles)];
}

const VERTEX = `
attribute vec3 position;
attribute vec3 normal;
uniform mat3 turn;
varying vec3 facing;
void main() {
    facing = turn * normal;
    vec3 p = turn * position;
    float camera = 11.0;
    gl_Position = vec4(p.x * 0.272 * camera, -p.y * 0.272 * camera, -p.z * 0.1 * (camera - p.z), camera - p.z);
}`;

/* facing: x points right, y down and z toward the viewer */
const FRAGMENT = `
precision highp float;
varying vec3 facing;
uniform float dark;
uniform vec3 deep;
uniform vec3 spark;
void main() {
    vec3 n = normalize(facing);
    float light = max(0.0, dot(n, normalize(vec3(-0.45, -0.6, 0.66))));
    float edge = min(1.0, pow(1.0 - abs(n.z), 2.2) * 1.1);
    vec3 night = mix(deep * 0.55, deep * 1.5, light);
    night = mix(night, mix(spark, vec3(1.0), edge * edge * 0.35), edge);
    vec3 day = mix(deep, mix(deep, spark, 0.35), light * 0.8);
    day = mix(day, spark, edge * 0.85);
    vec3 color = mix(day, night, dark) + pow(light, 26.0) * 0.45;
    gl_FragColor = vec4(color, 1.0);
}`;

/* A theme color as three numbers; the browser works out light-dark() for us */
/**
 * @param {HTMLElement} holder
 * @param {string} name - A color token, such as '--dp-spark'.
 * @returns {number[]} Red, green and blue, from 0 to 1.
 */
function themeColor(holder, name) {
    const probe = document.createElement('i');
    probe.style.color = `var(${name})`;
    probe.hidden = true;
    holder.append(probe);
    const numbers = getComputedStyle(probe)
        .color.match(/[\d.]+/g)
        .slice(0, 3)
        .map((n) => Number(n) / 255);
    probe.remove();
    return numbers;
}

/**
 * Draws a slowly turning knot with WebGL in the theme's colors, over the
 * picture inside the holder. The picture stays when WebGL is missing.
 * @param {HTMLElement} holder - A .dp-object with data-dp-knot.
 * @returns {() => void} A function that takes the drawing off again.
 */
export function knot(holder) {
    const canvas = document.createElement('canvas');
    canvas.setAttribute('aria-hidden', 'true');
    const gl = canvas.getContext('webgl', { alpha: true, antialias: true, premultipliedAlpha: true });
    if (!gl) {
        return () => {};
    }
    const program = gl.createProgram();
    for (const [type, source] of /** @type {[number, string][]} */ ([
        [gl.VERTEX_SHADER, VERTEX],
        [gl.FRAGMENT_SHADER, FRAGMENT]
    ])) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        return () => {};
    }
    holder.append(canvas);
    holder.dataset.dpLive = '';
    gl.useProgram(program);
    const [vertices, triangles] = shape();
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, triangles, gl.STATIC_DRAW);
    ['position', 'normal'].forEach((name, i) => {
        const at = gl.getAttribLocation(program, name);
        gl.enableVertexAttribArray(at);
        gl.vertexAttribPointer(at, 3, gl.FLOAT, false, 24, i * 12);
    });
    gl.enable(gl.DEPTH_TEST);
    const uniform = (name) => gl.getUniformLocation(program, name);
    const [turnAt, darkAt, deepAt, sparkAt] = ['turn', 'dark', 'deep', 'spark'].map(uniform);

    let time = 0;
    let last = 0;
    let request = 0;
    let onScreen = false;

    function color() {
        gl.uniform1f(darkAt, isDark() ? 1 : 0);
        gl.uniform3fv(deepAt, themeColor(holder, '--dp-deep'));
        gl.uniform3fv(sparkAt, themeColor(holder, '--dp-spark'));
    }

    function draw() {
        const [cz, sz, cy, sy, cx, sx] = [time * 0.12, time * 0.35, 0.55].flatMap((angle) => [Math.cos(angle), Math.sin(angle)]);
        const column = (x, y, z) => {
            const x1 = x * cz - y * sz;
            const y1 = x * sz + y * cz;
            const z2 = -x1 * sy + z * cy;
            return [x1 * cy + z * sy, y1 * cx - z2 * sx, y1 * sx + z2 * cx];
        };
        gl.uniformMatrix3fv(turnAt, false, [...column(1, 0, 0), ...column(0, 1, 0), ...column(0, 0, 1)]);
        gl.viewport(0, 0, canvas.width, canvas.height);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.drawElements(gl.TRIANGLES, triangles.length, gl.UNSIGNED_SHORT, 0);
    }

    function step(stamp) {
        request = 0;
        time += secondsBetween(stamp, last);
        last = stamp;
        draw();
        run();
    }

    function run() {
        if (!request && onScreen && !prefersReducedMotion() && !document.hidden && !behindModal(holder)) {
            request = requestAnimationFrame(step);
        }
    }

    const size = new ResizeObserver(() => {
        const ratio = Math.min(2, devicePixelRatio || 1);
        canvas.width = canvas.height = Math.max(1, Math.round(holder.clientWidth * ratio));
        draw();
    });
    const watcher = new IntersectionObserver(([entry]) => {
        onScreen = entry.isIntersecting;
        run();
    });
    const changed = () => {
        if (!holder.isConnected) {
            return; // taken off the page
        }
        color();
        draw();
        run();
    };
    color();
    size.observe(holder);
    watcher.observe(holder);
    document.addEventListener('dp:settings', changed);
    document.addEventListener('visibilitychange', run);
    const unwatch = watchModals(run); // rests behind an open dialog, goes on when it closes

    return () => {
        cancelAnimationFrame(request);
        unwatch();
        size.disconnect();
        watcher.disconnect();
        document.removeEventListener('dp:settings', changed);
        document.removeEventListener('visibilitychange', run);
        gl.getExtension('WEBGL_lose_context')?.loseContext();
        canvas.remove();
        delete holder.dataset.dpLive;
    };
}
