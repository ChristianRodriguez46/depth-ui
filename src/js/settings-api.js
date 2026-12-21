/* The settings a page can read and change, as one group:

     dp.settings.set({ theme: 'orchard', look: 'dark' });
     dp.settings.get('theme');   // 'orchard'
     dp.settings.reset();

   depth-ui.js gives this file out as "settings". The rest of settings.js
   stays inside the library. */
export { get, set, reset } from './settings.js';
