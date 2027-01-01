/* A fake page for the panel's tests. What the page's own HTML says is read once
   in a process, so each test file opens one page. */
import { fakePage } from './dom.js';

/**
 * @param {Record<string, string>} attributes - What the page's own HTML says on <html>.
 */
export async function openPanelPage(attributes) {
    const document = fakePage();
    HTMLElement.prototype.popover = null; // the panel needs a browser with popovers
    for (const [name, value] of Object.entries(attributes)) {
        document.documentElement.setAttribute(name, value);
    }

    /* The fake page keeps innerHTML as text, so the panel's own heading and reset
       button aren't there to find. A stand-in is enough to set it up. */
    const create = document.createElement.bind(document);
    document.createElement = (tag) => {
        const element = create(tag);
        if (tag === 'section') {
            element.querySelector = () => create('span');
        }
        return element;
    };
    document.body.prepend = (node) => document.body.replaceChildren(node, ...document.body.childNodes);

    const { addSettingsPanel } = await import('../../src/js/panel.js');
    const settings = await import('../../src/js/settings.js');

    const save = (choices) => localStorage.setItem('depth-ui', JSON.stringify(choices));

    /** Loads a new page's panel and lists its controls in the order they show, or null with no panel. */
    const listControls = (options) => {
        document.body.replaceChildren();
        const box = addSettingsPanel(options);
        if (!box) {
            return null;
        }
        return [...new Set([...box.innerHTMLWrites[0].matchAll(/name="dp-([a-z]+)"/g)].map((found) => found[1]))];
    };

    return { document, listControls, save, addSettingsPanel, settings };
}
