/* Gives the front page and the docs the colors of the portfolio around them.
   Load it in <head> before depth-ui/js/head.js, as a plain script.

   The portfolio saves the visitor's choices in localStorage "display". Both
   sites share one address, so this page can read them: the scheme (gold,
   ember, aurora, electric) and day or night. Until the visitor picks a Depth UI
   theme, the page wears the portfolio's colors (site.css). The examples don't
   load this file, so they keep their own. */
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

    var mark = function () {
        if (read('depth-ui').theme) {
            root.removeAttribute('data-site');
        } else {
            root.setAttribute('data-site', scheme);
        }
        // No Depth UI theme is chosen, so no theme button should look chosen
        setTimeout(function () {
            if (root.hasAttribute('data-site')) {
                document.querySelectorAll('input[type="radio"][name$="theme"]').forEach(function (input) {
                    input.checked = false;
                });
            }
        });
    };
    mark();
    document.addEventListener('dp:settings', mark);
    document.addEventListener('toggle', mark, true); // the panel opening
    addEventListener('load', mark);
})();
