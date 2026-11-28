// Reads amounts, percentages and yes/no out of what people actually say.
// Chrome's hi-IN recognition returns Devanagari ("ढाई हजार"), digits ("2500")
// or a mix ("2 हजार 500"). People who type may use romanised Hindi
// ("dhai hazaar") or English ("two thousand five hundred"). All are handled.
// Pure functions, no dependencies: shared by the browser and the tests.

// Strip nukta and unify chandrabindu so "हज़ार"/"हजार", "पाँच"/"पांच" match.
export function normalize(text) {
  return String(text || '')
    .normalize('NFD')
    .replace(/़/g, '') // nukta
    .replace(/ँ/g, 'ं') // chandrabindu -> anusvara
    .replace(/[​-‍﻿]/g, '')
    .replace(/[०-९]/g, (d) => String('०१२३४५६७८९'.indexOf(d)))
    .toLowerCase();
}

const WORDS_RAW = {
  // Devanagari 1-99
  'एक': 1, 'दो': 2, 'तीन': 3, 'चार': 4, 'पांच': 5, 'पाँच': 5, 'छह': 6, 'छः': 6, 'छे': 6, 'छै': 6,
  'सात': 7, 'आठ': 8, 'नौ': 9, 'दस': 10, 'ग्यारह': 11, 'बारह': 12, 'तेरह': 13, 'चौदह': 14,
  'पंद्रह': 15, 'पन्द्रह': 15, 'सोलह': 16, 'सत्रह': 17, 'अठारह': 18, 'उन्नीस': 19, 'बीस': 20,
  'इक्कीस': 21, 'बाईस': 22, 'तेईस': 23, 'चौबीस': 24, 'पच्चीस': 25, 'छब्बीस': 26, 'सत्ताईस': 27,
  'अट्ठाईस': 28, 'अठाईस': 28, 'उनतीस': 29, 'तीस': 30, 'इकतीस': 31, 'बत्तीस': 32, 'तैंतीस': 33,
  'चौंतीस': 34, 'पैंतीस': 35, 'छत्तीस': 36, 'सैंतीस': 37, 'अड़तीस': 38, 'उनतालीस': 39, 'चालीस': 40,
  'इकतालीस': 41, 'बयालीस': 42, 'तैंतालीस': 43, 'चवालीस': 44, 'चौवालीस': 44, 'पैंतालीस': 45,
  'छियालीस': 46, 'सैंतालीस': 47, 'अड़तालीस': 48, 'उनचास': 49, 'पचास': 50, 'इक्यावन': 51,
  'बावन': 52, 'तिरपन': 53, 'चौवन': 54, 'पचपन': 55, 'छप्पन': 56, 'सत्तावन': 57, 'अट्ठावन': 58,
  'उनसठ': 59, 'साठ': 60, 'इकसठ': 61, 'बासठ': 62, 'तिरसठ': 63, 'चौंसठ': 64, 'पैंसठ': 65,
  'छियासठ': 66, 'सड़सठ': 67, 'अड़सठ': 68, 'उनहत्तर': 69, 'सत्तर': 70, 'इकहत्तर': 71,
  'बहत्तर': 72, 'तिहत्तर': 73, 'चौहत्तर': 74, 'पचहत्तर': 75, 'छिहत्तर': 76, 'सतहत्तर': 77,
  'अठहत्तर': 78, 'उन्यासी': 79, 'उनासी': 79, 'अस्सी': 80, 'इक्यासी': 81, 'बयासी': 82,
  'तिरासी': 83, 'चौरासी': 84, 'पचासी': 85, 'छियासी': 86, 'सत्तासी': 87, 'अट्ठासी': 88,
  'नवासी': 89, 'नब्बे': 90, 'इक्यानवे': 91, 'बानवे': 92, 'तिरानवे': 93, 'चौरानवे': 94,
  'पचानवे': 95, 'पंचानवे': 95, 'छियानवे': 96, 'सत्तानवे': 97, 'अट्ठानवे': 98, 'निन्यानवे': 99,
  // Romanised Hindi
  ek: 1, do: 2, teen: 3, tin: 3, char: 4, chaar: 4, panch: 5, paanch: 5, chhe: 6, che: 6, chah: 6,
  saat: 7, aath: 8, ath: 8, nau: 9, das: 10, dus: 10, gyarah: 11, barah: 12, baarah: 12,
  terah: 13, chaudah: 14, pandrah: 15, solah: 16, satrah: 17, atharah: 18, unnees: 19, unnis: 19,
  bees: 20, bis: 20, pachees: 25, pachchis: 25, pachis: 25, tees: 30, tis: 30, chalees: 40,
  chalis: 40, pachas: 50, pachaas: 50, saath: 60, sattar: 70, assi: 80, assee: 80, nabbe: 90,
  // English
  zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9,
  ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16,
  seventeen: 17, eighteen: 18, nineteen: 19, twenty: 20, thirty: 30, forty: 40, fifty: 50,
  sixty: 60, seventy: 70, eighty: 80, ninety: 90,
};

