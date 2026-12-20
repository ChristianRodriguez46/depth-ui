/* Shared script for the help pages. It does five things:
   1. writes each code block from the preview next to it, so they cannot differ;
   2. gives each example its buttons for states (long text, one item, loading ...);
   3. wires the Copy buttons;
   4. wires the bar for theme, version and light or dark;
   5. runs the demos on the loading page. */
import { start, set, get, load, getJson, skeletons, form, say } from '../dist/js/depth-ui.js';
import { startNav } from '../dist/js/nav.js';
import { watchPicture } from '../dist/js/effects/object.js';

/* ---------- Code from markup ---------- */
const EMPTY = /\s(required|hidden|disabled|checked|popover|novalidate|selected|open|autofocus|readonly|multiple|data-[a-z-]+)=""/g;

/** Takes the markup of a preview and makes it fit to show: no doc- helpers, no
    empty values, indentation taken back to the left edge. */
function tidy(html) {
    const lines = html
        .replace(/\s+data-doc-[a-z-]+(="[^"]*")?/g, '')
        .replace(EMPTY, ' $1')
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

const examples = [...document.querySelectorAll('[data-doc-example]')].map((element) => {
    const preview = element.querySelector('[data-doc-preview]');
    return {
        element,
        preview,
        id: element.dataset.docExample,
        source: preview ? preview.innerHTML : '',
        states: (element.dataset.docStates || '').split(' ').filter(Boolean)
    };
});

for (const { element, preview, source } of examples) {
    const code = element.querySelector('[data-doc-code] code');
    if (preview && code) {
        code.textContent = tidy(source);
    }
}

/* ---------- Start the library ---------- */
start({ panel: { versions: true } });

/* ---------- Copy ---------- */
const say2 = (text) => {
    say('');
    setTimeout(() => say(text), 60);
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

document.querySelectorAll('[data-doc-copy]').forEach((button) => {
    button.hidden = false;
    button.addEventListener('click', async () => {
        const pre = button.closest('.doc-code').querySelector('pre');
        const label = button.dataset.label || (button.dataset.label = button.textContent);
        if (await copy(pre.textContent)) {
            button.textContent = 'Copied';
            say2('Copied');
        } else {
            getSelection().selectAllChildren(pre);
            button.textContent = 'Selected';
            say2('Could not copy. The code is selected, press Control and C.');
        }
        clearTimeout(button.timer);
        button.timer = setTimeout(() => {
            button.textContent = label;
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
    '.dp-choice span',
    '.dp-state-title',
    '.dp-state-text',
    '.dp-table td',
    '.dp-table th'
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

function fill(element) {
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
    form(element, { send, sent: 'This is a sample form, so nothing was sent.' });
    if (FORM_STATES.includes(mode)) {
        const had = document.activeElement;
        if (mode !== 'error') {
            fill(element);
        }
        element.requestSubmit();
        if (had?.closest('.doc-states')) {
            had.focus({ preventScroll: true });
        }
    }
}

function prepare(example, fresh) {
    const { preview } = example;
    if (fresh) {
        preview.querySelectorAll('.dp-object').forEach(watchPicture);
    }
    preview.querySelectorAll('.dp-nav').forEach((nav) => startNav(nav));
}

function render(example, name) {
    const { preview } = example;
    // In Rendered, live objects are stopped before their element goes, and start again after
    const flip = get('version') === 'rendered' && /data-dp-(sway|knot)/.test(example.source);
    if (flip) {
        set({ version: 'basic' });
    }
    preview.removeAttribute('data-dp-state');
    preview.removeAttribute('aria-busy');
    preview.inert = false;
    preview.innerHTML = example.source;
    prepare(example, true);
    setUpForm(preview, name);
    STATES[name]?.(preview, example);
    document.dispatchEvent(new CustomEvent('dp:settings')); // themed pictures
    if (flip) {
        set({ version: 'rendered' });
    }
}

for (const example of examples) {
    const { element, preview, states, id } = example;
    if (!preview) {
        continue;
    }
    prepare(example, false);
    setUpForm(preview, 'normal');
    // Links in a preview are only for show
    preview.addEventListener('click', (event) => {
        if (event.target.closest('a[href^="#"]')) {
            event.preventDefault();
        }
    });
    const holder = element.querySelector('.doc-states');
    if (!holder || !states.length) {
        continue;
    }
    const names = ['normal', ...states];
    holder.innerHTML = `<fieldset><legend>See each state</legend><div class="dp-choices">${names
        .map(
            (name, i) => `
        <label class="dp-choice"><input type="radio" name="doc-state-${id}" value="${name}"${i ? '' : ' checked'}><span>${LABELS[name]}</span></label>`
        )
        .join('')}
    </div></fieldset>`;
    holder.hidden = false;
    holder.addEventListener('change', ({ target }) => {
        render(example, target.value);
        say(`Showing: ${LABELS[target.value]}`);
    });
}

/* ---------- The bar ---------- */
const bar = document.querySelector('[data-doc-bar]');
if (bar) {
    bar.hidden = false;
    const usual = { theme: 'fig', version: 'basic', look: '' };
    const sync = () => {
        for (const input of bar.querySelectorAll('input')) {
            const name = input.name.slice(4);
            input.checked = (get(name) || usual[name]) === input.value;
        }
    };
    bar.addEventListener('change', ({ target }) => set({ [target.name.slice(4)]: target.value }));
    document.addEventListener('dp:settings', sync);
    sync();
}

/* ---------- Side by side on the start page ---------- */
const frames = document.querySelectorAll('iframe[data-doc-frame]');
if (frames.length) {
    const update = () => {
        for (const frame of frames) {
            const query = new URLSearchParams({ version: frame.dataset.docFrame, theme: get('theme') || 'fig' });
            if (get('look')) {
                query.set('look', get('look'));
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
        normal: (signal) => getJson('menu.json', signal),
        slow: async (signal) => {
            await wait(2500, signal); // added by this demo, not by Depth UI
            return getJson('menu.json', signal);
        },
        empty: async (signal) => {
            await getJson('menu.json', signal);
            return []; // the demo pretends the answer was an empty list
        },
        error: async (signal) => {
            await getJson('menu.json', signal);
            throw new Error('The demo makes this request fail on purpose');
        }
    };
    const run = (mode) =>
        load(region, {
            name: 'the sample menu',
            fetch: modes[mode],
            skeleton: () => skeletons.list(4),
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
        hero: ['skeletons.hero()', () => skeletons.hero()],
        cards: ['skeletons.cards(3)', () => skeletons.cards(3)],
        list: ['skeletons.list(4)', () => skeletons.list(4)],
        table: ['skeletons.table(4, 3)', () => skeletons.table(4, 3)],
        form: ['skeletons.form(3)', () => skeletons.form(3)],
        nav: ['skeletons.nav(4)', () => skeletons.nav(4)],
        gallery: ['skeletons.gallery(6)', () => skeletons.gallery(6)]
    };
    const show = (kind) => {
        const [call, make] = KINDS[kind];
        const node = make();
        stage.replaceChildren(node);
        document.getElementById('doc-skeleton-call').textContent =
            `import { load, skeletons } from 'https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.2/dist/js/depth-ui.js';\n\nload(region, {\n    fetch: (signal) => getJson('menu.json', signal),\n    skeleton: () => ${call}\n});`;
        document.getElementById('doc-skeleton-html').textContent = pretty(node);
    };
    const chooser = document.querySelector('[data-doc-skeleton-choice]');
    chooser.hidden = false;
    chooser.addEventListener('change', ({ target }) => show(target.value));
    show('cards');
}
