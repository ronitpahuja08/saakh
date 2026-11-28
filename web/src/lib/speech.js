// Speech for Saakh. Picks the best engine the server says is available:
//   listening: Wispr Flow API or Sarvam (server-side, need keys) -> Chrome Web Speech API (no key)
//   speaking:  Sarvam Bulbul voice (needs key) -> the browser's own voice (no key)
// If a paid engine fails mid-interview, Saakh switches to the browser and carries on.
// Note for the deck: Chrome's recognition sends audio to Google; Sarvam keeps it in India.
import { recordTurn, canRecord } from './recorder.js';

const SR = typeof window !== 'undefined' ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null;
export const canListen = Boolean(SR) || canRecord;
export const canBrowserListen = Boolean(SR);
export const canSpeak = typeof window !== 'undefined' && ('speechSynthesis' in window || typeof Audio !== 'undefined');
const isMobile = typeof navigator !== 'undefined' && /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent);

// ---- engine selection ----
const engines = { stt: 'browser', tts: 'browser', sttFailed: false, ttsFailed: false };
export function setEngines(cfg = {}) {
  engines.stt = cfg.stt || 'browser';
  engines.tts = cfg.tts || 'browser';
}
export const sttEngine = () => (engines.stt !== 'browser' && !engines.sttFailed && canRecord ? engines.stt : 'browser');
export const ttsEngine = () => (engines.tts !== 'browser' && !engines.ttsFailed ? engines.tts : 'browser');
export const usingServerSTT = () => sttEngine() !== 'browser';

// ---- speaking ----
let voices = [];
if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
  const load = () => { voices = window.speechSynthesis.getVoices(); };
  load();
  window.speechSynthesis.onvoiceschanged = load;
}

function pickVoice(lang) {
  const want = lang === 'hi' ? 'hi' : 'en';
  const list = voices.filter((v) => v.lang && v.lang.toLowerCase().startsWith(want));
  if (want === 'en') return list.find((v) => /en[-_]in/i.test(v.lang)) || list.find((v) => /google/i.test(v.name)) || list[0] || null;
  return list.find((v) => /google/i.test(v.name)) || list[0] || null;
}

let muted = false;
export const setMuted = (m) => { muted = m; if (m) stopSpeaking(); };
export const isMuted = () => muted;

let speakToken = 0;
let currentAudio = null;
export function stopSpeaking() {
  speakToken++;
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) window.speechSynthesis.cancel();
  if (currentAudio) { currentAudio.pause(); currentAudio = null; }
}

async function speakServer(text, lang, token) {
  const res = await fetch('/api/speech/tts', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, lang }),
  });
  if (!res.ok) throw new Error('tts failed');
  const { audio, mime } = await res.json();
  if (!audio) throw new Error('tts empty');
  if (token !== speakToken) return;
  await new Promise((resolve) => {
    const el = new Audio(`data:${mime || 'audio/mpeg'};base64,${audio}`);
    currentAudio = el;
    const guard = setTimeout(resolve, 2000 + text.length * 150);
    el.onended = () => { clearTimeout(guard); resolve(); };
    el.onerror = () => { clearTimeout(guard); resolve(); };
    el.play().catch(() => { clearTimeout(guard); resolve(); });
  });
}

/** Speaks text. Uses Sarvam's voice when available, else the browser's. */
export async function speak(text, lang = 'hi') {
  stopSpeaking();
  const token = ++speakToken;
  if (muted || !text) { await new Promise((r) => setTimeout(r, 250)); return; }
  if (ttsEngine() === 'sarvam') {
    try { await speakServer(text, lang, token); return; } catch { engines.ttsFailed = true; }
  }
  if (!('speechSynthesis' in window)) { await new Promise((r) => setTimeout(r, 250)); return; }
  // Sentence by sentence: Chrome cuts off long utterances.
  const chunks = String(text).split(/(?<=[।.?!])\s+/).filter((c) => c.trim());
  for (const chunk of chunks) {
    if (muted || token !== speakToken) return;
    await new Promise((resolve) => {
      const u = new SpeechSynthesisUtterance(chunk);
      const v = pickVoice(lang);
      if (v) u.voice = v;
      u.lang = lang === 'hi' ? 'hi-IN' : 'en-IN';
      u.rate = 0.92;
      const guard = setTimeout(resolve, 1500 + chunk.length * 110); // Chrome sometimes never fires onend
      u.onend = () => { clearTimeout(guard); resolve(); };
      u.onerror = () => { clearTimeout(guard); resolve(); };
      window.speechSynthesis.speak(u);
    });
  }
}

