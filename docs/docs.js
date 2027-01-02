/* Shared script for the help pages. It does eight things:
   1. writes each code block from the preview next to it, so they cannot differ;
   2. gives each example its choices for states (long text, one item, loading ...);
   3. wires the Copy buttons;
   4. wires the switches for theme, version and light or dark, and puts the theme on the examples;
   5. marks the section you are reading in the On this page rail;
   6. opens the search (Ctrl K, or Cmd K on a Mac) over every page, heading and public name;
   7. runs the demos on the loading page;
   8. shows the examples of a page one at a time, where the page asks for it.

   The top bar, the On this page lists and the search index are written by tools/build.py.

   The playground: an example can carry a few controls of its own, as data, so
   a new part adds them without touching this file. Put this inside the
   example's <section>, next to its preview:

     <script type="application/json" data-doc-play>
     { "controls": [
         { "label": "Tone", "on": ".dp-badge", "set": "class",
           "options": [["Neutral", ""], ["Ok", "dp-badge--ok"], ["Danger", "dp-badge--danger"]] },
         { "label": "Depth", "on": ".dp-card", "set": "data-dp-depth",
           "options": [["Not set", ""], ["Raised", "2"]], "more": true },
         { "label": "Mark", "on": ".dp-breadcrumb", "set": "--dp-breadcrumb-mark",
           "options": [["Chevron", ""], ["Slash", "'/'"], ["Dot", "'•'"]] }
     ] }
     </script>

   - label: what the control is called. Keep to the two or three that show what
     makes the part good; anything else gets "more": true and goes behind More options.
   - on: which elements in the preview it changes (a selector). The first one if left out.
   - set: "class" swaps one class of the list for another; an attribute name
     (data-dp-*, aria-*, dir, disabled, hidden, open) sets that attribute, and true sets it empty;
     a token name (--dp-*) sets it in the element's style attribute. Token values are text without
     ; { } < > \ or url(, and quotes inside them are single, so the code stays readable.
   - options: [label, value] pairs. Put first the one the markup already has.
   The preview and its code change together, so the code is always the HTML to copy.
   A mistake in the data shows in the console, which the browser checks catch. */
import * as dp from '../dist/js/depth-ui.js';
import searchIndex, { names } from './search-index.js';

/* ---------- Code from markup ---------- */
const EMPTY = /\s(required|hidden|disabled|checked|popover|novalidate|selected|open|autofocus|readonly|multiple|data-[a-z-]+)=""/g;

/** Takes the markup of a preview and makes it fit to show: no doc- helpers, no
    empty values, indentation taken back to the left edge. */
