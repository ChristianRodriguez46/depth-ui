# Working on Depth UI

The short version of how this repo works, for anyone making changes, people or tools. `CONTRIBUTING.md` has the full rules, and `MAP.md` shows where everything is.

## How a change moves

```
feature/<name> ──> development ──> testing ──> main ──> development
                       │              │
                  fix there      fix/<name> from testing,
                                 merged back into testing
```

1. **Features** start from `development` on a `feature/<name>` branch and merge into `development`.
2. **`development` is tested** on GitHub. If a test fails, it is fixed on `development` and tested again.
3. **When `development` passes,** it is merged into `testing`, and `testing` is tested.
4. **If `testing` fails,** the fix is made on a `fix/<name>` branch from `testing` and merged back into `testing`. Test again, and repeat until everything passes.
5. **When `testing` passes,** the release commit is made on `testing`: the version in `package.json`, the dated `CHANGELOG.md` heading, and `python tools/build.py`, which writes the version into the docs, the README and every CDN link.
6. **Once `testing` passes again,** it is merged into `main`. GitHub publishes the release, the zip and the website, and stages the version on npm for a maintainer to approve. Check that the release page and the website show the new version.
7. **`main` is merged into `development`,** so the next work starts from the released code.

## Rules that go with it

- A fix goes back to the branch where the problem was found, not always into `development`.
- `development` is updated only from `main`, after a release, never each time `testing` changes.
- The release commit is made on `testing`, never prepared on `development`.
- `main` only changes when every test on `testing` has passed.
- Merges between branches are merge commits (`git merge --no-ff`). History is never rewritten, and `main`, `testing` and `development` are never deleted.
- Every commit works: it builds and passes the checks. Commit messages follow Conventional Commits (see "Commits" in `CONTRIBUTING.md`).
- Before a merge, run `npm run build`, `npm run check` and `python tests/clean.py`, and check that the build leaves `docs` and `dist` unchanged.