const UNITS_RAW = {
  'सौ': 100, 'हजार': 1000, 'हज़ार': 1000, 'लाख': 100000, 'करोड़': 10000000,
  'हंड्रेड': 100, 'थाउजेंड': 1000, 'थाउसेंड': 1000, 'थौजेंड': 1000,
  sau: 100, hundred: 100, hazaar: 1000, hazar: 1000, hajar: 1000, hajaar: 1000,
  thousand: 1000, k: 1000, lakh: 100000, lac: 100000, lakhs: 100000, lacs: 100000,
  crore: 10000000, karod: 10000000,
};

// Whole-value fractions: ढाई = 2.5, डेढ़ = 1.5
const FRACTIONS_RAW = { 'ढाई': 2.5, 'डेढ़': 1.5, dhai: 2.5, dhaai: 2.5, dedh: 1.5, derh: 1.5, dhed: 1.5 };
// Modifiers on the next number: साढ़े तीन = 3.5, सवा दो = 2.25, पौने दो = 1.75
const MODIFIERS_RAW = { 'साढ़े': 0.5, 'सवा': 0.25, 'पौने': -0.25, sadhe: 0.5, saadhe: 0.5, saade: 0.5, sade: 0.5, sawa: 0.25, sava: 0.25, paune: -0.25, pone: -0.25 };

const SUM_WORDS_RAW = ['और', 'aur', 'and', 'plus', 'प्लस'];
const RANGE_WORDS_RAW = ['से', 'se', 'to', '-', 'या', 'ya', 'or', 'टू'];

const norm = (obj) => Object.fromEntries(Object.entries(obj).map(([k, v]) => [normalize(k), v]));
const WORDS = norm(WORDS_RAW);
const UNITS = norm(UNITS_RAW);
const FRACTIONS = norm(FRACTIONS_RAW);
const MODIFIERS = norm(MODIFIERS_RAW);
const SUM_WORDS = new Set(SUM_WORDS_RAW.map(normalize));
const RANGE_WORDS = new Set(RANGE_WORDS_RAW.map(normalize));

