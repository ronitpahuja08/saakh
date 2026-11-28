# Saakh · साख

**A voice-first loan interview for India's small shop owners.**
A shop owner talks about their business in Hindi, Hinglish or English. Saakh asks the questions a good loan officer would, checks the answers against their UPI or bank statement, asks out loud about any gaps, and gives the lender a one-page report with the borrower's own words behind every claim. The loan officer still decides.

> Open in **Google Chrome**. With no keys, speech recognition uses Chrome's built-in Web Speech API and needs internet.
>
> Built hands-free with **Wispr Flow** for the Scaler × Wispr *India Runs on Voice* hackathon.

## Run it

```bash
docker compose up --build
```

Open <http://localhost:3000> in Chrome.

- No `.env` file or API keys needed. The full flow works out of the box.
- A finished demo application is preloaded. Open **Lender view → Sunita Devi** to see a report right away.
- Your microphone is only allowed on `localhost` or `https://`.
- Port 3000 busy? Run `SAAKH_PORT=3080 docker compose up --build` and open <http://localhost:3080>.

### Without Docker

```bash
cd server && npm install && npm start          # API on :3000
cd web && npm install && npm run dev            # app on :5173 (proxies /api)
```

Tests: `cd web && npm test` (number reading) and `cd server && npm test` (statement, cross-checks, officer review, speech engine choice, audio storage).

## The demo flow (about 5 minutes)

1. **Consent.** Saakh explains that the conversation is recorded and shared only with the lender, and asks to begin. A spoken "हाँ" starts it.
2. **Interview.** 11 questions, one at a time, spoken aloud: name, business, years running, rent, daily sales, cash share, monthly stock, household costs, existing EMIs, loan amount and purpose. Each answer appears on a card ("किराया: ₹3,500 / महीना").
3. **Statement.** Say "हाँ" to use the built-in sample statement (Sunita General Store, Aug–Oct 2026), or upload a CSV.
4. **Cross-check.** Saakh compares the answers with the money and asks about each gap out loud:
   > "आपने बताया रोज़ लगभग ₹3,000 की बिक्री होती है, जिसमें 50% नकद। तो UPI में रोज़ लगभग ₹1,500 आना चाहिए, पर स्टेटमेंट में रोज़ लगभग ₹893 दिखता है। क्या आप बता सकते हैं ऐसा क्यों है?"

   If the explanation includes a number ("करीब सत्तर परसेंट नकद"), Saakh recalculates and says whether it now matches.
5. **Read-back.** Saakh speaks a summary. To fix something, the borrower says which item is wrong ("किराया") and then the new value, or says both at once ("किराया साढ़े तीन हजार"). Tapping a card also works.
6. **Consent to send.** Only a spoken yes sends it, with a timestamp.
7. **Lender report** at `#/report/:id`, labelled *"Assessment aid. The decision is the loan officer's."* The officer can replay the borrower's recorded answers.
8. **Officer's decision.** The loan officer records their own decision on the report (approve, approve a lower amount, field visit needed, more information, decline), with their name and notes. The lender list shows each application's status.

**To reproduce the demo story,** answer as Sunita: kirana shop, 6 years, rent ₹3,500, ₹3,000 a day, half in cash, ₹72,000 stock a month, ₹9,000 household, ₹1,500 EMI, ₹50,000 for a fridge. When asked about the UPI gap, say most customers pay cash, about 70 percent.

## What Saakh checks (plain arithmetic, no AI)

| Check | What it compares |
|---|---|
| Sales vs UPI | Stated daily sales × (100% − cash share) vs average daily customer UPI payments in the statement |
| Stock vs suppliers | Stated monthly stock purchases vs payments to wholesalers in the statement. This works even for cash-heavy shops, because suppliers are usually paid by UPI or bank transfer |
| Cash deposits | Cash deposited into the bank, as evidence for the cash part of sales |
| Margin | Implied margin (1 − stock ÷ sales) vs a typical range for that kind of business. **Ranges are illustrative, to be set with the lender** |
| Does it add up | Household costs + existing EMIs vs business earnings (sales − stock − rent). If they don't fit, Saakh asks whether anyone else in the household earns |

The report also shows **RBI microfinance indicators**: estimated annual household income against the ₹3 lakh limit, and existing plus proposed EMIs against 50% of monthly household income. The proposed EMI uses illustrative terms. Check the current RBI rules and the lender's policy before relying on them.

