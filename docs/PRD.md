# Saakh: prototype PRD for Round 2 submission

**Team:** FlabbergastedAI · **Hackathon:** Scaler × Wispr Flow, Build for Bharat, Round 2 · **Theme:** Livelihoods and small business
**Deadline:** 30 Nov 2026, 11:59 pm · **Status:** ready to build

---

## 1. What we are building

A single web page where a shop owner applies for a loan by talking in Hindi. Saakh asks eight questions, confirms every number aloud, checks the answers against the shop's UPI payments, asks one question about the gap, reads the profile back, speaks the true cost of the loan, takes a spoken yes, and produces a one-page file for the lender in which every number can be played back in the owner's voice.

**One-sentence pitch:** talk for ten minutes, and the lender hears your numbers in your own voice.

**This is a prototype.** The lender, the loan and the payment data are simulated. Saakh makes no lending decision and gives no score.

## 2. Who it is for

| | |
|---|---|
| **User (speaks)** | Owner of a cash-heavy small shop (kirana first) who wants ₹50,000 to ₹5 lakh and keeps accounts in their head. Speaks Hindi. Never types. |
| **Customer (pays, later)** | A field lender (NBFC, microfinance company, small-finance bank) that today sends officers to interview such shops. |
| **Reader of the output** | A loan officer, who gets the file before visiting the shop. |

## 3. Goals for tonight

1. One flow works end to end, by voice, with no typing by the owner.
2. `docker compose up` starts it and it works with **no secret keys**.
3. Three real shopkeepers finish it unaided, and we record their times.
4. A demo video of 3 minutes or less, a public GitHub repo, and a deck PDF are submitted before 11:59 pm.

**Not goals:** accounts or login, a lender dashboard, real bank data, real loans, any language other than Hindi, mobile-app packaging, lie or emotion detection, a credit score.

## 4. Submission gates (fail any one and the build cannot move ahead)

| Gate | How we meet it |
|---|---|
| Public GitHub repo | Create it first, push early, push often. |
| `docker compose up` starts it | One service, one Dockerfile, no build-time secrets. |
| A port opens to our app's main screen | `http://localhost:8000` shows the Saakh start screen. |
| Starts with no secret keys | Speech uses the browser. The AI model is optional; without a key the page shows "AI key not set: scripted mode" and everything still works. |
| `.env.example` present | Lists every variable with a comment. All are optional. |
| About 300+ lines of our own code | Easily met by the parser, flow and report. |
| YouTube demo ≤ 3 minutes | Section 14. |
| Deck PDF (text is what gets read) | Section 15. |

## 5. The user flow

| # | Screen state | Saakh says (Hindi, spoken and shown) | Owner does | System does |
|---|---|---|---|---|
| 0 | Start | Nothing yet. One big button: "शुरू करें" | Taps once (the only tap) | Asks for microphone permission |
| 1 | Consent | "नमस्ते। मैं साख हूँ। मैं आपकी दुकान के बारे में कुछ सवाल पूछूँगी और आपके जवाब लोन देने वाली कंपनी को भेजूँगी। आपकी आवाज़ रिकॉर्ड होगी। क्या आप तैयार हैं?" | "हाँ" | Stores the consent clip with a timestamp. "नहीं" ends the session politely. |
| 2 | Interview, 8 questions | See section 6 | Answers each by voice | Parses one figure per answer, saves the audio clip |
| 2a | Confirm (after every numeric answer) | "पाँच हज़ार रुपये। सही है?" | "हाँ" / "नहीं" | On "नहीं", asks the same question again (max 3 tries, then marks "not captured") |
| 3 | Cross-check | "अब मैं आपके साउंडबॉक्स को सुनूँगी।" then the gap question (section 8) | Lets the soundbox play, then explains | Tallies UPI amounts, computes the gap, records the explanation |
| 4 | Read-back | Reads the whole profile in 4 or 5 sentences. "सब सही है?" | "हाँ", or names what is wrong ("किराया गलत है") | Keyword match to the slot, re-asks that one question, reads back again |
| 5 | True cost | "पचास हज़ार का लोन, बारह महीने के लिए। आपको कुल लगभग छप्पन हज़ार सात सौ लौटाने होंगे, यानी रोज़ लगभग एक सौ पचपन रुपये। यह सिर्फ़ अंदाज़ा है, असली ब्याज कंपनी तय करेगी।" | Listens | Loan maths in code (section 9) |
| 6 | Send | "क्या मैं यह भेज दूँ?" | "हाँ, भेज दीजिए" | Saves the final consent clip, generates the lender file |
| 7 | Done | "भेज दिया। कंपनी दो दिन में आपसे बात करेगी।" (simulated) | — | Shows a link/QR to the lender file |

