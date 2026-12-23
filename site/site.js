/* Gives the front page and the docs the colors of the portfolio around them.
   Load it in <head> before depth-ui/js/head.js, as a plain script.

   The portfolio saves the visitor's choices in localStorage "display". Both
   sites share one address, so this page can read them: the scheme (gold,
   ember, aurora, electric) and day or night. The pages always wear the
   portfolio's colors (site.css). A Depth UI theme the visitor picks goes on the
   examples inside the docs (docs.js), and the examples folder doesn't load this
   file, so those keep their own. */
(function () {
    var root = document.documentElement;
    var read = function (key) {
        try {
            return JSON.parse(localStorage.getItem(key)) || {};
        } catch (error) {
            return {};
        }
    };
    var display = read('display');
    // Only the portfolio's own schemes; anything else in the save falls back to gold
    var schemes = ['gold', 'ember', 'aurora', 'electric'];
    var forVision = { redgreen: 'electric', blueyellow: 'ember' };
    var scheme = Object.prototype.hasOwnProperty.call(forVision, display.vision)
        ? forVision[display.vision]
        : schemes.indexOf(display.scheme) > -1
          ? display.scheme
          : 'gold';
    var forLook = { day: 'light', night: 'dark' };
    var look = Object.prototype.hasOwnProperty.call(forLook, display.look) && forLook[display.look];
    if (look) {
        root.setAttribute('data-dp-look', look); // a default: a look chosen in Depth UI still wins
    }

    root.setAttribute('data-site', scheme);
    // The portfolio's fonts are Depth UI's "flow" pair. On <html> this also keeps
    // the theme's own fonts off the page; the examples carry the theme and keep theirs.
    root.setAttribute('data-dp-fonts', 'flow');
})();
