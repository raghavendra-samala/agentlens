import js from "@eslint/js";
import globals from "globals";
export default [
  {
    files: ["lab/assets/*.js"],
    ...js.configs.recommended,
    languageOptions: { globals: globals.browser },
    rules: {
      ...js.configs.recommended.rules,
      "no-unused-vars": ["error", { caughtErrors: "none" }],
    },
  },
];
