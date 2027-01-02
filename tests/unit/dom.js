/* A small page for the unit tests: elements, text, attributes, simple
   selectors and the observers, so fill(), showState() and refresh() run in
   Node. Not a real browser: HTML given to innerHTML is kept as it is, not
   read. The browser tests (tests/check.py) check the real thing. */
import assert from 'node:assert/strict';
import { FakeElement as Tagged } from './browser.js';

class FakeNode extends EventTarget {
    constructor() {
        super();
        /** @type {FakeNode | null} */
        this.parentNode = null;
        /** @type {FakeNode[]} */
        this.childNodes = [];
        /** How many listeners of each type, to catch double setup */
        this.listening = {};
    }

    addEventListener(type, listener, options) {
        this.listening[type] = (this.listening[type] ?? 0) + 1;
        super.addEventListener(type, listener, options);
    }

    get isConnected() {
        let node = this;
        while (node.parentNode) {
            node = node.parentNode;
        }
        return node === globalThis.document; // only the page in use counts
    }

    get textContent() {
        return this.childNodes.map((child) => child.textContent).join('');
    }

    set textContent(text) {
        this.replaceChildren(String(text));
    }

    append(...items) {
        for (const item of items) {
            const node = item instanceof FakeNode ? item : new FakeText(String(item));
            node.remove();
            node.parentNode = this;
            this.childNodes.push(node);
        }
    }

    replaceChildren(...items) {
        for (const child of [...this.childNodes]) {
            child.remove();
        }
        this.append(...items);
    }

    before(...items) {
        const others = this.parentNode.childNodes.filter((node) => !items.includes(node));
        const at = others.indexOf(this);
        this.parentNode.replaceChildren(...others.slice(0, at), ...items, ...others.slice(at));
    }

    after(...items) {
        const others = this.parentNode.childNodes.filter((node) => !items.includes(node));
        const at = others.indexOf(this) + 1;
        this.parentNode.replaceChildren(...others.slice(0, at), ...items, ...others.slice(at));
    }

    remove() {
        if (this.parentNode) {
            const siblings = this.parentNode.childNodes;
            siblings.splice(siblings.indexOf(this), 1);
            this.parentNode = null;
        }
    }

    contains(other) {
        for (let node = other; node; node = node.parentNode) {
            if (node === this) {
                return true;
            }
        }
        return false;
    }

    get children() {
        return this.childNodes.filter((child) => child instanceof FakeElement);
    }

    /** Every element inside, in page order */
    descendants() {
        return this.children.flatMap((child) => [child, ...child.descendants()]);
    }

    querySelectorAll(selector) {
        return this.descendants().filter((element) => element.matches(selector));
    }

    querySelector(selector) {
        return this.querySelectorAll(selector)[0] ?? null;
    }
}

class FakeText extends FakeNode {
    constructor(text) {
        super();
        this.data = text;
        this.nodeType = 3;
    }

    get textContent() {
        return this.data;
    }
}

/* HTML given to innerHTML, kept as a string. */
class RawHtml extends FakeNode {
    constructor(html) {
        super();
        this.html = html;
    }

    get textContent() {
        return this.html.replace(/<[^>]*>/g, '');
    }
}

const escape = (text) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const camel = (name) => name.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
const dashed = (name) => name.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);

/* One simple selector: tag, #id, .class, [name], [name="value"], [name^="value"], :modal, :popover-open, :not(simple) */
function matchesCompound(element, compound) {
    const parts = compound.match(/:not\([^)]*\)|:disabled|:modal|:popover-open|\[[^\]]+\]|[.#]?[\w-]+|\*/g) ?? [];
    return parts.every((part) => {
        if (part === '*') {
            return true;
        }
        if (part === ':disabled') {
            return element.hasAttribute('disabled');
        }
        if (part === ':modal') {
            return element.modal === true;
        }
        if (part === ':popover-open') {
            return element.popoverOpen === true;
        }
        if (part.startsWith(':not(')) {
            return !matchesCompound(element, part.slice(5, -1));
        }
        if (part.startsWith('#')) {
            return element.id === part.slice(1);
        }
        if (part.startsWith('.')) {
            return element.classList.contains(part.slice(1));
        }
        if (part.startsWith('[')) {
            const [, name, operator, value] = part.match(/^\[([\w-]+)(?:(\^?=)"?([^"\]]*)"?)?\]$/);
            const actual = element.getAttribute(name);
            if (actual === null) {
                return false;
            }
            return !operator || (operator === '=' ? actual === value : actual.startsWith(value));
        }
        return element.localName === part.toLowerCase();
    });
}

