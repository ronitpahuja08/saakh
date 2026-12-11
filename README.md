# Saakh · साख

## Start here

**Problem:** a small-business loan interview should preserve the owner's answers and make financial cross-checks inspectable without requiring the owner to fill a long form.

Saakh is a voice-led prototype with spoken confirmation, statement cross-checks and a lender review screen. It supports the loan officer's review; it does not autonomously approve loans or assign a credit score.

**Fastest walkthrough:** follow [the Docker quickstart](#run-it-one-command-no-keys-needed), then [the three-minute interview](#try-it-in-3-minutes). Inspect the preloaded lender example at `http://localhost:8000/lender` before recording your own interview.

**What to inspect:** confirmed answers, replayable recordings, visible formulas, corrections and the officer's review. Treat the preloaded application as demonstration data. Browser speech behaviour and beta language support have separate dependencies, documented below; a completed demo is not evidence of lending effectiveness or regulatory approval.

**Apply for a small-business loan by talking, in your own language.**

Saakh is a voice-first loan interview for India's small shop owners. The owner answers ten spoken questions, Saakh confirms every number aloud, checks the answers against the shop's payments and bank statement, asks out loud about any gap, reads everything back, speaks the true cost of the loan, and takes a spoken "yes". The lender gets a one-page file where **every number can be played back in the owner's own voice**. The loan officer always makes the decision.

> **Theme:** Livelihoods and small business · **Team:** FlabbergastedAI · Scaler × Wispr Flow *India Runs on Voice*, Round 2
> Built hands-free with **Wispr Flow**.

---

## Run it (one command, no keys needed)

```bash
git clone https://github.com/ronitpahuja08/saakh.git
cd saakh
docker compose up --build
```

Open **http://localhost:8000** in **desktop Google Chrome** and allow the microphone.

- No `.env` file and no API keys are needed. The whole flow works with Chrome's built-in speech (English and Hindi).
- The first start builds the image (a minute or two). After that, `docker compose up` starts in seconds.
- A finished demo application (Sunita Devi) is preloaded, so the lender page is never empty: **http://localhost:8000/lender**
- Stop it with `Ctrl+C`, or `docker compose down`.

---

## The problem

Millions of small shops in India (kirana stores, tea stalls, tailors, repair shops) can't get formal loans. They have no tax returns or accounts, and many customers pay cash, so there is little record of what they earn. India has about **7.9 crore unincorporated non-farm enterprises** (NSO's ASUSE survey).

To lend to them, a microfinance lender or NBFC sends an officer who spends close to an hour asking questions and typing the answers into a long form. RBI's microfinance rules also require the lender to assess **household income** and keep total loan repayments within **50%** of it. This manual process makes small loans slow and costly, so lenders avoid them and owners turn to moneylenders at much higher rates.

**Why voice:** a loan interview is already a spoken conversation. Saakh doesn't make people speak into a form. It replaces the form and keeps the conversation, in the language the owner thinks in, with nothing to read or type.

## Who it's for

- **Shop owners** (the people who speak to Saakh): cash-heavy micro-businesses with little UPI or credit history, the ones payment-app loans miss.
- **Lenders** (who pay): microfinance institutions and NBFCs, and their loan officers.

---

## What happens in the app

1. **Choose a language and agree to start.** English and Hindi work out of the box. Bengali, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam and Punjabi are beta and need a Sarvam key.
2. **Ten spoken questions,** one at a time. Every answer is read back and confirmed ("Is that right?"). Saying "no" asks again; "later" skips a question.
   - **Optional "tell me about your shop" opening** (`SAAKH_STORY=1`): the owner describes the business once, Saakh fills every figure it hears and asks only the missing questions. Off by default.
   - **Fix an earlier answer at any time,** mid-sentence: while answering the slow-day question, say *"Five thousand. Actually, on a good day I earn twelve thousand, not ten."* Saakh updates the good-day figure, says so, and keeps the slow-day answer. Works in Hindi too (*"असल में अच्छे दिन में बारह हज़ार…"*).
   - **Suspiciously small amounts are checked:** if it hears "ten" for a day's sales (a cut-off "ten… thousand"), it asks *"Ten or ten thousand?"* instead of moving on.
   - **Listening is forgiving:** quiet voices are picked up, it waits for natural pauses, and if Sarvam has a hiccup it retries the same recording before falling back to Chrome for that one answer.
