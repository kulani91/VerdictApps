# Verdict — AI reliability API

Checks LLM responses for hallucinations against source docs, conversation
history, and policy rules, and auto-corrects them before delivery.

## What's real vs. what needs your own testing

| Part | Status |
|---|---|
| FastAPI app, routing, auth, DB models | Written and structurally complete |
| Grounding check (TF-IDF/cosine, `checks/grounding.py`) | Runs with **zero API keys**. Pure local logic — you can test this today. |
| Policy fallback check (`checks/policy.py`) | Local logic, no API keys needed. Deliberately naive — see its docstring. |
| LLM-judge check + auto-correction (`checks/llm_judge.py`) | Correct code against OpenAI's and Anthropic's real API shapes, but **not executed in this build environment** (no network access here). Needs a real `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` and a test run on your end. |
| Stripe billing (`billing.py`, `routers/billing_router.py`) | Follows Stripe's real API shape but **untested against a live Stripe account**. Needs real Stripe test-mode keys before you trust it. |
| Dashboard (`frontend/dashboard.html`) | Static HTML/JS, fully wired to the real backend endpoints — no mock data. |
| Usage limits / plan enforcement | Real — counted from the database, enforced before every check. |

I could not `pip install` or make live network calls in the sandbox this was
built in, so **run the whole thing yourself before relying on it.**

## Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate    # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# edit .env — at minimum, add an OPENAI_API_KEY or ANTHROPIC_API_KEY
# to get real semantic checking + auto-correction. Without one, only
# the free grounding + policy-fallback checks run.
uvicorn app.main:app --reload
```

Open `http://localhost:8000/dashboard.html` — sign up, copy your API key,
and try the quickstart `curl` command shown there.

## API

`POST /v1/check` — `X-API-Key` header required.

```json
{
  "response_text": "Annual plans can be refunded within 365 days.",
  "source_docs": "Refund policy: annual plans may be refunded within 30 days of purchase.",
  "policy_rules": ["never quote a price not in source_docs"],
  "conversation_history": [],
  "auto_correct": true
}
```

Returns a verdict (`pass` / `corrected` / `flagged`), the text to actually
show your user, a confidence score, and the specific claims that were
flagged and why.

## Known gaps / next steps

- **No email verification or password reset** — signup/login is bare-bones on purpose. Add before real users sign up.
- **No rate limiting beyond the monthly plan cap** — add per-second rate limiting (e.g. `slowapi`) before exposing this publicly.
- **`conversation_history` consistency checking only runs when the LLM judge is configured** — there's no local fallback for it, unlike grounding and policy.
- **CORS is wide open (`allow_origins=["*"]`)** in `main.py` — tighten it to your real frontend origin before production.
- **Grounding check is lexical, not semantic** — it will miss paraphrased hallucinations. The LLM judge is what catches those; treat grounding as the free first pass, not the whole system.
- **SQLite by default** — fine for development; switch `DATABASE_URL` to Postgres for production concurrency.
