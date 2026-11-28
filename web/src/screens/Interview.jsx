import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api.js';
import { canBrowserListen, canSpeak, listen, speak, stopSpeaking, usingServerSTT } from '../lib/speech.js';
import { canRecord } from '../lib/recorder.js';

const voiceOK = () => canBrowserListen || usingServerSTT();
const canListen = canBrowserListen || canRecord;
import { QUESTIONS, byId, matchField, T, summarySpeech } from '../lib/questions.js';
import { parseYesNo, parsePercent, parseAmount, formatINR } from '../lib/numbers.js';

const now = () => new Date().toISOString();
const ENGINE_LABEL = { wispr: 'Wispr Flow API', sarvam: 'Sarvam', browser: 'Chrome speech' };
const ABORT = 'abort';

const STEPS = [
  { id: 'interview', hi: 'बातचीत', en: 'Interview' },
  { id: 'statement', hi: 'स्टेटमेंट', en: 'Statement' },
  { id: 'checks', hi: 'मिलान', en: 'Cross-check' },
  { id: 'readback', hi: 'पुष्टि', en: 'Read-back' },
  { id: 'send', hi: 'भेजना', en: 'Send' },
];

export default function Interview({ lang, config }) {
  const [phase, setPhase] = useState('home');
  const [prompt, setPrompt] = useState('');
  const [interim, setInterim] = useState('');
  const [heard, setHeard] = useState('');
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [waiting, setWaiting] = useState(null); // 'text' | 'yesno' | 'statement' | 'field'
  const [typing, setTyping] = useState(!canListen);
  const [typed, setTyped] = useState('');
  const [answers, setAnswers] = useState({});
  const [qIndex, setQIndex] = useState(-1);
  const [summary, setSummary] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [activeCheck, setActiveCheck] = useState(null);
  const [followups, setFollowups] = useState([]);
  const [editing, setEditing] = useState(null);
  const [appId, setAppId] = useState(null);
  const [notice, setNotice] = useState(canListen ? '' : 'voice-unsupported');
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [level, setLevel] = useState(0);

  const runRef = useRef(0);
  const waiterRef = useRef(null);
  const listenRef = useRef(null);
  const pausedRef = useRef(false);
  const micBlockedRef = useRef(!canListen);
  const longRef = useRef(false);
  const transcriptRef = useRef([]);
  const audioIdsRef = useRef([]);
  const answersRef = useRef({});
  const langRef = useRef(lang);
  const inputRef = useRef(null);
  langRef.current = lang;

  useEffect(() => () => { runRef.current++; stopSpeaking(); listenRef.current?.stop(); }, []);
  useEffect(() => { if (typing && waiting) inputRef.current?.focus(); }, [typing, waiting]);

  const L = (o) => (typeof o === 'string' ? o : o[langRef.current]);
  const log = (role, text, audioId = null) => {
    if (!text) return;
    transcriptRef.current.push({ at: now(), role, text, ...(audioId ? { audioId } : {}) });
  };
  // Nothing was sent: delete any recordings made so far.
  const discardAudio = () => {
    const ids = audioIdsRef.current;
    audioIdsRef.current = [];
    if (ids.length) api.discardAudio(ids).catch(() => {});
  };
  const setAns = (patch) => { answersRef.current = { ...answersRef.current, ...patch }; setAnswers(answersRef.current); };

  // ---- input plumbing: a turn resolves from voice, typing, or a button ----
  function deliver(payload) {
    const w = waiterRef.current;
    if (!w) return;
    waiterRef.current = null;
    const h = listenRef.current;
    listenRef.current = null;
    h?.stop();
    setListening(false);
    setWaiting(null);
    setInterim('');
    w(payload);
  }

  async function startListening() {
    if (micBlockedRef.current || listenRef.current) return;
    pausedRef.current = false;
    setListening(true);
    setInterim('');
    const long = longRef.current;
    const h = listen({ lang: langRef.current, onInterim: setInterim, onLevel: setLevel, onProcessing: setProcessing, silenceMs: long ? 2400 : 1500, startTimeoutMs: long ? 12000 : 9000 });
    listenRef.current = h;
    const r = await h.promise;
    if (listenRef.current !== h) return; // turn already delivered by typing/button
    listenRef.current = null;
    setListening(false);
    if (r.error === 'not-allowed' || r.error === 'service-not-allowed' || r.error === 'audio-capture') {
      micBlockedRef.current = true;
      setTyping(true);
      setNotice('mic-blocked');
      return; // keep waiting for typed input
    }
    if (r.error === 'network') setNotice('network');
    if (r.error === 'engine-failed') setNotice('engine-failed'); // next turn uses Chrome speech
    if (r.audioId) audioIdsRef.current.push(r.audioId);
    deliver({ text: r.text || '', via: 'voice', audioId: r.audioId || null });
  }

  function waitInput(kind, { long = false } = {}) {
    longRef.current = long;
    return new Promise((resolve) => {
      waiterRef.current = resolve;
      setWaiting(kind);
      if (!pausedRef.current && !micBlockedRef.current) startListening();
    });
  }

  const guard = (my) => { if (runRef.current !== my) throw ABORT; };

  async function say(my, text) {
    guard(my);
    log('saakh', text);
    setPrompt(text);
    setHeard('');
    setSpeaking(true);
    await speak(text, langRef.current);
    setSpeaking(false);
    guard(my);
  }

  async function ask(my, text, kind = 'text', opts) {
    await say(my, text);
    const r = await waitInput(kind, opts);
    guard(my);
    const t = (r.text || '').trim();
    if (t) { log('borrower', t, r.audioId); setHeard(t); }
    return { ...r, text: t };
  }

  // "किराया साढ़े तीन हजार है" -> { value: 3500 } when the new value is in the same sentence
  function directValue(field, said) {
    const q = byId[field];
    if (q.kind === 'amount') { const a = parseAmount(said); if (a && (!q.validate || q.validate(a.value))) return { value: a.value }; }
    if (q.kind === 'percent') { const p = parsePercent(said); if (p) return { value: p.value }; }
    return null;
  }

  async function askYesNo(my, first, retry, { fieldAware = false } = {}) {
    let text = L(first);
    let empties = 0;
    for (;;) {
      const r = await ask(my, text, 'yesno');
      if (r.field) return { yn: 'no', field: r.field, said: '' };
      const yn = parseYesNo(r.text);
      if (fieldAware && yn !== 'yes') {
        // "नहीं, किराया गलत है" or just "किराया गलत है"
        const field = matchField(r.text);
        if (field) return { yn: 'no', field, said: r.text, direct: directValue(field, r.text) };
      }
      if (yn) return { yn, said: r.text };
      if (!r.text) { empties++; if (empties >= 2) setTyping(true); if (empties >= 3) pausedRef.current = true; }
      text = r.text ? L(retry) : L(empties >= 3 ? T.paused : T.sorry);
    }
  }

  async function askField(my, q, firstText) {
    let text = firstText || L(q.prompt);
    let fails = 0;
    let empties = 0;
    for (;;) {
      const r = await ask(my, text, 'text');
      if (!r.text) {
        empties++;
        if (empties >= 2) setTyping(true);
        if (empties >= 3) { pausedRef.current = true; text = L(T.paused); } else text = L(T.sorry);
        continue;
      }
      let v = q.parse(r.text);
      if ((!v || v.value === null || v.value === undefined) && config?.ai === 'on') {
        try {
          const out = await api.aiExtract({ field: q.id, kind: q.kind, question: q.prompt.en, answer: r.text });
          if (out.value !== null && out.value !== undefined && out.value !== '') v = { value: q.kind === 'text' ? String(out.value) : Number(out.value) };
        } catch { /* AI is optional */ }
        guard(my);
      }
      if (!v || v.value === null || v.value === undefined || Number.isNaN(v.value)) {
        fails++;
        if (fails >= 2) setTyping(true);
        text = L(q.reprompt) + (fails >= 2 && canListen ? ' ' + L(T.typeInstead) : '');
        continue;
      }
      if (q.validate && !q.validate(v.value)) { fails++; text = L(T.impossible); continue; }
      return { value: v.value, approx: v.approx, heard: r.text };
    }
  }

  // ---- the conversation ----
  async function run() {
    const my = ++runRef.current;
    transcriptRef.current = [];
    audioIdsRef.current = [];
    answersRef.current = {};
    pausedRef.current = false;
    if (!voiceOK()) { micBlockedRef.current = true; setTyping(true); setNotice('voice-unsupported'); }
    setAnswers({}); setSummary(null); setAnalysis(null); setFollowups([]); setAppId(null); setActiveCheck(null); setEditing(null); setQIndex(-1);
    const consent = {};
    const fups = [];
    const corrections = [];
    let statementInput = { source: 'sample' };

    try {
      // 1. Consent to record
      setPhase('consent');
      const c = await askYesNo(my, T.consent, T.consentRetry);
      if (c.yn === 'no') { discardAudio(); await say(my, L(T.declined)); setPhase('declined'); return; }
      consent.recording = { said: c.said, at: now() };

      // 2. Interview, one question at a time
      setPhase('interview');
      for (let i = 0; i < QUESTIONS.length; i++) {
        const q = QUESTIONS[i];
        setQIndex(i);
        const res = await askField(my, q);
        setAns({ [q.id]: res.value });
        await say(my, q.ack(res.value, langRef.current, res.approx));
      }
      setQIndex(QUESTIONS.length);

      // 3. Statement
      setPhase('statement');
      let st = null;
      let text = L(T.statement);
      while (!st) {
        const r = await ask(my, text, 'statement');
        if (r.statement) { st = r.statement; statementInput = r.statementInput; break; }
        if (parseYesNo(r.text) === 'yes' || /sample|सैंपल|डेमो|demo/i.test(r.text)) {
          st = await api.statement({ source: 'sample' });
          statementInput = { source: 'sample' };
        } else text = L(T.sorry) + ' ' + L(T.statement);
      }
      guard(my);
      setSummary(st.summary);

      // 4. Cross-check what was said against the money
      setPhase('checks');
      await say(my, L(T.comparing));
      let an = await api.analyze(answersRef.current, statementInput);
      guard(my);
      setAnalysis(an);
      const toAsk = an.checks.filter((x) => x.status === 'mismatch' && x.question);
      if (!toAsk.length) await say(my, L(T.allMatch));
      for (const chk of toAsk) {
        setActiveCheck(chk.id);
        let r = await ask(my, L(chk.question), 'text', { long: true });
        if (!r.text) r = await ask(my, L(T.explainAgain), 'text', { long: true });
        const f = { checkId: chk.id, question: L(chk.question), answer: r.text, at: now(), ...(r.audioId ? { audioId: r.audioId } : {}) };
        if (chk.updatesField === 'cash_share' && r.text) {
          const p = parsePercent(r.text);
          const before = answersRef.current.cash_share;
          if (p && p.value !== before && p.value >= 0 && p.value <= 100) {
            f.update = { field: 'cash_share', from: before, to: p.value };
            setAns({ cash_share: p.value });
            an = await api.analyze(answersRef.current, statementInput);
            guard(my);
            setAnalysis(an);
            const c2 = an.checks.find((x) => x.id === 'upi_sales');
            if (c2?.status === 'match') {
              fups.push(f); setFollowups([...fups]);
              await say(my, T.nowMatches(p.value, c2.numbers.expectedUpiDaily, c2.numbers.statementUpiDaily, langRef.current));
              continue;
            }
          }
        }
        fups.push(f); setFollowups([...fups]);
        await say(my, L(T.noted));
      }
      setActiveCheck(null);

      // 5. Read back, correct by voice
      setPhase('readback');
      await say(my, summarySpeech(answersRef.current, langRef.current));
      let yn = await askYesNo(my, T.allCorrect, T.allCorrect, { fieldAware: true });
      while (yn.yn === 'no') {
        let field = yn.field || null;
        let direct = yn.direct || null;
        let tries = 0;
        while (!field) {
          const r = await ask(my, L(tries ? T.whichAgain : T.whichWrong), 'field');
          if (r.field) { field = r.field; break; }
          field = matchField(r.text);
          if (field) direct = directValue(field, r.text);
          tries++;
        }
        const q = byId[field];
        setEditing(field);
        const res = direct || await askField(my, q, T.correctValue(L(q.label), langRef.current));
        corrections.push({ field, from: answersRef.current[field], to: res.value, at: now() });
        setAns({ [field]: res.value });
        setEditing(null);
        api.analyze(answersRef.current, statementInput).then((a2) => { if (runRef.current === my) setAnalysis(a2); }).catch(() => {});
        await say(my, `${L(q.label)}: ${q.show(res.value, langRef.current)}।`);
        const more = await askYesNo(my, T.anythingElse, T.anythingElse, { fieldAware: true });
        yn = more.yn === 'yes' ? { yn: 'no' } : more.field ? more : { yn: 'yes' };
      }

      // 6. Consent to send
      setPhase('send');
      const s = await askYesNo(my, T.sendConsent, T.sendRetry);
      if (s.yn !== 'yes') { discardAudio(); await say(my, L(T.notSent)); setPhase('notsent'); return; }
      consent.send = { said: s.said, at: now() };
      const saved = await api.save({
        lang: langRef.current,
        answers: answersRef.current,
        statement: statementInput,
        followups: fups,
        corrections,
        consent,
        transcript: transcriptRef.current,
      });
      guard(my);
      setAppId(saved.id);
      setPhase('done');
      await say(my, L(T.sent));
    } catch (err) {
      if (err === ABORT) return;
      console.error(err);
      setNotice('error:' + (err.message || 'Something went wrong'));
    }
  }

  function stopAll() {
    runRef.current++;
    discardAudio();
    stopSpeaking();
    const h = listenRef.current; listenRef.current = null; h?.stop();
    waiterRef.current = null;
    setListening(false); setSpeaking(false); setWaiting(null);
    setPhase('home');
  }

  function submitTyped(e) {
    e?.preventDefault();
    const t = typed.trim();
    if (!t || !waiterRef.current) return;
    setTyped('');
    deliver({ text: t, via: 'typed' });
  }

  function micPress() {
    if (phase === 'home' || phase === 'done' || phase === 'declined' || phase === 'notsent') { run(); return; }
    if (speaking) { stopSpeaking(); return; }
    if (listening) { listenRef.current?.stop(); return; }
    if (waiterRef.current) startListening();
  }

  async function pickStatement(kind, file) {
    if (waiting !== 'statement') return;
    try {
      setUploading(true);
      let input = { source: 'sample' };
      if (kind === 'csv') input = { source: 'csv', csv: await file.text() };
      const st = await api.statement(input);
      deliver({ statement: st, statementInput: input, text: '' });
    } catch (err) {
      setNotice('error:' + err.message);
    } finally {
      setUploading(false);
    }
  }

  const running = !['home', 'done', 'declined', 'notsent'].includes(phase);
  const stepIdx = STEPS.findIndex((s) => s.id === phase);
  const hi = lang === 'hi';

  if (!running && phase !== 'done') {
    return <Home lang={lang} config={config} phase={phase} onStart={run} notice={notice} />;
  }

  return (
    <div className="stage">
      <Notice notice={notice} lang={lang} onClose={() => setNotice('')} />

      <ol className="steps" aria-label="progress">
        {STEPS.map((s, i) => (
          <li key={s.id} className={i < stepIdx || phase === 'done' ? 'done' : i === stepIdx ? 'now' : ''}>
            <span className="dot">{i < stepIdx || phase === 'done' ? '✓' : i + 1}</span>
            <span className="lbl">{s[lang]}</span>
          </li>
        ))}
      </ol>
      {phase === 'interview' && (
        <div className="qbar"><div style={{ width: `${(Math.max(0, qIndex) / QUESTIONS.length) * 100}%` }} /></div>
      )}

      <div className="grid">
        <section className="talk">
          {phase === 'done' ? (
            <Done lang={lang} appId={appId} onRestart={run} />
          ) : (
            <>
              <div className={`bubble ${speaking ? 'speaking' : ''}`}>
                <div className="who">साख · Saakh {speaking && <span className="wave"><i /><i /><i /><i /></span>}</div>
                <p className="said">{prompt || '…'}</p>
              </div>

              <div className="you">
                <div className="who">{hi ? 'आप' : 'You'}</div>
                <p className={`heard ${listening ? 'live' : ''}`}>
                  {processing ? <span className="muted">{hi ? 'समझ रही हूँ…' : 'Understanding…'}</span>
                    : listening ? (interim || (hi ? 'सुन रही हूँ…' : 'Listening…')) : heard || <span className="muted">{waiting ? (hi ? 'आपकी बारी' : 'Your turn') : ''}</span>}
                </p>
              </div>

              <div className="controls">
                <button className={`mic ${listening ? 'on' : ''} ${speaking ? 'busy' : ''}`} onClick={micPress} disabled={micBlockedRef.current && !speaking}
                  style={listening ? { boxShadow: `0 0 0 ${Math.round(level * 26)}px rgba(179,57,47,.18)` } : undefined}
                  aria-label={listening ? 'Stop listening' : 'Speak'}>
                  <MicIcon />
                </button>
                <div className="mic-hint">
                  {speaking ? (hi ? 'बोल रही है… (रोकने के लिए दबाएँ)' : 'Speaking… (tap to skip)')
                    : listening ? (hi ? 'बोलिए — रुकने पर अपने आप भेजेगी' : 'Speak — sends when you pause')
                      : waiting ? (micBlockedRef.current ? (hi ? 'नीचे लिखिए' : 'Type below') : (hi ? 'बोलने के लिए दबाएँ' : 'Tap to speak')) : ''}
                </div>
                {waiting === 'yesno' && (
                  <div className="yesno">
                    <button onClick={() => deliver({ text: hi ? 'हाँ' : 'yes' })}>{hi ? 'हाँ' : 'Yes'}</button>
                    <button onClick={() => deliver({ text: hi ? 'नहीं' : 'no' })}>{hi ? 'नहीं' : 'No'}</button>
                  </div>
                )}
              </div>

              {waiting === 'statement' && (
                <div className="statement-pick">
                  <button className="primary" disabled={uploading} onClick={() => pickStatement('sample')}>
                    📄 {hi ? 'सैंपल स्टेटमेंट इस्तेमाल करें' : 'Use sample statement'}
                    <small>{hi ? 'सुनीता जनरल स्टोर · अगस्त–अक्टूबर 2026' : 'Sunita General Store · Aug–Oct 2026'}</small>
                  </button>
                  <label className="ghost">
                    {hi ? 'अपनी CSV फ़ाइल चुनें' : 'Upload a CSV statement'}
                    <input type="file" accept=".csv,text/csv" hidden onChange={(e) => e.target.files[0] && pickStatement('csv', e.target.files[0])} />
                  </label>
                  <a className="tiny" href="/api/statement/sample.csv" target="_blank" rel="noreferrer">{hi ? 'सैंपल फ़ाइल देखें' : 'View the sample file'}</a>
                </div>
              )}

              {(typing || waiting === 'field') && waiting && (
                <form className="typebox" onSubmit={submitTyped}>
                  <input ref={inputRef} value={typed} onChange={(e) => setTyped(e.target.value)}
                    placeholder={hi ? 'यहाँ लिखिए… जैसे "ढाई हजार"' : 'Type here… e.g. "2500"'} />
                  <button type="submit">{hi ? 'भेजें' : 'Send'}</button>
                </form>
              )}
              {!typing && waiting && waiting !== 'statement' && (
                <button className="link" onClick={() => setTyping(true)}>⌨️ {hi ? 'लिखकर जवाब दें' : 'Type instead'}</button>
              )}
              <button className="link stop" onClick={stopAll}>{hi ? 'बंद करें' : 'Stop'}</button>
            </>
          )}
        </section>

        <aside className="panel">
          {(phase === 'checks' || ((phase === 'readback' || phase === 'send' || phase === 'done') && analysis)) && analysis && (
            <Checks analysis={analysis} summary={summary} active={activeCheck} followups={followups} lang={lang} />
          )}
          {phase === 'statement' && summary && <StatementCard summary={summary} lang={lang} />}
          <Understood answers={answers} lang={lang} current={phase === 'interview' ? QUESTIONS[qIndex]?.id : null}
            editing={editing} tappable={phase === 'readback' && !!waiting}
            onTap={(id) => deliver({ field: id, text: '' })} big={phase === 'readback'} />
        </aside>
      </div>
    </div>
  );
}

