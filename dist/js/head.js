/* Puts a visitor's saved choices on <html> before the page is first drawn, so
   the colors don't flash, and collapses or opens each sidebar with
   data-dp-remember as it comes in, so it is drawn right the first time. Load it near the top of <head> as a plain script,
   with no defer and no type="module". It can also be pasted into the page
   between script tags: nothing in this file closes one. */
(function () {
    var root = document.documentElement;
    var names = ['theme', 'look', 'version', 'text', 'motion', 'contrast', 'links', 'spacing', 'toasts'];
    // Depth UI's themes: tools/build.py writes the ones it finds in the CSS here,
    // since this file can't import them. A site's own theme with a plain name is fine too.
    var themes = ['fig', 'orchard', 'harbor'];
    // The same lists as in settings.js: anything else that was saved is ignored.
    // This file can't import them, and a unit test keeps the two in step.
    // jscpd:ignore-start
    var values = {
        look: ['light', 'dark'],
        version: ['basic', 'rendered'],
        text: ['115', '130', '150'],
        motion: ['off'],
        contrast: ['more'],
        links: ['underline'],
        spacing: ['wide'],
        toasts: ['stay', 'timed']
    };
    // jscpd:ignore-end
    var defaults = (window.depthDefaults = {});
    var saved = {};
    try {
        saved = JSON.parse(localStorage.getItem('depth-ui')) || {};
    } catch (error) {
        /* storage is blocked: the page keeps its own settings */
    }
    function allowed(name) {
        var value = typeof saved === 'object' && Object.prototype.hasOwnProperty.call(saved, name) ? saved[name] : null;
        return (
            value === '' ||
            (typeof value === 'string' &&
                (name === 'theme' ? themes.indexOf(value) !== -1 || /^[a-z][a-z0-9-]{0,31}$/.test(value) : values[name].indexOf(value) !== -1))
        );
    }
    // sidebar.js has the same key and values. This runs before any sidebar
    // exists, so it watches the page until it is read.
    var seen = [];
    function readSidebar(name) {
        try {
            return name ? localStorage.getItem('depth-ui-sidebar:' + name) : null;
        } catch (error) {
            return null;
        }
    }
    function putBack(sidebar) {
        if (seen.indexOf(sidebar) === -1) {
            seen.push(sidebar);
            var choice = readSidebar(sidebar.getAttribute('data-dp-remember'));
            if (choice === 'collapsed') {
                sidebar.setAttribute('data-dp-collapsed', '');
            } else if (choice === 'open') {
                sidebar.removeAttribute('data-dp-collapsed');
            }
        }
        var isOpen = String(!sidebar.hasAttribute('data-dp-collapsed'));
        Array.prototype.forEach.call(sidebar.querySelectorAll('[data-dp-sidebar-toggle]'), function (button) {
            if (button.closest('.dp-sidebar') === sidebar && button.getAttribute('aria-expanded') !== isOpen) {
                button.setAttribute('aria-expanded', isOpen);
            }
        });
    }
    function putBackAll() {
        Array.prototype.forEach.call(document.querySelectorAll('.dp-sidebar[data-dp-remember]'), putBack);
    }
    if (document.readyState === 'loading') {
        var watcher = new MutationObserver(putBackAll);
        watcher.observe(root, { childList: true, subtree: true });
        document.addEventListener('DOMContentLoaded', function () {
            putBackAll();
            watcher.disconnect();
        });
    } else {
        putBackAll();
    }
    names.forEach(function (name) {
        var attribute = 'data-dp-' + name;
        defaults[name] = root.getAttribute(attribute) || '';
        if (!allowed(name)) {
            return;
        }
        if (saved[name]) {
            root.setAttribute(attribute, saved[name]);
        } else if (saved[name] === '') {
            root.removeAttribute(attribute);
        }
    });
})();
