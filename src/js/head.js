/* Puts a visitor's saved choices on <html> before the page is first drawn, so
   the colors don't flash. Load it in <head> as a plain script, without defer:
       <script src="depth-ui/js/head.js"></script> */
(function () {
    var root = document.documentElement;
    var names = ['theme', 'look', 'version', 'text', 'motion', 'contrast', 'links', 'spacing'];
    var defaults = window.depthDefaults = {};
    var saved = {};
    try {
        saved = JSON.parse(localStorage.getItem('depth-ui')) || {};
    } catch (error) { /* storage is blocked: the page keeps its own settings */ }
    names.forEach(function (name) {
        var attribute = 'data-dp-' + name;
        defaults[name] = root.getAttribute(attribute) || '';
        if (saved[name]) {
            root.setAttribute(attribute, saved[name]);
        } else if (saved[name] === '') {
            root.removeAttribute(attribute);
        }
    });
}());
