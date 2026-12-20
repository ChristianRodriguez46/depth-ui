/* Checks commit messages on pull requests: type(scope): what changed.
   The types and what each is for are in CONTRIBUTING.md, under Commits. */
export const TYPES = [
    'feat',
    'fix',
    'refactor',
    'perf',
    'docs',
    'style',
    'test',
    'build',
    'ci',
    'chore',
    'revert',
    // Ours, on top of the usual ones
    'remove',
    'security',
    'a11y',
    'deps',
    'release'
];

export default {
    extends: ['@commitlint/config-conventional'],
    rules: {
        'type-enum': [2, 'always', TYPES],
        'header-max-length': [2, 'always', 72],
        // Dependabot's messages hold long links; ours are short anyway
        'body-max-line-length': [0],
        'footer-max-line-length': [0]
    }
};