function Home({ lang, config, phase, onStart, notice }) {
  const hi = lang === 'hi';
  return (
    <div className="home">
      <Notice notice={notice} lang={lang} />
      {phase === 'declined' && <p className="flash">{hi ? 'कुछ भी रिकॉर्ड या शेयर नहीं किया गया।' : 'Nothing was recorded or shared.'}</p>}
      {phase === 'notsent' && <p className="flash">{hi ? 'जानकारी नहीं भेजी गई।' : 'Nothing was sent.'}</p>}
      <p className="eyebrow">{hi ? 'छोटे व्यापार के लिए लोन, बात करके' : 'A business loan application, by talking'}</p>
      <h1>{hi ? <>अपने व्यापार के बारे में <em>बताइए</em></> : <>Tell us about your <em>business</em></>}</h1>
      <p className="lede">
        {hi ? 'हिंदी, हिंग्लिश या अंग्रेज़ी में बोलिए। लगभग 5 मिनट। कुछ पढ़ना या लिखना नहीं।'
          : 'Speak in Hindi, Hinglish or English. About 5 minutes. Nothing to read or type.'}
      </p>
      <button className="mic hero" onClick={onStart} aria-label="Start">
        <MicIcon />
      </button>
      <p className="start-lbl">{hi ? 'शुरू करने के लिए दबाएँ' : 'Tap to start'}</p>

      <ol className="how">
        <li><span>🗣️</span>{hi ? 'अपने काम के बारे में बताइए' : 'Talk about your business'}</li>
        <li><span>📄</span>{hi ? 'UPI स्टेटमेंट दीजिए' : 'Share your UPI statement'}</li>
        <li><span>🔍</span>{hi ? 'फ़र्क हो तो साख पूछेगी' : 'Saakh asks about any gaps'}</li>
        <li><span>✅</span>{hi ? 'सुनिए, सुधारिए, भेजिए' : 'Hear it back, correct, send'}</li>
      </ol>

      <div className="badges">
        <span className={voiceOK() ? 'ok' : 'warn'}>{voiceOK() ? '🎙️ Voice ready' : '⚠️ Voice needs Chrome — typing works'}</span>
        {!canSpeak && <span className="warn">🔇 No speech output in this browser</span>}
        <span className="ok" title="Speech recognition engine">🗣️ {ENGINE_LABEL[config?.stt] || ENGINE_LABEL.browser}</span>
        <span className={config?.tts === 'sarvam' ? 'ok' : 'off'}>🔊 Voice: {config?.tts === 'sarvam' ? 'Sarvam' : 'browser'}</span>
        <span className={config?.ai === 'on' ? 'ok' : 'off'}>AI: {config?.ai || '…'}</span>
      </div>
      <p className="fine">
        {hi ? 'साख कभी लोन मंज़ूर या नामंज़ूर नहीं करती। फ़ैसला लोन अधिकारी का होता है।' : 'Saakh never approves or rejects a loan. The loan officer decides.'}
        <br />
        {config?.stt === 'sarvam'
          ? 'Speech is processed by Sarvam, an India-hosted service.'
          : config?.stt === 'wispr'
            ? 'Speech recognition by the Wispr Flow API.'
            : 'Prototype: speech recognition runs in Chrome (audio is processed by Google). Add a Wispr or Sarvam key to switch engines.'}
      </p>
    </div>
  );
}