/** An event whose target is element, with more fields, such as newState. */
function eventFrom(element, type, fields = {}) {
    const event = new Event(type);
    Object.defineProperty(event, 'target', { value: element });
    return Object.assign(event, fields);
}

class FakeElement extends FakeNode {
    constructor(tag, document) {
        super();
        this.localName = tag.toLowerCase();
        this.tagName = tag.toUpperCase();
        this.nodeType = 1;
        this.ownerDocument = document;
        /** @type {Map<string, string>} */
        this.attributeMap = new Map();
        this.style = {
            setProperty(name, value) {
                this[name] = value;
            },
            removeProperty(name) {
                delete this[name];
            }
        };
        this.offsetHeight = 0;
        this.inert = false;
        /** What getAnimations() gives back; a test fills it in */
        this.animations = [];
        this.innerHTMLWrites = [];
        const element = this;
        this.dataset = new Proxy(
            {},
            {
                get: (_, key) => element.getAttribute(`data-${dashed(String(key))}`) ?? undefined,
                set: (_, key, value) => (element.setAttribute(`data-${dashed(String(key))}`, value), true),
                deleteProperty: (_, key) => (element.removeAttribute(`data-${dashed(String(key))}`), true),
                has: (_, key) => element.hasAttribute(`data-${dashed(String(key))}`),
                ownKeys: () => [...element.attributeMap.keys()].filter((name) => name.startsWith('data-')).map((name) => camel(name.slice(5))),
                getOwnPropertyDescriptor: (_, key) =>
                    element.hasAttribute(`data-${dashed(String(key))}`)
                        ? { enumerable: true, configurable: true, value: element.getAttribute(`data-${dashed(String(key))}`) }
                        : undefined
            }
        );
        this.classList = {
            contains: (name) => (element.getAttribute('class') ?? '').split(/\s+/).includes(name),
            add: (...names) =>
                element.setAttribute('class', [...new Set([...(element.getAttribute('class') ?? '').split(/\s+/), ...names])].filter(Boolean).join(' ')),
            remove: (...names) =>
                element.setAttribute(
                    'class',
                    (element.getAttribute('class') ?? '')
                        .split(/\s+/)
                        .filter((name) => !names.includes(name))
                        .join(' ')
                )
        };
    }

    get id() {
        return this.getAttribute('id') ?? '';
    }

    set id(value) {
        this.setAttribute('id', value);
    }

    get className() {
        return this.getAttribute('class') ?? '';
    }

    set className(value) {
        this.setAttribute('class', value);
    }

    get hidden() {
        return this.hasAttribute('hidden');
    }

    set hidden(value) {
        if (value) {
            this.setAttribute('hidden', '');
        } else {
            this.removeAttribute('hidden');
        }
    }

    get innerHTML() {
        return this.childNodes
            .map((child) => {
                if (child instanceof FakeText) {
                    return escape(child.data);
                }
                if (child instanceof RawHtml) {
                    return child.html;
                }
                const element = /** @type {FakeElement} */ (child);
                const attributes = [...element.attributeMap].map(([name, value]) => (value === '' ? ` ${name}` : ` ${name}="${value}"`)).join('');
                return `<${element.localName}${attributes}>${element.innerHTML}</${element.localName}>`;
            })
            .join('');
    }

    set innerHTML(html) {
        this.innerHTMLWrites.push(html);
        this.replaceChildren(new RawHtml(html));
    }

    matches(selector) {
        return selector.split(',').some((one) => {
            const steps = one.trim().split(/\s+/);
            if (!matchesCompound(this, steps.pop())) {
                return false;
            }
            let node = this.parentNode;
            while (steps.length && node instanceof FakeElement) {
                if (matchesCompound(node, steps[steps.length - 1])) {
                    steps.pop();
                }
                node = node.parentNode;
            }
            return steps.length === 0;
        });
    }

    closest(selector) {
        for (let node = this; node instanceof FakeElement; node = node.parentNode) {
            if (node.matches(selector)) {
                return node;
            }
        }
        return null;
    }

    toggleAttribute(name, force = !this.hasAttribute(name)) {
        if (force) {
            this.setAttribute(name, '');
        } else {
            this.removeAttribute(name);
        }
        return force;
    }

    focus() {
        this.ownerDocument.activeElement = this;
    }