3. **Payments heard today:** Saakh listens to the shop's payment soundbox announcements (the Paytm or PhonePe speaker) and adds them up, as a live sample.
4. **Bank statement checks,** plain arithmetic with every formula shown:
   - `upi_sales`: stated daily sales × non-cash share vs UPI money per day in the statement
   - `supplier`: stated stock purchases vs payments to suppliers. This works even when customers pay cash, because wholesalers are usually paid by UPI or bank transfer.
   - `cash_deposits`: cash deposited into the bank, as supporting evidence
   - `margin`: implied margin vs an illustrative range for that kind of business
   - `adds_up`: household spending and EMIs vs what the business earns

   Gaps over 30% are asked about out loud, at most two, always as a question ("Do most customers pay in cash?"), never as an accusation. If the answer gives a new cash share ("about seventy out of a hundred in cash"), Saakh recalculates and says whether it now matches.
5. **Read-back** of the whole profile. Anything can be corrected by voice ("the rent is wrong").
6. **The true cost of the loan,** spoken: monthly instalment, total repaid, cost per day.
7. **A spoken "yes" sends it.** The lender file opens with an **Officer's brief** at the top: the key numbers (loan, instalment, what the business earns, what's left each month), what needs attention, what to ask on the visit, and what is consistent. Below it: every answer with a play button in the owner's voice, the checks with formulas, the cash flow, RBI microfinance indicators (household income limit, repayments within half of income) and the officer's decision panel. A QR code opens the file on a phone (set `PUBLIC_URL`, see below).
8. **Lender page** (`/lender`): the list of applications. The loan officer records approve, approve a lower amount, field visit, more information or decline, with their name. **Saakh itself never decides and gives no score.**

---

## Try it in 3 minutes

Open http://localhost:8000 in Chrome, choose **English**, press **Start**, allow the microphone, and answer out loud:

| Saakh asks | You say |
|---|---|
| What is your name? | "Sunita" |
| What does your shop sell, and how many years has it been running? | "A kirana shop, six years" |
| On a good day, how many rupees of sales do you make? | "Four thousand" |
| And on a slow day? | "Two thousand" |
| Out of every hundred rupees of sales, how many rupees come in cash? | "Fifty" |
| What is the monthly rent for your shop? | "Three thousand five hundred" |
| How many rupees of stock do you buy in a month? | "Seventy-two thousand" |
| How much does your household spend in a month? | "Nine thousand" |
| Do you pay any other loan instalment? | "Fifteen hundred" |
| How many rupees do you need, and for what? | "Fifty thousand, for a new fridge" |

Say **"yes"** after each read-back.

- **Soundbox step:** open the small **debug** toggle at the bottom right and press **play sample soundbox**. Seven sample payment announcements play through the laptop speaker and Saakh adds them up. Then say "stop" or press **Done**.
- **Statement step:** Saakh compares your answers with the sample bank statement. It will ask why UPI payments are lower than expected. Answer **"Most customers pay cash, about seventy out of a hundred"** and it recalculates and confirms the numbers now match.
- Confirm the read-back, listen to the loan cost, say **"yes"** to send, then open the lender file and press play on any number.

No microphone? Every question has on-screen **Yes / No** buttons and a **Type instead** option, so the flow can be finished by typing.

---

## API keys (all optional)

The app starts and runs the full flow with **no keys**. Keys only add extras. They are listed with placeholder values in [`.env.example`](.env.example).

