// Browser speech: Chrome's Web Speech API for listening, speechSynthesis for
// speaking. Needs no API key. Note for the deck: Chrome sends recognition audio
// to Google. Production would switch to an India-hosted service (e.g. Sarvam).

const SR = typeof window !== 'undefined' ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null;
export const canListen = Boolean(SR);
export const canSpeak = typeof window !== 'undefined' && 'speechSynthesis' in window;

let voices = [];
if (canSpeak) {
  const load = () => { voices = window.speechSynthesis.getVoices(); };
  load();
  window.speechSynthesis.onvoiceschanged = load;
}

function pickVoice(lang) {
  const want = lang === 'hi' ? 'hi' : 'en';
  const list = voices.filter((v) => v.lang && v.lang.toLowerCase().startsWith(want));
  if (want === 'en') {
    return list.find((v) => /en[-_]in/i.test(v.lang)) || list.find((v) => /google/i.test(v.name)) || list[0] || null;
  }
  return list.find((v) => /google/i.test(v.name)) || list[0] || null;
}

let muted = false;
export const setMuted = (m) => { muted = m; if (m) stopSpeaking(); };
export const isMuted = () => muted;

let speakToken = 0;
export function stopSpeaking() {
  speakToken++;
  if (canSpeak) window.speechSynthesis.cancel();
}

/** Speaks text sentence by sentence (Chrome cuts off long utterances). */
export async function speak(text, lang = 'hi') {
  if (!canSpeak || muted || !text) {
    await new Promise((r) => setTimeout(r, 250));
    return;
  }
  window.speechSynthesis.cancel();
  const token = ++speakToken;
  const chunks = String(text).split(/(?<=[।.?!])\s+/).filter((c) => c.trim());
  for (const chunk of chunks) {
    if (muted || token !== speakToken) return;
    await new Promise((resolve) => {
      const u = new SpeechSynthesisUtterance(chunk);
      const v = pickVoice(lang);
      if (v) u.voice = v;
      u.lang = lang === 'hi' ? 'hi-IN' : 'en-IN';
      u.rate = 0.92;
      // Safety net: Chrome sometimes never fires onend.
      const guard = setTimeout(resolve, 1500 + chunk.length * 110);
      u.onend = () => { clearTimeout(guard); resolve(); };
      u.onerror = () => { clearTimeout(guard); resolve(); };
      window.speechSynthesis.speak(u);
    });
  }
}

/**
 * Listens once. Resolves { text, error }.
 * Stops after `silenceMs` of quiet once speech starts, or `startTimeoutMs`
 * if nobody speaks at all.
 */
export function listen({ lang = 'hi', onInterim, silenceMs = 1600, startTimeoutMs = 9000 } = {}) {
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
      finalText = '';
      interimText = '';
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
      clearTimeout(startTimer);
      clearTimeout(silenceTimer);
      resolve({ text: (finalText || interimText).trim(), error: error === 'no-speech' || error === 'aborted' ? null : error });
    };
    try { rec.start(); } catch (err) { ended = true; resolve({ text: '', error: 'start-failed' }); }
  });

  return { promise, stop: () => { try { rec.stop(); } catch { /* noop */ } } };
}