    /** Nothing is laid out here, so everything measures 0 */
    getBoundingClientRect() {
        return { top: 0, right: 0, bottom: 0, left: 0, width: 0, height: 0 };
    }

    getAnimations() {
        return this.animations;
    }

    /* A dialog: open it as a modal, or close it. Like the browser, toggle and
       close don't bubble, so they are sent to the page for capture listeners. */
    showModal() {
        this.setAttribute('open', '');
        this.modal = true;
        this.ownerDocument.dispatchEvent(eventFrom(this, 'toggle', { newState: 'open' }));
    }

    close() {
        this.removeAttribute('open');
        this.modal = false;
        this.ownerDocument.dispatchEvent(eventFrom(this, 'close'));
    }

    get open() {
        return this.hasAttribute('open');
    }

    set open(value) {
        if (value) {
            this.setAttribute('open', '');
        } else {
            this.removeAttribute('open');
        }
    }

    get parentElement() {
        return this.parentNode instanceof FakeElement ? this.parentNode : null;
    }

    showPopover() {
        this.popoverOpen = true;
    }

    hidePopover() {
        this.popoverOpen = false;
    }

    getContext() {
        return null; // no canvas drawing in Node
    }
}

// Attributes work the same as in browser.js's stand-in: one Map for each element
for (const name of ['getAttribute', 'setAttribute', 'removeAttribute', 'hasAttribute']) {
    FakeElement.prototype[name] = Tagged.prototype[name];
}

class FakeDocument extends FakeNode {
    constructor() {
        super();
        this.made = {};
        this.documentElement = this.createElement('html');
        this.head = this.createElement('head');
        this.body = this.createElement('body');
        this.documentElement.append(this.head, this.body);
        this.append(this.documentElement);
        this.activeElement = this.body;
        this.baseURI = 'https://shop.example/';
        this.hidden = false;
        this.timeline = {};
    }

    createElement(tag) {
        this.made[tag] = (this.made[tag] ?? 0) + 1;
        return new FakeElement(tag, this);
    }

    createTextNode(text) {
        return new FakeText(text);
    }

    getElementById(id) {
        return this.querySelector(`#${id}`);
    }
}

class FakeObserver {
    static made = 0;

    constructor() {
        FakeObserver.made += 1;
    }

    observe() {}
    unobserve() {}
    disconnect() {}
}

/**
 * Makes element trees from a short list: ['section', { 'data-dp-region': '' }, ['div', { ... }], 'text'].
 * @param {FakeDocument} document
 * @param {any[]} tree
 * @returns {FakeElement}
 */
export function build(document, [tag, attributes = {}, ...children]) {
    const element = document.createElement(tag);
    for (const [name, value] of Object.entries(attributes)) {
        element.setAttribute(name, value);
    }
    for (const child of children) {
        element.append(Array.isArray(child) ? build(document, child) : child);
    }
    return element;
}

/**
 * Puts a fresh fake page on globalThis and returns its document.
 * @param {{ media?: Record<string, boolean> }} [options] - Media queries that match, such as { 'reduced-motion': true }.
 */
export function fakePage({ media = {} } = {}) {
    const document = new FakeDocument();
    const windowEvents = new EventTarget();
    const storage = new Map();
    Object.assign(globalThis, {
        window: globalThis,
        document,
        Node: FakeNode,
        Element: FakeElement,
        HTMLElement: FakeElement,
        Text: FakeText,
        ResizeObserver: FakeObserver,
        IntersectionObserver: FakeObserver,
        MutationObserver: FakeObserver,
        addEventListener: windowEvents.addEventListener.bind(windowEvents),
        removeEventListener: windowEvents.removeEventListener.bind(windowEvents),
        getComputedStyle: () => ({ position: 'static', borderTopLeftRadius: '0px', getPropertyValue: () => '' }),
        matchMedia: (query) => ({
            matches: Object.entries(media).some(([part, on]) => on && query.includes(part)),
            addEventListener() {}
        }),
        localStorage: {
            getItem: (key) => (storage.has(key) ? storage.get(key) : null),
            setItem: (key, value) => storage.set(key, String(value))
        }
    });
    return document;
}

/** Waits until check() is true, for effects that download their file first */
export async function until(check, what) {
    for (let i = 0; i < 200 && !check(); i++) {
        await new Promise((resolve) => setTimeout(resolve, 10));
    }
    assert.ok(check(), what);
}

/** How many observers the code made so far */
export const observersMade = () => FakeObserver.made;
