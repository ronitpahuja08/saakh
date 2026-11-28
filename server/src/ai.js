// Optional AI upgrade. Everything in Saakh works without it.
// With GEMINI_API_KEY set: understands answers the local parser could not read,
// and translates the borrower's own words into English for the lender report.

const KEY = () => process.env.GEMINI_API_KEY || '';
const MODEL = () => process.env.GEMINI_MODEL || 'gemini-2.5-flash';

export const aiEnabled = () => Boolean(KEY());

async function gemini(prompt, { timeoutMs = 8000 } = {}) {
  if (!aiEnabled()) {
    const err = new Error('key not set');
    err.code = 'key_not_set';
    throw err;
  }
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODEL()}:generateContent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': KEY() },
      body: JSON.stringify({
        contents: [{ role: 'user', parts: [{ text: prompt }] }],
        generationConfig: { responseMimeType: 'application/json', temperature: 0 },
      }),
      signal: ctrl.signal,
    });
    if (!res.ok) throw new Error(`Gemini returned ${res.status}`);
    const data = await res.json();
    const text = data?.candidates?.[0]?.content?.parts?.[0]?.text || '{}';
    return JSON.parse(text);
  } finally {
    clearTimeout(timer);
  }
}

/** Pull one value out of a free-form spoken answer. */
export async function extractValue({ field, kind, question, answer }) {
  const prompt = `You help a loan officer in India record a small shop owner's spoken answer.
Question asked (field "${field}", expected ${kind}): ${question}
Answer as transcribed (Hindi, Hinglish or English, may be Devanagari): ${answer}
Return JSON {"value": ...}. For "amount" return a number in rupees (convert words like ढाई हजार to 2500).
For "percent" return 0-100, the share of sales paid in CASH. For "years" return a number.
For "text" return a short English string. If the answer does not contain it, return {"value": null}.`;
  const out = await gemini(prompt);
  return { value: out?.value ?? null };
}

/** Translate the borrower's own words to English. Returns array in same order. */
export async function translate(texts) {
  if (!texts.length) return [];
  const prompt = `Translate each item from Hindi/Hinglish to plain English. Keep numbers exact.
Return JSON {"items": [..]} with the same number of items in the same order.
Items: ${JSON.stringify(texts)}`;
  const out = await gemini(prompt, { timeoutMs: 12000 });
  return Array.isArray(out?.items) ? out.items : [];
}
