import fs from 'node:fs';

const rulesConfig = JSON.parse(
  fs.readFileSync(new URL('./adherence.rules.json', import.meta.url), 'utf8')
);

const restrictedImports = [];
const restrictedSyntax = [];

for (const rule of rulesConfig.rules) {
  if (Array.isArray(rule.eslintImportBan)) {
    for (const ban of rule.eslintImportBan) {
      restrictedImports.push({
        name: ban.name,
        message: ban.message || `${rule.message} (${rule.fixHint})`,
      });
    }
  }
  if (Array.isArray(rule.eslintSelector)) {
    for (const sel of rule.eslintSelector) {
      restrictedSyntax.push({
        selector: sel.selector,
        message: sel.message || `${rule.message} (${rule.fixHint})`,
      });
    }
  }
}

export default [
  {
    name: 'seikoclaw/frontend-taste-adherence',
    files: ['**/*.{js,jsx,ts,tsx}'],
    rules: {
      ...(restrictedImports.length > 0
        ? { 'no-restricted-imports': ['error', { paths: restrictedImports }] }
        : {}),
      ...(restrictedSyntax.length > 0
        ? { 'no-restricted-syntax': ['error', ...restrictedSyntax] }
        : {}),
    },
  },
];
