/* Saakh front end. The server owns the state machine; per turn the browser
   speaks `say[]`, listens as `listen` says, sends what it heard, renders the reply.
   Contract: docs/CONTRACT.md (including "Languages"). Vanilla JS, no build step. */
(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition || null;
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const inr = (n) => '₹' + Math.round(Number(n) || 0).toLocaleString('en-IN');

  const EASE_OUT = 'cubic-bezier(0.23, 1, 0.32, 1)';
  const SILENCE_MS = 8000;
  const POST_SPEECH_GAP_MS = 250;
  const LS_KEY = 'saakh.lang';

  /* ------------------------------------------------------------------ i18n */
  // Beta languages use the English chrome; only Saakh's speech is in their language.
  const I18N = {
    en: {
      aria_conversation: 'Conversation',
      intro_title: 'Talk. Saakh writes your loan file.',
      intro_line: 'Answer a few short questions out loud. Every figure is read back to you, and the lender hears your answers in your own voice.',
      lender_view: 'Lender view',
      all_apps: 'All applications',
      continue_typing: 'Continue without the microphone',
      stmt_use: 'Use your own bank statement (CSV)',
      stmt_clear: 'Remove',
      stmt_chosen: '{name} will be read when you start',
      stmt_reading: 'Reading your statement',
      stmt_read: 'Statement read: {days} days',
      stmt_failed: '{msg} Using the sample statement instead.',
      stmt_failed_generic: 'That file could not be read as a bank statement.',
      yes: 'Yes',
      no: 'No',
      type_instead: 'Type instead',
      type_label: 'Your answer',
      send: 'Send',
      mic_off_type: 'Microphone is off. Type your answer below.',
      pick_hint: 'Or tap the item in your record that is wrong',
      st_label: 'Bank statement',
      st_sample: 'Sample',
      st_uploaded: 'Uploaded',
      st_days: '{days} days',
      choose_language: 'Language',
      needs_key: 'Needs Sarvam key',
      beta: 'beta',
      start: 'Start',
      mic_note: 'Saakh will ask to use your microphone.',
      mic_asking: 'Allow the microphone to begin.',
      you_said: 'You said',
      sb_done: 'Done',
      sb_title: 'Sample: today\'s payments',
      sb_total: '{n} payments, {sum}',
      sb_total_one: '{n} payment, {sum}',
      sb_waiting: 'Waiting for a payment announcement',
      open_file: 'Open lender file',
      qr_caption: 'Scan to open the file on a phone',
      res_title: 'What your voice got you',
      res_sub: 'Talked once. Checked against your money. Here is what you walk away with.',
      pp_kicker: 'Saakh Business Passport',
      pp_share: 'Share on WhatsApp',
      pp_file: 'Open lender file',
      res_offers: 'Offers from your file',
      res_coach: 'Your credit coach',
      res_fine: 'Lenders A, B and C are simulated. Offers are estimates from your own numbers; a real lender decides. Saakh gives no score.',
      res_answers: 'Show my answers',
      res_hide: 'Show my results',
      pp_sales: 'Sales a month (est.)', pp_cash: 'Cash / digital', pp_checked: 'Checked against', pp_checks: 'Checks consistent',
      pp_afford: 'Can afford', pp_voice: 'Built by voice in', pp_days: 'days of bank data', pp_min: 'min', pp_month: '/ month', pp_years: 'years',
      of_best: 'Best for you', of_month: 'a month', of_for: 'for', of_months: 'months', of_total: 'total repaid', of_notyet: 'Not yet', of_rate: 'a year',
      qr_local: 'Phone scan needs this page opened from your computer’s Wi-Fi address (e.g. http://192.168.x.x:8000) or a public link. On this computer, use the button.',
      qr_alt: 'QR code for the lender file',
      ended: 'The conversation has ended. Nothing more will be recorded.',
      restart: 'Start again',
      erase: 'Delete my data',
      erase_q: 'Your voice clips and answers will be permanently deleted from this machine. Delete them?',
      erase_yes: 'Yes, delete',
      erase_no: 'Keep it',
      retry: 'Try again',
      ledger_title: 'Your record',
      ledger_empty: 'Fills in as you speak',
      ledger_meta: 'File {sid} · {date}',
      amount: 'Amount',
      prototype: 'Prototype: simulated lender and payment data',
      phase_speaking: 'Saakh is speaking',
      phase_listening: 'Your turn. I\'m listening',
      phase_thinking: 'Working it out',
      phase_soundbox: 'Listening to the soundbox',
      no_mic_debug: 'No microphone: type in the debug box',
      not_understood: 'No figure caught',
      not_captured: 'Not captured',
      skipped: 'Later',
      seal: 'Confirmed',
      say_again: 'Didn\'t catch that. Please say it again.',
      need_chrome: 'Please open this in Chrome',
      net_needed: 'Speech recognition needs the internet. Check the connection and try again.',
      answer_failed: 'Your answer could not be sent. Check the connection or server and try again.',
      session_failed: 'Could not reach the server. Try again in a moment.',
      session_lost: 'That conversation was not found. Please start again.',
      mic_denied: 'Microphone access was blocked. Click the lock icon in the address bar, allow the microphone, then press Start.',
      mic_missing: 'No microphone found. Connect one, then press Start.',
      mic_busy: 'The microphone is in use by another app. Close it, then press Start.',
      mic_generic: 'The microphone could not start. Open this in Chrome and try again.',
      mic_off_soundbox: 'Microphone is off. Press Done to continue.',
      ro_server: 'Connecting to server',
      ro_voice_sarvam: 'Sarvam voice',
      ro_voice_browser: 'Browser voice',
      ro_ears_sarvam: 'Sarvam listening',
      ro_ears_browser: 'Browser listening',
      loan_label: 'Loan {p}, {m} months',
      loan_total: 'Total {t}',
      loan_sub: '{emi} a month, about {day} a day. Assumes {rate}% a year; an estimate only.',
      cc_fallback: 'Sample: today\'s payments',
      cc_statement: 'Sample: bank statement',
    },
    hi: {
      aria_conversation: 'बातचीत',
      intro_title: 'बोलिए। साख आपकी लोन फ़ाइल लिखेगी।',
      intro_line: 'कुछ छोटे सवालों के जवाब बोलकर दीजिए। हर रकम आपको दोहराकर सुनाई जाएगी, और लोन कंपनी आपके जवाब आपकी अपनी आवाज़ में सुनेगी।',
      lender_view: 'लोन कंपनी का पन्ना',
      all_apps: 'सभी अर्ज़ियाँ',
      continue_typing: 'माइक के बिना आगे बढ़ें',
      stmt_use: 'अपना बैंक स्टेटमेंट (CSV) लगाएँ',
      stmt_clear: 'हटाएँ',
      stmt_chosen: '{name} शुरू करने पर पढ़ा जाएगा',
      stmt_reading: 'आपका स्टेटमेंट पढ़ रही हूँ',
      stmt_read: 'स्टेटमेंट पढ़ लिया: {days} दिन',
      stmt_failed: '{msg} नमूना स्टेटमेंट से काम चलाएँगे।',
      stmt_failed_generic: 'यह फ़ाइल बैंक स्टेटमेंट की तरह पढ़ी नहीं जा सकी।',
      yes: 'हाँ',
      no: 'नहीं',
      type_instead: 'लिखकर बताएँ',
      type_label: 'आपका जवाब',
      send: 'भेजें',
      mic_off_type: 'माइक बंद है। नीचे लिखकर जवाब दीजिए।',
      pick_hint: 'या खाते में जो बात गलत है, उस पर टैप कीजिए',
      st_label: 'बैंक स्टेटमेंट',
      st_sample: 'नमूना',
      st_uploaded: 'आपका लगाया हुआ',
      st_days: '{days} दिन',
      choose_language: 'भाषा',
      needs_key: 'Sarvam key चाहिए',
      beta: 'beta',
      start: 'शुरू करें',
      mic_note: 'साख आपसे माइक की अनुमति माँगेगी।',
      mic_asking: 'शुरू करने के लिए माइक की अनुमति दीजिए।',
      you_said: 'आपकी बात',
      sb_done: 'हो गया',
      sb_title: 'नमूना: आज के भुगतान',
      sb_total: '{n} भुगतान, {sum}',
      sb_total_one: '{n} भुगतान, {sum}',
      sb_waiting: 'भुगतान की आवाज़ का इंतज़ार है',
      open_file: 'लोन फ़ाइल खोलें',
      qr_caption: 'फ़ोन से स्कैन करके फ़ाइल देखें',
      res_title: 'आपकी आवाज़ से आपको क्या मिला',
      res_sub: 'एक बार बात की, पैसों के हिसाब से मिलान हुआ। यह रहा आपका नतीजा।',
      pp_kicker: 'साख बिज़नेस पासपोर्ट',
      pp_share: 'WhatsApp पर भेजें',
      pp_file: 'लोन फ़ाइल खोलें',
      res_offers: 'आपकी फ़ाइल पर ऑफ़र',
      res_coach: 'आपका क्रेडिट कोच',
      res_fine: 'संस्था A, B और C नकली (सिमुलेटेड) हैं। ऑफ़र आपके ही बताए हिसाब से अंदाज़ा हैं; असली फ़ैसला लोन देने वाली संस्था करेगी। साख कोई स्कोर नहीं देती।',
      res_answers: 'मेरे जवाब दिखाएँ',
      res_hide: 'मेरा नतीजा दिखाएँ',
      pp_sales: 'महीने की बिक्री (अंदाज़ा)', pp_cash: 'नकद / डिजिटल', pp_checked: 'मिलान', pp_checks: 'मेल खाती जाँच',
      pp_afford: 'किस्त भर सकते हैं', pp_voice: 'आवाज़ से बना', pp_days: 'दिन का बैंक डेटा', pp_min: 'मिनट में', pp_month: '/ महीना', pp_years: 'साल',
      of_best: 'आपके लिए सबसे अच्छा', of_month: 'महीना', of_for: '', of_months: 'महीने', of_total: 'कुल वापसी', of_notyet: 'अभी नहीं', of_rate: 'सालाना',
      qr_local: 'फ़ोन से स्कैन के लिए यह पेज कंप्यूटर के Wi-Fi पते (जैसे http://192.168.x.x:8000) या पब्लिक लिंक से खोलें। इस कंप्यूटर पर बटन दबाएँ।',
      qr_alt: 'लोन फ़ाइल का QR कोड',
      ended: 'बातचीत बंद हुई। अब कुछ रिकॉर्ड नहीं होगा।',
      restart: 'फिर से शुरू करें',
      erase: 'मेरा डेटा मिटाएँ',
      erase_q: 'आपकी आवाज़ और सारे जवाब इस मशीन से हमेशा के लिए मिट जाएँगे। मिटाएँ?',
      erase_yes: 'हाँ, मिटाएँ',
      erase_no: 'रहने दें',
      retry: 'फिर कोशिश करें',
      ledger_title: 'आपका खाता',
      ledger_empty: 'आप बोलेंगे, यह भरता जाएगा',
      ledger_meta: 'फ़ाइल {sid} · {date}',
      amount: 'रकम',
      prototype: 'प्रोटोटाइप: लोन कंपनी और भुगतान का डेटा नमूना है',
      phase_speaking: 'साख बोल रही है',
      phase_listening: 'अब आप बोलिए, मैं सुन रही हूँ',
      phase_thinking: 'समझ रही हूँ',
      phase_soundbox: 'साउंडबॉक्स सुन रही हूँ',
      no_mic_debug: 'माइक नहीं है: debug में लिखकर भेजिए',
      not_understood: 'रकम समझ नहीं आई',
      not_captured: 'दर्ज नहीं हुआ',
      skipped: 'बाद में',
      seal: 'सही',
      say_again: 'सुनाई नहीं दिया, एक बार फिर बोलिए।',
      need_chrome: 'कृपया Chrome में खोलें',
      net_needed: 'आवाज़ पहचानने के लिए इंटरनेट चाहिए। इंटरनेट जाँचकर फिर कोशिश करें।',
      answer_failed: 'जवाब भेजा नहीं जा सका। इंटरनेट या सर्वर जाँचकर फिर कोशिश करें।',
      session_failed: 'सर्वर से जुड़ नहीं पाए। थोड़ी देर में फिर कोशिश करें।',
      session_lost: 'पिछली बातचीत नहीं मिली। नए सिरे से शुरू कीजिए।',
      mic_denied: 'माइक की अनुमति नहीं मिली। ऊपर पता-पट्टी में ताले के निशान पर क्लिक करें, माइक को Allow करें, फिर "शुरू करें" दबाएँ।',
      mic_missing: 'कोई माइक नहीं मिला। माइक लगाइए, फिर "शुरू करें" दबाएँ।',
      mic_busy: 'माइक किसी और ऐप में चल रहा है। उसे बंद करके "शुरू करें" दबाएँ।',
      mic_generic: 'माइक शुरू नहीं हो पाया। Chrome में खोलकर फिर कोशिश करें।',
      mic_off_soundbox: 'माइक बंद है। "हो गया" दबाकर आगे बढ़िए।',
      ro_server: 'सर्वर से जुड़ रहे हैं',
      ro_voice_sarvam: 'Sarvam आवाज़',
      ro_voice_browser: 'ब्राउज़र आवाज़',
      ro_ears_sarvam: 'Sarvam सुन रहा है',
      ro_ears_browser: 'ब्राउज़र सुन रहा है',
      loan_label: 'लोन {p}, {m} महीने',
      loan_total: 'कुल {t}',
      loan_sub: 'हर महीने {emi}, रोज़ लगभग {day}। {rate}% सालाना ब्याज मानकर, सिर्फ़ अंदाज़ा।',
      cc_fallback: 'नमूना: आज के भुगतान',
      cc_statement: 'नमूना: बैंक खाता',
    },
  };

  // Shown before a session exists, in question order (same ids the server uses).
  const SLOTS = ['name', 'shop_type_years', 'sales_good_day', 'sales_slow_day', 'cash_share', 'rent', 'stock_monthly', 'household_monthly', 'other_emi', 'loan_need'];
  const SLOT_LABELS = {
    en: ['Name', 'Shop and years running', 'Sales on a good day', 'Sales on a slow day', 'Cash share', 'Monthly rent', 'Stock bought monthly', 'Household spending', 'Other EMIs', 'Loan needed'],
    hi: ['नाम', 'दुकान', 'अच्छे दिन की बिक्री', 'हल्के दिन की बिक्री', 'नकद हिस्सा', 'किराया', 'महीने का माल', 'घर का महीने का खर्च', 'दूसरी किस्त', 'लोन की ज़रूरत'],
  };
  const FALLBACK_LANGS = [
    { code: 'en-IN', name: 'English', native: 'English', available: true, beta: false },
    { code: 'hi-IN', name: 'Hindi', native: 'हिन्दी', available: true, beta: false },
  ];

  const S = {
    status: null,
    langs: FALLBACK_LANGS,
    lang: 'en-IN',           // chosen on the start screen
    sessionLang: 'en-IN',    // what the server says the session speaks
    ui: 'en',
    tts: 'browser',
    stt: 'browser',
    sid: null,
    turn: null,
    epoch: 0,                // bumps on every new turn or cancel; stale callbacks compare against it
    inflight: false,
    starting: false,
    view: 'start',
    phase: 'idle',
    phaseLabel: null,
    debug: params.has('debug'),
    skipSpeech: false,
    cancels: [],
    stream: null,
    micOk: false,
    ctx: null,
    micAn: null,
    ttsAn: null,
    audio: null,
    voicesReady: Promise.resolve(),
    speakDone: null,
    synth: { active: false, kick: 0 },
    utter: null,
    prev: {},
    oldVal: {},
    sbQueue: Promise.resolve(),
    sbShown: 0,
    sbTotalShown: 0,
    sbCount: 0,
    sbAnim: 0,
    samplePlayer: null,
    statementFile: null,     // optional CSV chosen on the start screen
    micBlocked: false,       // mic denied, missing or unsupported: offer typing
    missCount: 0,            // turns in a row where nothing usable was heard
    lastEvent: null,
  };

  const log = (...a) => { if (S.debug) console.log('[saakh]', ...a); };

  function t(key, vars) {
    let s = (I18N[S.ui] && I18N[S.ui][key]) || I18N.en[key] || key;
    if (vars) Object.keys(vars).forEach((k) => { s = s.split('{' + k + '}').join(vars[k]); });
    return s;
  }

  function applyI18n() {
    document.querySelectorAll('[data-i18n]').forEach((el) => { el.textContent = t(el.dataset.i18n); });
    document.querySelectorAll('[data-i18n-aria]').forEach((el) => { el.setAttribute('aria-label', t(el.dataset.i18nAria)); });
    $('qr-img').alt = t('qr_alt');
    document.title = S.ui === 'hi' ? 'साख' : 'Saakh';
  }

  function setUiFor(code) {
    S.ui = /^hi/i.test(code) ? 'hi' : 'en';
    document.documentElement.lang = code;
    document.body.dataset.ui = S.ui;
    applyI18n();
    renderBadges();
    setPhase(S.phase, S.phaseLabel);
  }

  /* ------------------------------------------------------------------ HTTP */

  async function api(path, opts = {}, timeoutMs = 15000) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeoutMs);
    try {
      const res = await fetch(path, { ...opts, signal: ctl.signal });
      if (!res.ok) {
        const e = new Error(path + ' ' + res.status);
        e.status = res.status;
        throw e;
      }
      return res;
    } finally {
      clearTimeout(timer);
    }
  }

  async function postJSON(path, body, retry = 1) {
    for (let i = 0; ; i++) {
      try {
        const r = await api(path, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
        return await r.json();
      } catch (e) {
        const clientErr = e.status && e.status >= 400 && e.status < 500;
        if (i >= retry || clientErr) throw e;
        await sleep(700);
      }
    }
  }

  /* ------------------------------------------------- status and languages */

  function readStoredLang() {
    try { return localStorage.getItem(LS_KEY); } catch (e) { return null; }
  }
  function storeLang(code) {
    try { localStorage.setItem(LS_KEY, code); } catch (e) { /* private mode */ }
  }

  async function loadStatus() {
    try {
      const r = await api('/api/status', {}, 6000);
      S.status = await r.json();
    } catch (e) {
      S.status = null;
      setTimeout(() => { if (!S.status) loadStatus(); }, 3000);
    }
    const st = S.status || {};
    S.tts = st.tts === 'sarvam' ? 'sarvam' : 'browser';
    S.stt = st.stt === 'sarvam' ? 'sarvam' : 'browser';
    S.langs = Array.isArray(st.languages) && st.languages.length ? st.languages : FALLBACK_LANGS;
    if (!S.sid) {
      const wanted = readStoredLang() || st.default_lang || 'en-IN';
      const ok = S.langs.find((l) => l.code === wanted && l.available !== false);
      chooseLang(ok ? ok.code : (st.default_lang || 'en-IN'), false);
    }
    renderBadges();
    checkBrowser();
  }

  function chooseLang(code, remember) {
    S.lang = code;
    if (remember) storeLang(code);
    setUiFor(code);
    renderLangs();
    if (!S.sid) renderPlaceholderRows();
    checkBrowser();
  }

  function renderLangs() {
    const grid = $('lang-grid');
    grid.textContent = '';
    S.langs.forEach((l) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'lang';
      b.setAttribute('role', 'radio');
      const checked = l.code === S.lang;
      b.setAttribute('aria-checked', String(checked));
      b.tabIndex = checked ? 0 : -1;
      b.dataset.code = l.code;
      const nat = document.createElement('span');
      nat.className = 'native';
      nat.lang = l.code;
      nat.textContent = l.native || l.name || l.code;
      const meta = document.createElement('span');
      meta.className = 'meta';
      meta.lang = 'en';
      if (l.available === false) {
        b.disabled = true;
        meta.textContent = t('needs_key');
      } else {
        meta.textContent = l.name && l.name !== l.native ? l.name : l.code;
      }
      if (l.beta) {
        const tag = document.createElement('span');
        tag.className = 'beta';
        tag.textContent = t('beta');
        meta.appendChild(tag);
      }
      b.append(nat, meta);
      b.addEventListener('click', () => chooseLang(l.code, true));
      grid.appendChild(b);
    });
  }

  // Arrow keys move within the radio group, as a radio group should.
  function onLangKey(e) {
    if (!['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].includes(e.key)) return;
    const opts = [...$('lang-grid').querySelectorAll('.lang:not([disabled])')];
    const i = opts.findIndex((o) => o.dataset.code === S.lang);
    if (i < 0) return;
    e.preventDefault();
    const d = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : -1;
    const next = opts[(i + d + opts.length) % opts.length];
    chooseLang(next.dataset.code, true);
    const el = $('lang-grid').querySelector('[data-code="' + next.dataset.code + '"]');
    if (el) el.focus();
  }

  function renderBadges() {
    const box = $('readouts');
    box.textContent = '';
    const add = (text, cls, lang) => {
      const s = document.createElement('span');
      s.className = 'readout' + (cls ? ' ' + cls : '');
      if (lang) s.lang = lang;
      const dot = document.createElement('i');
      dot.setAttribute('aria-hidden', 'true');
      s.append(dot, document.createTextNode(text));
      box.appendChild(s);
    };
    if (!S.status) { add(t('ro_server'), 'warn'); return; }
    add(t(S.tts === 'sarvam' ? 'ro_voice_sarvam' : 'ro_voice_browser'), S.tts === 'sarvam' ? 'live' : '');
    // A separate listening read-out only when it differs from the voice engine (e.g. after a fallback).
    if (S.stt !== S.tts) add(t(S.stt === 'sarvam' ? 'ro_ears_sarvam' : 'ro_ears_browser'), S.stt === 'sarvam' ? 'live' : '');
    if (S.status.llm === 'not set') add('AI key not set: scripted mode', '', 'en');
  }

  function needsChrome() {
    return S.stt === 'browser' && !SR;
  }

  function checkBrowser() {
    const btn = $('start-btn');
    if (needsChrome()) {
      startNote(t('need_chrome'), true);
      btn.disabled = !S.debug;
    } else {
      btn.disabled = S.starting;
    }
  }

  function startNote(text, warn) {
    const n = $('start-note');
    n.textContent = text;
    n.classList.toggle('warn', !!warn);
  }

  /* ----------------------------------------------------------------- audio */

  function initVoices() {
    if (!('speechSynthesis' in window)) return;
    try { speechSynthesis.cancel(); } catch (e) { /* ignore */ }
    S.voicesReady = new Promise((resolve) => {
      if ((speechSynthesis.getVoices() || []).length) return resolve();
      speechSynthesis.addEventListener('voiceschanged', () => resolve());
      setTimeout(resolve, 2500);
    });
  }

  function pickVoice(code) {
    if (!('speechSynthesis' in window)) return null;
    const list = speechSynthesis.getVoices() || [];
    const lc = (v) => (v.lang || '').replace('_', '-').toLowerCase();
    const want = code.toLowerCase();
    const base = want.split('-')[0];
    if (base === 'en') {
      return list.find((v) => lc(v).startsWith('en-in')) || list.find((v) => lc(v).startsWith('en')) || null;
    }
    return list.find((v) => lc(v) === want) || list.find((v) => lc(v).startsWith(base)) || null;
  }

  // Runs inside the start tap so autoplay and speech are unlocked.
  function ensureAudio() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!S.ctx && AC) {
      try { S.ctx = new AC(); } catch (e) { S.ctx = null; }
    }
    if (S.ctx && S.ctx.state === 'suspended') S.ctx.resume().catch(() => {});
    if (!S.audio) {
      S.audio = new Audio();
      S.audio.preload = 'auto';
      if (S.ctx) {
        try {
          const src = S.ctx.createMediaElementSource(S.audio);
          S.ttsAn = S.ctx.createAnalyser();
          S.ttsAn.fftSize = 2048;
          S.ttsAn.smoothingTimeConstant = 0.2;
          src.connect(S.ttsAn);
          S.ttsAn.connect(S.ctx.destination);
        } catch (e) { S.ttsAn = null; }
      }
    }
    if ('speechSynthesis' in window) {
      try {
        const u = new SpeechSynthesisUtterance(' ');
        u.volume = 0;
        speechSynthesis.speak(u);
      } catch (e) { /* ignore */ }
    }
  }

  function adoptStream(stream) {
    if (S.stream && S.stream.active) return;
    S.stream = stream;
    S.micOk = true;
    if (S.ctx) {
      try {
        S.micAn = S.ctx.createAnalyser();
        S.micAn.fftSize = 2048;
        S.micAn.smoothingTimeConstant = 0;
        S.ctx.createMediaStreamSource(stream).connect(S.micAn);
      } catch (e) { S.micAn = null; }
    }
    stream.getAudioTracks().forEach((tr) => tr.addEventListener('ended', () => { S.micOk = false; }));
  }

  async function ensureMic() {
    if (S.stream && S.stream.active) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      const e = new Error('no getUserMedia');
      e.name = 'NotSupportedError';
      throw e;
    }
    // No echo cancellation: Saakh never listens while speaking, and AEC would
    // erase a soundbox played through this same laptop.
    const p = navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    if (S.debug) {
      // A headless tester may never answer the permission prompt: do not block on it.
      p.then(adoptStream).catch(() => {});
      const stream = await Promise.race([
        p,
        sleep(4000).then(() => { const e = new Error('mic timeout'); e.name = 'TimeoutError'; throw e; }),
      ]);
      adoptStream(stream);
      return;
    }
    adoptStream(await p);
  }

  function micMessage(e) {
    const name = (e && e.name) || '';
    if (name === 'NotAllowedError' || name === 'SecurityError' || name === 'PermissionDeniedError') return t('mic_denied');
    if (name === 'NotFoundError' || name === 'DevicesNotFoundError') return t('mic_missing');
    if (name === 'NotReadableError') return t('mic_busy');
    return t('mic_generic');
  }

  /* -------------------------------------------------------------- speaking */

  const ttsCache = new Map();

  function fetchTTS(text) {
    const lang = S.sessionLang;
    const key = lang + '\u0000' + text;
    if (ttsCache.has(key)) return ttsCache.get(key);
    const p = (async () => {
      const r = await api('/api/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, lang }),
      }, 15000);
      const blob = await r.blob();
      if (!blob.size) throw new Error('empty tts');
      return URL.createObjectURL(blob);
    })();
    ttsCache.set(key, p);
    p.catch(() => ttsCache.delete(key));
    return p;
  }

  function stopSpeech() {
    if (S.audio) { try { S.audio.pause(); } catch (e) { /* ignore */ } }
    if ('speechSynthesis' in window) { try { speechSynthesis.cancel(); } catch (e) { /* ignore */ } }
    S.synth.active = false;
    const done = S.speakDone;
    S.speakDone = null;
    if (done) done();
  }

  function playUrl(url) {
    return new Promise((resolve, reject) => {
      const a = S.audio;
      let done = false;
      let guard = 0;
      const finish = (err) => {
        if (done) return;
        done = true;
        clearTimeout(guard);
        a.onended = null;
        a.onerror = null;
        if (S.speakDone === cancel) S.speakDone = null;
        if (err) reject(err); else resolve();
      };
      const cancel = () => finish();
      S.speakDone = cancel;
      a.onended = () => finish();
      a.onerror = () => finish(new Error('audio element error'));
      guard = setTimeout(() => finish(), 30000);
      if (S.ctx && S.ctx.state === 'suspended') S.ctx.resume().catch(() => {});
      a.src = url;
      const p = a.play();
      if (p && p.catch) p.catch((err) => finish(err));
    });
  }

  function speakBrowser(text) {
    return new Promise((resolve) => {
      let done = false;
      let guard = 0;
      const finish = () => {
        if (done) return;
        done = true;
        clearTimeout(guard);
        S.synth.active = false;
        if (S.speakDone === finish) S.speakDone = null;
        resolve();
      };
      S.speakDone = finish;
      const voice = pickVoice(S.sessionLang);
      if (!voice) {
        // No voice for this language: the sentence stays on screen for a reading pause.
        S.synth.active = true;
        guard = setTimeout(finish, Math.min(7000, Math.max(1800, text.length * 75)));
        return;
      }
      const u = new SpeechSynthesisUtterance(text);
      u.voice = voice;
      u.lang = voice.lang || S.sessionLang;
      u.rate = 0.95;
      u.onstart = () => { S.synth.active = true; };
      u.onboundary = () => { S.synth.kick = 1; };
      u.onend = finish;
      u.onerror = finish;
      S.utter = u; // keep a reference: Chrome can drop onend for collected utterances
      S.synth.active = true;
      try {
        if (speechSynthesis.speaking || speechSynthesis.pending) speechSynthesis.cancel();
        speechSynthesis.speak(u);
      } catch (e) { finish(); return; }
      // Chrome sometimes never fires onend; never let that stall the flow.
      guard = setTimeout(finish, Math.max(6000, text.length * 160));
    });
  }

  async function speakOne(text, ep) {
    if (S.skipSpeech) { await sleep(40); return; }
    if (S.tts === 'sarvam') {
      try {
        const url = await fetchTTS(text);
        if (ep !== S.epoch || S.skipSpeech) return;
        await playUrl(url);
        return;
      } catch (e) {
        if (ep !== S.epoch) return;
        log('sarvam tts failed, browser voice for the rest of the session', e);
        S.tts = 'browser';
        renderBadges();
      }
    }
    if (ep !== S.epoch) return;
    await speakBrowser(text);
  }

  async function speakAll(lines, ep) {
    if (!lines.length) return;
    setPhase('speaking');
    for (let i = 0; i < lines.length; i++) {
      if (ep !== S.epoch) return;
      setSay(lines[i]);
      if (S.tts === 'sarvam' && !S.skipSpeech && lines[i + 1]) fetchTTS(lines[i + 1]).catch(() => {});
      await speakOne(lines[i], ep);
    }
    if (ep !== S.epoch) return;
    S.synth.active = false;
    await sleep(S.skipSpeech ? 0 : POST_SPEECH_GAP_MS); // so Saakh never hears herself
  }

  /* ------------------------------------------------------------- listening */

  function cancelActive() {
    S.epoch++;
    const fns = S.cancels;
    S.cancels = [];
    fns.forEach((fn) => { try { fn(); } catch (e) { /* ignore */ } });
    stopSpeech();
  }

  function silenceTimer(ep) {
    let tm = 0;
    const pause = () => clearTimeout(tm);
    const arm = () => {
      clearTimeout(tm);
      tm = setTimeout(() => { if (ep === S.epoch && !S.inflight) sendAnswer('', 'silence'); }, SILENCE_MS);
    };
    S.cancels.push(pause);
    arm();
    return { arm, pause };
  }

  function startRecorder() {
    if (!S.stream || !S.stream.active || !window.MediaRecorder) return null;
    const chunks = [];
    let mr;
    try {
      const has = (ty) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(ty);
      const type = has('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : (has('audio/webm') ? 'audio/webm' : '');
      mr = new MediaRecorder(S.stream, type ? { mimeType: type } : undefined);
      mr.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
      mr.start(250);
    } catch (e) {
      log('recorder failed', e);
      return null;
    }
    const make = () => (chunks.length ? new Blob(chunks, { type: mr.mimeType || 'audio/webm' }) : null);
    return {
      stop() {
        return new Promise((resolve) => {
          if (mr.state === 'inactive') return resolve(make());
          mr.onstop = () => resolve(make());
          try { mr.stop(); } catch (e) { resolve(make()); }
        });
      },
      abort() { try { if (mr.state !== 'inactive') mr.stop(); } catch (e) { /* ignore */ } },
    };
  }

  // Energy end-of-speech detector with an adaptive noise floor.
  function vad(ep, o) {
    const quietMs = o.quietMs || 1700;
    const maxMs = o.maxMs || 20000;
    const minSpeechMs = o.minSpeechMs || 300;
    const an = S.micAn;
    const buf = new Float32Array(an.fftSize);
    const t0 = performance.now();
    let floor = 0.004;
    let speaking = false;
    let above = 0;
    let speechMs = 0;
    let quiet = 0;
    let startedAt = 0;
    let last = t0;
    let stopped = false;
    const iv = setInterval(() => {
      if (stopped || ep !== S.epoch) { clearInterval(iv); return; }
      const now = performance.now();
      const dt = now - last;
      last = now;
      an.getFloatTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      const rms = Math.sqrt(sum / buf.length);
      if (!speaking) {
        const calibrating = now - t0 < 350;
        const up = calibrating ? 0.25 : 0.015;
        floor = rms < floor ? floor * 0.8 + rms * 0.2 : floor * (1 - up) + rms * up;
        floor = Math.min(Math.max(floor, 0.0015), 0.08);
        if (calibrating) return;
        const startThr = Math.max(floor * 2.6, 0.008); // quiet voices count; no need to shout
        if (rms > startThr) {
          above += dt;
          if (above >= 90) {
            speaking = true;
            startedAt = now;
            speechMs = above;
            quiet = 0;
            if (o.onStart) o.onStart();
          }
        } else {
          above = 0;
        }
      } else {
        const endThr = Math.max(floor * 1.8, 0.0055);
        if (rms > endThr) { speechMs += dt; quiet = 0; } else { quiet += dt; }
        if (quiet >= quietMs || now - startedAt >= maxMs) {
          if (speechMs >= minSpeechMs) {
            stopped = true;
            clearInterval(iv);
            o.onEnd();
          } else {
            speaking = false; above = 0; speechMs = 0; quiet = 0;
            if (o.onReset) o.onReset();
          }
        }
      }
    }, 30);
    const stop = () => { stopped = true; clearInterval(iv); };
    S.cancels.push(stop);
    return stop;
  }

  async function transcribe(blob, purpose) {
    const fd = new FormData();
    fd.append('file', blob, 'speech.webm');
    if (S.sid) fd.append('session_id', S.sid);
    fd.append('lang', S.sessionLang);
    fd.append('purpose', purpose || 'answer');
    const r = await api('/api/stt', { method: 'POST', body: fd }, 20000);
    const j = await r.json();
    return {
      text: String(j.transcript || '').trim(),
      en: j.transcript_en ? String(j.transcript_en).trim() : null,
    };
  }

  function dropToBrowserSTT() {
    S.stt = 'browser';
    renderBadges();
  }

  // Sarvam transcription with one retry of the same recording. Returns null if both fail.
  async function transcribeWithRetry(blob, purpose, ep) {
    for (let i = 0; i < 2; i++) {
      try {
        const res = await transcribe(blob, purpose);
        S.sttFails = 0;
        return res;
      } catch (e) {
        if (ep !== S.epoch) return null;
        log('sarvam stt failed', e && e.status, 'attempt', i + 1);
        if (i === 0) await sleep(400);
      }
    }
    S.sttFails = (S.sttFails || 0) + 1;
    return null;
  }

  function micOffLabel() {
    return S.debug ? t('no_mic_debug') : t('mic_off_type');
  }

  function listenAnswer(ep) {
    setTranscript('');
    if (!S.micOk) {
      setPhase('listening', micOffLabel());
      return;
    }
    if (S.stt === 'sarvam' && S.micAn) listenSarvam(ep);
    else listenBrowser(ep);
  }

  function listenSarvam(ep) {
    if (!S.micAn) { dropToBrowserSTT(); listenBrowser(ep); return; }
    setPhase('listening');
    const rec = startRecorder();
    S.cancels.push(() => rec && rec.abort());
    const sil = silenceTimer(ep);
    vad(ep, {
      onStart: () => { sil.pause(); setTranscript('…', true); },
      onReset: () => { sil.arm(); setTranscript(''); },
      onEnd: async () => {
        sil.pause();
        setPhase('thinking');
        const blob = rec ? await rec.stop() : null;
        if (ep !== S.epoch) return;
        if (!blob) { listenSarvam(ep); return; }
        const res = await transcribeWithRetry(blob, 'answer', ep);
        if (ep !== S.epoch) return;
        if (!res) {
          setTranscript(t('say_again'), false, true);
          if ((S.sttFails || 0) >= 3) {
            // Sarvam is really down: use the browser for the rest of the session.
            log('sarvam stt failed 3 times in a row, browser recogniser for the rest of the session');
            dropToBrowserSTT();
            listenBrowser(ep);
          } else {
            listenSarvam(ep); // try Sarvam again on the next answer
          }
          return;
        }
        if (!res.text) {
          setTranscript(t('say_again'), false, true);
          listenSarvam(ep);
          return;
        }
        setTranscript(res.text, false, false, res.en);
        sendAnswer(res.text, 'answer', blob, res.en);
      },
    });
  }

  function isFatalSRError(err) {
    return err === 'not-allowed' || err === 'service-not-allowed' || err === 'audio-capture';
  }

  function listenBrowser(ep) {
    if (!SR) {
      setPhase('idle');
      showNotice(t('need_chrome'), null);
      return;
    }
    setPhase('listening');
    const rec = startRecorder();
    const sil = silenceTimer(ep);
    let r = null;
    let carry = '';
    let finalText = '';
    let interim = '';
    let settle = 0;
    let finished = false;
    let fatal = '';
    let netErrors = 0;

    S.cancels.push(() => {
      finished = true;
      clearTimeout(settle);
      try { if (r) r.abort(); } catch (e) { /* ignore */ }
      if (rec) rec.abort();
    });

    const finish = async (text) => {
      if (finished || ep !== S.epoch) return;
      text = (text || '').trim();
      if (!text) return;
      finished = true;
      clearTimeout(settle);
      sil.pause();
      try { if (r) r.abort(); } catch (e) { /* ignore */ }
      setTranscript(text);
      setPhase('thinking');
      const blob = rec ? await rec.stop() : null;
      if (ep !== S.epoch) return;
      sendAnswer(text, 'answer', blob);
    };

    const begin = () => {
      if (finished || ep !== S.epoch) return;
      fatal = '';
      r = new SR();
      r.lang = S.sessionLang;
      r.interimResults = true;
      r.continuous = true;
      r.maxAlternatives = 1;
      r.onresult = (ev) => {
        if (finished || ep !== S.epoch) return;
        let fin = '';
        let int = '';
        for (let i = 0; i < ev.results.length; i++) {
          const res = ev.results[i];
          if (res.isFinal) fin += res[0].transcript + ' ';
          else int += res[0].transcript + ' ';
        }
        finalText = (carry + ' ' + fin).trim();
        interim = int.trim();
        const shown = (finalText + ' ' + interim).trim();
        if (!shown) return;
        sil.pause();
        setTranscript(shown, !!interim);
        clearTimeout(settle);
        settle = setTimeout(() => finish(shown), interim ? 2300 : 1700);
      };
      r.onerror = (ev) => {
        if (ep !== S.epoch) return;
        log('recogniser error', ev.error);
        if (isFatalSRError(ev.error)) fatal = ev.error;
        if (ev.error === 'network') netErrors++;
        // 'no-speech' and 'aborted' are routine: onend restarts.
      };
      r.onend = () => {
        if (finished || ep !== S.epoch) return;
        if (fatal) {
          finished = true;
          sil.pause();
          if (rec) rec.abort();
          S.micBlocked = true;
          refreshFallback();
          setPhase('listening', micOffLabel());
          if (!S.debug) showNotice(micMessage({ name: 'NotAllowedError' }), () => listenAnswer(ep));
          return;
        }
        const pending = (finalText + ' ' + interim).trim();
        if (pending) { finish(pending); return; }
        carry = finalText;
        if (netErrors >= 5) {
          finished = true;
          sil.pause();
          setPhase('idle');
          showNotice(t('net_needed'), () => listenAnswer(ep));
          return;
        }
        setTimeout(begin, netErrors ? 900 : 120);
      };
      try { r.start(); } catch (e) { setTimeout(begin, 300); }
    };
    begin();
  }

  /* -------------------------------------------------------------- soundbox */

  function listenSoundbox(ep) {
    setTranscript('');
    if (!S.micOk) {
      setPhase('listening', micOffLabel());
      return;
    }
    setPhase('listening', t('phase_soundbox'));
    if (S.stt === 'sarvam' && S.micAn) soundboxSarvam(ep);
    else soundboxBrowser(ep);
  }

  function soundboxSarvam(ep) {
    let stopped = false;
    let stopVad = null;
    let rec = null;
    S.cancels.push(() => { stopped = true; if (stopVad) stopVad(); if (rec) rec.abort(); });
    const loop = () => {
      if (stopped || ep !== S.epoch) return;
      rec = startRecorder();
      const mine = rec;
      stopVad = vad(ep, {
        quietMs: 900,
        maxMs: 15000,
        onStart: () => setTranscript('…', true),
        onEnd: async () => {
          const blob = mine ? await mine.stop() : null;
          loop(); // keep listening for the next announcement right away
          if (!blob) return;
          const res = await transcribeWithRetry(blob, 'soundbox', ep);
          if (stopped || ep !== S.epoch) return;
          if (res && res.text) { setTranscript(res.text, false, false, res.en); postSoundbox(res.text, ep, res.en); }
          if (!res && (S.sttFails || 0) >= 3) {
            stopped = true;
            if (stopVad) stopVad();
            if (rec) rec.abort();
            dropToBrowserSTT();
            soundboxBrowser(ep);
          }
        },
      });
    };
    loop();
  }

  function soundboxBrowser(ep) {
    if (!SR) { showNotice(t('need_chrome'), null); return; }
    let r = null;
    let stopped = false;
    let netErrors = 0;
    let fatal = '';
    S.cancels.push(() => { stopped = true; try { if (r) r.abort(); } catch (e) { /* ignore */ } });
    const begin = () => {
      if (stopped || ep !== S.epoch) return;
      let handled = 0;
      fatal = '';
      r = new SR();
      // Announcements are Hindi on most soundboxes; English sessions still hear them in Hindi.
      r.lang = /^en/i.test(S.sessionLang) ? 'hi-IN' : S.sessionLang;
      r.interimResults = true;
      r.continuous = true;
      r.maxAlternatives = 1;
      r.onresult = (ev) => {
        if (stopped || ep !== S.epoch) return;
        let int = '';
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const res = ev.results[i];
          if (res.isFinal) {
            if (i >= handled) {
              handled = i + 1;
              const tx = res[0].transcript.trim();
              if (tx) { setTranscript(tx); postSoundbox(tx, ep); }
            }
          } else {
            int += res[0].transcript;
          }
        }
        if (int.trim()) setTranscript(int.trim(), true);
      };
      r.onerror = (ev) => {
        if (isFatalSRError(ev.error)) fatal = ev.error;
        if (ev.error === 'network') netErrors++;
      };
      r.onend = () => {
        if (stopped || ep !== S.epoch) return;
        if (fatal) {
          stopped = true;
          S.micBlocked = true;
          refreshFallback();
          setPhase('listening', S.debug ? t('no_mic_debug') : t('mic_off_soundbox'));
          return;
        }
        setTimeout(begin, netErrors ? 900 : 120);
      };
      try { r.start(); } catch (e) { setTimeout(begin, 300); }
    };
    begin();
  }

  function postSoundbox(text, ep, en) {
    S.sbQueue = S.sbQueue.then(async () => {
      if (ep !== S.epoch || !S.sid) return;
      try {
        const body = { session_id: S.sid, transcript: text };
        if (en) body.transcript_en = en;
        const res = await postJSON('/api/soundbox', body);
        if (ep !== S.epoch) return;
        renderPayments(res);
        if (res && res.done) finishSoundbox();
      } catch (e) {
        log('soundbox post failed', e);
        if (e.status === 404) sessionLost();
      }
    });
    return S.sbQueue;
  }

  function finishSoundbox() {
    if (S.turn && S.turn.listen === 'soundbox') sendAnswer('', 'soundbox_done');
  }

  /* ----------------------------------------------------------- turn loop */

  async function runTurn(tn) {
    cancelActive();
    const ep = S.epoch;
    S.turn = tn;
    if (tn.session_id) S.sid = tn.session_id;
    if (tn.lang && tn.lang !== S.sessionLang) {
      S.sessionLang = tn.lang;
      setUiFor(tn.lang);
    }
    hideNotice();
    trackMisses(tn);
    S.lastEvent = null;
    renderTurn(tn);
    const lines = Array.isArray(tn.say) ? tn.say : (tn.say ? [String(tn.say)] : []);
    await speakAll(lines.filter(Boolean), ep);
    if (ep !== S.epoch) return;
    if (tn.listen === 'answer') listenAnswer(ep);
    else if (tn.listen === 'soundbox') listenSoundbox(ep);
    else setPhase('idle');
    if (tn.state === 'DONE' && S.sid) showResults(ep); // the payoff: offers, passport, coaching
  }

  async function sendAnswer(transcript, event = 'answer', blob = null, en = null) {
    if (!S.sid || !S.turn || S.inflight) return false;
    const turn = S.turn;
    S.inflight = true;
    S.lastEvent = event;
    cancelActive();
    setPhase('thinking');
    hideNotice();
    if (!$('stage-note').dataset.hint) stageNote(''); // the statement result has been seen by now
    if (blob && turn.clip_key) uploadClip(S.sid, turn.clip_key, blob);
    const body = { session_id: S.sid, transcript: transcript || '', event };
    if (en) body.transcript_en = en;
    try {
      const next = await postJSON('/api/answer', body, 1);
      if (!next || !next.state) throw new Error('bad turn');
      S.inflight = false;
      runTurn(next);
      return true;
    } catch (e) {
      S.inflight = false;
      setPhase('idle');
      log('answer failed', e);
      if (e.status === 404) sessionLost();
      else showNotice(t('answer_failed'), () => sendAnswer(transcript, event, null, en));
      return false;
    }
  }

  function sessionLost() {
    resetToStart();
    startNote(t('session_lost'), true);
  }

  async function uploadClip(sid, key, blob) {
    for (let i = 0; i < 2; i++) {
      try {
        const fd = new FormData();
        fd.append('session_id', sid);
        fd.append('key', key);
        fd.append('file', blob, key + '.webm');
        await api('/api/clip', { method: 'POST', body: fd }, 20000);
        return;
      } catch (e) {
        log('clip upload failed', key, e);
        await sleep(800);
      }
    }
  }

  async function onStart(noMic) {
    if (S.starting || S.sid) return;
    if (needsChrome() && !S.debug) { startNote(t('need_chrome'), true); return; }
    S.starting = true;
    $('start-btn').disabled = true;
    ensureAudio();
    if (!noMic) {
      startNote(t('mic_asking'));
      try {
        await ensureMic();
      } catch (e) {
        log('mic failed', e);
        if (!S.debug) {
          startNote(micMessage(e), true);
          $('nomic-btn').hidden = false;
          S.starting = false;
          $('start-btn').disabled = false;
          return;
        }
        S.micBlocked = true;
      }
    } else if (!S.micOk) {
      S.micBlocked = true;
    }
    $('nomic-btn').hidden = true;
    await S.voicesReady;
    await startSession();
    S.starting = false;
  }

  async function startSession() {
    resetSessionUI();
    showSession();
    S.sessionLang = S.lang;
    setSay('…');
    setPhase('thinking');
    try {
      const body = { lang: S.lang };
      if ($('debug-source').value) body.source = $('debug-source').value;
      const tn = await postJSON('/api/session', body, 1);
      if (!tn || !tn.session_id) throw new Error('bad session');
      S.sid = tn.session_id;
      renderMeta();
      // The owner's own statement goes up before the first answer; the sample stays the default.
      if (S.statementFile) await uploadStatement(S.sid, S.statementFile);
      if (S.sid !== tn.session_id) return;
      runTurn(tn);
    } catch (e) {
      log('session failed', e);
      setPhase('idle');
      showNotice(t('session_failed'), () => startSession());
    }
  }

  function stageNote(text, warn) {
    const n = $('stage-note');
    n.textContent = text || '';
    n.hidden = !text;
    n.classList.toggle('warn', !!warn);
  }

  async function uploadStatement(sid, file) {
    stageNote(t('stmt_reading'));
    try {
      const fd = new FormData();
      fd.append('session_id', sid);
      fd.append('file', file, file.name || 'statement.csv');
      const res = await fetch('/api/statement', { method: 'POST', body: fd });
      let j = {};
      try { j = await res.json(); } catch (e) { /* non-JSON error */ }
      if (res.ok && j && j.ok !== false) {
        const days = j.summary && j.summary.days;
        stageNote(days != null ? t('stmt_read', { days }) : t('stmt_read', { days: '?' }));
      } else {
        stageNote(t('stmt_failed', { msg: (j && j.message) || t('stmt_failed_generic') }), true);
      }
    } catch (e) {
      log('statement upload failed', e);
      stageNote(t('stmt_failed', { msg: t('stmt_failed_generic') }), true);
    }
  }

  function chooseStatement(file) {
    S.statementFile = file || null;
    $('stmt-chosen').hidden = !file;
    $('stmt-btn').hidden = !!file;
    $('stmt-name').textContent = file ? t('stmt_chosen', { name: file.name }) : '';
    if (!file) $('stmt-file').value = '';
  }

  function resetToStart() {
    cancelActive();
    hideResults();
    S.inflight = false;
    S.sid = null;
    S.turn = null;
    S.starting = false;
    stopSamples();
    resetSessionUI();
    chooseStatement(null);
    $('nomic-btn').hidden = true;
    setPhase('idle');
    S.view = 'start';
    document.body.dataset.view = 'start';
    S.sessionLang = S.lang;
    setUiFor(S.lang);
    renderLangs();
    renderPlaceholderRows();
    startNote(t('mic_note'));
    checkBrowser();
    $('debug-json').textContent = 'no turn yet';
    const sel = $('lang-grid').querySelector('[aria-checked="true"]');
    (sel || $('start-btn')).focus({ preventScroll: true });
  }

  /* ------------------------------------------------------------- rendering */

  function setPhase(p, label) {
    S.phase = p;
    S.phaseLabel = label == null ? null : label;
    document.body.dataset.phase = p;
    const key = { speaking: 'phase_speaking', listening: 'phase_listening', thinking: 'phase_thinking' }[p];
    $('phase-text').textContent = label != null ? label : (key ? t(key) : '');
  }

  function showSession() {
    if (S.view === 'session') return;
    S.view = 'session';
    document.body.dataset.view = 'session';
    ['session', 'session-lower'].forEach((id) => {
      const el = $(id);
      el.hidden = false;
      el.classList.remove('view-in');
      void el.offsetWidth;
      el.classList.add('view-in');
    });
    Trace.resize();
  }

  function resetSessionUI() {
    S.prev = {};
    S.oldVal = {};
    S.sbShown = 0;
    S.sbTotalShown = 0;
    S.sbCount = 0;
    $('say').textContent = '';
    $('say').dataset.text = '';
    $('say').style.fontSize = '';
    $('say-live').textContent = '';
    setTranscript('');
    renderHeard(null);
    $('soundbox').hidden = true;
    $('sb-list').textContent = '';
    $('finale').hidden = true;
    $('heard-zone').hidden = false;
    $('cc-line').hidden = true;
    $('st-line').hidden = true;
    $('loan-line').hidden = true;
    $('fallback').hidden = true;
    $('type-form').hidden = true;
    $('type-input').value = '';
    stageNote('');
    document.body.dataset.pick = '';
    S.missCount = 0;
    S.lastEvent = null;
    S.lastInked = null;
    $('progress-ink').style.transform = 'scaleX(0)';
    $('sheet-meta').textContent = t('ledger_empty');
    hideNotice();
  }

  function renderMeta() {
    if (!S.sid) { $('sheet-meta').textContent = t('ledger_empty'); return; }
    const d = new Date();
    const date = d.toLocaleDateString(S.ui === 'hi' ? 'hi-IN' : 'en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
    $('sheet-meta').textContent = t('ledger_meta', { sid: S.sid, date });
  }

  function renderPlaceholderRows() {
    const labels = SLOT_LABELS[S.ui] || SLOT_LABELS.en;
    renderProfile(SLOTS.map((slot, i) => ({ slot, label: labels[i], status: 'pending', display: '' })));
    $('sheet-meta').textContent = t('ledger_empty');
  }

  function setSay(text) {
    const box = $('say');
    if (box.dataset.text === text) return;
    box.dataset.text = text;
    $('say-live').textContent = text;
    const old = box.querySelector('.say-line:not(.out)');
    const line = document.createElement('span');
    line.className = 'say-line';
    line.textContent = text;
    box.appendChild(line);
    fitSay(box, line);
    const move = !reduceMotion.matches;
    if (old) {
      old.classList.add('out');
      const a = old.animate(
        [
          { opacity: 1, filter: 'blur(0px)', transform: 'translateY(0)' },
          { opacity: 0, filter: 'blur(2px)', transform: move ? 'translateY(-6px)' : 'translateY(0)' },
        ],
        { duration: 170, easing: EASE_OUT, fill: 'forwards' }
      );
      a.onfinish = () => old.remove();
    }
    line.animate(
      [
        { opacity: 0, filter: 'blur(2px)', transform: move ? 'translateY(8px)' : 'translateY(0)' },
        { opacity: 1, filter: 'blur(0px)', transform: 'translateY(0)' },
      ],
      { duration: 260, delay: old ? 60 : 0, easing: EASE_OUT, fill: 'backwards' }
    );
    const outs = box.querySelectorAll('.say-line.out');
    if (outs.length > 2) outs[0].remove();
  }

  // The spoken sentence never runs past three lines: step the size down until it fits.
  function fitSay(box, line) {
    box.style.fontSize = '';
    for (let i = 0; i < 4; i++) {
      const lh = parseFloat(getComputedStyle(box).lineHeight) || 1;
      if (line.offsetHeight <= lh * 3.2) return;
      box.style.fontSize = Math.pow(0.88, i + 1) + 'em';
    }
  }

  function setTranscript(text, interim, hint, en) {
    const el = $('transcript');
    el.textContent = text || '';
    el.classList.toggle('interim', !!interim);
    el.classList.toggle('hint', !!hint);
    const enEl = $('transcript-en');
    const showEn = en && text && en.trim().toLowerCase() !== text.trim().toLowerCase();
    enEl.textContent = showEn ? en : '';
  }

  function renderTurn(tn) {
    $('debug-json').textContent = JSON.stringify(tn, null, 2);
    if (tn.progress && tn.progress.total) {
      const f = tn.state === 'DONE' ? 1 : Math.max(0, Math.min(1, tn.progress.step / tn.progress.total));
      $('progress-ink').style.transform = 'scaleX(' + f + ')';
    }
    if (Array.isArray(tn.profile)) renderProfile(tn.profile);
    renderHeard(tn.heard || null);
    renderCrosscheck(tn);
    renderStatement(tn);
    renderLoan(tn.loan);
    renderFinale(tn);
    renderFallback(tn);
    setPickMode(tn);
    keepRowInView();
  }

  // Nothing usable heard twice in a row (silence, or an answer that did not parse) -> offer typing.
  function trackMisses(tn) {
    const h = tn.heard;
    if (S.lastEvent === 'silence' || (h && h.ok === false)) S.missCount++;
    else if (S.lastEvent === 'answer' && (!h || h.ok !== false)) S.missCount = 0;
  }

  function typingOffered() {
    return S.micBlocked || needsChrome() || S.missCount >= 2;
  }

  function renderFallback(tn) {
    const answering = tn.listen === 'answer' || tn.listen === 'soundbox';
    const yesno = tn.listen === 'answer' && tn.expect === 'yesno';
    const typing = answering && typingOffered();
    $('yesno').hidden = !yesno;
    $('type-btn').hidden = !typing || !$('type-form').hidden;
    if (!typing) $('type-form').hidden = true;
    $('fallback').hidden = !(yesno || typing);
  }

  function refreshFallback() {
    if (S.turn) renderFallback(S.turn);
  }

  function openTyping() {
    $('type-btn').hidden = true;
    $('type-form').hidden = false;
    $('fallback').hidden = false;
    $('type-input').focus();
  }

  function answerChoice(yes) {
    if (!S.turn || S.turn.listen !== 'answer') return;
    const word = t(yes ? 'yes' : 'no');
    setTranscript(word);
    sendAnswer(S.ui === 'hi' ? word : word.toLowerCase(), 'answer', null, yes ? 'yes' : 'no');
  }

  function setPickMode(tn) {
    const pick = tn.listen === 'answer' && (tn.state === 'READBACK' || (tn.state === 'FIX' && !tn.slot));
    document.body.dataset.pick = pick ? '1' : '';
    [...$('rows').children].forEach((li) => {
      if (pick) { li.tabIndex = 0; li.setAttribute('role', 'button'); }
      else { li.removeAttribute('tabindex'); li.removeAttribute('role'); }
    });
    if (pick) setPhaseHint(t('pick_hint'));
    else setPhaseHint('');
  }

  function setPhaseHint(text) {
    if (!text) { if ($('stage-note').dataset.hint) { stageNote(''); delete $('stage-note').dataset.hint; } return; }
    stageNote(text);
    $('stage-note').dataset.hint = '1';
  }

  function pickRow(li) {
    if (document.body.dataset.pick !== '1' || !S.turn || !li) return;
    const r = (S.turn.profile || []).find((p) => p.slot === li.dataset.slot);
    if (!r) return;
    const label = rowLabel(r);
    setTranscript(label);
    sendAnswer(label, 'answer', null, r.label_en || label);
  }

  // Desktop rows scroll inside the sheet: keep the row being asked (or just inked) in view.
  function keepRowInView() {
    const ol = $('rows');
    if (ol.scrollHeight <= ol.clientHeight + 1) return;
    const li = ol.querySelector('.row[data-status="asking"]') ||
      (S.lastInked && ol.querySelector('.row[data-slot="' + S.lastInked + '"]'));
    if (!li) return;
    const top = li.offsetTop;
    const bottom = top + li.offsetHeight;
    let target = null;
    if (top < ol.scrollTop + 4) target = top - 8;
    else if (bottom > ol.scrollTop + ol.clientHeight - 4) target = bottom - ol.clientHeight + 8;
    if (target != null) ol.scrollTo({ top: Math.max(0, target), behavior: reduceMotion.matches ? 'auto' : 'smooth' });
  }

  function statementInfo(tn) {
    const a = tn.analysis || {};
    const cc = tn.crosscheck || {};
    return a.statement || tn.statement || cc.statement || null;
  }

  function renderStatement(tn) {
    const line = $('st-line');
    const st = statementInfo(tn);
    if (!st || !st.source) { line.hidden = true; return; }
    const wasHidden = line.hidden;
    line.textContent = '';
    const label = document.createElement('span');
    label.textContent = t('st_label');
    const fig = document.createElement('strong');
    fig.className = 'plain';
    fig.textContent = t(st.source === 'uploaded' ? 'st_uploaded' : 'st_sample');
    line.append(label, fig);
    const days = st.summary && st.summary.days;
    if (days != null) {
      const sub = document.createElement('span');
      sub.className = 'sub';
      sub.textContent = t('st_days', { days });
      line.appendChild(sub);
    }
    line.hidden = false;
    if (wasHidden) { line.classList.remove('landing'); void line.offsetWidth; line.classList.add('landing'); }
  }

  function renderHeard(h) {
    const el = $('heard');
    const fig = $('heard-fig');
    const words = $('heard-words');
    el.classList.remove('bad', 'landing');
    if (!h) { fig.textContent = ''; words.textContent = ''; fig.classList.remove('text'); return; }
    if (h.transcript) setTranscript(h.transcript, false, false, h.transcript_en);
    const w = h.words || h.words_hi || '';
    if (h.ok === false) {
      fig.textContent = h.transcript ? t('not_understood') : '';
      words.textContent = '';
      if (h.transcript) el.classList.add('bad');
    } else {
      fig.textContent = h.display || '';
      words.textContent = w && w !== h.display ? w : '';
    }
    fig.classList.toggle('text', !!fig.textContent && !/^[₹\d]/.test(fig.textContent));
    if (fig.textContent) {
      void el.offsetWidth;
      el.classList.add('landing');
    }
  }

  const INKED = { confirmed: true, corrected: true };

  function buildRow(slot) {
    const li = document.createElement('li');
    li.className = 'row';
    li.dataset.slot = slot;
    li.innerHTML =
      '<span class="mark" aria-hidden="true"></span>' +
      '<div class="desc"><span class="label"></span><span class="raw"></span></div>' +
      '<div class="seal-slot"></div>' +
      '<div class="money"><span class="old"></span><span class="val"></span></div>';
    return li;
  }

  function rowLabel(r) {
    return r.label || (S.ui === 'hi' ? r.label_hi : r.label_en) || r.label_en || r.label_hi || r.slot;
  }

  function renderProfile(profile) {
    const ol = $('rows');
    const slots = profile.map((r) => r.slot).join('|');
    if (ol.dataset.slots !== slots) {
      ol.textContent = '';
      ol.dataset.slots = slots;
      profile.forEach((r) => ol.appendChild(buildRow(r.slot)));
    }
    profile.forEach((r, i) => updateRow(ol.children[i], r));
  }

  function updateRow(li, r) {
    const prev = S.prev[r.slot] || {};
    const status = r.status || 'pending';
    const display = r.display || '';
    const inked = !!INKED[status];
    const wasInked = !!INKED[prev.status];

    li.dataset.status = status;
    li.querySelector('.label').textContent = rowLabel(r);

    if (status === 'corrected' && prev.inked && prev.inked !== display) S.oldVal[r.slot] = prev.inked;
    if (!inked && status !== 'asking') delete S.oldVal[r.slot];

    let value = '';
    let raw = '';
    if (inked) {
      value = display;
      raw = r.raw_text ? '“' + r.raw_text + '”' : (r.words || r.words_hi || '');
    } else if (status === 'asking') {
      value = display; // during a correction the old value stays faint until re-inked
    } else if (status === 'not_captured') {
      value = '—';
      raw = t('not_captured');
    } else if (status === 'skipped') {
      value = t('skipped');
    }
    if (r.note) raw = raw ? raw + ' · ' + r.note : r.note;

    const money = li.querySelector('.money');
    const val = li.querySelector('.val');
    const old = li.querySelector('.old');
    money.classList.toggle('text', !!value && !/^[₹\d—-]/.test(value));
    li.querySelector('.raw').textContent = raw;
    old.textContent = status === 'corrected' && S.oldVal[r.slot] ? S.oldVal[r.slot] : '';
    val.textContent = value;

    const slot = li.querySelector('.seal-slot');
    let seal = slot.querySelector('.seal');
    if (inked && (!wasInked || prev.display !== display)) {
      S.lastInked = r.slot;
      val.classList.remove('inking');
      void val.offsetWidth;
      val.classList.add('inking');
      if (!seal) {
        seal = document.createElement('span');
        seal.className = 'seal';
        slot.appendChild(seal);
      }
      seal.textContent = t('seal');
      seal.setAttribute('aria-label', t('seal'));
      seal.classList.remove('landing');
      void seal.offsetWidth;
      seal.classList.add('landing');
    } else if (inked && seal) {
      seal.textContent = t('seal');
    } else if (!inked && seal) {
      seal.remove();
    }

    S.prev[r.slot] = { status, display, inked: inked ? display : prev.inked };
  }

  function ccLabel(cc) {
    return cc.label || (S.ui === 'hi' ? cc.label_hi : null) || (cc.source === 'statement' ? t('cc_statement') : t('cc_fallback'));
  }

  function renderCrosscheck(tn) {
    const cc = tn.crosscheck;
    const sb = $('soundbox');
    const inSoundbox = tn.listen === 'soundbox';
    sb.hidden = !inSoundbox;
    $('heard').hidden = inSoundbox;
    $('heard-zone').classList.toggle('compact', inSoundbox);
    if (inSoundbox) {
      $('sb-title').textContent = cc ? ccLabel(cc) : t('sb_title');
      renderPayments(cc || { payments: [], total: 0, count: 0 });
    }
    const line = $('cc-line');
    if (cc && !inSoundbox) {
      const wasHidden = line.hidden;
      line.textContent = '';
      const label = document.createElement('span');
      label.textContent = ccLabel(cc);
      const fig = document.createElement('strong');
      fig.textContent = t(cc.count === 1 ? 'sb_total_one' : 'sb_total', { n: cc.count || 0, sum: inr(cc.total || 0) });
      line.append(label, fig);
      line.hidden = false;
      if (wasHidden) { line.classList.remove('landing'); void line.offsetWidth; line.classList.add('landing'); }
    } else if (!cc) {
      line.hidden = true;
    }
  }

  function renderPayments(res) {
    if (!res) return;
    const list = $('sb-list');
    const payments = Array.isArray(res.payments) ? res.payments : [];
    // The server may send only the latest payments; `count` is the running total,
    // so append exactly the ones not yet written.
    const count = res.count != null ? Number(res.count) : payments.length;
    if (count < S.sbShown) { list.textContent = ''; S.sbShown = 0; }
    const fresh = Math.max(0, Math.min(payments.length, count - S.sbShown));
    const startAt = payments.length - fresh;
    const empty = list.querySelector('.sb-empty');
    if (!count) {
      if (!empty) {
        const li = document.createElement('li');
        li.className = 'sb-empty';
        li.textContent = t('sb_waiting');
        list.appendChild(li);
      }
    } else if (empty) {
      empty.remove();
    }
    for (let i = startAt; i < payments.length; i++) {
      const p = payments[i] || {};
      const li = document.createElement('li');
      li.className = 'new';
      const tx = document.createElement('span');
      tx.className = 't';
      tx.textContent = p.text || '';
      const a = document.createElement('span');
      a.className = 'a';
      a.textContent = inr(p.amount);
      li.append(tx, a);
      li.style.animationDelay = Math.min(i - startAt, 4) * 50 + 'ms';
      list.appendChild(li);
    }
    if (fresh > 0) list.scrollTop = list.scrollHeight;
    S.sbShown = Math.max(S.sbShown, count);
    S.sbCount = count;
    countUp(Number(res.total) || 0);
  }

  function writeTotal(sum) {
    $('sb-total').textContent = t(S.sbCount === 1 ? 'sb_total_one' : 'sb_total', { n: S.sbCount, sum: inr(sum) });
  }

  function countUp(target) {
    const from = S.sbTotalShown;
    S.sbTotalShown = target;
    cancelAnimationFrame(S.sbAnim);
    if (from === target || reduceMotion.matches) { writeTotal(target); return; }
    const t0 = performance.now();
    const dur = 600;
    const step = (now) => {
      const k = Math.min(1, (now - t0) / dur);
      const e = 1 - Math.pow(1 - k, 3);
      writeTotal(from + (target - from) * e);
      if (k < 1) S.sbAnim = requestAnimationFrame(step);
    };
    S.sbAnim = requestAnimationFrame(step);
  }

  function renderLoan(loan) {
    const line = $('loan-line');
    if (!loan) { line.hidden = true; return; }
    const wasHidden = line.hidden;
    line.textContent = '';
    const label = document.createElement('span');
    label.textContent = t('loan_label', { p: inr(loan.principal), m: loan.months || 12 });
    const fig = document.createElement('strong');
    fig.textContent = t('loan_total', { t: inr(loan.total) });
    const sub = document.createElement('span');
    sub.className = 'sub';
    const rate = loan.annual_rate != null ? Math.round(loan.annual_rate * 100) : 24;
    sub.textContent = t('loan_sub', { emi: inr(loan.emi), day: inr(loan.per_day), rate });
    line.append(label, fig, sub);
    line.hidden = false;
    if (wasHidden) { line.classList.remove('landing'); void line.offsetWidth; line.classList.add('landing'); }
  }

  function renderFinale(tn) {
    const fin = $('finale');
    const isDone = tn.state === 'DONE';
    const isEnded = tn.state === 'ENDED' || (tn.listen === 'none' && !isDone);
    const wasHidden = fin.hidden;
    fin.hidden = !(isDone || isEnded);
    $('finale-done').hidden = !isDone;
    $('finale-ended').hidden = !isEnded;
    $('heard-zone').hidden = isDone || isEnded;
    if (isDone && S.sid) {
      $('report-link').href = tn.report_url || '/report/' + S.sid;
      $('qr-img').src = '/qr/' + encodeURIComponent(S.sid) + '.svg';
      // A QR that points at "localhost" can't open on a phone: say so instead of failing silently.
      api('/api/qr/' + encodeURIComponent(S.sid), {}, 5000)
        .then((r) => r.json())
        .then((j) => { const cap = document.querySelector('.qr figcaption'); if (cap) cap.textContent = j.phone_reachable ? t('qr_caption') : t('qr_local'); })
        .catch(() => {});
    }
    if (!fin.hidden && wasHidden) { fin.classList.remove('landing'); void fin.offsetWidth; fin.classList.add('landing'); }
  }


  /* ------------------------------------------------------- results: what the owner gets back */

  function inrFmt(n) { return '₹' + Math.round(n).toLocaleString('en-IN'); }

  function ppRow(label, value) {
    const d = document.createElement('div');
    const dt = document.createElement('dt'); dt.textContent = label;
    const dd = document.createElement('dd'); dd.textContent = value;
    d.append(dt, dd);
    return d;
  }

  function renderResults(r) {
    const p = r.passport || {};
    $('pp-name').textContent = p.name || '—';
    $('pp-shop').textContent = [p.shop, p.years != null ? p.years + ' ' + t('pp_years') : ''].filter(Boolean).join(' · ');
    const g = $('pp-grid'); g.textContent = '';
    if (p.monthly_sales) g.append(ppRow(t('pp_sales'), inrFmt(p.monthly_sales)));
    if (p.cash_share != null) g.append(ppRow(t('pp_cash'), p.cash_share + ' / ' + (100 - p.cash_share)));
    if (p.statement_days) g.append(ppRow(t('pp_checked'), p.statement_days + ' ' + t('pp_days')));
    if (p.checks_total) g.append(ppRow(t('pp_checks'), p.checks_ok + ' / ' + p.checks_total));
    if (p.afford_emi) g.append(ppRow(t('pp_afford'), inrFmt(p.afford_emi) + ' ' + t('pp_month')));
    if (p.voice_minutes) g.append(ppRow(t('pp_voice'), p.voice_minutes + ' ' + t('pp_min')));
    $('pp-seal').hidden = !(p.checks_total && p.checks_ok === p.checks_total);
    $('pp-qr').src = r.qr_url || '';
    $('pp-file').href = r.report_url || '#';
    $('pp-share').href = 'https://wa.me/?text=' + encodeURIComponent(r.share_text || '');

    const box = $('offers'); box.textContent = '';
    (r.offers || []).forEach((o) => {
      const c = document.createElement('div');
      c.className = 'offer' + (o.best ? ' is-best' : '') + (o.status !== 'offer' ? ' is-notyet' : '');
      const kind = S.ui === 'hi' && o.kind_hi ? o.kind_hi : o.kind;
      let html = '<div class="of-head"><span class="of-name"></span><span class="of-kind"></span></div>';
      if (o.best) html = '<span class="of-badge"></span>' + html;
      c.innerHTML = html;
      c.querySelector('.of-name').textContent = o.name;
      c.querySelector('.of-kind').textContent = kind;
      if (o.best) c.querySelector('.of-badge').textContent = t('of_best');
      if (o.status === 'offer') {
        const amt = document.createElement('div'); amt.className = 'of-amt'; amt.textContent = inrFmt(o.amount);
        const emi = document.createElement('div'); emi.className = 'of-emi';
        emi.textContent = inrFmt(o.emi) + ' ' + t('of_month') + ' · ' + o.months + ' ' + t('of_months');
        const meta = document.createElement('div'); meta.className = 'of-meta';
        meta.textContent = o.rate_pct + '% ' + t('of_rate') + ' · ' + inrFmt(o.total) + ' ' + t('of_total');
        c.append(amt, emi, meta);
      } else {
        const ny = document.createElement('div'); ny.className = 'of-notyet'; ny.textContent = t('of_notyet');
        const why = document.createElement('div'); why.className = 'of-meta'; why.textContent = o.reason || '';
        c.append(ny, why);
      }
      box.append(c);
    });

    const tl = $('tips'); tl.textContent = '';
    (r.tips || []).forEach((tp) => {
      const li = document.createElement('li');
      const b = document.createElement('b'); b.textContent = tp.title;
      const sp = document.createElement('span'); sp.textContent = tp.text;
      li.append(b, sp);
      tl.append(li);
    });
    $('results').hidden = false;
    $('sheet').hidden = true;
    $('res-answers').textContent = t('res_answers');
    $('results').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  async function showResults(ep) {
    try {
      const res = await api('/api/result/' + encodeURIComponent(S.sid), {}, 12000);
      const r = await res.json();
      if (ep !== S.epoch) return;
      renderResults(r);
      // A beat after "Sent", Saakh tells the owner what their voice just got them.
      await sleep(700);
      if (ep !== S.epoch) return;
      await speakAll(r.say || [], ep);
      if (ep === S.epoch) setPhase('idle');
    } catch (e) { log('results failed', e); }
  }

  function hideResults() {
    $('results').hidden = true;
    $('sheet').hidden = false;
  }

  /* ------------------------------------------------------- notices, erase */

  let noticeAction = null;
  function showNotice(text, action, label) {
    $('notice-text').textContent = text;
    noticeAction = action || null;
    const btn = $('notice-btn');
    btn.hidden = !action;
    btn.textContent = label || t('retry');
    $('notice').hidden = false;
  }
  function hideNotice() { $('notice').hidden = true; noticeAction = null; }

  let confirmReturn = null;
  function openConfirm(e) {
    confirmReturn = e && e.currentTarget;
    $('confirm').hidden = false;
    $('confirm-no').focus();
  }
  function closeConfirm() {
    $('confirm').hidden = true;
    if (confirmReturn && confirmReturn.isConnected && confirmReturn.offsetParent) confirmReturn.focus();
  }
  async function eraseData() {
    const sid = S.sid;
    $('confirm-yes').disabled = true;
    cancelActive();
    if (sid) {
      try { await api('/api/session/' + encodeURIComponent(sid), { method: 'DELETE' }, 10000); }
      catch (e) { log('delete failed', e); }
    }
    ttsCache.clear();
    $('confirm-yes').disabled = false;
    $('confirm').hidden = true;
    resetToStart();
  }

  /* ------------------------------------------------------------ voice trace */

  const Trace = (() => {
    const cv = $('trace');
    const g = cv.getContext('2d');
    const N = 120;
    const pts = new Float32Array(N);
    const tgt = new Float32Array(N);
    const buf = new Float32Array(2048);
    let w = 1, h = 1, dpr = 1;
    let mix = 0;        // 0 = owner (paper white), 1 = Saakh (marigold)
    let peak = 0.12;
    let level = 0;      // eases the line in and out of rest
    let time = 0;

    function resize() {
      const r = cv.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 3);
      w = Math.max(1, Math.round(r.width * dpr));
      h = Math.max(1, Math.round(r.height * dpr));
      if (cv.width !== w) cv.width = w;
      if (cv.height !== h) cv.height = h;
    }

    function fromAnalyser(an, auto) {
      const len = Math.min(buf.length, an.fftSize);
      an.getFloatTimeDomainData(buf);
      const win = Math.floor(len / N);
      let mx = 0;
      for (let i = 0; i < N; i++) {
        let s = 0;
        const o = i * win;
        for (let j = 0; j < win; j++) s += buf[o + j];
        const v = s / win;
        tgt[i] = v;
        if (Math.abs(v) > mx) mx = Math.abs(v);
      }
      // low-passed samples are small; normalise against a slow peak so speech fills the line
      peak = Math.max(peak * 0.985, mx, auto ? 0.012 : 0.02);
      const gain = 0.9 / peak;
      for (let i = 0; i < N; i++) tgt[i] *= gain;
    }

    function synthetic() {
      S.synth.kick *= 0.92;
      const env = 0.32 + 0.38 * Math.abs(Math.sin(time * 4.1)) * (0.6 + 0.4 * Math.sin(time * 1.7)) + 0.35 * S.synth.kick;
      for (let i = 0; i < N; i++) {
        tgt[i] = env * (0.55 * Math.sin(i * 0.23 + time * 7.3) + 0.3 * Math.sin(i * 0.51 - time * 11.2) + 0.25 * Math.sin(i * 0.08 + time * 2.9));
      }
    }

    function frame() {
      time += 1 / 60;
      let active = false;
      let targetMix = 0;
      if (S.phase === 'listening' && S.micAn) {
        fromAnalyser(S.micAn, true);
        active = true;
      } else if (S.phase === 'speaking') {
        targetMix = 1;
        if (S.tts === 'sarvam' && S.ttsAn && S.audio && !S.audio.paused) {
          fromAnalyser(S.ttsAn, false);
          active = true;
        } else if (S.synth.active) {
          synthetic();
          active = true;
        }
      }
      if (!active) tgt.fill(0);
      level += ((active ? 1 : 0) - level) * 0.12;
      mix += (targetMix - mix) * 0.1;
      for (let i = 0; i < N; i++) pts[i] += (tgt[i] - pts[i]) * 0.35;
      draw();
      requestAnimationFrame(frame);
    }

    function draw() {
      g.clearRect(0, 0, w, h);
      const mid = Math.round(h / 2) + 0.5;
      g.lineWidth = 1 * dpr;
      g.strokeStyle = 'rgba(143,176,207,0.28)';
      g.beginPath();
      g.moveTo(0, mid);
      g.lineTo(w, mid);
      g.stroke();

      const amp = h * 0.44 * level;
      const r = Math.round(238 + (240 - 238) * mix);
      const gg = Math.round(241 + (162 - 241) * mix);
      const b = Math.round(248 + (2 - 248) * mix);
      const color = 'rgb(' + r + ',' + gg + ',' + b + ')';
      const pad = 2 * dpr;
      const step = (w - pad * 2) / (N - 1);
      const y = (i) => {
        const x = i / (N - 1);
        const taper = Math.pow(Math.sin(Math.PI * x), 0.7); // the line settles at both ends
        const v = Math.max(-1.1, Math.min(1.1, pts[i]));
        return mid - v * amp * taper;
      };
      const path = () => {
        g.beginPath();
        g.moveTo(pad, y(0));
        for (let i = 1; i < N - 1; i++) {
          const x0 = pad + i * step;
          const x1 = pad + (i + 1) * step;
          g.quadraticCurveTo(x0, y(i), (x0 + x1) / 2, (y(i) + y(i + 1)) / 2);
        }
        g.lineTo(w - pad, y(N - 1));
      };
      g.lineCap = 'round';
      g.lineJoin = 'round';
      g.globalAlpha = 0.16 * level;
      g.lineWidth = 7 * dpr;
      g.strokeStyle = color;
      path();
      g.stroke();
      g.globalAlpha = 0.35 + 0.65 * level;
      g.lineWidth = 2.25 * dpr;
      path();
      g.stroke();
      g.globalAlpha = 1;
    }

    if ('ResizeObserver' in window) new ResizeObserver(resize).observe(cv);
    window.addEventListener('resize', resize);
    resize();
    requestAnimationFrame(frame);
    return { resize };
  })();

  /* ----------------------------------------------------------------- debug */

  function setDebug(open) {
    $('debug').hidden = !open;
    $('debug-toggle').setAttribute('aria-expanded', String(open));
    if (open) {
      S.debug = true;
      checkBrowser();
    }
  }

  async function playSamples() {
    if (S.samplePlayer) { stopSamples(); return; }
    let clips = [];
    try {
      const r = await api('/api/soundbox/samples', {}, 8000);
      clips = (await r.json()).clips || [];
    } catch (e) { log('samples failed', e); return; }
    const a = new Audio();
    S.samplePlayer = a;
    $('debug-samples').textContent = 'stop samples';
    for (const src of clips) {
      if (S.samplePlayer !== a) return;
      await new Promise((resolve) => {
        a.onended = resolve;
        a.onerror = resolve;
        a.src = src;
        a.play().catch(resolve);
      });
      await sleep(900);
    }
    if (S.samplePlayer === a) stopSamples();
  }

  function stopSamples() {
    if (S.samplePlayer) { try { S.samplePlayer.pause(); } catch (e) { /* ignore */ } }
    S.samplePlayer = null;
    $('debug-samples').textContent = 'play sample soundbox';
  }

  function submitText(text) {
    text = String(text || '').trim();
    if (!text || !S.sid || !S.turn) return Promise.resolve(false);
    if (S.turn.listen === 'soundbox') {
      setTranscript(text);
      return postSoundbox(text, S.epoch).then(() => true);
    }
    if (S.turn.listen === 'none') return Promise.resolve(false);
    setTranscript(text);
    return sendAnswer(text, 'answer', null);
  }

  function sendEvent(name) {
    return sendAnswer('', name || 'answer');
  }

  /* ------------------------------------------------------------------ wire */

  function wire() {
    $('start-btn').addEventListener('click', () => onStart(false));
    $('lang-grid').addEventListener('keydown', onLangKey);
    $('sb-done').addEventListener('click', finishSoundbox);
    $('restart-btn').addEventListener('click', () => resetToStart());
    $('res-answers').addEventListener('click', () => {
      const showingResults = !$('results').hidden;
      $('results').hidden = showingResults;
      $('sheet').hidden = !showingResults;
      $('res-answers').textContent = t(showingResults ? 'res_hide' : 'res_answers');
      // keep the toggle reachable while answers are shown
      if (showingResults) $('sheet').after($('res-answers')); else $('results').append($('res-answers'));
    });
    $('notice-btn').addEventListener('click', () => { const a = noticeAction; hideNotice(); if (a) a(); });
    $('erase-btn').addEventListener('click', openConfirm);
    $('erase-btn-2').addEventListener('click', openConfirm);
    $('confirm-no').addEventListener('click', closeConfirm);
    $('confirm-yes').addEventListener('click', eraseData);
    $('confirm').addEventListener('click', (e) => { if (e.target === $('confirm')) closeConfirm(); });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !$('confirm').hidden) closeConfirm();
    });

    $('yes-btn').addEventListener('click', () => answerChoice(true));
    $('no-btn').addEventListener('click', () => answerChoice(false));
    $('type-btn').addEventListener('click', openTyping);
    $('type-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const input = $('type-input');
      const v = input.value;
      input.value = '';
      submitText(v);
    });
    $('rows').addEventListener('click', (e) => pickRow(e.target.closest('.row')));
    $('rows').addEventListener('keydown', (e) => {
      if ((e.key === 'Enter' || e.key === ' ') && e.target.classList.contains('row')) { e.preventDefault(); pickRow(e.target); }
    });
    $('stmt-btn').addEventListener('click', () => $('stmt-file').click());
    $('stmt-file').addEventListener('change', (e) => chooseStatement(e.target.files && e.target.files[0]));
    $('stmt-clear').addEventListener('click', () => { chooseStatement(null); $('stmt-btn').focus(); });
    $('nomic-btn').addEventListener('click', () => { S.micBlocked = true; onStart(true); });

    $('debug-toggle').addEventListener('click', () => setDebug($('debug').hidden));
    $('debug-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const input = $('debug-text');
      const v = input.value;
      input.value = '';
      submitText(v);
    });
    $('debug-start').addEventListener('click', () => { S.debug = true; onStart(true); });
    $('debug-silence').addEventListener('click', () => sendEvent('silence'));
    $('debug-samples').addEventListener('click', playSamples);
    $('debug-skip').addEventListener('change', (e) => {
      S.skipSpeech = e.target.checked;
      if (S.skipSpeech && S.phase === 'speaking') stopSpeech();
    });
    window.addEventListener('pagehide', () => { try { speechSynthesis.cancel(); } catch (e) { /* ignore */ } });
  }

  window.saakh = {
    get state() { return S.turn ? S.turn.state : 'START'; },
    get lastTurn() { return S.turn; },
    get phase() { return S.phase; },
    get sessionId() { return S.sid; },
    get lang() { return S.sid ? S.sessionLang : S.lang; },
    get modes() { return { tts: S.tts, stt: S.stt, mic: S.micOk, voice: !!pickVoice(S.sessionLang) }; },
    setLang: (code) => { if (!S.sid) chooseLang(code, true); },
    submitText,
    sendEvent,
    start: () => { S.debug = true; return onStart(true); },
  };

  wire();
  initVoices();
  chooseLang(readStoredLang() || 'en-IN', false);
  if (S.debug) setDebug(true);
  loadStatus();
})();