| Variable | What it adds | Without it | Cost / availability risk |
|---|---|---|---|
| `SARVAM_API_KEY` | [Sarvam AI](https://www.sarvam.ai) (India-hosted) does the listening and the speaking, with a natural Hindi voice; unlocks the 8 beta languages. The key stays on the server. | Chrome's built-in speech recognition and voice (English, Hindi) | Paid per use. If Sarvam is down or expensive, Saakh falls back to browser speech |
| `SARVAM_STT_MODEL` / `SARVAM_TTS_MODEL` / `SARVAM_TTS_SPEAKER` | Choose Sarvam models and voice | Defaults: `saaras:v3`, `bulbul:v3`, `ritu` | — |
| `LLM_API_KEY` / `LLM_MODEL` | One-line English summary of the owner's explanations in the lender file (Anthropic Claude) | Raw transcript shown; the page says "scripted mode" (key not set) | Paid per use, optional |
| `CROSSCHECK_SOURCE` | `both` (soundbox, then statement), `soundbox` or `statement` | `both` | — |
| `LOAN_ANNUAL_RATE` | Illustrative interest rate for the spoken loan cost | `0.24` (24% a year) | — |
| `PUBLIC_URL` | Address a phone can open, used in the lender file's QR code: your live link, or your computer's Wi-Fi address like `http://192.168.1.20:8000` (same Wi-Fi) | The address the page was opened on. `localhost` only works on the computer itself, and the page says so under the QR | — |
| `PORT`, `DATA_DIR` | Server port and storage folder | `8000`, `/data` | — |

To use keys:

```bash
cp .env.example .env      # then replace the placeholder values with real keys
docker compose up --build
```

Docker Compose reads `.env` automatically. Placeholder values like `your-sarvam-api-key-here` count as "not set", so an unedited copy behaves like no `.env`. `.env` is in `.gitignore`; never commit real keys.

---

## What is real and what is simulated

| Real | Simulated |
|---|---|
| The voice interview, number understanding (English and Hindi words, digits, mixed), spoken confirmations and corrections | The lender: nothing is sent to a real lender |
| All checks, formulas, cash flow and RBI indicators | The loan amount, term and rate are illustrative, not an offer |
| Recording every answer and playing it back in the lender file | Soundbox clips in `demo/soundbox/` are computer-generated announcements, labelled as a sample |
| The officer's decision panel and the applications list | The bank statement is sample data (`demo/sample-statement.csv`) unless you upload a CSV |
| | Margin ranges and RBI figures are illustrative, to be set with a real lender |

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "Open in Chrome" message | Use desktop Google Chrome. Other browsers don't support recording and recognising speech together. Android Chrome isn't reliable for this; demo on a laptop. |
| Microphone doesn't work | Allow the mic from the icon in Chrome's address bar. The mic only works on `localhost` or `https://`. |
| Port 8000 is already in use | Change the left number in `docker-compose.yml` (for example `"8080:8000"`) and open that port. |
| First build fails with a network timeout | Run `docker compose up --build` again (downloads are retried). |
| Speech isn't recognised | Browser speech needs an internet connection. Check you are online, or add a Sarvam key. |

---

## How it's built

- **Backend:** Python 3.12, FastAPI, Uvicorn. The server owns the interview state machine, so the browser can't skip steps.
- **Frontend:** plain HTML, CSS and JavaScript served by FastAPI (no build step).
- **Speech:** Sarvam speech-to-text and text-to-speech through a server-side proxy, or Chrome's Web Speech API and speech synthesis.
- **Number understanding:** custom English and Hindi parsers (`app/numbers_en.py`, `app/numbers_hi.py`): "ढाई हज़ार", "fifteen hundred", "2.5k", "दो से तीन हज़ार" and more.
- **Storage:** sessions and audio on a Docker volume (`saakh-data`). No database needed.

```
Dockerfile, docker-compose.yml, requirements.txt, .env.example
app/
  main.py          routes: interview, voice proxy, statement upload, lender list, review
  flow.py          the ten questions, state machine, English and Hindi messages
  numbers_en.py    English number parser, number-to-words, yes/no
  numbers_hi.py    Hindi number parser, number-to-words, yes/no
  crosscheck.py    soundbox tally and gap rule
  statement.py     bank / UPI statement CSV parser and summary
  checks.py        statement and story checks, cash flow, RBI indicators
  loan.py          EMI maths for the spoken loan cost
  review.py        the loan officer's decision
  report.py        builds the lender file and the lender list
  sarvam.py        Sarvam speech-to-text, text-to-speech, translation
  llm.py           optional English summary; does nothing without a key
  seed.py          the Sunita Devi demo application
  templates/       report.html, lender.html
  static/          index.html, app.js, style.css, report.css
demo/
  sample-statement.csv  three-month sample bank statement (default)
  statement.csv         older 30-day sample (CROSSCHECK_SOURCE=statement)
  soundbox/             simulated announcement clips
tests/             pytest suites (350+ tests)
docs/              PRD.md (product spec), CONTRACT.md (API contract)
```

## Tests

```bash
docker run --rm -v "$PWD":/w -w /w python:3.12-slim \
  sh -c "pip install -q -r requirements.txt && pytest -q"
```

## Privacy

- Answers and audio stay on the machine running the container, in the `saakh-data` Docker volume.
- The **मेरा डेटा मिटाएँ** (delete my data) button deletes the session and its recordings.
- Nothing is sent to a lender; the lender is simulated.
- With a Sarvam key, speech goes to Sarvam (India-hosted). With browser speech, Chrome sends audio to Google. A real deployment would use India-hosted speech to meet RBI's digital lending rules and India's data protection law (DPDP Act).

## Team

**FlabbergastedAI**: Ronit Pahuja, Shreshth Behal, Aadhar Gupta.
