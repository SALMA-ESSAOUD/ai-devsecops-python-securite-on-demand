// Configuration ESLint — SAST du front-end React (propriétaire : P3).
//
// Exécution : depuis web/lint, `npm ci` puis `npm run lint`. Le script se
// place dans web/ (racine du projet front) pour que les motifs ci-dessous
// s'appliquent à src/ ; les plugins restent résolus depuis web/lint.

import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import security from "eslint-plugin-security";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  {
    ignores: ["**/dist/**", "**/node_modules/**", "**/lint/**"],
  },
  {
    // « **/src » : fonctionne depuis web/ (npm run lint) comme depuis la
    // racine du dépôt (hook pré-commit, qui passe web/src/...).
    files: ["**/src/**/*.{ts,tsx}"],
    extends: [
      js.configs.recommended,
      ...tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      security.configs.recommended,
    ],
    languageOptions: {
      ecmaVersion: 2024,
      sourceType: "module",
      globals: globals.browser,
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    rules: {
      // ── Règles de sécurité propres au projet ─────────────────────────────
      // Exécution de code dynamique (XSS, injection).
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
      "no-script-url": "error",
      "no-restricted-syntax": [
        "error",
        {
          // React échappe tout texte ; ce point d'entrée contourne l'échappement.
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message:
            "dangerouslySetInnerHTML est interdit : afficher le texte via React (échappé).",
        },
        {
          selector:
            "AssignmentExpression[left.property.name=/^(innerHTML|outerHTML)$/]",
          message: "innerHTML/outerHTML est interdit : utiliser textContent ou React.",
        },
        {
          selector: "CallExpression[callee.property.name='insertAdjacentHTML']",
          message: "insertAdjacentHTML est interdit (injection HTML).",
        },
        {
          selector: "CallExpression[callee.object.name='document'][callee.property.name='write']",
          message: "document.write est interdit (injection HTML).",
        },
      ],
      // Faux positifs fréquents de ce plugin sur du code React typé :
      // l'accès objet[clé] est ici fait sur des clés issues de types fermés.
      "security/detect-object-injection": "off",
    },
  },
);
