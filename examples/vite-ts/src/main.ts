import 'depth-ui/css';
import 'depth-ui/rendered.css'; // only for Rendered
import * as dp from 'depth-ui';

// Starts every part on the page and adds the settings panel
dp.start();

// The settings are typed: a wrong name or value is underlined in the editor
const button = document.querySelector<HTMLButtonElement>('#look');
button?.addEventListener('click', () => {
    dp.settings.set({ look: dp.isDark() ? 'light' : 'dark' });
});
