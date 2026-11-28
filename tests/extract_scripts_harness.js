// Test offline dell'estrazione keyed (modules/gemini_extract_scripts.py).
// Uso: node extract_scripts_harness.js <file-con-lo-script-generato>
const fs = require('fs');
const assert = require('assert');

const code = fs.readFileSync(process.argv[2], 'utf8');
(0, eval)(code);
const fns = globalThis.__extractFns;
if (!fns) {
  console.error('NO_FNS: hook node assente dallo script generato');
  process.exit(1);
}

const pretty = `{
  "block_1": {
    "orig": "J'EN CONCLUS QUE LE SYMBOLE EST EN PLACE.",
    "transl": "Ne deduco che il simbolo sia a posto."
  },
  "block_2": {
    "orig": "ALORS, ILS SONT COINCÉS.",
    "transl": "Allora sono in trappola."
  }
}`;
const compact = JSON.stringify(JSON.parse(pretty));

function blocksOf(candidate) {
  const data = JSON.parse(candidate);
  const out = {};
  for (const [k, v] of Object.entries(data)) {
    if (!/^block_\d+$/.test(k)) continue;
    out[k] = (typeof v === 'string' && v.trim().startsWith('{'))
      ? JSON.parse(v)
      : v;
  }
  return out;
}

// 1) Compatto
assert.deepStrictEqual(blocksOf(fns.resolveCandidate(compact)).block_1,
  { orig: "J'EN CONCLUS QUE LE SYMBOLE EST EN PLACE.",
    transl: 'Ne deduco che il simbolo sia a posto.' });

// 2) Pretty multi-riga
assert.deepStrictEqual(blocksOf(fns.resolveCandidate(pretty)).block_2,
  { orig: 'ALORS, ILS SONT COINCÉS.', transl: 'Allora sono in trappola.' });

// 3) Virgolette tipografiche del renderer
const curly = pretty.replace(/"/g, '\u201C');
const curlyResolved = blocksOf(fns.resolveCandidate(curly));
assert.strictEqual(curlyResolved.block_1.orig,
  "J'EN CONCLUS QUE LE SYMBOLE EST EN PLACE.");
assert.strictEqual(curlyResolved.block_2.transl, 'Allora sono in trappola.');

// 4) Virgola finale di troppo
const trailing = '{"block_1": {"orig": "A.", "transl": "B."},}';
assert.strictEqual(blocksOf(fns.resolveCandidate(trailing)).block_1.transl, 'B.');

// 5) Graffa esterna troncata
const truncated = pretty.trimEnd().slice(0, -1);
const truncResolved = blocksOf(fns.resolveCandidate(truncated));
assert.strictEqual(truncResolved.block_1.orig,
  "J'EN CONCLUS QUE LE SYMBOLE EST EN PLACE.");
assert.strictEqual(truncResolved.block_2.transl, 'Allora sono in trappola.');

// 6) Completezza keyed
assert.strictEqual(fns.isCompleteResult(JSON.parse(compact)), true);
assert.strictEqual(fns.isCompleteResult({ block_1: { orig: 'x' } }), false);

// 7) Virgolette doppie GREZZE in valori stringa: non troncano il testo
const rawQuotes = '{"block_1": "HE SAID "BONJOUR" TO ME", "block_2": "ALORS BON"}';
const rawResolved = blocksOf(fns.resolveCandidate(rawQuotes));
assert.strictEqual(rawResolved.block_1, 'HE SAID "BONJOUR" TO ME');
assert.strictEqual(rawResolved.block_2, 'ALORS BON');

// 8) Virgolette doppie GREZZE in valori oggetto (dual payload OCR)
const rawDual = '{"block_1": {"orig": "LUI DICE "CIAO" ORA", "transl": "HO DETTO "CIAO""}}';
const rawDualResolved = blocksOf(fns.resolveCandidate(rawDual));
assert.strictEqual(rawDualResolved.block_1.orig, 'LUI DICE "CIAO" ORA');
assert.strictEqual(rawDualResolved.block_1.transl, 'HO DETTO "CIAO"');

console.log('ALL_OK');
