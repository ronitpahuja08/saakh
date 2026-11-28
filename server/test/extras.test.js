import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { applyReview } from '../src/review.js';
import { speechConfig, transcribe, synthesize } from '../src/speech.js';
import { createAudioStore } from '../src/audio.js';

const app = { id: 'x1', answers: { loan_amount: 50000 } };

test('officer review: valid decisions are recorded with name and time', () => {
  const out = applyReview(app, { officer: 'R. Verma', decision: 'approve', amount: 50000, notes: 'Shop visited' });
  assert.equal(out.review.officer, 'R. Verma');
  assert.equal(out.review.decision, 'approve');
  assert.equal(out.review.amount, 50000);
  assert.ok(out.review.at);
  const v = applyReview(out, { officer: 'R. Verma', decision: 'visit' });
  assert.equal(v.review.amount, null);
  assert.equal(v.reviewHistory.length, 1); // earlier decision kept
});

test('officer review: rejects missing or inconsistent input', () => {
  assert.throws(() => applyReview(app, { decision: 'approve', amount: 1 }), /name/);
  assert.throws(() => applyReview(app, { officer: 'A', decision: 'auto' }), /decision/);
  assert.throws(() => applyReview(app, { officer: 'A', decision: 'approve' }), /amount/);
  assert.throws(() => applyReview(app, { officer: 'A', decision: 'approve_lower', amount: 60000 }), /lower/);
});

test('speech engine choice follows the keys that are set', () => {
  const saved = { ...process.env };
  try {
    delete process.env.WISPR_API_KEY; delete process.env.SARVAM_API_KEY;
    assert.deepEqual(speechConfig(), { stt: 'browser', tts: 'browser', wispr: 'key not set', sarvam: 'key not set' });
    process.env.SARVAM_API_KEY = 'x';
    assert.equal(speechConfig().stt, 'sarvam');
    assert.equal(speechConfig().tts, 'sarvam');
    process.env.WISPR_API_KEY = 'y';
    assert.equal(speechConfig().stt, 'wispr'); // Wispr preferred for listening
    assert.equal(speechConfig().tts, 'sarvam'); // Sarvam still speaks
  } finally {
    process.env = saved;
  }
});

test('without keys, server speech says "key not set"', async () => {
  const saved = { ...process.env };
  try {
    delete process.env.WISPR_API_KEY; delete process.env.SARVAM_API_KEY;
    await assert.rejects(transcribe(Buffer.from('x')), /key not set/);
    await assert.rejects(synthesize('नमस्ते'), /key not set/);
  } finally {
    process.env = saved;
  }
});

test('audio store saves, serves and deletes recordings', () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'saakh-'));
  try {
    const store = createAudioStore(dir);
    const id = store.save(Buffer.from('RIFF....WAVE'), 'audio/wav');
    assert.match(id, /^[a-f0-9]{16}\.wav$/);
    assert.equal(store.file(id).type, 'audio/wav');
    assert.equal(store.file('../../etc/passwd'), null); // no path tricks
    assert.equal(store.remove([id, 'nope.wav']), 1);
    assert.equal(store.file(id), null);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
