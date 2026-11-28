// Records one spoken answer from the microphone, stops on its own when the
// speaker goes quiet, and returns 16 kHz mono WAV (what Wispr and Sarvam take).
// Used for server-side speech engines and to keep audio for the loan officer.

let stream = null;
let ctx = null;

export const canRecord = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof window.MediaRecorder !== 'undefined';

async function getStream() {
  if (stream && stream.getAudioTracks().some((t) => t.readyState === 'live')) return stream;
  stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
  return stream;
}

function audioCtx() {
  if (!ctx || ctx.state === 'closed') ctx = new (window.AudioContext || window.webkitAudioContext)();
  return ctx;
}

/**
 * Records until silence. Resolves { wav: Blob|null, spoke: boolean, error }.
 * onLevel(0..1) can drive a level meter.
 */
export function recordTurn({ silenceMs = 1500, startTimeoutMs = 9000, maxMs = 30000, onLevel } = {}) {
  let cancelled = false;
  let stopFn = () => { cancelled = true; };
  const promise = (async () => {
    let s;
    try { s = await getStream(); } catch (e) {
      return { wav: null, spoke: false, error: e?.name === 'NotAllowedError' ? 'not-allowed' : 'audio-capture' };
    }
    // Stopped while waiting for the microphone: don't start recording at all.
    if (cancelled) return { wav: null, spoke: false, error: null };
    const ac = audioCtx();
    if (ac.state === 'suspended') await ac.resume().catch(() => {});
    const src = ac.createMediaStreamSource(s);
    const analyser = ac.createAnalyser();
    analyser.fftSize = 1024;
    src.connect(analyser);
    const buf = new Float32Array(analyser.fftSize);

    const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg', 'audio/mp4'].find((m) => MediaRecorder.isTypeSupported?.(m)) || '';
    const rec = new MediaRecorder(s, mime ? { mimeType: mime } : undefined);
    const chunks = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);

    let spoke = false;
    let loudFor = 0;
    let quietSince = 0;
    const started = performance.now();
    let raf = 0;
    let finished = false;

    const done = new Promise((resolve) => { rec.onstop = resolve; });
    const stop = () => {
      if (finished) return;
      finished = true;
      cancelAnimationFrame(raf);
      try { rec.state !== 'inactive' && rec.stop(); } catch { /* noop */ }
      try { src.disconnect(); } catch { /* noop */ }
    };
    stopFn = stop;

    // Simple voice-activity detection on loudness.
    let last = performance.now();
    const tick = () => {
      const now = performance.now();
      const dt = now - last; last = now;
      analyser.getFloatTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      const rms = Math.sqrt(sum / buf.length);
      onLevel && onLevel(Math.min(1, rms * 12));
      const loud = rms > 0.02;
      if (loud) { loudFor += dt; quietSince = 0; if (loudFor > 180) spoke = true; } else { loudFor = 0; if (!quietSince) quietSince = now; }
      const elapsed = now - started;
      if ((spoke && quietSince && now - quietSince > silenceMs) || (!spoke && elapsed > startTimeoutMs) || elapsed > maxMs) { stop(); return; }
      raf = requestAnimationFrame(tick);
    };
    rec.start(250);
    raf = requestAnimationFrame(tick);
    await done;
    onLevel && onLevel(0);
    if (!spoke || !chunks.length) return { wav: null, spoke: false, error: null };
    try {
      const wav = await toWav16k(new Blob(chunks, { type: rec.mimeType || 'audio/webm' }));
      return { wav, spoke: true, error: null };
    } catch {
      return { wav: null, spoke: true, error: 'decode-failed' };
    }
  })();
  return { promise, stop: () => stopFn() };
}

/** Decode any recorded blob and re-encode as 16 kHz mono 16-bit WAV. */
export async function toWav16k(blob) {
  const ac = audioCtx();
  const decoded = await ac.decodeAudioData(await blob.arrayBuffer());
  const rate = 16000;
  const length = Math.ceil(decoded.duration * rate);
  const off = new OfflineAudioContext(1, length, rate);
  const node = off.createBufferSource();
  node.buffer = decoded;
  node.connect(off.destination);
  node.start();
  const rendered = await off.startRendering();
  return encodeWav(rendered.getChannelData(0), rate);
}

export function encodeWav(samples, rate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buffer);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, 'RIFF'); v.setUint32(4, 36 + samples.length * 2, true); str(8, 'WAVE');
  str(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, 'data'); v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const x = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
  }
  return new Blob([buffer], { type: 'audio/wav' });
}

export function releaseMic() {
  stream?.getTracks().forEach((t) => t.stop());
  stream = null;
}
