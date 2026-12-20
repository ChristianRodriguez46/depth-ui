/* Puts a visitor's saved choices on <html> before the page is first drawn, so
   the colors don't flash. Load it in <head> as a plain script, without defer:
       <script src="depth-ui/js/head.js"></script> */
(function () {
    var root = document.documentElement;
    var names = ['theme', 'look', 'version', 'text', 'motion', 'contrast', 'links', 'spacing'];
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
        spacing: ['wide']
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