**Rules for the whole flow**

- The owner speaks; Saakh never asks them to type or pick from a list.
- Saakh speaks one short sentence at a time and waits.
- Every number is confirmed aloud before it is used anywhere.
- If nothing is heard for 8 seconds, Saakh repeats the question once, then offers "बाद में" (skip).
- The transcript and the parsed value are always visible on screen, so a helper or judge can see what was understood.
- A text box exists only behind a small "debug" toggle, for testing. It is not part of the user flow.

## 6. The eight questions

| Slot id | Question (spoken) | Type | Sanity range | Used for |
|---|---|---|---|---|
| `shop_type_years` | "आपकी दुकान किस चीज़ की है, और कितने साल से चल रही है?" | text + years | 0 to 60 years | Profile |
| `sales_good_day` | "अच्छे दिन में कितने रुपये की बिक्री होती है?" | rupees | 200 to 2,00,000 | Sales range |
| `sales_slow_day` | "और हल्के दिन में?" | rupees | 100 to 2,00,000, ≤ good day | Sales range |
| `cash_share` | "सौ रुपये की बिक्री में से कितने रुपये नकद आते हैं?" | rupees out of 100 | 0 to 100 | Cross-check |
| `rent` | "दुकान का महीने का किराया कितना है? अपनी दुकान है तो 'अपनी' बोलिए।" | rupees or "own" | 0 to 2,00,000 | Costs |
| `stock_monthly` | "महीने में कितने रुपये का माल खरीदते हैं?" | rupees | 0 to 50,00,000 | Costs, margin check |
| `other_emi` | "कोई और किस्त चल रही है? हर महीने कितनी?" | rupees or "none" | 0 to 5,00,000 | Existing debt |
| `loan_need` | "आपको कितने रुपये चाहिए, और किस काम के लिए?" | rupees + text | 5,000 to 5,00,000 | The ask |

Asking cash share as "out of 100 rupees" avoids the word "percent", which many owners do not use and which speech recognition handles badly.

If a value is outside its sanity range, Saakh does not reject it. It says the number back and asks once more: "आपने दो लाख कहा। सही है?"

## 7. Speech

### 7.1 Listening (speech to text)

- **Default, no key:** the browser's `SpeechRecognition` (Chrome, `lang = "hi-IN"`, `interimResults = true`). Works on `http://localhost` without HTTPS. It needs an internet connection, because Chrome sends the audio to Google.
- **Optional upgrade:** Sarvam speech-to-text if `SARVAM_API_KEY` is set. Build this only if time allows.
- **Supported browser:** desktop Chrome. State this in the README. Other browsers show "कृपया Chrome में खोलें".

### 7.2 Speaking (text to speech)

- `speechSynthesis` with a `hi-IN` voice. Pick the first voice whose `lang` starts with `hi`. If none exists, show the text large on screen and continue.
- All prompts are written in Devanagari so the voice pronounces them correctly.
- Numbers are spoken from a code-built Hindi phrase (section 7.4), never left to the voice to read digits.

### 7.3 Recording the owner's voice

- `MediaRecorder` on the same microphone stream, started when listening starts and stopped when the answer is final. One clip per slot, uploaded as `webm`.
- **Risk:** running `MediaRecorder` and `SpeechRecognition` together works on desktop Chrome but is unreliable on Android Chrome. Demo on a laptop. Test this in the first 30 minutes.

### 7.4 Hindi number parser (the most important piece of code)

Written in plain Python, with unit tests. The AI model is never asked to read a number.

It must accept all three forms Chrome may return:

