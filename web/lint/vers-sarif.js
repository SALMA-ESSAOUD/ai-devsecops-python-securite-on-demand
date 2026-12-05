// Convertit la sortie JSON d'ESLint en SARIF 2.1.0 pour l'onglet
// « Code scanning » de GitHub. Écrit sans dépendance externe, pour ne pas
// ajouter de paquet tiers à la chaîne d'outillage (risque supply chain).
//
// Usage : node vers-sarif.js <entree.json> <sortie.sarif>

import { readFileSync, writeFileSync } from "node:fs";
import { dirname, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const [entree, sortie] = process.argv.slice(2);
if (!entree || !sortie) {
  console.error("Usage : node vers-sarif.js <entree.json> <sortie.sarif>");
  process.exit(2);
}

// Racine du dépôt (web/lint/../..) : chemins SARIF relatifs au dépôt.
const racine = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const resultatsEslint = JSON.parse(readFileSync(entree, "utf8"));
const regles = new Map();
const resultats = [];

for (const fichier of resultatsEslint) {
  const uri = relative(racine, fichier.filePath).split(sep).join("/");
  for (const m of fichier.messages) {
    const id = m.ruleId ?? "eslint/erreur-analyse";
    if (!regles.has(id)) {
      regles.set(id, { id, shortDescription: { text: id } });
    }
    resultats.push({
      ruleId: id,
      level: m.severity === 2 ? "error" : "warning",
      message: { text: m.message },
      locations: [
        {
          physicalLocation: {
            artifactLocation: { uri },
            region: {
              startLine: Math.max(m.line ?? 1, 1),
              startColumn: Math.max(m.column ?? 1, 1),
            },
          },
        },
      ],
    });
  }
}

const sarif = {
  version: "2.1.0",
  $schema: "https://json.schemastore.org/sarif-2.1.0.json",
  runs: [
    {
      tool: { driver: { name: "ESLint", rules: [...regles.values()] } },
      results: resultats,
    },
  ],
};

writeFileSync(sortie, JSON.stringify(sarif, null, 2));
console.log(`${resultats.length} résultat(s) ESLint écrit(s) dans ${sortie}`);
