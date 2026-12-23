import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

// head.js puts the visitor's saved colors on <html> before the page is drawn,
// so it has to be a plain script at the top of <head>. Vite only bundles
// module scripts, so this writes the installed copy into the page, and it
// always matches the version in node_modules. If your site sends a
// Content-Security-Policy, copy head.js into public/ and link it instead.
const head = readFileSync(createRequire(import.meta.url).resolve('depth-ui/dist/js/head.js'), 'utf8');

export default defineConfig({
    // The pictures are not in the npm package. Here they come from the repo's
    // assets folder; in your own project, copy the folders you use into
    // public/ and delete this line.
    publicDir: fileURLToPath(new URL('../../assets', import.meta.url)),
    plugins: [
        {
            name: 'depth-ui-head',
            transformIndexHtml: () => [{ tag: 'script', children: head, injectTo: 'head-prepend' }]
        }
    ]
});