export function tokenize(text) {
  let t = normalize(text)
    .replace(/(\d),(?=\d)/g, '$1') // 2,500 -> 2500
    .replace(/₹/g, ' ')
    .replace(/(^|\s)(rs\.?|inr)(?=\s|\d|$)/g, ' ')
    .replace(/(\d)\s*-\s*(\d)/g, '$1 - $2') // 1000-1500 range
    .replace(/(\d)([^\d\s.])/g, '$1 $2') // 2हजार, 2.5k
    .replace(/([^\d\s.])(\d)/g, '$1 $2');
  return t
    .split(/[\s,!?।|:;"'()\/]+/)
    .map((tok) => tok.replace(/^\.+|\.+$/g, ''))
    .filter(Boolean);
}

// Turns tokens into one or more number "phrases".
function phrases(tokens) {
  const out = []; // {value, joiner}
  let total = 0;
  let current = 0;
  let has = false;
  let mod = 0;
  let last = 'none'; // num | unit100 | unit | other | sum
  let joiner = null;

  const flush = (nextJoiner) => {
    if (has) out.push({ value: total + current, joiner });
    total = 0; current = 0; has = false; mod = 0; joiner = nextJoiner;
  };

  for (const tok of tokens) {
    let n = null;
    if (/^\d+(\.\d+)?$/.test(tok)) n = parseFloat(tok);
    else if (tok in WORDS) n = WORDS[tok];
    else if (tok in FRACTIONS) n = FRACTIONS[tok];

    if (n !== null) {
      const englishCompound = last === 'num' && current % 10 === 0 && current >= 20 && current < 100 && n < 10 && !/^\d/.test(tok);
      if (has && (last === 'num' || last === 'other') && !englishCompound) flush(null);
      current += n + mod;
      mod = 0;
      has = true;
      last = 'num';
      continue;
    }
    if (tok in MODIFIERS) {
      if (has && (last === 'num' || last === 'other')) flush(null);
      mod = MODIFIERS[tok];
      last = 'mod';
      continue;
    }
    if (tok in UNITS) {
      const u = UNITS[tok];
      // "सवा लाख" -> 1.25 lakh ; "हजार" alone -> 1000
      const base = current || (mod ? 1 + mod : 1);
      mod = 0;
      if (u === 100) {
        current = base * 100;
        last = 'unit100';
      } else {
        total += base * u;
        current = 0;
        last = 'unit';
      }
      has = true;
      continue;
    }
    if (SUM_WORDS.has(tok)) { if (has) last = 'sum'; continue; }
    if (RANGE_WORDS.has(tok)) { if (has) flush('range'); continue; }
    if (has) last = 'other';
  }
  flush(null);
  return out;
}

/**
 * parseAmount("ढाई हजार") -> { value: 2500, approx: false }
 * Returns null when no number is found.
 */
export function parseAmount(text) {
  const ps = phrases(tokenize(text));
  if (!ps.length) return null;
  if (ps.length >= 2 && ps[1].joiner === 'range') {
    let a = ps[0].value;
    const b = ps[1].value;
    // "दो से तीन हजार" -> 2000 to 3000
    if (a < b && a < 100 && b >= 1000) a = a * Math.pow(10, Math.floor(Math.log10(b)));
    return { value: Math.round((a + b) / 2), approx: true, range: [a, b] };
  }
  // Several separate numbers ("एक दिन में तीन हजार"): the largest is the amount.
  const best = ps.reduce((m, p) => (p.value > m ? p.value : m), 0);
  return { value: Math.round(best * 100) / 100, approx: false };
}

const YES = ['हाँ', 'हां', 'हा', 'हान', 'जी', 'हांजी', 'ठीक', 'सही', 'बिलकुल', 'बिल्कुल', 'भेज', 'भेजो', 'भेजिए', 'शुरू', 'करो', 'करिए', 'चलो',
  'ओके', 'यस', 'yes', 'yeah', 'yep', 'ya', 'haan', 'han', 'haa', 'ha', 'ji', 'sahi', 'theek', 'thik', 'ok', 'okay', 'correct', 'right', 'sure', 'bhej', 'start'].map(normalize);
const NO = ['नहीं', 'नही', 'ना', 'मत', 'गलत', 'रुको', 'नो', 'no', 'nahi', 'nahin', 'nai', 'na', 'nope', 'galat', 'wrong', 'stop'].map(normalize);

/** Returns 'yes' | 'no' | null. "No" wins, so "सही नहीं" is no. */
export function parseYesNo(text) {
  const toks = tokenize(text);
  if (toks.some((t) => NO.includes(t))) return 'no';
  if (toks.some((t) => YES.includes(t))) return 'yes';
  return null;
}

const PERCENT_UNITS = ['प्रतिशत', 'परसेंट', 'पर्सेंट', 'फीसदी', 'फ़ीसदी', '%', 'percent', 'pratishat', 'pratisat', 'fisadi'].map(normalize);

/**
 * Share of sales in cash, 0-100.
 * "आधा" -> 50, "70 परसेंट" -> 70, "सौ में से साठ" -> 60, "ज्यादातर" -> 70 (approx)
 */
export function parsePercent(text) {
  const r = rawPercent(text);
  if (!r) return null;
  const n = normalize(text);
  const upi = /upi|यूपीआई|यूपीआय|ऑनलाइन|online|phonepe|फोनपे|फ़ोनपे|paytm|पेटीएम|gpay|जीपे|qr|क्यूआर|स्कैन|scan/.test(n);
  const cash = /नकद|नगद|कैश|cash|nakad|nagad|naqad/.test(n);
  // "सब UPI से" means 0% cash
  if (upi && !cash) return { value: 100 - r.value, approx: r.approx };
  return r;
}

function rawPercent(text) {
  const n = normalize(text);
  const toks = tokenize(n);
  const has = (list) => list.map(normalize).some((w) => toks.includes(w));

  // "सौ में से 60" / "100 mein se 60"
  const outOf = n.match(/(?:सौ|100|sau)\s*(?:में|me|mein|main)\s*(?:से|se)\s*(.+)/);
  if (outOf) {
    const a = parseAmount(outOf[1]);
    if (a && a.value <= 100) return { value: a.value, approx: false };
  }
  // number followed by a percent word, or "%"
  const pctIdx = toks.findIndex((t) => PERCENT_UNITS.includes(t));
  if (pctIdx > 0 || /\d\s*%/.test(n)) {
    const a = parseAmount(toks.slice(0, pctIdx > 0 ? pctIdx : toks.length).join(' ').replace('%', ''));
    if (a && a.value <= 100) return { value: a.value, approx: a.approx };
  }
  if (/तीन\s*चौथाई|teen\s*chauthai|three\s*quarter/.test(n)) return { value: 75, approx: false };
  if (/चौथाई|chauthai|quarter/.test(n)) return { value: 25, approx: false };
  if (has(['आधा', 'आधे', 'आधी', 'aadha', 'adha', 'aadhe', 'adhe', 'half'])) return { value: 50, approx: false };
  if (has(['ज्यादातर', 'ज्यादा', 'अधिकतर', 'ज़्यादातर', 'zyadatar', 'jyadatar', 'mostly', 'most'])) return { value: 70, approx: true };
  if (has(['थोड़ा', 'थोड़े', 'कम', 'thoda', 'kam', 'little', 'few'])) return { value: 20, approx: true };
  if (has(['पूरा', 'पूरी', 'सब', 'सारा', 'सभी', 'poora', 'pura', 'sab', 'all', 'everything'])) {
    if (has(['नहीं', 'नही', 'nahi', 'not'])) return null;
    return { value: 100, approx: false };
  }
  if (/कुछ\s*नहीं|कोई\s*नहीं|kuch\s*nahi|none|zero|nothing/.test(n)) return { value: 0, approx: false };
  // A bare number up to 100 in a percent question
  const a = parseAmount(n);
  if (a && a.value <= 100) return { value: a.value, approx: a.approx };
  return null;
}

/** "अपनी दुकान है" -> true (owned, no rent) */
export function saysOwned(text) {
  return /अपनी|अपना|खुद|खुदकी|own|apni|apna|khud|मेरी\s*(?:अपनी|खुद)/.test(normalize(text));
}

/** "कोई लोन नहीं" -> true */
export function saysNone(text) {
  const n = normalize(text);
  return /कोई\s*नहीं|कुछ\s*नहीं|नहीं\s*है|नहीं\s*चल|none|no\s*loan|nothing|kuch\s*nahi|koi\s*nahi|zero/.test(n) || parseYesNo(n) === 'no';
}

/** "2015 से" -> years since 2015 */
export function parseYears(text, now = new Date()) {
  const a = parseAmount(text);
  if (!a) return null;
  const y = now.getFullYear();
  if (a.value >= 1950 && a.value <= y) return { value: y - a.value, approx: a.approx };
  return a;
}

export function formatINR(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return '—';
  return '₹' + Math.round(n).toLocaleString('en-IN');
}
