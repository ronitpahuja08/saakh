# Saakh

Saakh is a prototype web page where a shop owner applies for a loan by talking in Hindi. Saakh asks eight questions, confirms every number aloud, checks the answers against the shop's UPI payments, asks one question about any gap, reads the profile back, speaks the true cost of the loan, takes a spoken yes, and produces a one-page file for a lender in which every number can be played back in the owner's voice. In one sentence: talk for ten minutes, and the lender hears your numbers in your own voice.

## Run it

```
git clone <this repo's URL>
cd Saakh
docker compose up
```

Then open http://localhost:8000 in desktop Chrome. It works with no keys and no `.env` file. The first start builds the image, which takes a minute or two.

## Voice

- With `SARVAM_API_KEY` set, Sarvam does the listening and the speaking. The key stays on the server and never reaches the browser.
- Without it, the browser does both: Chrome's speech recognition and speech synthesis (a `hi-IN` voice).
- Desktop Chrome is required. Other browsers show a message asking you to open Chrome. Android Chrome is not reliable for recording and recognising together; demo on a laptop.
- An internet connection is needed in both modes.
- Chrome's recogniser sends audio to Google. A real deployment would need India-hosted speech to meet the RBI digital lending rules.

## What is simulated

- The lender: nobody receives anything.
- The loan: the amount, term and interest rate (24% a year by default) are illustrative, not an offer.
- The payment data: the soundbox clips in `demo/soundbox/` are computer-voice announcements generated on a Mac, not recordings of a real soundbox. A few clips stand in for a day of payments, and the screen labels them as a sample. The statement option reads `demo/statement.csv`, which is sample data.
- Saakh makes no lending decision and gives no score.

## The flow

1. Consent to start.
2. Eight questions, each answer spoken back and confirmed ("no" re-asks).
3. Cross-check against payments: Saakh listens to the soundbox announcements (or reads the sample statement) and totals them.
4. If the gap between what the owner said and what the payments show is over 15 points, one question about it.
5. Read-back of the whole profile; any number can be corrected by voice.
6. The true cost of the loan is spoken: monthly instalment, total repaid, cost per day.
7. A spoken yes, then the lender file with a play button for every number, a QR code, and a one-page print layout.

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
| `CROSSCHECK_SOURCE` | `soundbox` | `soundbox` or `statement` |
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
  main.py          routes
  flow.py          questions, state machine, prompts
  numbers_hi.py    Hindi number parser, number-to-words, yes/no
  crosscheck.py    soundbox tally, statement reader, gap rules
  loan.py          EMI maths
  report.py        builds the lender file
  llm.py           optional summary; no-op without a key
  templates/       report.html
  static/          index.html, app.js, style.css, report.css
demo/
  statement.csv    sample bank statement
  soundbox/        simulated announcement clips and README.txt
tests/             pytest suites
docs/              PRD.md, CONTRACT.md
```

## Team

FlabbergastedAI. Scaler x Wispr Flow Build for Bharat, Round 2.
