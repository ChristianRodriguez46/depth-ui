# Depth UI with Vite and TypeScript

A one-page project that uses Depth UI from npm, the way an app would. CI also
installs the freshly packed package here (`tests/package.py`), so this page is
checked against what would be published, in `vite dev` and after `vite build`.

## Start your own from it

1. Copy this folder and run `npm install`, then `npm install depth-ui`.
2. Delete the `publicDir` line in `vite.config.ts`, and copy the picture
   folders you use from the repo's `assets/` into `public/`, for example
   `assets/objects/cup` to `public/objects/cup`. The npm package has no pictures.
3. `npm run dev` to work on it, `npm run build` to make the site in `dist/`.

## What each file does

- `index.html`: the page. Rendered is on (`data-dp-version="rendered"`).
- `src/main.ts`: imports the CSS and the library, starts it, and wires one
  button to the typed settings call.
- `vite.config.ts`: writes `head.js` into the top of the page, so the saved
  colors are on before anything is drawn. A plain script tag pointing into
  `node_modules` works in `vite dev` but is gone after `vite build`.
- `tsconfig.json`: the usual Vite setup. `tsconfig.plain.json` is the same
  without Vite's types, to show that Depth UI's own types cover
  `import 'depth-ui/css'` with no extra `.d.ts` file.

## Try it inside this repo

```sh
npm pack --pack-destination ..        # in the repo root
cd examples/vite-ts
npm ci
npm install --no-save ../../../depth-ui-*.tgz
npm run dev
```

Or run every check at once: `python tests/package.py` from the repo root.