function Done({ lang, appId, onRestart }) {
  const hi = lang === 'hi';
  return (
    <div className="done">
      <div className="tick">✓</div>
      <h2>{hi ? 'भेज दिया गया' : 'Sent to the loan officer'}</h2>
      <p>{hi ? 'लोन अधिकारी आपकी जानकारी देखकर फ़ैसला करेंगे। साख कोई फ़ैसला नहीं करती।' : 'The loan officer will review it and decide. Saakh does not make the decision.'}</p>
      <a className="btn primary" href={`#/report/${appId}`}>{hi ? 'लोन अधिकारी की रिपोर्ट देखें →' : 'Open the lender report →'}</a>
      <button className="link" onClick={onRestart}>{hi ? 'नई बातचीत शुरू करें' : 'Start a new interview'}</button>
    </div>
  );
}

function Notice({ notice, lang, onClose }) {
  if (!notice) return null;
  const hi = lang === 'hi';
  const msg = notice === 'voice-unsupported'
    ? (hi ? 'इस ब्राउज़र में आवाज़ पहचान नहीं है। Chrome में खोलें, या लिखकर जवाब दें।' : 'This browser cannot recognise speech. Open in Chrome, or type your answers.')
    : notice === 'mic-blocked'
      ? (hi ? 'माइक की अनुमति नहीं मिली। एड्रेस बार में माइक की अनुमति दें, या लिखकर जवाब दें।' : 'Microphone permission was blocked. Allow it in the address bar, or type your answers.')
      : notice === 'engine-failed'
        ? (hi ? 'आवाज़ सेवा में दिक्कत आई। अब ब्राउज़र की आवाज़ पहचान इस्तेमाल हो रही है। कृपया फिर से बोलिए।' : 'The speech service had a problem. Switched to browser speech recognition. Please say that again.')
      : notice === 'network'
        ? (hi ? 'आवाज़ पहचान के लिए इंटरनेट चाहिए। आप लिखकर भी जवाब दे सकते हैं।' : 'Speech recognition needs internet. You can type instead.')
        : notice.replace(/^error:/, '');
  return (
    <div className="notice" role="status">
      <span>{msg}</span>
      {onClose && <button onClick={onClose} aria-label="Dismiss">×</button>}
    </div>
  );
}