function tidy(html) {
    const lines = html
        .replace(/\s+data-doc-[a-z-]+(="[^"]*")?/g, '')
        .replace(EMPTY, ' $1')
        // WebKit writes a token's quotes as double ones, which an attribute can only hold as &quot;
        .replace(/ style="[^"]*"/g, (style) => style.replaceAll('&quot;', "'"))
        .replace(/\r/g, '')
        .split('\n')
        .map((line) => line.replace(/\s+$/, ''));
    while (lines.length && !lines[0].trim()) {
        lines.shift();
    }
    while (lines.length && !lines[lines.length - 1].trim()) {
        lines.pop();
    }
    const indent = Math.min(...lines.filter((line) => line.trim()).map((line) => line.match(/^ */)[0].length));
    return lines.map((line) => line.slice(indent)).join('\n');
}

/** Lays out an element tree one tag to a line (for the HTML the skeletons make) */
function pretty(node, depth = 0) {
    const pad = '    '.repeat(depth);
    const attributes = [...node.attributes].map((a) => (a.value === '' ? a.name : `${a.name}="${a.value}"`));
    const open = `<${[node.localName, ...attributes].join(' ')}>`;
    const close = `</${node.localName}>`;
    if (!node.children.length) {
        return `${pad}${open}${node.textContent.replace(' ', '&nbsp;')}${close}`;
    }
    return [`${pad}${open}`, ...[...node.children].map((child) => pretty(child, depth + 1)), `${pad}${close}`].join('\n');
}

/* ---------- The playground's controls, read from data ---------- */
const SETTABLE = /^(class|data-dp-[a-z-]+|aria-[a-z]+|dir|disabled|hidden|open|maxlength|--dp-[a-z0-9-]+)$/;
// A token value goes into a style attribute: nothing that ends the declaration, opens markup or loads a file
const UNSAFE_IN_STYLE = /[;{}<>\\]|url\(/i;

/** The markup of a preview as a fragment you can change. @param {string} html */
function parse(html) {
    const holder = document.createElement('template');
    holder.innerHTML = html;
    return holder;
}

/** What a control changes in a fragment: its "on" elements, or the first element. */
const targetsOf = (fragment, control) => (control.on ? [...fragment.querySelectorAll(control.on)] : [fragment.firstElementChild].filter(Boolean));

/** Reads an example's controls, keeping only those that are written right. @param {Element} element @param {string} id @param {string} source */
function readControls(element, id, source) {
    const data = element.querySelector('script[data-doc-play]');
    if (!data) {
        return [];
    }
    let controls;
    try {
        controls = JSON.parse(data.textContent).controls;
    } catch (error) {
        console.error(`playground ${id}: the data is not JSON (${error.message})`);
        return [];
    }
    const fragment = parse(source).content;
    return (Array.isArray(controls) ? controls : []).filter((control, i) => {
        const options = Array.isArray(control?.options) ? control.options : [];
        const problem =
            typeof control?.label !== 'string' || !control.label
                ? 'it needs a label'
                : !SETTABLE.test(control.set ?? '')
                  ? `"set" must be class or an attribute such as data-dp-depth`
                  : options.length < 2 || !options.every((o) => Array.isArray(o) && typeof o[0] === 'string' && (typeof o[1] === 'string' || o[1] === true))
                    ? 'it needs two or more [label, value] options'
                    : control.set === 'class' && !options.every(([, value]) => /^[a-z0-9 -]*$/.test(String(value)))
                      ? 'class values are class names'
                      : control.set.startsWith('--') && !options.every(([, value]) => typeof value === 'string' && !UNSAFE_IN_STYLE.test(value))
                        ? 'token values are plain text without ; { } < > \\ or url('
                        : '';
        if (problem) {
            console.error(`playground ${id}, control ${i + 1}: ${problem}`);
            return false;
        }
        try {
            if (!targetsOf(fragment, control).length) {
                console.error(`playground ${id}, control "${control.label}": "${control.on}" matches nothing in the preview`);
                return false;
            }
        } catch {
            console.error(`playground ${id}, control "${control.label}": "${control.on}" is not a selector`);
            return false;
        }
        return true;
    });
}

/** Marks the elements each control changes, so it finds the same ones after a Shuffle. tidy() keeps the mark out of the code. */
function markTargets(preview, controls) {
    controls.forEach((control, index) => {
        for (const target of targetsOf(preview, control)) {
            target.dataset.docTarget = `${target.dataset.docTarget ?? ''} ${index}`.trim();
        }
    });
}

/** Sets one control's value on its marked elements under root. */
function applyControl(root, control, index, value) {
    for (const target of root.querySelectorAll(`[data-doc-target~="${index}"]`)) {
        if (control.set === 'class') {
            target.classList.remove(...control.options.flatMap(([, option]) => String(option).split(' ')).filter(Boolean));
            target.classList.add(...String(value).split(' ').filter(Boolean));
        } else if (control.set.startsWith('--')) {
            target.style.setProperty(control.set, value); // an empty value removes the token
            if (!target.style.length) {
                target.removeAttribute('style');
            }
        } else if (value === '') {
            target.removeAttribute(control.set);
        } else {
            target.setAttribute(control.set, value === true ? '' : value);
        }
    }
}

/** Puts one control's value in the preview and in the markup its code is written from.
    The preview is changed where it stands, so a Shuffle and typed text stay. */
function useControl(example, index, choice) {
    const control = example.controls[index];
    const value = control.options[choice][1];
    const copy = parse(example.source);
    applyControl(copy.content, control, index, value);
    example.source = copy.innerHTML;
    applyControl(example.preview, control, index, value);
    dp.refresh(example.preview);
    showCode(example);
}

const examples = [...document.querySelectorAll('[data-doc-example]')].map((element) => {
    const preview = element.querySelector('[data-doc-preview]');
    const id = element.dataset.docExample;
    const controls = preview ? readControls(element, id, preview.innerHTML) : [];
    if (preview) {
        markTargets(preview, controls);
    }
    return {
        element,
        preview,
        id,
        source: preview ? preview.innerHTML : '',
        code: element.querySelector('[data-doc-code] code'),
        states: (element.dataset.docStates || '').split(' ').filter(Boolean),
        controls
    };
});

/** Writes the code block from the example's markup. */
function showCode(example) {
    if (example.preview && example.code) {
        example.code.textContent = tidy(example.source);
    }
}

examples.forEach(showCode);

/* ---------- Start the library ---------- */
dp.start({ panel: { versions: true } });

/* ---------- Copy ---------- */
const announceAgain = (text) => {
    dp.announce('');
    setTimeout(() => dp.announce(text), 60);
};

async function copy(text) {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch {
        const area = document.createElement('textarea');
        area.value = text;
        area.setAttribute('aria-hidden', 'true');
        area.style.cssText = 'position:fixed;inset-block-start:0;opacity:0';
        document.body.append(area);
        area.select();
        let done = false;
        try {
            done = document.execCommand('copy');
        } catch {
            /* falls through */
        }
        area.remove();
        return done;
    }
}

/* Two blocks with the same name get the heading they sit under, so each name is unique */
const blocks = [...document.querySelectorAll('pre[data-doc-code], .doc-code pre')];
for (const pre of blocks) {
    const name = pre.getAttribute('aria-label');
    if (name && blocks.filter((other) => other.getAttribute('aria-label') === name).length > 1) {
        // Headings inside a preview belong to the sample, not to the docs
        const heading = [...document.querySelectorAll('.doc-main h2, .doc-main h3')]
            .filter((h) => !h.closest('[data-doc-preview], [data-dp-region]') && h.compareDocumentPosition(pre) & Node.DOCUMENT_POSITION_FOLLOWING)
            .pop();
        if (heading) {
            pre.setAttribute('aria-label', `${name} under ${heading.textContent.trim()}`);
        }
    }
}

/** The name of a code block, such as "HTML code for Buttons" */
const blockName = (pre) => pre.getAttribute('aria-label') || 'code';

document.querySelectorAll('[data-doc-copy]').forEach((button) => {
    const pre = button.closest('.doc-code').querySelector('pre');
    const name = blockName(pre);
    button.hidden = false;
    button.setAttribute('aria-label', `Copy ${name}`);
    button.addEventListener('click', async () => {
        const label = button.dataset.label || (button.dataset.label = button.textContent);
        if (await copy(pre.textContent)) {
            button.textContent = 'Copied';
            button.setAttribute('aria-label', `Copied ${name}`);
            announceAgain(`Copied ${name}`);
        } else {
            getSelection().selectAllChildren(pre);
            button.textContent = 'Selected';
            button.setAttribute('aria-label', `Selected ${name}`);
            announceAgain(`Could not copy ${name}. It is selected, press Ctrl+C or Command+C.`);
        }
        clearTimeout(button.timer);
        button.timer = setTimeout(() => {
            button.textContent = label;
            button.setAttribute('aria-label', `Copy ${name}`);
        }, 2000);
    });
});

/* ---------- States ---------- */
const LABELS = {
    normal: 'Normal',
    long: 'Very long text',
    short: 'Very short text',
    image: 'Missing picture',
    one: 'One item',
    many: 'Many items',
    loading: 'Loading',
    busy: 'Working',
    error: 'Error',
    sending: 'Sending',
    sent: 'Sent',
    failed: 'Failed',
    still: 'Still picture',
    placeholder: 'Placeholder',
    open: 'Open'
};

// The words Content swaps. Numbers are left as they are: they aren't prose
const TEXT = [
    '.dp-card-title',
    '.dp-card-text',
    '.dp-card-meta',
    '.dp-list-title',
    '.dp-list-text',
    '.dp-list-end',
    '.dp-hero-title',
    '.dp-hero-text',
    '.dp-hero-note-title',
    '.dp-hero-note-text',
    '.dp-button',
    '.dp-link',
    '.dp-nav-brand',
    '.dp-nav-links a',
    '.dp-field-label',
    '.dp-field-hint',
    '.dp-alert-title',
    '.dp-alert-text',
    '.dp-choice span',
    '.dp-state-title',
    '.dp-state-text',
    '.dp-table :is(td, th):not(.dp-table-number)',
    '.dp-fold > summary',
    '.dp-fold-body p'
].join(',');
const TITLES = '.dp-card-title, .dp-list-title, .dp-hero-title, .dp-nav-brand';
const LONG = 'and a lot more sample words that run on, so the text has to wrap over many lines.';
const WORD = 'Averyveryveryverylongunbrokensampleword';

const leaves = (root) => [...root.querySelectorAll(TEXT)].filter((el) => !el.children.length && el.textContent.trim());
const items = (root) => root.querySelector('[data-doc-items]');
const noMotion = (root) =>
    root.querySelectorAll('[data-dp-sway], [data-dp-knot]').forEach((el) => {
        el.removeAttribute('data-dp-sway');
        el.removeAttribute('data-dp-knot');
    });

const STATES = {
    long(root) {
        for (const el of leaves(root)) {
            el.textContent = `${el.textContent.trim()} ${el.matches(TITLES) ? `${WORD} ` : ''}${LONG}`;
        }
    },
    short(root) {
        for (const el of leaves(root)) {
            el.textContent = el.textContent.trim().split(/\s+/)[0];
        }
    },
    image(root) {
        noMotion(root);
        for (const img of root.querySelectorAll('img')) {
            img.removeAttribute('data-dp-themed');
            img.removeAttribute('srcset');
            img.parentElement.querySelectorAll(':scope > source').forEach((source) => source.remove());
            img.src = 'data:,';
        }
    },
    one(root) {
        const box = items(root);
        while (box && box.children.length > 1) {
            box.lastElementChild.remove();
        }
    },
    many(root) {
        const box = items(root);
        if (!box) {
            return;
        }
        const first = [...box.children];
        for (let i = 0; box.children.length < 12; i += 1) {
            box.append(first[i % first.length].cloneNode(true));
        }
    },
    loading(root, { preview }) {
        preview.dataset.dpState = 'loading';
        preview.inert = true;
        preview.setAttribute('aria-busy', 'true');
    },
    busy(root) {
        root.querySelectorAll('.dp-button').forEach((button) => {
            button.setAttribute('data-dp-busy', '');
            button.setAttribute('aria-disabled', 'true');
        });
    },
    still(root) {
        noMotion(root);
    },
    placeholder(root) {
        noMotion(root);
        root.querySelectorAll('.dp-object').forEach((holder) => {
            holder.dataset.dpState = 'loading';
        });
    },
    open() {
        document.getElementById('dp-panel')?.showPopover();
    }
};

const wait = (ms, signal) =>
    new Promise((resolve, reject) => {
        const timer = setTimeout(resolve, ms);
        signal?.addEventListener('abort', () => {
            clearTimeout(timer);
            reject(new DOMException('Stopped', 'AbortError'));
        });
    });

const FORM_STATES = ['error', 'sending', 'sent', 'failed'];

/* Examples whose form says its own words. Each send() stands in for a server, as the code under the example does. */
const SAMPLE_FORMS = {
    'server-answer': {
        send: async (data) => {
            await wait(700);
            if (data.get('quantity') > 6) {
                const errors = { name: 'There is already an order under this name.', quantity: 'Order 1 to 6 at a time.' };
                throw new Error('Refused', { cause: { message: 'Nothing was ordered.', errors } });
            }
            return { number: 1042 };
        },
        sent: (order) => `Order ${order.number} is saved.`,
        failed: (error) => error.cause?.message,
        fieldErrors: (error) => error.cause?.errors
    },
    'save-draft': {
        send: () => wait(700),
        sent: (answer, data) => (data.get('do') === 'draft' ? 'Draft saved.' : 'Order 1042 received.')
    }
};

function answerAll(element) {
    for (const control of element.elements) {
        if (!control.willValidate || ['submit', 'button'].includes(control.type)) {
            continue;
        }
        if (control.type === 'radio') {
            if (!element.querySelector(`input[type="radio"][name="${CSS.escape(control.name)}"]:checked`)) {
                control.checked = true;
            }
        } else if (control.type === 'checkbox') {
            control.checked = true;
        } else if (control.tagName === 'SELECT') {
            control.selectedIndex = control.options.length > 1 ? 1 : 0;
        } else {
            control.value = { email: 'sample@example.com', tel: '555 0100', number: '2' }[control.type] || 'Sample text';
        }
    }
}

function setUpForm(root, mode) {
    const element = root.querySelector('form.dp-form');
    if (!element) {
        return;
    }
    const send = {
        normal: () => wait(700),
        error: () => wait(700),
        sending: () => new Promise(() => {}),
        sent: async () => {},
        failed: async () => {
            throw new Error('Sample failure, made by the docs on purpose');
        }
    }[mode];
    const own = SAMPLE_FORMS[root.closest('[data-doc-example]').dataset.docExample];
    dp.enhanceForm(element, own ?? { send, sent: 'This is a sample form, so nothing was sent.' });
    if (FORM_STATES.includes(mode)) {
        const had = document.activeElement;
        if (mode !== 'error') {
            answerAll(element);
        }
        element.requestSubmit();
        if (had?.closest('.doc-states')) {
            had.focus({ preventScroll: true });
        }
    }
}

function render(example, name) {
    const { preview } = example;
    // In Rendered, live objects are stopped before their element goes, and start again after
    const flip = dp.settings.get('version') === 'rendered' && /data-dp-(sway|knot)/.test(example.source);
    if (flip) {
        dp.settings.set({ version: 'basic' });
    }
    preview.removeAttribute('data-dp-state');
    preview.removeAttribute('aria-busy');
    preview.inert = false;
    preview.innerHTML = example.source;
    dp.refresh(preview); // the new navigation and 3D objects
    setUpForm(preview, name);
    STATES[name]?.(preview, example);
    document.dispatchEvent(new CustomEvent('dp:settings')); // themed pictures
    if (flip) {
        dp.settings.set({ version: 'rendered' });
    }
}

/* ---------- Try it: content, box width and order ----------
   Each example gets a row of choices above its preview. The parts answer to
   the width of their own box, so changing the box shows what a sidebar or a
   phone column would do, without resizing the window. */
const WIDTHS = {
    full: { label: 'Full', size: '' },
    column: { label: 'Column', size: '36rem' },
    phone: { label: 'Phone', size: '23rem' },
    sidebar: { label: 'Sidebar', size: '16rem' }
};
// Examples whose part is fixed to the window, where a narrower box shows nothing new
const FIXED = new Set(['panel']);
// Examples whose order means something (a week of opening hours), can't be seen
// (nav links sit in the closed Menu sheet when the box is narrow), or can leave a
// hole (tiles of mixed sizes, until tiles can stack small ones beside a big one),
// so no Shuffle
const ORDERED = new Set(['table', 'nav', 'tiles']);

/** Text made safe to put in HTML. @param {unknown} text */
const escape = (text) => String(text).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

/** A group of radio choices. @param {string} legend @param {string} title @param {string} name @param {[string, string][]} options */
const choiceGroup = (legend, title, name, options) =>
    `<fieldset><legend>${escape(legend)}<span class="dp-hidden"> of ${escape(title)}</span></legend><div class="dp-choices">${options
        .map(
            ([value, label], i) =>
                `<label class="dp-choice"><input type="radio" name="${name}" value="${escape(value)}"${i ? '' : ' checked'}><span>${escape(label)}</span></label>`
        )
        .join('')}</div></fieldset>`;

/** Shuffles the items in place, so the same parts sit in a new order. @param {Element} box */
function shuffle(box) {
    const children = [...box.children];
    for (let i = children.length - 1; i > 0; i -= 1) {
        const j = Math.floor(Math.random() * (i + 1));
        [children[i], children[j]] = [children[j], children[i]];
    }
    // A shuffle that changes nothing would look broken, so move the first one along
    if (children.every((child, i) => child === box.children[i]) && children.length > 1) {
        children.push(children.shift());
    }
    box.append(...children);
}

const rootFontPx = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
const boxWidthPx = (preview) => Math.round(preview.getBoundingClientRect().width);

/* ---------- Box width: the presets and the handle at the preview's edge ---------- */
const STEP_PX = 16; // one press of an arrow key
const LEAP_PX = 64; // with Shift, or Page Up and Page Down
const DRAG_START_PX = 6; // sideways before a press becomes a drag, so a swipe up or down resizes nothing

/** The narrowest and widest a preview can be where it stands, in px. docs.css sets both limits. */
function boxLimits(preview) {
    const frame = preview.parentElement;
    const cap = getComputedStyle(preview).maxInlineSize; // a length, or 100% of the frame
    const widest = Math.round(Math.min(frame.clientWidth, cap.endsWith('px') ? parseFloat(cap) : Infinity));
    const narrowest = parseFloat(getComputedStyle(frame).getPropertyValue('--doc-narrowest')) * rootFontPx();
    return { narrowest: Math.min(widest, Math.round(narrowest)), widest };
}

/** The one place that sets a box's width, so the presets always say what the box is.
    @param {string} preset - A key of WIDTHS, or '' for a width of the visitor's own. */
function setBoxWidth(example, preset, size = WIDTHS[preset].size) {
    example.preview.style.inlineSize = size;
    for (const input of example.widthInputs) {
        input.checked = input.value === preset;
    }
    describe(example);
}

/** Gives a box a width of its own, within its limits. All the way out is Full, which goes on following the page. */
function resizeBox(example, px) {
    const { narrowest, widest } = boxLimits(example.preview);
    const width = Math.round(Math.min(widest, Math.max(narrowest, px)));
    // At the widest it goes on: a box as wide as there is room for now still has to become Full
    if (width === boxWidthPx(example.preview) && width < widest) {
        return;
    }
    if (width === widest) {
        setBoxWidth(example, 'full');
    } else {
        setBoxWidth(example, '', `${width}px`);
    }
}

/** Puts a handle on the preview's end edge, for the mouse, touch, pen and keyboard. */
function addResizeHandle(example, title) {
    const { preview, id } = example;
    const frame = document.createElement('div');
    frame.className = 'doc-frame';
    preview.before(frame);
    preview.id ||= `doc-preview-${id}`;
    const handle = document.createElement('div');
    handle.className = 'doc-resize';
    handle.tabIndex = 0;
    handle.setAttribute('role', 'separator');
    handle.setAttribute('aria-orientation', 'vertical');
    handle.setAttribute('aria-label', `Width of the ${title} preview`);
    handle.setAttribute('aria-controls', preview.id);
    frame.append(preview, handle);

    // Right to left, the end edge is on the left, so leftward is wider
    const towardEnd = () => (getComputedStyle(frame).direction === 'rtl' ? -1 : 1);
    let drag = null;
    handle.addEventListener('pointerdown', (event) => {
        if (!event.isPrimary || event.button !== 0) {
            return;
        }
        event.preventDefault(); // no text selection while dragging
        handle.focus({ preventScroll: true });
        handle.setPointerCapture(event.pointerId);
        drag = {
            pointer: event.pointerId,
            x: event.clientX,
            y: event.clientY,
            width: boxWidthPx(preview),
            // What a cancelled drag puts back
            preset: example.widthInputs.find((input) => input.checked)?.value ?? '',
            size: preview.style.inlineSize
        };
    });
    handle.addEventListener('pointermove', (event) => {
        if (event.pointerId !== drag?.pointer) {
            return;
        }
        if (!event.buttons) {
            endDrag(); // the button was let go where the page couldn't hear it
            return;
        }
        const sideways = event.clientX - drag.x;
        example.isDragging ||= Math.abs(sideways) >= DRAG_START_PX && Math.abs(sideways) > Math.abs(event.clientY - drag.y);
        if (example.isDragging) {
            resizeBox(example, drag.width + sideways * towardEnd());
        }
    });
    // The browser took the gesture over, to scroll the page for one
    handle.addEventListener('pointercancel', (event) => {
        if (event.pointerId === drag?.pointer && example.isDragging) {
            setBoxWidth(example, drag.preset, drag.size);
        }
        endDrag();
    });
    handle.addEventListener('lostpointercapture', () => endDrag());
    function endDrag() {
        drag = null;
        example.isDragging = false;
        describe(example); // the handle's own values waited for this
    }
    handle.addEventListener('keydown', (event) => {
        if (event.altKey || event.ctrlKey || event.metaKey) {
            return;
        }
        const width = boxWidthPx(preview);
        const { narrowest, widest } = boxLimits(preview);
        const step = (event.shiftKey ? LEAP_PX : STEP_PX) * towardEnd();
        const asked = {
            ArrowRight: width + step,
            ArrowLeft: width - step,
            PageUp: width + LEAP_PX,
            PageDown: width - LEAP_PX,
            Home: narrowest,
            End: widest
        }[event.key];
        if (asked !== undefined) {
            event.preventDefault();
            resizeBox(example, asked);
        }
    });
    example.handle = handle;
    // The frame too: it sets the widest, even when the box has a width of its own
    const observer = new ResizeObserver(() => describe(example));
    observer.observe(frame);
    observer.observe(preview);
    describe(example); // a separator needs its value from the start, before the observer's first turn
}

/** Says the box's width in the line under the choices, and on the handle. While it is dragged only
    the line follows: a screen reader may speak every change of the handle's value. */
function describe(example) {
    const { preview, handle, readout, content, states } = example;
    if (!readout) {
        return;
    }
    const px = boxWidthPx(preview);
    const rem = (px / rootFontPx()).toFixed(1);
    const box = `Box: ${px} px (${rem}rem) wide.`;
    readout.textContent = states.length ? `Content: ${LABELS[content]}. ${box}` : box;
    if (handle && !example.isDragging) {
        const { narrowest, widest } = boxLimits(preview);
        handle.setAttribute('aria-valuemin', String(narrowest));
        handle.setAttribute('aria-valuemax', String(widest));
        handle.setAttribute('aria-valuenow', String(px));
        handle.setAttribute('aria-valuetext', `${px} pixels`);
    }
}

/* In a narrow box only the part's own row and Content stay out, so the example
   isn't a screen of buttons away. The rest moves into More options. */
const NARROW_REM = 34;

/** @param {HTMLElement} holder - The choices of one example. @param {string} id */
function foldWhenNarrow(holder, id) {
    const tools = holder.querySelector('.doc-tools');
    const folded = holder.querySelector('.doc-more > .doc-tools');
    const extras = [tools.querySelector(`[name="doc-width-${id}"]`)?.closest('fieldset'), tools.querySelector('.doc-order')].filter(Boolean);
    if (!folded || !extras.length) {
        return;
    }
    const place = () => {
        const narrow = holder.clientWidth < NARROW_REM * rootFontPx();
        if (narrow === (extras[0].parentElement === folded)) {
            return;
        }
        const had = /** @type {HTMLElement} */ (document.activeElement);
        if (narrow) {
            folded.prepend(...extras);
        } else {
            tools.append(...extras);
        }
        // Moving an element drops its focus, so give it back where the visitor can see it
        if (extras.some((extra) => extra.contains(had))) {
            holder.querySelector('details').open ||= narrow;
            had.focus({ preventScroll: true });
        }
    };
    place();
    new ResizeObserver(() => requestAnimationFrame(place)).observe(holder);
}

for (const example of examples) {
    const { element, preview, states, id, controls } = example;
    if (!preview) {
        continue;
    }
    setUpForm(preview, 'normal');
    // Links in a preview are only for show: none of them leaves the page or moves it
    preview.addEventListener('click', (event) => {
        if (event.target.closest('a[href]')) {
            event.preventDefault();
        }
    });
    const holder = element.querySelector('.doc-states');
    const sizable = !FIXED.has(id);
    if (!holder || (!states.length && !sizable && !controls.length)) {
        continue;
    }
    const title = element.querySelector('h3')?.textContent.trim() || 'this example';
    const groups = [];
    // The part's own controls first: they show what makes it good
    const controlGroup = (control) =>
        choiceGroup(
            control.label,
            title,
            `doc-play-${id}-${controls.indexOf(control)}`,
            control.options.map(([label], i) => [String(i), label]) // each choice by its place in the list
        );
    groups.push(...controls.filter((control) => !control.more).map(controlGroup));
    // Less common controls, and the direction every part must handle, wait behind More options
    const more = controls.filter((control) => control.more).map(controlGroup);
    // On a page that shows one example at a time, the choices every example has wait there too
    const shared = element.dataset.docTopic ? more : groups;
    if (states.length) {
        shared.push(
            choiceGroup(
                'Content',
                title,
                `doc-state-${id}`,
                ['normal', ...states].map((name) => [name, LABELS[name]])
            )
        );
    }
    if (sizable) {
        groups.push(
            choiceGroup(
                'Box width',
                title,
                `doc-width-${id}`,
                Object.entries(WIDTHS).map(([value, { label }]) => [value, label])
            )
        );
    }
    if (sizable && !ORDERED.has(id) && items(preview)?.children.length > 1) {
        shared.push(
            `<div class="doc-order"><span class="doc-order-label">Order</span><button type="button" class="dp-button dp-button--plain" data-doc-shuffle>Shuffle<span class="dp-hidden"> ${escape(title)}</span></button></div>`
        );
    }
    if (sizable) {
        more.push(
            choiceGroup('Direction', title, `doc-dir-${id}`, [
                ['', 'Left to right'],
                ['rtl', 'Right to left']
            ])
        );
    }
    const moreBox = more.length ? `<details class="doc-more"><summary>More options</summary><div class="doc-tools">${more.join('')}</div></details>` : '';
    holder.innerHTML = `<div class="doc-tools">${groups.join('')}</div>${moreBox}${sizable ? '<p class="doc-readout" data-doc-readout></p>' : ''}`;
    holder.hidden = false;
    foldWhenNarrow(holder, id);
    example.content = 'normal';
    example.readout = holder.querySelector('[data-doc-readout]');

    const shuffler = holder.querySelector('[data-doc-shuffle]');
    // One item can't change order, so Shuffle waits until there are more
    const updateShuffler = () => shuffler && (shuffler.disabled = !(items(preview)?.children.length > 1));

    holder.addEventListener('change', ({ target }) => {
        if (target.name === `doc-state-${id}`) {
            example.content = target.value;
            render(example, target.value);
            updateShuffler();
            dp.announce(`Showing: ${LABELS[target.value]}${target.value === 'loading' ? ' (preview paused)' : ''}`);
        } else if (target.name.startsWith(`doc-play-${id}-`)) {
            useControl(example, Number(target.name.slice(`doc-play-${id}-`.length)), Number(target.value));
        } else if (target.name === `doc-dir-${id}`) {
            // Only the preview turns: dir belongs on your page's <html>, not in the part
            if (target.value) {
                preview.dir = target.value;
            } else {
                preview.removeAttribute('dir');
            }
        } else if (target.name === `doc-width-${id}`) {
            setBoxWidth(example, target.value); // the radio says its own label, so nothing is announced
        }
        describe(example);
    });
    shuffler?.addEventListener('click', () => {
        shuffle(items(preview));
        dp.announce('The items are in a new order');
    });

    if (sizable) {
        preview.dataset.docSizable = '';
        example.widthInputs = [...holder.querySelectorAll(`[name="doc-width-${id}"]`)];
        addResizeHandle(example, title);
    }
}

/* ---------- One example at a time ----------
   The examples in a [data-doc-topics] each have a short name (data-doc-topic) and,
   where a layout says something, the boxes of a small drawing (data-doc-shape).
   The script puts a row of choices on top and shows the example that is chosen.
   A set of one needs no choice. Without the script they follow each other. */
const DRAWING = { width: 48, height: 30, columns: 6, gap: 2 };

/** Draws a layout. @param {string} shape - Its boxes, "x,y,width,height" each, in columns and rows */
function drawShape(shape) {
    const boxes = shape.split(' ').map((box) => box.split(',').map(Number));
    const rows = Math.max(...boxes.map(([, y, , height]) => y + height));
    const [column, row] = [DRAWING.width / DRAWING.columns, DRAWING.height / rows];
    const rects = boxes.map(
        ([x, y, width, height]) =>
            `<rect x="${x * column + DRAWING.gap / 2}" y="${y * row + DRAWING.gap / 2}" width="${width * column - DRAWING.gap}" height="${height * row - DRAWING.gap}" rx="1.5"/>`
    );
    return `<svg viewBox="0 0 ${DRAWING.width} ${DRAWING.height}" aria-hidden="true">${rects.join('')}</svg>`;
}

/** Scrolls a row, and nothing else, to an item of it that is out of sight. */
function scrollRowTo(row, item) {
    const [box, own] = [row, item].map((element) => element.getBoundingClientRect());
    if (own.left < box.left || own.right > box.right) {
        row.scrollLeft += own.left + own.width / 2 - (box.left + box.width / 2);
    }
}

/** Shows one example and hides the others beside it. @param {HTMLElement} topic */
function showTopic(topic) {
    for (const other of topic.parentElement.querySelectorAll('[data-doc-topic]')) {
        other.hidden = other !== topic;
    }
    // Hiding loses where a row had been swiped to, such as the chosen tab of a long row of tabs
    for (const tab of topic.querySelectorAll('[role="tab"][aria-selected="true"]')) {
        scrollRowTo(tab.closest('[role="tablist"]'), tab);
    }
    const input = topic.parentElement.querySelector(`.doc-picker input[value="${topic.dataset.docExample}"]`);
    if (!input) {
        return; // the only example: there is no row of choices
    }
    input.checked = true;
    scrollRowTo(input.closest('.dp-choices'), input.closest('.dp-choice')); // on a phone the choices are a row to swipe
}

for (const [index, set] of document.querySelectorAll('[data-doc-topics]').entries()) {
    const topics = [...set.querySelectorAll('[data-doc-topic]')];
    if (topics.length < 2) {
        continue;
    }
    const choices = topics.map(
        ({ dataset }) =>
            `<label class="dp-choice"><input type="radio" name="doc-topic-${index}" value="${escape(dataset.docExample)}"><span>${dataset.docShape ? drawShape(dataset.docShape) : ''}${escape(dataset.docTopic)}</span></label>`
    );
    topics[0].insertAdjacentHTML(
        'beforebegin',
        `<fieldset class="doc-picker"><legend class="dp-hidden">Example to show</legend><div class="dp-choices">${choices.join('')}</div></fieldset>`
    );
    set.querySelector('.doc-picker').addEventListener('change', ({ target }) => {
        const topic = topics.find(({ dataset }) => dataset.docExample === target.value);
        showTopic(topic);
        // So the address opens this one again. The state stays: tabs keep their place for Back in it.
        history.replaceState(history.state, '', `#${topic.querySelector('h3').id}`);
    });
    showTopic(topics[0]);
    addEventListener('popstate', () => location.hash || showTopic(topics[0])); // Back to the page as it opened
}

/* On a phone the choices say enough, and the example comes sooner. The heading
   stays for screen readers and for links. */
const phone = matchMedia('(max-width: 39.99rem)');
const nameExamples = () => {
    for (const heading of document.querySelectorAll('.doc-stage-head h2')) {
        heading.classList.toggle('dp-hidden', phone.matches);
    }
};
phone.addEventListener('change', nameExamples);
nameExamples();

/** Opens what an address points into: the example that is hidden, or the fold that is closed.
    @param {string} hash @returns {Element | null} The element with that id, if it was out of sight */
function reveal(hash) {
    const target = document.getElementById(hash.slice(1));
    const topic = target?.closest('[data-doc-topic]');
    const fold = target?.closest('.doc-lookup');
    const wasHidden = Boolean(topic?.hidden || (fold && !fold.open));
    if (topic) {
        showTopic(topic);
    }
    if (fold) {
        fold.open = true;
    }
    return wasHidden ? target : null;
}
reveal(location.hash);
// Before the browser jumps to a link on this page, also to one it has jumped to before
document.addEventListener('click', ({ target }) => {
    const link = target.closest('a[href^="#"]');
    if (link && !link.closest('[data-doc-preview]')) {
        reveal(link.hash);
    }
});
// A typed address, Back and Forward: a browser can't scroll to what was hidden when it looked
addEventListener('popstate', () => reveal(location.hash)?.scrollIntoView({ behavior: 'instant' }));

/* ---------- On this page: mark the section being read ---------- */
const rail = document.querySelector('.doc-rail');
if (rail) {
    const sections = [...rail.querySelectorAll('a')]
        .map((link) => ({ link, heading: document.getElementById(link.hash.slice(1)) }))
        .filter((section) => section.heading);
    let marked;
    /** Where a heading comes to rest after a jump to it, in px from the top of the window. */
    const restingLine = (heading) =>
        (parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0) + (parseFloat(getComputedStyle(heading).scrollMarginTop) || 0) + 8;
    const mark = () => {
        // The last heading that has reached its resting line is the one being read
        let current = sections.filter(({ heading }) => heading.getBoundingClientRect().top <= restingLine(heading)).pop() ?? sections[0];
        // At the end of the page the last headings can't scroll up that far
        if (innerHeight + scrollY >= document.documentElement.scrollHeight - 2) {
            const asked = sections.find(({ link }) => link.hash === location.hash);
            current = asked && asked.heading.getBoundingClientRect().top >= 0 ? asked : sections[sections.length - 1];
        }
        if (current === marked) {
            return;
        }
        marked?.link.removeAttribute('aria-current');
        current.link.setAttribute('aria-current', 'location');
        marked = current;
        // A long rail scrolls on its own, so keep the mark in view without moving the page
        const box = rail.getBoundingClientRect();
        const link = current.link.getBoundingClientRect();
        if (link.top < box.top || link.bottom > box.bottom) {
            rail.scrollTop += link.top - box.top - box.height / 2;
        }
    };
    let queued = false;
    const queueMark = () => {
        if (!queued && sections.length) {
            queued = true;
            requestAnimationFrame(() => {
                queued = false;
                mark();
            });
        }
    };
    addEventListener('scroll', queueMark, { passive: true });
    for (const name of ['hashchange', 'resize', 'load']) {
        addEventListener(name, queueMark);
    }
    document.addEventListener('dp:settings', queueMark); // the text size moves the headings
    queueMark();
}

/* The choices above the examples push the page down after the browser has
   jumped to an address such as button.html#slots, so jump again */
addEventListener('load', () => {
    if (location.hash && performance.getEntriesByType('navigation')[0]?.type === 'navigate') {
        document.getElementById(location.hash.slice(1))?.scrollIntoView({ behavior: 'instant' });
    }
});

/* ---------- Search every page, heading and public name ---------- */
const MOST_OF_A_KIND = 30;
/** A query written like a name asks for names first */
const NAME_START = /^(dp-|dp\.|data-|--)/;
/** Only the start that names share asks for the list of the names that begin so */
const BARE_START = /^(--(dp-)?|data-(dp-)?|dp-)$/;

/** Text as the search compares it: one case, and spaces and hyphens alike, so 'card-side' is 'card side'. */
const normalize = (text) =>
    text
        .toLowerCase()
        .replace(/[\s-]+/g, ' ')
        .trim();

/** An entry ready to compare. @param {string} found - The words it can be found by. */
const makeEntry = (entry, found) => ({ ...entry, text: normalize(entry.title), words: normalize(found) });

const pageEntries = searchIndex.map((page) => {
    // Other words for the page, found but never shown. Each has a space before it, so ' com' finds only words that start with it
    const also = ` ${normalize((page.also ?? []).join(' '))}`;
    return makeEntry({ title: page.title, context: page.group, address: page.file, headings: page.headings, also }, `${page.title} ${page.group}`);
});
const headingEntries = searchIndex.flatMap((page) =>
    page.headings.map(([anchor, heading]) => makeEntry({ title: heading, context: page.title, address: `${page.file}#${anchor}` }, `${heading} ${page.title}`))
);
const nameEntries = names.map(([name, description, address]) => {
    const plain = normalize(name.replace(/^(data-dp-|--dp-|dp-)/, '')); // 'card side' for dp-card--side
    // A name is found by itself, not by its description, which would match nearly anything
    return makeEntry({ title: name, context: description, address, plain }, `${name} ${plain}`);
});

/** How well a page or heading answers, lower is better: its title starts with the query, or holds it,
    or a page's other words do, or none of those. */
function rankTitle(entry, query) {
    if (entry.text.startsWith(query)) return 0;
    if (entry.text.includes(query)) return 1;
    return entry.also?.includes(` ${query}`) ? 2 : 3;
}

/** The same for a name. @param {string} typed - As typed, which tells --dp-bend from dp-bend. */
function rankName(entry, typed, query) {
    const title = entry.title.toLowerCase();
    if (title === typed) return 0;
    if (entry.text === query || entry.plain === query) return 1;
    if (title.startsWith(typed)) return 2;
    return entry.text.startsWith(query) || entry.plain.startsWith(query) ? 3 : 4;
}

/** Whether every term is a whole word of the entry: 'side' is not one of 'Sidebar'. */
const saysEvery = (entry, terms) => {
    const words = entry.words.split(/[^a-z0-9]+/);
    return terms.every((term) => words.includes(term));
};

/** A page found by one word of its title opens at the heading about that word, and says so:
    'gallery' opens the Gallery heading of 'List, table, gallery'. */
function openAtHeading(page, query) {
    const [anchor, heading] = page.headings.find(([, text]) => normalize(text) === query) ?? [];
    return anchor && page.text !== query ? { ...page, context: `${page.context}: ${heading}`, address: `${page.address}#${anchor}` } : page;
}

/**
 * The entries that hold every word typed, pages, headings and names each with
 * their own limit, so one kind never pushes another out. With nothing typed, the pages.
 * @param {string} typed
 */
function findEntries(typed) {
    const raw = typed.trim().toLowerCase();
    const query = normalize(typed);
    // All of them: with one kind in the list, there is nothing for a limit to keep in view
    if (BARE_START.test(raw)) {
        return nameEntries.filter((entry) => entry.title.startsWith(raw));
    }
    if (!query) {
        return pageEntries;
    }
    const terms = query.split(' ');
    const findBest = (entries, rank) =>
        entries
            .filter((entry) => terms.every((term) => entry.words.includes(term) || entry.also?.includes(` ${term}`)))
            .sort((a, b) => rank(a) - rank(b))
            .slice(0, MOST_OF_A_KIND);
    const [pages, headings] = [pageEntries, headingEntries].map((entries) => findBest(entries, (entry) => rankTitle(entry, query)));
    const places = [...pages.map((page) => openAtHeading(page, query)), ...headings];
    const found = findBest(nameEntries, (entry) => rankName(entry, raw, query));
    if (NAME_START.test(raw)) {
        return [...found, ...places];
    }
    const exact = found.filter((entry) => entry.plain === query);
    const others = found.filter((entry) => entry.plain !== query);
    // 'card side' means the class, unless a page or heading really says both words:
    // then the class comes after the matching pages, before their headings
    if (!places.some((entry) => saysEvery(entry, terms))) {
        return [...exact, ...places, ...others];
    }
    return [...places.slice(0, pages.length), ...exact, ...places.slice(pages.length), ...others];
}

/** Goes to a result. On this page it also moves focus to the heading, so the next Tab starts there. */
function visit(address) {
    const url = new URL(address, location.href);
    const heading = url.pathname === location.pathname && url.hash && document.getElementById(url.hash.slice(1));
    if (!heading) {
        location.assign(url);
        return;
    }
    history.pushState(null, '', url.hash);
    reveal(url.hash);
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
    heading.scrollIntoView();
    dispatchEvent(new HashChangeEvent('hashchange'));
}

/** Makes the search dialog. Result text goes in as text, never as markup. */
function makeSearch() {
    const dialog = document.createElement('dialog');
    dialog.className = 'doc-search';
    dialog.setAttribute('aria-label', 'Search the docs');
    dialog.innerHTML = `<div class="doc-search-box">
        <div class="doc-search-head">
            <input type="text" inputmode="search" enterkeyhint="go" autocomplete="off" autocapitalize="off" spellcheck="false"
                role="combobox" aria-label="Search pages, headings and names" aria-expanded="true" aria-controls="doc-search-results" aria-autocomplete="list" placeholder="Search the docs">
            <button type="button" class="dp-button dp-button--plain dp-button--small">Close</button>
        </div>
        <p class="doc-search-count" role="status"></p>
        <ul id="doc-search-results" role="listbox" aria-label="Results" tabindex="-1"></ul>
    </div>`;
    const input = dialog.querySelector('input');
    const list = dialog.querySelector('ul');
    const count = dialog.querySelector('.doc-search-count');
    let results = [];
    let active = 0;

    const select = (index) => {
        active = index;
        [...list.children].forEach((option, i) => option.setAttribute('aria-selected', String(i === active)));
        const option = list.children[active];
        if (option) {
            input.setAttribute('aria-activedescendant', option.id);
            option.scrollIntoView({ block: 'nearest' });
        } else {
            input.removeAttribute('aria-activedescendant');
        }
    };
    const show = () => {
        results = findEntries(input.value);
        list.replaceChildren(
            ...results.map((entry, i) => {
                const option = document.createElement('li');
                option.id = `doc-search-result-${i}`;
                option.setAttribute('role', 'option');
                const isName = entry.plain !== undefined;
                option.className = isName ? 'doc-search-name' : '';
                const title = document.createElement(isName ? 'code' : 'span');
                if (isName) {
                    title.dir = 'ltr';
                }
                title.textContent = entry.title;
                const context = document.createElement('small');
                context.textContent = entry.context;
                option.append(title, ' ', context);
                return option;
            })
        );
        count.textContent = results.length === 1 ? '1 result' : results.length ? `${results.length} results` : 'No results. Try a shorter word.';
        select(0);
    };
    const choose = (index) => {
        const entry = results[index];
        if (entry) {
            dialog.returnValue = entry.address;
            dialog.close();
        }
    };

    input.addEventListener('input', show);
    input.addEventListener('keydown', (event) => {
        if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && results.length) {
            event.preventDefault();
            select((active + (event.key === 'ArrowDown' ? 1 : results.length - 1)) % results.length);
        } else if (event.key === 'Enter' && !event.isComposing) {
            event.preventDefault();
            choose(active);
        }
    });
    const optionOf = (event) => [...list.children].indexOf(event.target.closest('[role="option"]'));
    list.addEventListener('pointermove', (event) => optionOf(event) >= 0 && optionOf(event) !== active && select(optionOf(event)));
    list.addEventListener('click', (event) => choose(optionOf(event)));
    dialog.querySelector('button').addEventListener('click', () => dialog.close());
    // The box fills the dialog, so a click on the dialog itself is a click outside it
    dialog.addEventListener('click', (event) => event.target === dialog && dialog.close());
    dialog.addEventListener('close', () => {
        const address = dialog.returnValue;
        if (address) {
            visit(address);
        }
    });
    document.body.append(dialog);

    return () => {
        const opener = /** @type {HTMLElement} */ (document.activeElement);
        dialog.returnValue = '';
        input.value = '';
        dialog.showModal();
        show();
        input.focus();
        // Not every browser gives focus back by itself
        dialog.addEventListener('close', () => !dialog.returnValue && opener.focus({ preventScroll: true }), { once: true });
    };
}

const searchButton = document.querySelector('[data-doc-search-open]');
if (searchButton) {
    const onMac = /Mac|iPhone|iPad/.test(navigator.platform);
    let openSearch;
    const open = () => {
        openSearch ??= makeSearch();
        const dialog = document.querySelector('.doc-search');
        if (!dialog.open) {
            openSearch();
        }
    };
    searchButton.querySelector('kbd').textContent = onMac ? '\u2318 K' : 'Ctrl K';
    searchButton.setAttribute('aria-keyshortcuts', onMac ? 'Meta+K' : 'Control+K');
    searchButton.hidden = false;
    searchButton.addEventListener('click', open);
    addEventListener('keydown', (event) => {
        if (event.key.toLowerCase() === 'k' && (onMac ? event.metaKey : event.ctrlKey) && !event.altKey && !event.shiftKey) {
            event.preventDefault();
            const dialog = /** @type {HTMLDialogElement | null} */ (document.querySelector('.doc-search'));
            if (dialog?.open) {
                dialog.close();
            } else {
                open();
            }
        }
    });
}

/* ---------- The switches: example colors on the page, version and light or dark in the top bar ---------- */
const bar = document.querySelector('[data-doc-bar]');
const switches = document.querySelector('[data-doc-switches]');
const usual = { theme: 'fig', version: 'basic', look: '' };
const chosen = (name) => dp.settings.get(name) || usual[name];
const sync = () => {
    for (const input of bar?.querySelectorAll('input') ?? []) {
        input.checked = chosen(input.name.slice(4)) === input.value;
    }
    for (const select of switches?.querySelectorAll('select') ?? []) {
        select.value = chosen(select.dataset.docSetting);
    }
};
bar?.addEventListener('change', ({ target }) => dp.settings.set({ [target.name.slice(4)]: target.value }));
switches?.addEventListener('change', ({ target }) => dp.settings.set({ [target.dataset.docSetting]: target.value }));
for (const part of [bar, switches]) {
    if (part) {
        part.hidden = false;
    }
}
document.addEventListener('dp:settings', sync);
sync();

/* ---------- The examples wear the theme ----------
   The pages keep the portfolio's colors (site/site.css). The theme picked in the
   bar or the panel goes on each example, so only the examples change. */
const previews = document.querySelectorAll('[data-doc-preview]');
const dress = () => {
    const theme = dp.settings.get('theme') || 'fig';
    for (const preview of previews) {
        preview.dataset.dpTheme = theme;
    }
};
document.addEventListener('dp:settings', dress);
dress();

/* ---------- Side by side on the start page ---------- */
const frames = document.querySelectorAll('iframe[data-doc-frame]');
if (frames.length) {
    const update = () => {
        for (const frame of frames) {
            const query = new URLSearchParams({ version: frame.dataset.docFrame, theme: dp.settings.get('theme') || 'fig' });
            if (dp.settings.get('look')) {
                query.set('look', dp.settings.get('look'));
            }
            const address = `sample.html?${query}`;
            if (frame.getAttribute('src') !== address) {
                frame.setAttribute('src', address);
            }
        }
    };
    document.addEventListener('dp:settings', update);
    update();
}

/* ---------- Loading page: the request demo ---------- */
const region = document.getElementById('demo-region');
if (region) {
    const row = (item) => {
        const li = document.createElement('li');
        li.className = 'dp-list-item';
        for (const [tag, className, text] of [
            ['h3', 'dp-list-title', item.name],
            ['p', 'dp-list-text', item.note],
            ['p', 'dp-list-end', item.price]
        ]) {
            const part = document.createElement(tag);
            part.className = className;
            part.textContent = text;
            li.append(part);
        }
        return li;
    };
    const modes = {
        normal: (signal) => dp.fetchJson('menu.json', signal),
        slow: async (signal) => {
            await wait(2500, signal); // added by this demo, not by Depth UI
            return dp.fetchJson('menu.json', signal);
        },
        empty: async (signal) => {
            await dp.fetchJson('menu.json', signal);
            return []; // the demo pretends the answer was an empty list
        },
        error: async (signal) => {
            await dp.fetchJson('menu.json', signal);
            throw new Error('The demo makes this request fail on purpose');
        }
    };
    const run = (mode) =>
        dp.fill(region, {
            name: 'the sample menu',
            source: modes[mode],
            skeleton: () => dp.skeletons.list(4),
            render: (data) => {
                const list = document.createElement('ul');
                list.className = 'dp-list';
                list.append(...data.map(row));
                return list;
            }
        });
    document.querySelectorAll('[data-doc-mode]').forEach((button) => {
        button.disabled = false;
        button.addEventListener('click', () => run(button.dataset.docMode));
    });
}

/* ---------- Loading page: ready-made skeletons ---------- */
const stage = document.querySelector('[data-doc-skeleton-stage]');
if (stage) {
    const KINDS = {
        hero: ['dp.skeletons.hero()', () => dp.skeletons.hero()],
        cards: ['dp.skeletons.cards(3)', () => dp.skeletons.cards(3)],
        list: ['dp.skeletons.list(4)', () => dp.skeletons.list(4)],
        table: ['dp.skeletons.table(4, 3)', () => dp.skeletons.table(4, 3)],
        form: ['dp.skeletons.form(3)', () => dp.skeletons.form(3)],
        nav: ['dp.skeletons.nav(4)', () => dp.skeletons.nav(4)],
        gallery: ['dp.skeletons.gallery(6)', () => dp.skeletons.gallery(6)]
    };
    const show = (kind) => {
        const [call, make] = KINDS[kind];
        const node = make();
        stage.replaceChildren(node);
        document.getElementById('doc-skeleton-call').textContent =
            `import * as dp from 'https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/js/depth-ui.js';\n\ndp.fill(region, {\n    source: (signal) => dp.fetchJson('menu.json', signal),\n    skeleton: () => ${call}\n});`;
        document.getElementById('doc-skeleton-html').textContent = pretty(node);
    };
    const chooser = document.querySelector('[data-doc-skeleton-choice]');
    chooser.hidden = false;
    chooser.addEventListener('change', ({ target }) => show(target.value));
    show('cards');
}
