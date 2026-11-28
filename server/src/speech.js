// Optional server-side speech engines. Saakh picks the best one available:
//   speech-to-text: Wispr Flow API -> Sarvam (India-hosted) -> browser (Chrome)
//   text-to-speech: Sarvam Bulbul -> browser voice
// With no keys set, everything falls back to the browser and the app still works.
import { createHash } from 'node:crypto';

const env = (k, d = '') => process.env[k] || d;

export function speechConfig() {
  const wispr = Boolean(env('WISPR_API_KEY'));
  const sarvam = Boolean(env('SARVAM_API_KEY'));
  return {
    stt: wispr ? 'wispr' : sarvam ? 'sarvam' : 'browser',
    tts: sarvam ? 'sarvam' : 'browser',
    wispr: wispr ? 'on' : 'key not set',
    sarvam: sarvam ? 'on' : 'key not set',
  };
}

// Words a loan interview is full of; helps the recogniser get them right.
const DOMAIN_TERMS = ['किराया', 'किस्त', 'EMI', 'UPI', 'नकद', 'बिक्री', 'सामान', 'थोक', 'लोन', 'हजार', 'लाख', 'किराना', 'साख'];

async function withTimeout(promise, ms, ctrl) {
  const t = setTimeout(() => ctrl.abort(), ms);
  try { return await promise; } finally { clearTimeout(t); }
}

function fail(provider, status, body) {
  const err = new Error(`${provider} speech-to-text failed (${status})`);
  err.detail = String(body || '').slice(0, 300);
  return err;
}

/** wav: Buffer (16 kHz mono WAV). lang: 'hi' | 'en'. Returns { text, provider }. */
export async function transcribe(wav, lang = 'hi') {
  const { stt } = speechConfig();
  if (stt === 'wispr') return { text: await wisprSTT(wav, lang), provider: 'wispr' };
  if (stt === 'sarvam') return { text: await sarvamSTT(wav, lang), provider: 'sarvam' };
  const err = new Error('key not set');
  err.code = 'key_not_set';
  throw err;
}

async function wisprSTT(wav, lang) {
  const ctrl = new AbortController();
  const res = await withTimeout(fetch(env('WISPR_API_URL', 'https://platform-api.wisprflow.ai/api/v1/dash/api'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${env('WISPR_API_KEY')}` },
    body: JSON.stringify({
      audio: wav.toString('base64'),
      language: [lang === 'hi' ? 'hi' : 'en'],
      context: { app: { type: 'other' }, dictionary_context: DOMAIN_TERMS },
    }),
    signal: ctrl.signal,
  }), 15000, ctrl);
  if (!res.ok) throw fail('Wispr', res.status, await res.text());
  const data = await res.json();
  return String(data.text || '').trim();
}

async function sarvamSTT(wav, lang) {
  const ctrl = new AbortController();
  const form = new FormData();
  form.append('file', new Blob([wav], { type: 'audio/wav' }), 'answer.wav');
  form.append('model', env('SARVAM_STT_MODEL', 'saaras:v4'));
  form.append('mode', 'transcribe');
  form.append('language_code', lang === 'hi' ? 'hi-IN' : 'en-IN');
  const res = await withTimeout(fetch('https://api.sarvam.ai/speech-to-text', {
    method: 'POST',
    headers: { 'api-subscription-key': env('SARVAM_API_KEY') },
    body: form,
    signal: ctrl.signal,
  }), 15000, ctrl);
  if (!res.ok) throw fail('Sarvam', res.status, await res.text());
  const data = await res.json();
  return String(data.transcript || '').trim();
}

// Saakh repeats the same prompts often, so cache spoken audio.
const ttsCache = new Map();

/** Returns { audio: base64, mime } using Sarvam Bulbul. */
export async function synthesize(text, lang = 'hi') {
  if (speechConfig().tts !== 'sarvam') {
    const err = new Error('key not set');
    err.code = 'key_not_set';
    throw err;
  }
  const key = createHash('sha1').update(`${lang}|${text}`).digest('hex');
  if (ttsCache.has(key)) return ttsCache.get(key);
  const ctrl = new AbortController();
  const res = await withTimeout(fetch('https://api.sarvam.ai/text-to-speech', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'api-subscription-key': env('SARVAM_API_KEY') },
    body: JSON.stringify({
      text: String(text).slice(0, 2500),
      language_code: lang === 'hi' ? 'hi-IN' : 'en-IN',
      model: env('SARVAM_TTS_MODEL', 'bulbul:v3'),
      speaker: env('SARVAM_SPEAKER', 'priya'),
      pace: 0.95,
      output_audio_codec: 'mp3',
    }),
    signal: ctrl.signal,
  }), 15000, ctrl);
  if (!res.ok) throw new Error(`Sarvam text-to-speech failed (${res.status})`);
  const data = await res.json();
  const out = { audio: data.audios?.[0] || '', mime: 'audio/mpeg' };
  if (out.audio) {
    if (ttsCache.size > 300) ttsCache.clear();
    ttsCache.set(key, out);
  }
  return out;
}