function Understood({ answers, lang, current, editing, tappable, onTap, big }) {
  const hi = lang === 'hi';
  const filled = QUESTIONS.filter((q) => answers[q.id] !== undefined || q.id === current);
  return (
    <div className={`understood ${big ? 'big' : ''}`}>
      <h3>{hi ? 'साख ने क्या समझा' : 'What Saakh understood'}{tappable && <small>{hi ? ' · गलत हो तो टैप करें' : ' · tap to fix'}</small>}</h3>
      {!filled.length && <p className="muted">{hi ? 'आपके जवाब यहाँ दिखेंगे।' : 'Your answers will appear here.'}</p>}
      <div className="cards">
        {filled.map((q) => {
          const has = answers[q.id] !== undefined;
          return (
            <button key={q.id} type="button" disabled={!tappable}
              className={`card ${q.id === current ? 'current' : ''} ${editing === q.id ? 'editing' : ''}`}
              onClick={() => tappable && onTap(q.id)}>
              <span className="ic">{q.icon}</span>
              <span className="k">{q.label[lang]}</span>
              <span className="v">{has ? q.show(answers[q.id], lang) : '…'}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function StatementCard({ summary, lang }) {
  const hi = lang === 'hi';
  return (
    <div className="stmt">
      <h3>📄 {hi ? 'स्टेटमेंट' : 'Statement'}</h3>
      <dl>
        <div><dt>{hi ? 'अवधि' : 'Period'}</dt><dd>{summary.period.from} → {summary.period.to}</dd></div>
        <div><dt>{hi ? 'UPI से रोज़ (औसत)' : 'UPI in per day'}</dt><dd>{formatINR(summary.upiDailyAvg)}</dd></div>
        <div><dt>{hi ? 'सप्लायर्स को / महीना' : 'To suppliers / month'}</dt><dd>{formatINR(summary.supplierMonthly)}</dd></div>
        <div><dt>{hi ? 'नकद जमा / महीना' : 'Cash deposits / month'}</dt><dd>{formatINR(summary.cashDepositsMonthly)}</dd></div>
      </dl>
    </div>
  );
}

const STATUS = {
  match: { hi: 'मेल खाता है', en: 'Matches', cls: 'ok' },
  mismatch: { hi: 'फ़र्क है', en: 'Gap found', cls: 'flag' },
  info: { hi: 'सबूत', en: 'Evidence', cls: 'info' },
};

function Checks({ analysis, active, followups, lang }) {
  const hi = lang === 'hi';
  const asked = new Set(followups.map((f) => f.checkId));
  return (
    <div className="checks">
      <h3>🔍 {hi ? 'बताई बातें बनाम पैसे का हिसाब' : 'What was said vs what the money shows'}</h3>
      {analysis.checks.map((c) => {
        const s = STATUS[c.status];
        const resolved = asked.has(c.id) && c.status === 'match';
        return (
          <div key={c.id} className={`check ${c.id === active ? 'active' : ''} ${s.cls}`}>
            <div className="row">
              <span className="title">{c.title}</span>
              <span className={`chip ${resolved ? 'ok' : s.cls}`}>{resolved ? (hi ? 'समझाया · अब मेल' : 'Explained · now matches') : s[lang]}</span>
            </div>
            {c.id === 'upi_sales' && (
              <Compare lang={lang}
                a={{ k: hi ? 'आपकी बात से UPI / दिन' : 'Expected UPI / day', v: c.numbers.expectedUpiDaily }}
                b={{ k: hi ? 'स्टेटमेंट में / दिन' : 'Statement / day', v: c.numbers.statementUpiDaily }} />
            )}
            {c.id === 'supplier' && (
              <Compare lang={lang}
                a={{ k: hi ? 'बताया सामान / महीना' : 'Stated stock / month', v: c.numbers.statedMonthlyStock }}
                b={{ k: hi ? 'सप्लायर्स को / महीना' : 'Paid to suppliers / month', v: c.numbers.statementSupplierMonthly }} />
            )}
            {(c.id === active || c.kind !== 'statement') && <p className="formula">{c.formula}</p>}
          </div>
        );
      })}
      <p className="fine">Typical-margin ranges are illustrative, to be set with the lender.</p>
    </div>
  );
}

function Compare({ a, b }) {
  return (
    <div className="compare">
      <div><small>{a.k}</small><strong>{formatINR(a.v)}</strong></div>
      <span className="vs">vs</span>
      <div><small>{b.k}</small><strong>{formatINR(b.v)}</strong></div>
    </div>
  );
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" width="40%" height="40%" aria-hidden="true">
      <path fill="currentColor" d="M12 15a3.5 3.5 0 0 0 3.5-3.5v-6a3.5 3.5 0 1 0-7 0v6A3.5 3.5 0 0 0 12 15Zm6-3.5a1 1 0 1 0-2 0 4 4 0 0 1-8 0 1 1 0 1 0-2 0 6 6 0 0 0 5 5.91V20H8.5a1 1 0 1 0 0 2h7a1 1 0 1 0 0-2H13v-2.59a6 6 0 0 0 5-5.91Z" />
    </svg>
  );
}
