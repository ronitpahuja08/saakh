// The interview script: what Saakh asks, how each answer is read, and what it
// says back. One question at a time, the way a good credit officer would ask.
import { parseAmount, parsePercent, parseYears, saysOwned, saysNone, formatINR, normalize } from './numbers.js';

const amountOrNull = (text) => {
  const a = parseAmount(text);
  return a ? { value: a.value, approx: a.approx } : null;
};

function cleanText(text) {
  return String(text || '')
    .replace(/मेरा\s*नाम|नाम\s*है|मेरी\s*दुकान|हमारी|हमारा|मेरा|मेरी|\bmy\s*name\s*is\b|\bi\s*am\b|\bi\s*run\b|\bi\s*have\b|\bit'?s\b|\ba\s+|\ban\s+/gi, ' ')
    .replace(/\s+(है|हैं|हूँ|हूं|जी)\s*[।.]?$/g, '')
    .replace(/[।.]+$/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

const text = (t) => {
  const v = cleanText(t);
  return v.length >= 2 ? { value: v } : null;
};

export const QUESTIONS = [
  {
    id: 'name', kind: 'text', icon: '🙏',
    label: { hi: 'नाम', en: 'Name' },
    keywords: ['नाम', 'name', 'naam'],
    prompt: { hi: 'आपका नाम क्या है?', en: 'What is your name?' },
    reprompt: { hi: 'अपना नाम बताइए।', en: 'Please tell me your name.' },
    parse: text,
    ack: (v, l) => (l === 'hi' ? `नमस्ते ${v} जी।` : `Thank you, ${v}.`),
    show: (v) => v,
  },
  {
    id: 'business_type', kind: 'text', icon: '🏪',
    label: { hi: 'व्यापार', en: 'Business' },
    keywords: ['व्यापार', 'धंधा', 'business', 'dhanda', 'vyapar'],
    prompt: { hi: 'आपका कौन सा व्यापार है? जैसे किराना, चाय की दुकान, या सिलाई।', en: 'What business do you run? For example a kirana store, tea stall or tailoring.' },
    reprompt: { hi: 'आप क्या बेचते हैं, या कौन सा काम करते हैं?', en: 'What do you sell, or what work do you do?' },
    parse: text,
    ack: (v, l) => (l === 'hi' ? `अच्छा, ${v}।` : `Got it, ${v}.`),
    show: (v) => v,
  },
  {
    id: 'years', kind: 'years', icon: '📅',
    label: { hi: 'कितने साल से', en: 'Years running' },
    keywords: ['साल', 'वर्ष', 'year', 'years', 'saal'],
    prompt: { hi: 'यह काम कितने साल से चला रहे हैं?', en: 'How many years have you been running it?' },
    reprompt: { hi: 'कितने साल हुए? जैसे पाँच साल।', en: 'How many years? For example, five years.' },
    parse: (t) => parseYears(t),
    validate: (v) => v >= 0 && v <= 80,
    ack: (v, l) => (l === 'hi' ? `${v} साल।` : `${v} years.`),
    show: (v, l) => (l === 'hi' ? `${v} साल` : `${v} years`),
  },
  {
    id: 'rent', kind: 'amount', icon: '🏠',
    label: { hi: 'किराया', en: 'Shop rent' },
    keywords: ['किराया', 'किराए', 'रेंट', 'rent', 'kiraya'],
    prompt: { hi: 'दुकान का किराया हर महीने कितना है? अपनी दुकान हो तो "अपनी" बोलिए।', en: 'How much is the shop rent each month? If you own it, say "own".' },
    reprompt: { hi: 'हर महीने कितने रुपये किराया देते हैं? जैसे चार हज़ार।', en: 'How many rupees of rent a month? For example, four thousand.' },
    parse: (t) => amountOrNull(t) || (saysOwned(t) ? { value: 0 } : null),
    validate: (v) => v >= 0 && v <= 300000,
    ack: (v, l) => (v === 0 ? (l === 'hi' ? 'अपनी दुकान, किराया नहीं।' : 'Own shop, no rent.') : l === 'hi' ? `किराया ${formatINR(v)} महीना।` : `Rent ${formatINR(v)} a month.`),
    show: (v, l) => (v === 0 ? (l === 'hi' ? 'अपनी दुकान' : 'Owned') : `${formatINR(v)} / ${l === 'hi' ? 'महीना' : 'month'}`),
  },
  {
    id: 'daily_sales', kind: 'amount', icon: '💰',
    label: { hi: 'रोज़ की बिक्री', en: 'Daily sales' },
    keywords: ['बिक्री', 'बिकरी', 'सेल', 'कमाई', 'sale', 'sales', 'bikri', 'roz'],
    prompt: { hi: 'एक आम दिन में कितनी बिक्री होती है?', en: 'On a normal day, how much do you sell?' },
    reprompt: { hi: 'एक अंदाज़ा बताइए, जैसे ढाई हज़ार रुपये रोज़।', en: 'Give me a rough figure, for example two and a half thousand a day.' },
    parse: amountOrNull,
    validate: (v) => v >= 50 && v <= 1000000,
    ack: (v, l, a) => (l === 'hi' ? `रोज़ ${a ? 'लगभग ' : ''}${formatINR(v)} की बिक्री।` : `About ${formatINR(v)} of sales a day.`),
    show: (v, l) => `${formatINR(v)} / ${l === 'hi' ? 'दिन' : 'day'}`,
  },
  {
    id: 'cash_share', kind: 'percent', icon: '💵',
    label: { hi: 'नकद हिस्सा', en: 'Cash share' },
    keywords: ['नकद', 'नगद', 'कैश', 'cash', 'nakad', 'प्रतिशत', 'परसेंट', 'percent'],
    prompt: { hi: 'इसमें से कितना हिस्सा नकद में आता है? जैसे आधा, या साठ प्रतिशत।', en: 'How much of that is paid in cash? For example half, or sixty percent.' },
    reprompt: { hi: 'सौ में से कितने रुपये नकद आते हैं?', en: 'Out of every hundred rupees, how much comes in cash?' },
    parse: (t) => parsePercent(t),
    validate: (v) => v >= 0 && v <= 100,
    ack: (v, l) => (l === 'hi' ? `${v} प्रतिशत नकद।` : `${v}% in cash.`),
    show: (v, l) => `${v}% ${l === 'hi' ? 'नकद' : 'cash'}`,
  },
  {
    id: 'monthly_stock', kind: 'amount', icon: '📦',
    label: { hi: 'महीने का सामान', en: 'Stock per month' },
    keywords: ['सामान', 'माल', 'स्टॉक', 'थोक', 'खरीद', 'stock', 'maal', 'saman', 'supplier', 'सप्लायर'],
    prompt: { hi: 'हर महीने थोक में कितने का सामान खरीदते हैं?', en: 'How much stock do you buy from wholesalers each month?' },
    reprompt: { hi: 'महीने भर में सामान पर लगभग कितना खर्च होता है?', en: 'Roughly how much do you spend on stock in a month?' },
    parse: amountOrNull,
    validate: (v) => v >= 0 && v <= 10000000,
    ack: (v, l) => (l === 'hi' ? `हर महीने ${formatINR(v)} का सामान।` : `${formatINR(v)} of stock a month.`),
    show: (v, l) => `${formatINR(v)} / ${l === 'hi' ? 'महीना' : 'month'}`,
  },
  {
    id: 'household_expense', kind: 'amount', icon: '🍲',
    label: { hi: 'घर का खर्च', en: 'Household costs' },
    keywords: ['घर', 'खर्च', 'घरेलू', 'household', 'ghar', 'kharch'],
    prompt: { hi: 'घर का खर्च हर महीने कितना होता है?', en: 'How much are your household expenses each month?' },
    reprompt: { hi: 'राशन, बिजली, बच्चों की पढ़ाई मिलाकर महीने में कितना?', en: 'Food, electricity, school fees together: how much a month?' },
    parse: amountOrNull,
    validate: (v) => v >= 0 && v <= 1000000,
    ack: (v, l) => (l === 'hi' ? `घर का खर्च ${formatINR(v)}।` : `Household costs ${formatINR(v)}.`),
    show: (v, l) => `${formatINR(v)} / ${l === 'hi' ? 'महीना' : 'month'}`,
  },
  {
    id: 'existing_emi', kind: 'amount', icon: '🧾',
    label: { hi: 'पुरानी किस्त', en: 'Existing EMIs' },
    keywords: ['किस्त', 'किश्त', 'ईएमआई', 'emi', 'kist', 'पुराना', 'पुरानी'],
    prompt: { hi: 'क्या कोई पुराना लोन या किस्त चल रही है? हो तो हर महीने कितनी?', en: 'Do you have any loan or EMI running now? If yes, how much a month?' },
    reprompt: { hi: 'हर महीने कितनी किस्त भरते हैं? कोई न हो तो "नहीं" बोलिए।', en: 'How much EMI do you pay a month? If none, say "no".' },
    parse: (t) => amountOrNull(t) || (saysNone(t) ? { value: 0 } : null),
    validate: (v) => v >= 0 && v <= 500000,
    ack: (v, l) => (v === 0 ? (l === 'hi' ? 'कोई किस्त नहीं।' : 'No EMIs.') : l === 'hi' ? `किस्त ${formatINR(v)} महीना।` : `EMI ${formatINR(v)} a month.`),
    show: (v, l) => (v === 0 ? (l === 'hi' ? 'कोई नहीं' : 'None') : `${formatINR(v)} / ${l === 'hi' ? 'महीना' : 'month'}`),
  },
  {
    id: 'loan_amount', kind: 'amount', icon: '🎯',
    label: { hi: 'कितना लोन', en: 'Loan needed' },
    keywords: ['लोन', 'रकम', 'loan', 'amount'],
    prompt: { hi: 'आपको कितना लोन चाहिए?', en: 'How much loan do you need?' },
    reprompt: { hi: 'कितने रुपये चाहिए? जैसे पचास हज़ार।', en: 'How many rupees? For example, fifty thousand.' },
    parse: amountOrNull,
    validate: (v) => v >= 1000 && v <= 5000000,
    ack: (v, l) => (l === 'hi' ? `${formatINR(v)} का लोन।` : `A loan of ${formatINR(v)}.`),
    show: (v) => formatINR(v),
  },
  {
    id: 'loan_purpose', kind: 'text', icon: '🛠️',
    label: { hi: 'किस काम के लिए', en: 'Purpose' },
    keywords: ['किसलिए', 'मकसद', 'वजह', 'इस्तेमाल', 'purpose', 'kislie'],
    prompt: { hi: 'यह पैसा किस काम में लगाएंगे?', en: 'What will you use the money for?' },
    reprompt: { hi: 'लोन से क्या खरीदेंगे या क्या करेंगे?', en: 'What will you buy or do with the loan?' },
    parse: text,
    ack: (_v, l) => (l === 'hi' ? 'धन्यवाद।' : 'Thank you.'),
    show: (v) => v,
  },
];

export const byId = Object.fromEntries(QUESTIONS.map((q) => [q.id, q]));

/** Which field is the borrower talking about? "किराया गलत है" -> rent */
export function matchField(spoken) {
  const n = normalize(spoken);
  // EMI before loan amount: "पुराना लोन" is the EMI, "लोन" alone is the amount
  if (/किस्त|किश्त|ईएमआई|\bemi\b|kist|पुरान/.test(n)) return 'existing_emi';
  // Specific fields first, so "दुकान का किराया" is rent, not business.
  const order = ['rent', 'daily_sales', 'cash_share', 'monthly_stock', 'household_expense', 'loan_amount', 'years', 'loan_purpose', 'name', 'business_type'];
  for (const id of order) {
    if (byId[id].keywords.some((k) => n.includes(normalize(k)))) return id;
  }
  return null;
}

export const T = {
  consent: {
    hi: 'नमस्ते। मैं साख हूँ। मैं आपसे आपके व्यापार के बारे में कुछ सवाल पूछूँगी, जैसे लोन अधिकारी पूछते हैं। इसमें लगभग पाँच मिनट लगेंगे। यह बातचीत रिकॉर्ड होगी और सिर्फ़ लोन देने वाली संस्था के साथ शेयर होगी। क्या हम शुरू करें?',
    en: 'Hello, I am Saakh. I will ask you a few questions about your business, like a loan officer would. It takes about five minutes. This conversation is recorded and shared only with the lender. Shall we begin?',
  },
  consentRetry: { hi: 'शुरू करने के लिए "हाँ" बोलिए, या रुकने के लिए "नहीं"।', en: 'Say "yes" to begin, or "no" to stop.' },
  declined: { hi: 'कोई बात नहीं। कुछ भी रिकॉर्ड या शेयर नहीं किया गया। धन्यवाद।', en: 'No problem. Nothing was recorded or shared. Thank you.' },
  sorry: { hi: 'माफ़ कीजिए, सुनाई नहीं दिया। फिर से बोलिए।', en: "Sorry, I didn't catch that. Please say it again." },
  typeInstead: { hi: 'आप नीचे लिखकर भी जवाब दे सकते हैं।', en: 'You can also type your answer below.' },
  paused: { hi: 'जब तैयार हों, माइक दबाकर बोलिए। आपकी बातें सेव हैं।', en: 'Take your time. Press the mic when you are ready. Your answers are saved.' },
  impossible: { hi: 'यह रकम सही नहीं लग रही। एक बार फिर बताइए।', en: "That number doesn't look right. Please say it once more." },
  statement: {
    hi: 'धन्यवाद। अब अपना UPI या बैंक स्टेटमेंट दीजिए, पिछले तीन महीने का। डेमो के लिए सैंपल स्टेटमेंट इस्तेमाल करने के लिए "हाँ" बोलिए, या अपनी फ़ाइल चुनिए।',
    en: 'Thank you. Now please share your UPI or bank statement for the last three months. Say "yes" to use the sample statement, or choose your file.',
  },
  comparing: { hi: 'अब आपकी बताई बातें स्टेटमेंट से मिलाते हैं।', en: 'Now let me compare what you told me with the statement.' },
  allMatch: { hi: 'आपकी बताई बातें स्टेटमेंट से मेल खाती हैं।', en: 'What you told me matches the statement.' },
  noted: { hi: 'धन्यवाद। आपकी बात आपके ही शब्दों में लोन अधिकारी तक पहुँचेगी।', en: 'Thank you. Your explanation will reach the loan officer in your own words.' },
  explainAgain: { hi: 'अपने शब्दों में थोड़ा बताइए। पता न हो तो "पता नहीं" बोल सकते हैं।', en: 'Please explain in your own words. If you are not sure, you can say "I don\'t know".' },
  nowMatches: (cash, expected, actual, l) => (l === 'hi'
    ? `धन्यवाद। ${cash} प्रतिशत नकद के हिसाब से UPI में रोज़ लगभग ${formatINR(expected)} आना चाहिए, और स्टेटमेंट में ${formatINR(actual)} है। अब यह मेल खाता है।`
    : `Thank you. With ${cash}% in cash, about ${formatINR(expected)} a day should come by UPI, and the statement shows ${formatINR(actual)}. That now matches.`),
  allCorrect: { hi: 'क्या सब सही है?', en: 'Is everything correct?' },
  whichWrong: { hi: 'कौन सी बात गलत है? जैसे "किराया" या "बिक्री"। आप कार्ड पर टैप भी कर सकते हैं।', en: 'Which one is wrong? For example "rent" or "sales". You can also tap the card.' },
  whichAgain: { hi: 'मैं समझ नहीं पाई। कार्ड पर लिखा नाम बोलिए, जैसे "किराया"।', en: "I didn't get which one. Say the name on the card, like \"rent\"." },
  correctValue: (label, l) => (l === 'hi' ? `${label} — सही जवाब बताइए।` : `${label}: what is the correct answer?`),
  anythingElse: { hi: 'और कुछ बदलना है?', en: 'Anything else to change?' },
  sendConsent: { hi: 'क्या मैं यह जानकारी लोन अधिकारी को भेज दूँ?', en: 'Shall I send this to the loan officer?' },
  sendRetry: { hi: 'भेजने के लिए "हाँ" बोलिए, या "नहीं"।', en: 'Say "yes" to send, or "no".' },
  notSent: { hi: 'ठीक है, कुछ भी नहीं भेजा गया।', en: 'Okay, nothing has been sent.' },
  sent: { hi: 'भेज दिया गया। लोन अधिकारी आपकी जानकारी देखकर फ़ैसला करेंगे। धन्यवाद।', en: 'Sent. The loan officer will review it and make the decision. Thank you.' },
};

export function summarySpeech(answers, l) {
  const a = answers;
  const s = (id) => byId[id].show(a[id], l);
  if (l === 'hi') {
    return `${a.name} जी, आपका ${a.business_type}, ${a.years} साल से। किराया ${s('rent')}। रोज़ लगभग ${formatINR(a.daily_sales)} की बिक्री, ${a.cash_share} प्रतिशत नकद। हर महीने ${formatINR(a.monthly_stock)} का सामान। घर का खर्च ${formatINR(a.household_expense)}। पुरानी किस्त ${s('existing_emi')}। आपको ${formatINR(a.loan_amount)} चाहिए, ${a.loan_purpose} के लिए।`;
  }
  return `${a.name}, ${a.business_type}, running ${a.years} years. Rent ${s('rent')}. About ${formatINR(a.daily_sales)} of sales a day, ${a.cash_share}% in cash. ${formatINR(a.monthly_stock)} of stock a month. Household costs ${formatINR(a.household_expense)}. Existing EMIs ${s('existing_emi')}. You need ${formatINR(a.loan_amount)} for ${a.loan_purpose}.`;
}
