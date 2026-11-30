# Saakh

Saakh is a prototype web page where a shop owner applies for a loan by talking, in English or Hindi (other Indian languages in beta through Sarvam). Saakh asks ten questions, confirms every number aloud, checks the answers against the shop's payments and bank statement, asks about up to two gaps, reads the profile back, speaks the true cost of the loan, takes a spoken yes, and produces a file for a lender in which every number can be played back in the owner's voice. A lender page lists the applications, and the loan officer records their own decision. In one sentence: talk for ten minutes, and the lender hears your numbers in your own voice.

## Run it

```
git clone <this repo's URL>
cd Saakh
docker compose up
```

Then open http://localhost:8000 in desktop Chrome. It works with no keys and no `.env` file. The first start builds the image, which takes a minute or two.

## Voice

- With `SARVAM_API_KEY` set, Sarvam does the listening and the speaking. The key stays on the server and never reaches the browser.
- Without it, the browser does both: Chrome's speech recognition and speech synthesis, in English (`en-IN`) or Hindi (`hi-IN`).
- Bengali, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam and Punjabi are beta and need `SARVAM_API_KEY`: Saakh's English sentences are machine-translated by Sarvam (English is kept if that fails), and the owner's speech is transcribed and translated to English for the number parser.
- Desktop Chrome is required. Other browsers show a message asking you to open Chrome. Android Chrome is not reliable for recording and recognising together; demo on a laptop.
- An internet connection is needed in both modes.
- Chrome's recogniser sends audio to Google. A real deployment would need India-hosted speech to meet the RBI digital lending rules.

## What is simulated

- The lender: nobody receives anything.
- The loan: the amount, term and interest rate (24% a year by default) are illustrative, not an offer.
- The payment data: the soundbox clips in `demo/soundbox/` are computer-voice announcements generated on a Mac, not recordings of a real soundbox. A few clips stand in for a day of payments, and the screen labels them as a sample. The bank statement is `demo/sample-statement.csv` (three months of sample data) unless a CSV is uploaded for the session; `demo/statement.csv` is an older 30-day sample used by `CROSSCHECK_SOURCE=statement`.
- The demo application "Sunita Devi" (id `5a11e7a0`) is created at startup so the lender page is never empty. It is marked "Demo application" and has no audio.
- The business margin ranges and the RBI microfinance figures are illustrative, to be set with a real lender.
- Saakh makes no lending decision and gives no score.

## The flow

1. Choose a language, then consent to start.
2. Ten questions: name, shop and years, sales on a good and a slow day, cash share, rent, stock bought, household spending, other EMIs, the loan needed. Each answer is spoken back and confirmed ("no" re-asks; three failed tries mark it "not captured"; "later" skips it).
3. Payments heard today: Saakh listens to soundbox announcements and totals them as a live sample.
4. Statement checks (plain arithmetic, every figure with its formula):
   - `upi_sales`: stated daily sales (average of good and slow day) × non-cash share vs UPI money per day in the statement;
   - `supplier`: stated stock purchases vs payments to suppliers;
   - `cash_deposits`: cash deposited, as evidence only;
   - `margin`: implied margin vs an illustrative range for the type of business;
   - `adds_up`: household spending and EMIs vs what the business earns;
   - plus a cash-flow table and RBI microfinance indicators (household income limit, repayments within half of income) using the same EMI as the spoken cost.
   Gaps over 30% are asked about, at most two aloud, always as a question about how the money moves. If the owner's answer to the UPI question gives a new cash share ("about seventy percent cash"), Saakh recalculates and says whether it now matches.
5. Read-back of the whole profile; anything can be corrected by voice ("the rent is wrong").
6. The true cost of the loan is spoken: monthly instalment, total repaid, cost per day.
7. A spoken yes, then the lender file: the interview with a play button for every number, then the checks, cash flow, RBI indicators and the officer's decision panel.
8. The lender page (`/lender`) lists sent applications; the officer records approve, approve a lower amount, field visit, more information or decline, with their name. Saakh itself never decides.

Ported from the team's first prototype (Node/React): the statement parser, the checks and their formulas, the margin benchmarks, the cash-flow and RBI indicators, the cash-share recalculation, the officer review and the Sunita Devi demo application. Not ported: the Wispr API hook (no API access) and the Gemini fallback (this build uses `LLM_API_KEY` for the optional summary).

## Environment variables

All are optional. See `.env.example`.

| Variable | Default | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | unset | Turns on Sarvam speech-to-text and text-to-speech; browser speech otherwise |
| `SARVAM_STT_MODEL` | app default | Sarvam speech-to-text model |
| `SARVAM_TTS_MODEL` | app default | Sarvam text-to-speech model |
| `SARVAM_TTS_SPEAKER` | app default | Sarvam voice for Saakh |
| `LLM_API_KEY` | unset | Chat model for an English summary of explanations; without it the raw transcript is used and the page says "scripted mode" |
| `LLM_MODEL` | unset | Model name for that summary |
| `CROSSCHECK_SOURCE` | `both` | `both` (soundbox sample, then statement checks), `soundbox` alone, or `statement` alone |
| `LOAN_ANNUAL_RATE` | `0.24` | Illustrative annual rate |
| `PORT` | `8000` | Server port inside the container (compose pins it to 8000) |
| `DATA_DIR` | `/data` | Where sessions and audio are stored |

## Tests

```
docker run --rm -v "$PWD":/w -w /w python:3.12-slim sh -c "pip install -q -r requirements.txt && pytest -q"
```

## Privacy

Answers and audio stay on the machine running the container, under `/data` (a Docker volume named `saakh-data`). The "मेरा डेटा मिटाएँ" button deletes the session and its audio. Nothing is sent to a lender; the lender is simulated. Text for speech goes to Sarvam only if you set `SARVAM_API_KEY`, and Chrome's recogniser sends audio to Google when you use browser speech.

## Repository layout

```
Dockerfile, docker-compose.yml, requirements.txt, .env.example
app/
  main.py          routes (interview, voice proxy, statement upload, lender list, review)
  flow.py          questions, state machine, message catalog (English, Hindi)
  numbers_en.py    English number parser, number-to-words, yes/no
  numbers_hi.py    Hindi number parser, number-to-words, yes/no
  crosscheck.py    soundbox tally, old statement reader, soundbox gap rule
  statement.py     bank/UPI statement CSV parser and summary
  checks.py        statement and story checks, cash flow, RBI indicators
  review.py        the loan officer's decision
  seed.py          the Sunita Devi demo application
  loan.py          EMI maths
  sarvam.py        Sarvam speech-to-text, text-to-speech, translation
  report.py        builds the lender file and the lender list
  llm.py           optional summary; no-op without a key
  templates/       report.html, lender.html
  static/          index.html, app.js, style.css, report.css
demo/
  sample-statement.csv  three-month sample bank statement (used by default)
  statement.csv    older 30-day sample statement
  soundbox/        simulated announcement clips and README.txt
tests/             pytest suites
docs/              PRD.md, CONTRACT.md
```

## Team

FlabbergastedAI. Scaler x Wispr Flow Build for Bharat, Round 2.