| Heard | Parsed |
|---|---|
| `5000`, `5,000`, `₹5000` | 5000 |
| `पाँच हज़ार`, `पांच हजार` | 5000 |
| `paanch hazaar`, `panch hazar` | 5000 |
| `ढाई हज़ार` / `dhai hazaar` | 2500 |
| `डेढ़ लाख` / `dedh lakh` | 150000 |
| `साढ़े तीन हज़ार` / `saadhe teen hazaar` | 3500 |
| `सवा दो हज़ार` | 2250 |
| `पौने दो लाख` | 175000 |
| `चार पाँच हज़ार` (a range) | low 4000, high 5000; Saakh asks which |
| `पचास हज़ार` | 50000 |
| `साठ` (for the cash-share question) | 60 |
| `अपनी`, `खुद की` (rent) | 0, flag `own` |
| `नहीं`, `कोई नहीं` (EMI) | 0, flag `none` |

Requirements:

- Units: सौ, हज़ार, लाख, करोड़. Multipliers: डेढ़ (1.5), ढाई (2.5), साढ़े (+0.5), सवा (+0.25), पौने (−0.25).
- Number words 0 to 99 in Devanagari and common Roman spellings (a lookup table; Hindi numbers under 100 are irregular).
- Returns `{value, raw_text, confidence, flags}`. `raw_text` is always kept and shown in the lender file beside the number.
- If nothing parses, return `null` and Saakh says "मुझे रकम समझ नहीं आई, एक बार फिर बोलिए।"
- A reverse function `to_hindi_words(5000) → "पाँच हज़ार"` for the confirm step and the read-back.
- Yes/no detector: yes = हाँ, जी, सही, ठीक, बिल्कुल, भेज; no = नहीं, गलत, ना.

**Acceptance:** at least 30 unit-test cases pass, including every row above.

## 8. The cross-check

Build both sources behind one interface. **Show only one in the demo.** Decide which at the 30-minute mark (section 13).

### 8.1 Source A: the soundbox (preferred)

- Saakh switches the recogniser to continuous mode and listens while a soundbox (for the demo, a second phone) plays payment announcements.
- Pattern to match: an amount followed by रुपये / rupaye / rupees, in a phrase containing प्राप्त / prapt / received, e.g. "पेटीएम पर पचास रुपये प्राप्त हुए".
- Each match adds a row to an on-screen list and to a running total with a count: "5 भुगतान, ₹620".
- The owner says "बस" or taps "हो गया" to stop listening. (In the demo the presenter may stop it.)
- **Demo honesty:** a few clips stand in for a day. The screen labels this "नमूना: आज के भुगतान". Say so in the video and the README.
- Prepare 6 to 8 announcement clips in `/demo/soundbox/`. Record them from a real soundbox if anyone has one; otherwise generate them with the browser voice and say they are simulated.

### 8.2 Source B: a sample bank statement (fallback)

- A CSV in `/demo/statement.csv` with 30 days of rows: `date, description, credit, debit`. Preloaded; the owner uploads nothing.
- UPI credits per day = total of credit rows marked UPI ÷ 30.
- Supplier debits per month = total of debit rows to named suppliers.

### 8.3 The arithmetic (plain code)

```
avg_sales_day    = (sales_good_day + sales_slow_day) / 2
seen_upi_day     = soundbox total for the sample day   (A)
                 = UPI credits / 30                     (B)
implied_cash_pct = 100 × (1 − seen_upi_day / avg_sales_day), clamped 0..100
gap_points       = implied_cash_pct − cash_share
```

| Case | Saakh asks |
|---|---|
| `abs(gap_points) ≤ 15` | No gap question. "आपकी बताई बिक्री और भुगतान मिलते-जुलते हैं।" |
| `gap_points > 15` (less UPI seen than stated) | "आपने रोज़ लगभग {avg} की बिक्री बताई और सौ में से {cash_share} नकद। साउंडबॉक्स ने {seen} रुपये सुने। बाकी पैसा कैसे आता है?" |
| `gap_points < −15` (more UPI seen than stated) | "साउंडबॉक्स ने {seen} रुपये सुने, जो आपकी बताई बिक्री से ज़्यादा लगता है। क्या आज का दिन ख़ास था?" |
| Source B only: supplier debits differ from `stock_monthly` by more than 30% | "आपने महीने का माल {stock} बताया। खाते में सप्लायर को {debits} गए हैं। बाकी माल कैसे खरीदते हैं?" |

