// Conventional Commits, checked by machine on every commit-msg.
//
// The one rule this file adds to config-conventional is `no-attribution-trailer`: this repository's history
// describes changes, never who or what typed them. A `Co-Authored-By:` line, a "Generated with" note or a tool
// signature is rejected before the commit exists, so that no session default can sneak one in.

const FORBIDDEN = [
  /^\s*co-authored-by\s*:/i,
  /^\s*(authored|assisted|generated)[- ]by\s*:/i,
  /^\s*generated with\b/i,
  /claude\.com\/claude-code/i,
  /noreply@anthropic\.com/i,
  /^\s*🤖/u,
];

const SCOPES = ["web", "api", "infra", "design", "docs", "deps", "ci", "skills"];

export default {
  extends: ["@commitlint/config-conventional"],
  plugins: [
    {
      rules: {
        "no-attribution-trailer": ({ raw }) => {
          const hit = String(raw)
            .split("\n")
            .find((line) => FORBIDDEN.some((pattern) => pattern.test(line)));
          return [
            !hit,
            hit
              ? `attribution lines are forbidden in this repository (found: "${hit.trim()}"); describe the change, not who wrote it`
              : "",
          ];
        },
      },
    },
  ],
  rules: {
    "no-attribution-trailer": [2, "always"],
    "scope-enum": [2, "always", SCOPES],
    "header-max-length": [2, "always", 72],
    "body-max-line-length": [2, "always", 120],
  },
};