// ---- listening ----

async function upload(wav) {
  try {
    const res = await fetch('/api/audio', { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav });
    return res.ok ? (await res.json()).audioId : null;
  } catch { return null; }
}

/** Chrome Web Speech API. Resolves { text, error }. */
function browserListen({ lang, onInterim, silenceMs, startTimeoutMs }) {
  if (!SR) return { promise: Promise.resolve({ text: '', error: 'unsupported' }), stop: () => {} };
  const rec = new SR();
  rec.lang = lang === 'hi' ? 'hi-IN' : 'en-IN';
  rec.interimResults = true;
  rec.continuous = true;
  rec.maxAlternatives = 1;
  let finalText = '';
  let interimText = '';
  let error = null;
  let silenceTimer = null;
  let ended = false;
  const startTimer = setTimeout(() => { try { rec.stop(); } catch { /* already stopped */ } }, startTimeoutMs);
  const promise = new Promise((resolve) => {
    rec.onresult = (e) => {
      clearTimeout(startTimer);
      finalText = ''; interimText = '';
      for (let i = 0; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) finalText += r[0].transcript + ' ';
        else interimText += r[0].transcript + ' ';
      }
      onInterim && onInterim((finalText + interimText).trim());
      clearTimeout(silenceTimer);
      silenceTimer = setTimeout(() => { try { rec.stop(); } catch { /* noop */ } }, silenceMs);
    };
    rec.onerror = (e) => { error = e.error; };
    rec.onend = () => {
      if (ended) return;
      ended = true;
      clearTimeout(startTimer); clearTimeout(silenceTimer);
      resolve({ text: (finalText || interimText).trim(), error: error === 'no-speech' || error === 'aborted' ? null : error });
    };
    try { rec.start(); } catch { ended = true; resolve({ text: '', error: 'start-failed' }); }
  });
  return { promise, stop: () => { try { rec.stop(); } catch { /* noop */ } } };
}

/**
 * Listens for one answer. Resolves { text, error, audioId }.
 * audioId: the saved recording the loan officer can replay (null if none).
 */
export function listen({ lang = 'hi', onInterim, onLevel, onProcessing, silenceMs = 1600, startTimeoutMs = 9000 } = {}) {
  // Wispr / Sarvam: record here, transcribe on the server.
  if (usingServerSTT()) {
    const r = recordTurn({ silenceMs, startTimeoutMs, onLevel });
    const promise = (async () => {
      const out = await r.promise;
      if (out.error === 'not-allowed' || out.error === 'audio-capture') return { text: '', error: out.error, audioId: null };
      if (!out.wav) return { text: '', error: null, audioId: null };
      onProcessing && onProcessing(true);
      try {
        const res = await fetch(`/api/speech/stt?lang=${lang}`, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: out.wav });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) { engines.sttFailed = true; return { text: '', error: 'engine-failed', audioId: data.audioId || null }; }
        return { text: data.text || '', error: null, audioId: data.audioId || null };
      } catch {
        engines.sttFailed = true;
        return { text: '', error: 'engine-failed', audioId: null };
      } finally {
        onProcessing && onProcessing(false);
      }
    })();
    return { promise, stop: r.stop };
  }

  // Chrome: recognise in the browser; on desktop, also keep a recording for the officer.
  const b = browserListen({ lang, onInterim, silenceMs, startTimeoutMs });
  const keep = canRecord && !isMobile ? recordTurn({ silenceMs: 60000, startTimeoutMs: 60000, maxMs: 45000, onLevel }) : null;
  const promise = (async () => {
    const res = await b.promise;
    if (!keep) return { ...res, audioId: null };
    keep.stop();
    const rec = await keep.promise;
    const audioId = res.text && rec.wav ? await upload(rec.wav) : null;
    return { ...res, audioId };
  })();
  return { promise, stop: () => { b.stop(); } };
}
