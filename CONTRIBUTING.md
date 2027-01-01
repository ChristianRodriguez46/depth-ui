# Contributing

Thank you for helping. This page says how to suggest a change and the rules every change follows.

## Suggesting a change

1. Fork the repo. In your fork, make a branch from `development` for one change.
2. Make the change in `src/`, `docs/` or `examples/`. Never edit `dist/` by hand: it is made from `src/`.
3. Run the checks below. If your change is to the library itself (anything that ends up in `dist/`), add a line about it to `CHANGELOG.md` under "Unreleased". Changes to the docs site, the examples or the tooling stay out of the changelog: they go live on `main` through GitHub Pages without a new version.
4. Open a pull request into **`development`**, not `main`, that says what changed and why. The same checks run there on GitHub, and a maintainer reviews it.

For anything larger than a fix, open an issue first, so we can agree on it before you build it.

## Running the checks

You need [Node.js](https://nodejs.org) (the LTS version) and [Python](https://www.python.org) 3.9 or newer.

```sh
npm ci                     # once: installs the type checker
npm run build             # makes dist/ from src/, with the type files
npm run check:types        # the JavaScript matches its JSDoc
npm run format:check       # the code is formatted (npm run format fixes it)
npm run check:unused       # no unused files, exports or packages (knip)
npm run check:duplicates   # no code written twice (jscpd)
npm run test:unit          # the unit tests, in Node
python tests/clean.py      # nothing private in the files
python -m pip install --require-hashes -r tests/requirements.txt
python -m playwright install chrome
python tests/check.py      # every page in Chrome
python tests/package.py    # the npm package in a Vite and TypeScript project
```

`python tests/check.py layout keyboard` runs only some parts. `PARTS`, near the end of that file, has all their names: most are called after the part or page they test, `focus` tries every Tab stop of every page, `focus_moves` the dialogs, the tab bar and toasts, and `shots` puts pictures in `tests/shots/`, to look at by eye. Add `--browser=webkit` or `--browser=firefox` to run them in Playwright's WebKit or Firefox instead of Chrome, after `python -m playwright install webkit firefox`. CI runs all three, each as six jobs side by side: `layout --version=basic`, `layout --version=rendered`, `focus` with `--window=320`, `--window=768` and `--window=1280`, and `--skip=layout,focus` for every other part. A misspelled part, version or width stops the run rather than skipping anything. In WebKit, Tab skips links, the way Safari does by default, so the keyboard checks start at the Menu button there.

`knip.json` lists the files a site or a page loads first. A file the library loads with `import()` goes there too, since knip can't follow it. When two copies are needed on purpose, put `jscpd:ignore-start` and `jscpd:ignore-end` comments around one of them and say why.

The test tools are pinned to exact versions, with hashes, in `tests/requirements.txt`. To update them, run the command at the top of `tests/requirements.in`. The GitHub actions in `.github/workflows/` are pinned to a commit, with the version in a comment beside it. Dependabot opens a pull request into `development` each week when an action or an npm package has a new version.

## Code style

Match the code around you. `.editorconfig` sets the basics, and most editors read it on their own. Prettier formats the JavaScript, JSON and YAML: run `npm run format` before you commit. CSS, HTML and Markdown are formatted by hand, the same way as the files around them.

- **Formatting:** 4 spaces, never tabs (2 in YAML and in the files npm writes). LF line endings, UTF-8, and a newline at the end of every file. In JavaScript: single quotes, a semicolon after every statement, and `const` unless the value changes.
- **Naming:** classes are `dp-component-part--version`: one hyphen before a part, two before a version, such as `dp-card-title` and `dp-button--small`. The table below has the rest.
- **JSDoc:** every export has a block with one line on what it does, `@param` for each input, `@returns`, and at least one `@example`.
- **Comments:** short and plain. Say why the code does something, not what it does: the code already says that.

## Names

| What | Pattern | Example |
|---|---|---|
| Class | `dp-`, the component, then `-` and a part, or `--` and a version. One version per class: stack them | `dp-card`, `dp-card-title`, `dp-button--small`, `dp-button dp-button--small dp-button--plain` |
| Attribute | `data-dp-` | `data-dp-theme`, `data-dp-region` |
| Token | `--dp-` | `--dp-action`, `--dp-space-4` |
| CSS file | One for each part | `src/css/components/card.css` |
| Script | One for each job; effects in `src/js/effects/` | `src/js/loading.js`, `src/js/effects/knot.js` |
| Function | A verb or a plain name, no prefix | `fill()`, `announce()`, `knot()` |

Components use only tokens, never fixed colors, so a theme restyles everything.

Hyphens name the part, two hyphens name its version. Never a version of a version, like `dp-button--small--plain`.

A class says what a part is, `--` says which version of it, and `data-dp-*` says a state or a behavior. Never two spellings for one thing. Names already released stay as they are.

## Cascade layers

The library's CSS sits in layers, listed here from weakest to strongest. `tools/build.py` holds the order in `ORDER`.

| Layer | Holds |
|---|---|
| `depth.tokens` | The tokens and the themes |
| `depth.base` | Page defaults and the helper classes |
| `depth.components` | The parts, one file each in `src/css/components/` |
| `depth.rendered` | What the Rendered version adds |
| `depth.utilities` | Classes you put on a part to change how it sits, such as the layouts. One file each in `src/css/utilities/` |

`depth.utilities` comes last so that a class you add on purpose wins: `dp-card dp-stack` takes the stack's `display` and `gap`, not the card's. Only put a class there when it is meant to beat the part it sits on. A part's own styles belong in `depth.components`.

## JavaScript

- Plain JavaScript modules, with no build step. Nothing runs on import, so a server can load the files.
- Every exported function has a JSDoc block above it: one line on what it does, an `@example`, then `@param` for each input and `@returns`.

```js
/**
 * Reads one setting from <html>.
 * @example dp.settings.get('theme') // 'orchard'
 * @param {string} name - A setting, such as 'theme' or 'look'.
 * @returns {string} Its value, or '' when nothing is set.
 */
export function get(name) { ... }
```

`npm run check:types` reads these blocks and fails when the code and the JSDoc disagree.

## Security

- **No visitor data in HTML strings.** Anything a visitor or a server sent goes in as text (`textContent`) or as elements, never through `innerHTML`.
- **Fetch only from your own site.** Library code reads pages and data only from the page's own site, as `fetchHtml()` does. Check the address before fetching it.
- **No secrets.** Keys, passwords and tokens never go in the repo: everything here is public, and so is everything a browser downloads.

To report a problem privately, see [SECURITY.md](SECURITY.md).

## Adding a theme

1. Add `src/css/themes/<name>.css`, with its colors under `[data-dp-theme="<name>"]`. Copy an existing theme to start.
2. Run `python tools/build.py`. It finds the theme in the CSS and writes its name into `src/js/themes.js` and `src/js/head.js`, so the panel offers it and a visitor's choice of it is kept. Commit those two files with the CSS.

A theme name is lower-case letters, digits and hyphens, starting with a letter. The build stops on any other name, because the name goes into scripts and picture addresses.

## What every part needs

- Light and dark, in every theme.
- Keyboard use and a visible focus ring. Screen readers hear the same as people see.
- WCAG 2.2 AA contrast.
- Reduced motion: nothing moves on its own when a visitor asks for less motion.
- A fallback: without JavaScript, WebGL or a new CSS feature the page still works.
- Its docs page, with a live example, the code and a Restyle it table.

## When a part is done

Check these for a new part, and for a changed one:

- [ ] A docs page that shows it as it is now.
- [ ] A browser check in `tests/check.py`.
- [ ] Types: JSDoc on anything it exports.
- [ ] Its name in the API test, `tests/unit/api.test.js`.
- [ ] Its place in `README.md`: a new part in "The parts", a new function in "The JavaScript". `tests/unit/readme.test.js` checks both.
- [ ] Its entries in `src/editor-help.json`.
- [ ] A look in Basic and Rendered, in all three themes, light and dark.
- [ ] A look on a deep card and on a spark card (`dp-card--deep`, `dp-card--spark`).

## Commits

One change for each commit. The first line follows [Conventional Commits](https://www.conventionalcommits.org): `type(scope): what changed`, in lower case and under 72 characters.

| Type | Use it for | Example |
|---|---|---|
| `feat` | Something new for people who use Depth UI | `feat(tabs): add tabs` |
| `fix` | A bug fix | `fix(nav): close the menu after a choice` |
| `refactor` | Code that changes shape but works the same | `refactor(loading): split fill() into steps` |
| `perf` | The same result, faster or smaller | `perf(knot): draw fewer frames when hidden` |
| `docs` | Only the docs, README or comments | `docs(install): explain the CDN links` |
| `style` | Formatting and code style, no change in behavior | `style: use single quotes in form.js` |
| `test` | Adding or fixing tests | `test(settings): cover broken saved settings` |
| `build` | The build script, dist/ or the package | `build: copy the fonts into dist` |
| `ci` | The GitHub workflows | `ci: run the unit tests on pull requests` |
| `chore` | Upkeep that fits nowhere else | `chore: ignore the test screenshots` |
| `revert` | Undoing an earlier commit | `revert: add tabs` |
| `remove` | Taking out a feature or a file | `remove(panel): drop the old icon` |
| `security` | Closing a way the library could be misused | `security(loading): fetch parts only from the same site` |
| `a11y` | Accessibility: keyboard, screen readers, contrast, motion | `a11y(card): give the link a visible focus ring` |
| `deps` | Updating a package or a GitHub action | `deps: update typescript to 7.1.3` |
| `release` | Setting the version for a release | `release: 0.2.0` |

- **Scope** is optional: the part that changed, in brackets, such as `(loading)`, `(settings)` or `(card)`.
- **Breaking changes** get a `!` before the colon, such as `feat(nav)!: rename the menu classes`. Say how to update in the body and in `CHANGELOG.md`.
- **The body** is one paragraph of 2 to 5 short bullets, each on its own line, saying what changed and why. With git, pass it as one `-m`:

```sh
git commit -m "fix(loading): reject fetchHtml addresses from other sites" -m "- Allows only the page's own site
- Removes inline event handlers from the part
- Adds tests for bad addresses and attack markup"
```

On every pull request, a check reads each of its commits and fails when a first line doesn't follow this form ([commitlint](https://commitlint.js.org), set up in `commitlint.config.js`). Merge commits, Dependabot's pull requests and those between `development`, `testing` and `main` are skipped. `npm run check:commits` runs the same check on your branch before you push.

## Tests

Every change comes with tests, and the tests try bad input too, not only the input that works:

- Nothing: an empty string, `null` and `undefined`.
- The wrong type: a number, an object or a list where text is expected.
- Extremes: very long text, zero, negative and huge numbers.
- Unusual text: emoji, other scripts, and only spaces.
- Attack strings: `<script>`, `<img onerror>`, `javascript:` and `../`.
- Network failures: 404, 500, a timeout, an answer that isn't JSON, and an empty answer.
- Broken saved settings in `localStorage`.

Unit tests use `node:test`, which comes with Node, and live in `tests/unit/`. Run them with `npm run test:unit`. `tests/unit/browser.js` stands in for the browser there: `<html>`, `localStorage`, `fetch` and the rest.

## Every commit works

Anyone can check out any commit, and it builds, runs and passes the checks. A commit may hold a bug nobody has found yet, but never half-finished work: no "work in progress" commits. Split a big change into steps that each work on their own. If a commit turns out to be broken, a new commit fixes or reverts it; history is never rewritten.

## Branches

| Branch | Holds | Changes come from |
|---|---|---|
| `main` | What is released and live | `testing`, and `fix/<name>` branches for urgent fixes |
| `testing` | The next release, being checked | `development`, and `fix/<name>` branches |
| `development` | Finished work for the next release | The maintainers' `feature/<name>` branches, and pull requests from forks |

- **Features, refactors, docs and experiments** start from `development` on a `feature/<name>` branch. Fixing what you find while building is part of the feature.
- **The maintainers merge their own branches locally,** with a merge commit (`git merge --no-ff feature/<name>`), and push the result. Pull requests are for forks and Dependabot.
- **Before it is merged,** a branch merges the latest `development` into itself, so the checks run on the code as it will be.
- **Two features that change the same code** aren't merged one by one. At a safe point, where both work, one branch is merged into the other. The later one then checks the combined code: all the tests, code nothing uses any more, and the same thing written twice. Then one merge brings both in.
- **A fix goes back to the branch where the problem was found.** A failing check on `development` is fixed on `development`, and its tests run again. `testing` is the last line of defense, so nothing broken is expected there; if something slips through, it is fixed on a `fix/<name>` branch from `testing` and merged back into `testing`, not into `development`.
- **An urgent fix to the live release** starts from `main` on a `fix/<name>` branch, with a patch version and a changelog line, and goes back into `main`. It is the only change that skips `testing`.
- Everything else moves up by merges: development → testing → main, each only after its tests pass on GitHub. Nobody commits new work to these three branches directly.
- Only `main` flows back down. After a release, `main` is merged into `development` once, so the next work starts from the released code, fixes made on `testing` included. `development` is not updated each time `testing` changes, which would only run the tests again for nothing. When `main` changes, the flow-down workflow opens pull requests from `main` into `testing` and into `development`, and skips a branch that already has the same files (`testing` after a normal release). Merge them soon, so every branch stays up to date.
- A merge commit keeps every commit. Pull requests from forks are **squashed** into one. Rebase is turned off. Delete a `feature/` or `fix/` branch once it is merged.

## Releases

1. When `development` has enough for a release and its tests pass on GitHub, it is merged into `testing`. A failing test on `development` is fixed there first.
2. `testing` is checked: the tests, and the pages in Chrome, Firefox and Safari. Anything found is fixed on a `fix/<name>` branch from `testing`, merged back into `testing` and checked again, until everything passes.
3. When everything passes, one commit on `testing` sets the version. It is made on `testing`, never prepared on `development`, because a version is only decided once `testing` passes. It sets the number in `package.json`, and "Unreleased" in `CHANGELOG.md` becomes the number and the date. Then run `npm run build`, not `tools/build.py` alone, which leaves out the type files. It writes the new number into the docs, the README and every CDN link (`@0.3` and `@0.3.0` forms), so nothing still points at the old release. In docs text, write a version as `<span data-doc-version>` or `<span data-doc-release>` so the build keeps it current.
4. Once the tests pass on `testing` with the version commit, `testing` is merged into `main`. GitHub then publishes the release, its zip and the website on its own. The release page lists an integrity hash for every file in `dist/` (`tools/hashes.py`). Check that the release page and the website show the new version.
5. The same workflow stages the version on npm. Staged means npm holds it back until a maintainer approves it with two-factor, on the package's page on npmjs.com or with `npm stage list depth-ui` and then `npm stage approve <id>`. Only then does `npm install depth-ui` get it. The workflow can stage but not publish, so nothing reaches npm users without a person saying yes.
6. `main` is merged into `development`, so it has the released code. The next change on `development` starts a new "Unreleased" heading at the top of the changelog.

If an urgent fix reaches `main` while `testing` already has a version commit waiting, the pull request from `main` into `testing` shows a conflict in `package.json` and `CHANGELOG.md`. Keep both changes: the fix's changelog line, and the higher version.

`main`, `testing` and `development` are never deleted, also after a pull request from one into another. Keep "Automatically delete head branches" off in the repo settings, because it deletes them too. If one is ever deleted by mistake, the pull request page has a Restore branch button.

Choosing the number, from the "Unreleased" list:

| The list has | 0.1.1 becomes | After 1.0, 1.1.1 becomes |
|---|---|---|
| A change that can break a site using Depth UI, such as a renamed class or function | 0.2.0 | 2.0.0 |
| Something new that breaks nothing | 0.2.0 | 1.2.0 |
| Only fixes, or only docs that ship with the library | 0.1.2 | 1.1.2 |

Mark a breaking change in the changelog and say how to update, so people know before they move to the new version.

## Fonts, pictures and code from others

Everything in Depth UI can be used in commercial websites and products, so everything added must allow that too.

| Accepted | Not accepted |
|---|---|
| Fonts under the SIL Open Font License | Fonts that are "free for personal use" |
| Code, pictures and textures under MIT, Apache 2.0, BSD or CC0 | GPL, and anything marked non-commercial |

Add a font's copyright line to `src/fonts/OFL.txt`, and credit every outside file with its source in the pull request.

## License

By contributing, you agree that your work is released under the [MIT license](LICENSE), like the rest of the library.