- Ask **at most two** gap questions.
- The wording is always a question about how the money moves. It never says or implies the owner is wrong.
- The owner's answer is stored as an audio clip and raw transcript. It is not parsed into numbers.
- With an AI key, the model writes a one-line English summary of the explanation for the officer. Without a key, the raw Hindi transcript is shown.

## 9. Loan maths (plain code)

```
P = loan_need, n = 12 months, annual_rate = 24% (illustrative), r = annual_rate / 12
EMI        = P × r × (1+r)^n / ((1+r)^n − 1)
total      = EMI × n
per_day    = total / 365
```

Check case: ₹50,000 → EMI ₹4,728, total ₹56,736, about ₹155 a day.

The rate is a config value, shown as "illustrative" on screen, in speech and in the file. Round spoken amounts to the nearest hundred (total) and five (per day).

*Note: this replaces the rougher ₹61,400 example in the earlier team PDF.*

## 10. The lender file

One HTML page at `/report/{session_id}`, printable to one A4 page. English labels, since the officer reads it; the owner's words stay in Hindi.

| Section | Content |
|---|---|
| Header | "Saakh interview file", session id, date and time, "Prototype: simulated lender and payment data" |
| Shop | Type, years running, rent (or "own premises") |
| Sales | Range: slow day to good day. Average per day. |
| Payments seen | Source (soundbox sample or statement), amount, count |
| Cash | Stated cash share; implied cash share from the cross-check |
| Differences | Each gap question, the owner's explanation (transcript + summary if available), ▶ play |
| Costs and debt | Monthly stock, other EMIs |
| The ask | Amount, purpose, illustrative repayment the owner heard |
| Consent | ▶ play "हाँ" (start) and ▶ play "हाँ, भेज दीजिए" (end), with timestamps |
| What was checked | A plain list: which figures were only stated, which were compared with payment data. "Payment data shows a floor on sales, not total sales." |
| Footer | "Saakh records and structures the interview. It does not score the applicant or judge honesty. The lender decides." |

Every numeric row shows: **the number · the owner's raw words · ▶ play**.

Rows that were corrected during read-back carry a small "corrected by owner" tag.

## 11. Technical design

Keep it small. One container, no database, no build step for the front end.

### 11.1 Stack

| Layer | Choice | Why |
|---|---|---|
| Server | Python 3.12, FastAPI, Uvicorn | Small, and the parser is easy to test in Python |
| Front end | One HTML file, vanilla JS, one CSS file | No bundler, nothing to break |
| Speech | Browser Web Speech API | No key needed |
| Storage | In-memory session dict + files under `/data/{session_id}/` | No database to set up |
| AI model (optional) | Any chat model behind `LLM_API_KEY`; a single `llm.py` wrapper | Used only for the English summary of explanations. Falls back to raw transcript. |
| Container | One `Dockerfile`, one `docker-compose.yml`, port 8000, a volume for `/data` | Meets the gate |

### 11.2 Repository layout

```
saakh/
  docker-compose.yml
  Dockerfile
  .env.example
  README.md
  requirements.txt
  app/
    main.py            # routes
    flow.py            # question list, state machine, prompts
    numbers_hi.py      # Hindi number parser + to_hindi_words + yes/no
    crosscheck.py      # soundbox tally, statement reader, gap rules
    loan.py            # EMI maths
    report.py          # builds the lender file
    llm.py             # optional summary; no-op without a key
    templates/report.html
    static/index.html
    static/app.js      # mic, recogniser, TTS, recorder, UI
    static/style.css
  demo/
    statement.csv
    soundbox/*.mp3
  tests/
    test_numbers_hi.py
    test_crosscheck.py
    test_loan.py
```

### 11.3 Server routes