A gap is never treated as an accusation. Saakh asks, records the answer in the borrower's own words, and marks each check *matches*, *explained · now consistent*, *explained · officer to review* or *not explained*.

## Reading spoken numbers

Chrome's `hi-IN` recognition returns Devanagari (`ढाई हजार`), digits (`2500`) or a mix (`2 हजार 500`). [`web/src/lib/numbers.js`](web/src/lib/numbers.js) handles all of these, plus romanised Hindi and English:

`ढाई हजार` → 2500 · `साढ़े तीन सौ` → 350 · `सवा लाख` → 125000 · `पौने दो हजार` → 1750 · `पच्चीस सौ` → 2500 · `2.5k` → 2500 · `दो से तीन हजार` → 2500 (range, marked approximate) · `आधा` → 50% · `सब UPI से` → 0% cash

## When things go wrong

| Situation | What happens |
|---|---|
| Nothing heard | "माफ़ कीजिए, सुनाई नहीं दिया। फिर से बोलिए।" After 2 tries a text box appears. After 3, Saakh pauses until the mic is pressed. Answers so far are kept |
| No number in the answer | Asks again with an example ("जैसे ढाई हज़ार रुपये रोज़") |
| Impossible value | "यह रकम सही नहीं लग रही। एक बार फिर बताइए।" |
| Microphone blocked or not Chrome | Typing mode for every question. The flow still finishes |
| No internet for speech | Message shown, typing still works |
| Yes/no questions | On-screen हाँ / नहीं buttons as well as voice |
| Unreadable statement | Explains the problem. The sample statement is always available |
| Statement under 30 days | Flagged in the report |

## Speech engines and optional keys

Saakh picks its engines automatically from the keys you set. **None are required.**

| Key | What it adds | Without it |
|---|---|---|
| `WISPR_API_KEY` | Speech recognition by the **Wispr Flow API** (preferred when set). Access is by approval from Wispr | Next engine |
| `SARVAM_API_KEY` | **Sarvam** India-hosted speech-to-text (`saaras:v4`), and a natural Hindi voice for Saakh (`bulbul:v3`) | Chrome speech, browser voice |
| `GEMINI_API_KEY` | Reads answers the built-in parser can't, and translates the borrower's words to English in the report | "key not set" |

Listening order: **Wispr → Sarvam → Chrome**. Speaking: **Sarvam → browser voice**. With a server-side engine, Saakh records each answer in the browser, stops when the speaker pauses, converts it to 16 kHz WAV and sends it to the server. If that engine fails mid-interview, Saakh tells the borrower, switches to Chrome speech and carries on.

Copy `.env.example` to `.env` to set keys; `docker compose` passes them through. The home screen shows which engines are active.

> The Wispr and Sarvam integrations follow their public API docs but were built without live keys, so test them once you have keys.

## Recordings

Each spoken answer is saved so the loan officer can replay it in the report (on desktop browsers, and always when Wispr or Sarvam is used). If the borrower declines at the start, stops, or says no to sending, their recordings are deleted.

## Privacy note (prototype vs production)

With no keys, the prototype uses the browser's speech recognition, which sends audio to Google. With a Sarvam key, speech is processed by an India-hosted service; that is the production setup. It would also store data in India, ask for consent under the DPDP Act, use data only for this loan, and delete it on request. Saakh never makes a credit decision.

## Project layout

```
web/      React + Vite borrower app and lender report
  src/lib/numbers.js     spoken-number reader (+ tests)
  src/lib/questions.js   interview script, prompts, read-back
  src/lib/speech.js      picks the engine: Wispr / Sarvam / Chrome (listen, speak)
  src/lib/recorder.js    records an answer, detects the pause, makes 16 kHz WAV
  src/screens/           Interview, Report, ReviewPanel, Lender
server/   Node + Express API
  src/statement.js       CSV parsing, categorising, monthly summary
  src/checks.js          cross-checks, cash flow, RBI indicators
  src/application.js     builds the lender report record
  src/ai.js              optional Gemini calls
  src/speech.js          optional Wispr and Sarvam speech calls
  src/audio.js           stores recordings for the officer to replay
  src/review.js          the loan officer's decision
  data/sample-statement.csv   3 months of fictional bank + UPI activity
  scripts/generate-sample.js  regenerates it (deterministic)
```

All names in the sample data are fictional.
