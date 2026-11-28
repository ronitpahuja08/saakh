import express from 'express';
import path from 'node:path';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { createStore } from './store.js';
import { analyse } from './checks.js';
import { buildApplication, loadStatement, sampleCSV } from './application.js';
import { aiEnabled, extractValue } from './ai.js';
import { DEMO_INPUT } from './seed.js';
import { speechConfig, transcribe, synthesize } from './speech.js';
import { createAudioStore } from './audio.js';
import { applyReview } from './review.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.PORT) || 3000;
const DATA_DIR = process.env.DATA_DIR || path.join(here, '..', 'storage');
const WEB_DIST = process.env.WEB_DIST || path.join(here, '..', '..', 'web', 'dist');

const store = createStore(DATA_DIR);
const audio = createAudioStore(DATA_DIR);
const app = express();
app.use(express.json({ limit: '3mb' }));
const rawAudio = express.raw({ type: ['audio/*', 'application/octet-stream'], limit: '15mb' });

const wrap = (fn) => (req, res) => Promise.resolve(fn(req, res)).catch((err) => {
  console.error(err);
  res.status(400).json({ error: err.message || 'Something went wrong' });
});

app.get('/api/health', (_req, res) => res.json({ ok: true }));

app.get('/api/config', (_req, res) => res.json({
  ai: aiEnabled() ? 'on' : 'key not set',
  ...speechConfig(),
}));

// ---- speech (optional engines; browser speech needs none of this) ----

// Speech-to-text with Wispr or Sarvam. Body: 16 kHz WAV. Also keeps the audio.
app.post('/api/speech/stt', rawAudio, wrap(async (req, res) => {
  if (speechConfig().stt === 'browser') return res.status(503).json({ error: 'key not set' });
  if (!req.body?.length) return res.status(400).json({ error: 'No audio received' });
  const lang = req.query.lang === 'en' ? 'en' : 'hi';
  const audioId = audio.save(req.body, req.get('content-type') || 'audio/wav');
  try {
    const { text, provider } = await transcribe(req.body, lang);
    res.json({ text, provider, audioId });
  } catch (err) {
    console.error(err.message, err.detail || '');
    res.status(502).json({ error: err.message, audioId });
  }
}));

// Text-to-speech with Sarvam Bulbul (a natural Hindi voice).
app.post('/api/speech/tts', wrap(async (req, res) => {
  if (speechConfig().tts === 'browser') return res.status(503).json({ error: 'key not set' });
  const { text, lang } = req.body || {};
  if (!text) return res.status(400).json({ error: 'No text' });
  res.json(await synthesize(text, lang === 'en' ? 'en' : 'hi'));
}));

// Recorded answers, for the officer to replay.
app.post('/api/audio', rawAudio, (req, res) => {
  if (!req.body?.length) return res.status(400).json({ error: 'No audio received' });
  res.json({ audioId: audio.save(req.body, req.get('content-type') || 'audio/wav') });
});
app.get('/api/audio/:id', (req, res) => {
  const f = audio.file(req.params.id);
  if (!f) return res.status(404).json({ error: 'Not found' });
  res.type(f.type).sendFile(f.path);
});
// If the borrower says no to sending, their recordings are deleted.
app.post('/api/audio/discard', (req, res) => {
  const ids = Array.isArray(req.body?.ids) ? req.body.ids.slice(0, 200) : [];
  res.json({ deleted: audio.remove(ids) });
});

app.get('/api/statement/sample.csv', (_req, res) => {
  res.type('text/csv').send(sampleCSV());
});

// Summarise a statement: the built-in sample, or an uploaded CSV.
app.post('/api/statement', wrap(async (req, res) => {
  res.json(loadStatement(req.body?.statement));
}));

// Run the cross-checks on the answers so far.
app.post('/api/analyze', wrap(async (req, res) => {
  const { answers, statement } = req.body || {};
  const st = loadStatement(statement);
  res.json({ statement: st, ...analyse(answers || {}, st.summary) });
}));

// Optional AI: read a value the local parser could not.
app.post('/api/ai/extract', wrap(async (req, res) => {
  if (!aiEnabled()) return res.status(503).json({ error: 'key not set' });
  res.json(await extractValue(req.body || {}));
}));

app.get('/api/applications', (_req, res) => {
  res.json(store.list().map((a) => ({
    id: a.id,
    createdAt: a.createdAt,
    demo: a.demo,
    name: a.answers?.name,
    business: a.business?.label,
    loanAmount: a.answers?.loan_amount,
    loanPurpose: a.answers?.loan_purpose,
    flags: (a.checks || []).filter((c) => ['mismatch', 'explained', 'unexplained', 'explained_consistent'].includes(c.displayStatus)).length,
    unexplained: (a.checks || []).filter((c) => c.displayStatus === 'unexplained').length,
    review: a.review ? { decision: a.review.decision, officer: a.review.officer, at: a.review.at } : null,
  })));
});

// The loan officer records their own decision. Saakh never decides.
app.post('/api/applications/:id/review', wrap(async (req, res) => {
  const a = store.get(req.params.id);
  if (!a) return res.status(404).json({ error: 'Not found' });
  const saved = store.save(applyReview(a, req.body || {}));
  res.json({ review: saved.review });
}));

app.get('/api/applications/:id', (req, res) => {
  const a = store.get(req.params.id);
  if (!a) return res.status(404).json({ error: 'Not found' });
  res.json(a);
});

app.post('/api/applications', wrap(async (req, res) => {
  const body = req.body || {};
  if (!body.consent?.send) return res.status(400).json({ error: 'The borrower has not agreed to send this yet.' });
  const record = store.save(await buildApplication({ ...body, demo: false }));
  res.json({ id: record.id });
}));

// Serve the built web app
if (existsSync(WEB_DIST)) {
  app.use(express.static(WEB_DIST));
  app.get(/^(?!\/api\/).*/, (_req, res) => res.sendFile(path.join(WEB_DIST, 'index.html')));
} else {
  app.get('/', (_req, res) => res.send('Saakh API is running. Build the web app (cd web && npm run build) or run it with `npm run dev`.'));
}

async function seed() {
  if (store.list().some((a) => a.demo)) return;
  // Phrase the demo follow-up with the real numbers from the sample statement.
  const st = loadStatement({ source: 'sample' });
  const first = analyse({ ...DEMO_INPUT.answers, cash_share: 50, rent: 3000 }, st.summary);
  const q = first.checks.find((c) => c.id === 'upi_sales')?.question?.hi;
  const input = structuredClone(DEMO_INPUT);
  if (q) {
    input.followups[0].question = q;
    const line = input.transcript.find((x) => x.role === 'saakh' && x.text.startsWith('आपने बताया रोज़'));
    if (line) line.text = q;
  }
  store.save({ ...(await buildApplication(input)), id: 'demo-sunita' });
  console.log('Seeded demo application: /report/demo-sunita');
}

seed().catch((e) => console.error('Seed failed:', e.message)).finally(() => {
  app.listen(PORT, () => {
    console.log(`Saakh running on http://localhost:${PORT}  (AI: ${aiEnabled() ? 'on' : 'key not set'})`);
  });
});