| Route | Purpose |
|---|---|
| `GET /` | Main screen |
| `GET /api/status` | `{llm: "set" \| "not set", stt: "browser" \| "sarvam", source: "soundbox" \| "statement"}`, shown as small badges on screen |
| `POST /api/session` | Start a session, returns `session_id` and the first prompt |
| `POST /api/answer` | `{session_id, transcript}` → parsed value, next prompt, next state |
| `POST /api/clip` | Upload the audio clip for a slot (multipart) |
| `POST /api/soundbox` | `{session_id, transcript}` → matched payments so far and the running total |
| `GET /report/{session_id}` | The lender file |
| `GET /clip/{session_id}/{slot}.webm` | Audio for a play button |
| `DELETE /api/session/{session_id}` | Deletes the session and its audio |

The server owns the state machine. The browser only listens, speaks and shows what the server returns. This keeps the flow testable without a microphone.

### 11.4 States

`START → CONSENT → ASK(slot) ⇄ CONFIRM(slot) → CROSSCHECK_LISTEN → GAP_QUESTION → READBACK ⇄ FIX(slot) → TRUE_COST → SEND_CONSENT → DONE`

### 11.5 Environment variables (all optional)

```
# .env.example
LLM_API_KEY=          # optional. Without it the app runs in scripted mode.
LLM_MODEL=            # optional. Model name for the summary.
SARVAM_API_KEY=       # optional. Better Hindi speech recognition.
CROSSCHECK_SOURCE=soundbox   # soundbox | statement
LOAN_ANNUAL_RATE=0.24        # illustrative only
PORT=8000
```

### 11.6 Privacy

- Audio and answers stay on the machine running the container, under `/data`.
- A visible "मेरा डेटा मिटाएँ" button deletes the session.
- Nothing is sent to a lender; the lender is simulated. The README says this.
- Note in the README that Chrome's recogniser sends audio to Google, and that a real deployment needs India-hosted speech to meet RBI's digital lending rules.

## 12. Acceptance checklist

**Gates**
- [ ] Fresh clone, `docker compose up`, no `.env` file: main screen loads at `localhost:8000`.
- [ ] Status badge reads "AI key not set: scripted mode" and the full flow still completes.
- [ ] `.env.example` and README are present; README has run steps, the Chrome requirement and what is simulated.

**Flow**
- [ ] A full session completes by voice with one tap (the start button).
- [ ] Every numeric answer is spoken back and confirmed before use.
- [ ] "नहीं" at a confirm re-asks the question.
- [ ] A wrong value can be corrected by voice at read-back.
- [ ] The gap question appears when the gap is over 15 points and not otherwise.
- [ ] The true cost is spoken before the final consent.
- [ ] The lender file opens, every number has a working play button, and it prints on one page.

**Quality**
- [ ] Number parser: 30+ unit tests pass.
- [ ] We recorded 20 spoken rupee amounts and counted how many were right before and after confirmation. The count goes in the deck.
- [ ] Three shopkeepers finished unaided. Times and one quote each go in the deck.
- [ ] Silence, gibberish and an out-of-range number do not crash the flow.

## 13. Build plan

Times are hours from the start of the build. Adjust to the hours actually left.

| When | Person 1: voice loop | Person 2: logic and Docker | Person 3: report, demo, deck |
|---|---|---|---|
| 0:00 to 0:30 | Mic + recogniser + TTS on a bare page. **Test:** speak 20 amounts, note what Chrome returns. | Repo, Dockerfile, compose, `/api/status`. **Test:** play a soundbox clip at the laptop, see if an amount is heard. | Report layout in static HTML. Line up three shopkeepers. |
| **0:30 decision** | | **Soundbox heard reliably (4 of 5 clips)? Source A. Otherwise source B. Do not build the other further.** | |
| 0:30 to 2:30 | Recorder + clip upload, confirm step, silence handling | Number parser + tests, state machine, questions | Report template wired to session data, play buttons |
| 2:30 to 4:00 | Read-back and correction by voice | Cross-check, gap rules, loan maths | Deck draft; README |
| 4:00 to 5:00 | End-to-end run-throughs, fix what breaks | Fresh-clone Docker test on a second laptop | User tests with shopkeepers (bring the laptop) |
| 5:00 to 6:30 | Fixes from user tests | Optional AI summary; `.env.example` | Record the demo video |
| 6:30 to 7:30 | Final fresh-clone test | Push, tag | Upload video, finish deck, submit |

