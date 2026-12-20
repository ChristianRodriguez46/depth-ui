// The sample coffee shop. Everything here is all a page like this needs.
import { start, fill, fetchHtml, skeletons, enhanceForm } from '../../dist/js/depth-ui.js';

// "versions" adds the Basic / Rendered choice to the panel; a real shop leaves it out
start({ panel: { versions: true } });

fill(document.getElementById('food-region'), {
    name: 'the menu',
    source: (signal) => fetchHtml('menu.html', '#items', signal),
    skeleton: () => skeletons.list(8, { columns: true })
});

enhanceForm(document.getElementById('group-form'), {
    // A real shop sends the order here, for example with fetch()
    send: async () => {},
    sent: 'This is a sample form, so nothing was sent. On a real site your order would be on its way.'
});
