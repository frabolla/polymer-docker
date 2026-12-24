// Lint of the web interface, run from the repository root (CI job "test"):
//   npx --yes eslint@9.39.5 --config docker/tests/eslint.config.mjs docker/app/static
// No imports on purpose: nothing to install besides eslint itself.
const readonly = (names) => Object.fromEntries(names.split(" ").map((n) => [n, "readonly"]));

export default [
  {
    files: ["docker/app/static/**/*.js"],
    languageOptions: {
      ecmaVersion: 2023,
      sourceType: "module",
      globals: readonly(
        "AbortController AbortSignal Audio Blob CSS Event EventSource FormData HTMLElement IntersectionObserver " +
          "MutationObserver ResizeObserver URL URLSearchParams XMLHttpRequest clearInterval clearTimeout " +
          "console document encodeURIComponent decodeURIComponent fetch history localStorage location " +
          "navigator performance queueMicrotask requestAnimationFrame setInterval setTimeout structuredClone window",
      ),
    },
    rules: {
      "no-undef": "error",
      "no-unused-vars": ["error", { args: "none", caughtErrors: "none" }],
      "no-dupe-keys": "error",
      "no-const-assign": "error",
      "no-import-assign": "error",
      "no-unreachable": "error",
    },
  },
];