**Submit at least one hour before the deadline.** Uploads and form errors take longer than expected.

**If time runs short, cut in this order:** Sarvam option → AI summary → supplier-debit rule → correction by voice at read-back (keep the per-answer confirm) → soundbox (use the statement). **Never cut:** per-number confirmation, the gap question, the play buttons, the no-key mode.

## 14. Demo video (≤ 3 minutes, one take if possible)

| Time | What is shown |
|---|---|
| 0:00 to 0:20 | One sentence on the problem. One number: about 2.4 crore shops, most paid largely in cash. |
| 0:20 to 0:30 | Terminal: `docker compose up`. Browser: start screen with the "key not set" badge. |
| 0:30 to 1:15 | A real shopkeeper (or teammate as Sunita) answers three questions. Each number is spoken back and confirmed. |
| 1:15 to 1:45 | Soundbox clips play. The counter climbs. Saakh asks the gap question; the owner explains. |
| 1:45 to 2:10 | Read-back, one correction by voice, the true cost, "हाँ, भेज दीजिए". |
| 2:10 to 2:40 | The lender file. Click a number: the owner's voice plays. |
| 2:40 to 3:00 | Shopkeepers who finished, with times. "The lender and payment data are simulated. No lender has been asked yet; that is our first step." |

Add Hindi-to-English subtitles. Judges may not all follow Hindi.

## 15. Deck outline (text-first, about 8 slides)

1. **Problem:** cash-heavy shops cannot show their sales; lenders send two people on two visits.
2. **Who and how many:** 7.92 crore unincorporated enterprises, about 2.42 crore shops (MoSPI ASUSE 2025); ₹30 lakh crore credit gap (SIDBI). Our first users: kirana shops, one city.
3. **Solution:** the flow in six steps, with a screenshot of the gap question.
4. **Why voice:** owners keep accounts in their head; the form is the barrier. The file keeps their own voice.
5. **What exists:** PhonePe/Paytm lend on app data; HyperVerge automates the lender's side. The empty corner: borrower-started, voice-only, explains the cash gap.
6. **Proof:** number-recognition count, three shopkeepers' times and quotes.
7. **What it depends on, and if it fails:** browser speech → Sarvam → Bhashini → open models; AI model optional, scripted fallback; payment data via Account Aggregator through the lender later. Rules: RBI Digital Lending Directions 2025, DPDP consent.
8. **Launch and Round 3:** one lender, one city, one shop type, priced per accepted file. Next: daily 20-second closing, supplier voice reference, real consented bank data. **Stated plainly:** no lender spoken to yet.

Open and attribute before using: the 37% cash figure, the soundbox count, HyperVerge's 45 to 60 minutes.

## 16. Risks

| Risk | Likelihood | What we do |
|---|---|---|
| Chrome mishears Hindi amounts | High | Confirm every number; parser handles three forms; raw words kept; measured count in the deck |
| Soundbox audio not recognised | Medium | 30-minute test; statement fallback already loaded |
| Recorder and recogniser clash | Medium | Demo on desktop Chrome; if it clashes, record the whole session as one clip and seek by timestamp |
| No Hindi voice on the demo laptop | Low | Check voices at start; fall back to on-screen text |
| No internet at demo time | Low | Browser recognition needs it; record the video early |
| Judges think it accuses the owner | Medium | Gap wording is a question about how money moves; the file says "no score, no judgement" |
| "Why would a lender trust this?" | High | Say it structures the interview before the visit and does not replace it; say no lender has been asked yet |

## 17. Open questions (do not block the build)

1. The exact Round 2 judging weights on the dashboard: has anyone read them today?
2. Does "starts with no secret keys" allow an optional key? We assume yes, since the app runs fully without one.
3. Can anyone reach a loan officer today for a ten-minute call? One quote would strengthen slides 5 and 8.
4. Does anyone have access to a real soundbox to record announcements?
