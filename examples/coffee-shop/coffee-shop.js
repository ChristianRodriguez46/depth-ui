// The sample coffee shop. Everything here is all a page like this needs.
import * as dp from '../../dist/js/depth-ui.js';

// versions: true puts a Basic / Rendered switch in the accessibility panel so you can compare them here.
// A real shop picks one with data-dp-version on <html> and leaves this out.
dp.start({ panel: { versions: true } });

dp.fill(document.getElementById('food-region'), {
    name: 'the menu',
    source: (signal) => dp.fetchHtml('menu.html', '#items', signal),
    skeleton: () => dp.skeletons.list(8, { columns: true })
});

dp.enhanceForm(document.getElementById('group-form'), {
    // A real shop sends the order here, for example with fetch()
    send: async () => {},
    sent: 'This is a sample form, so nothing was sent. On a real site your order would be on its way.'
});
