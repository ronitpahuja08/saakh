// Builds the final application record the lender sees.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { parseStatement, summarise } from './statement.js';
import { analyse } from './checks.js';
import { aiEnabled, translate } from './ai.js';

const here = path.dirname(fileURLToPath(import.meta.url));
export const SAMPLE_CSV_PATH = path.join(here, '..', 'data', 'sample-statement.csv');
let sampleCache = null;

export function sampleCSV() {
  if (!sampleCache) sampleCache = readFileSync(SAMPLE_CSV_PATH, 'utf8');
  return sampleCache;
}

export function loadStatement(statement) {
  const csv = statement?.source === 'csv' ? statement.csv : sampleCSV();
  const txns = parseStatement(csv);
  return { source: statement?.source === 'csv' ? 'uploaded' : 'sample', summary: summarise(txns) };
}

const UNKNOWN = /पता\s*नहीं|मालूम\s*नहीं|नहीं\s*पता|don'?t\s*know|no\s*idea|pata\s*nahi|malum\s*nahi/i;

export function followupStatus(check, followup) {
  if (check.status === 'match' && followup) return 'explained_consistent';
  if (check.status === 'match' || check.status === 'info') return check.status;
  if (!followup || !followup.answer || !followup.answer.trim() || UNKNOWN.test(followup.answer)) return 'unexplained';
  return 'explained';
}

export async function buildApplication(input) {
  const { answers, statement, followups = [], transcript = [], consent = {}, corrections = [], lang = 'hi', demo = false } = input;
  const st = loadStatement(statement);
  const result = analyse(answers, st.summary);

  // Every check that was ever raised during the interview stays in the report,
  // even if the borrower's explanation made the numbers line up.
  const byId = Object.fromEntries(followups.map((f) => [f.checkId, f]));
  const checks = result.checks.map((c) => {
    const f = byId[c.id] || null;
    return { ...c, followup: f, displayStatus: followupStatus(c, f) };
  });

  let translations = null;
  if (aiEnabled()) {
    try {
      const borrowerLines = transcript.filter((t) => t.role === 'borrower').map((t) => t.text);
      const fAnswers = followups.map((f) => f.answer || '');
      const out = await translate([...fAnswers, ...borrowerLines]);
      if (out.length === fAnswers.length + borrowerLines.length) {
        translations = { followups: out.slice(0, fAnswers.length), transcript: out.slice(fAnswers.length) };
      }
    } catch {
      translations = null;
    }
  }

  return {
    createdAt: new Date().toISOString(),
    demo,
    lang,
    answers,
    statement: st,
    business: result.business,
    checks,
    cashflow: result.cashflow,
    rbi: result.rbi,
    assumptions: result.assumptions,
    transcript,
    corrections,
    consent,
    translations,
    aiTranslation: translations ? 'done' : aiEnabled() ? 'failed' : 'key not set',
  };
}
