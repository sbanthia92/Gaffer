# The Gaffer

An AI analyst for Fantasy Premier League. Ask about your squad and get a clear verdict backed by live data.

**The website has shut down.** Its live FPL data and planners live on in [fpl-context-mcp](https://github.com/sbanthia92/fpl-context-mcp), a free add-on for ChatGPT, Claude and other AI apps.

## What it does

Ask about captaincy, transfers, chips or mini-league rivals. Every answer gives a verdict, the data behind it and the reasoning.

Three sources feed each answer:

1. **Live FPL data:** Claude calls tools for your squad, fixtures, player stats and standings. The transfer and chip planners do their maths in code.
2. **Season stats:** stored in PostgreSQL and read through version 0.7 of [fpl-context-mcp](https://github.com/sbanthia92/fpl-context-mcp) (newer versions no longer use a database). This season is match by match. Past seasons are totals only.
3. **Player news:** FPL's own injury flags, plus a web search for the players an answer gives a verdict on. Search results are not stored.

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11+, FastAPI, streaming answers |
| AI | Claude, with a multi-turn tool loop and prompt caching |
| Data | PostgreSQL, public FPL API, fpl-context-mcp |
| Frontend | React, TypeScript, Vite |
| Infra | One EC2 instance, nginx, Terraform, GitHub Actions |

How it fits together, and why: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it locally

```bash
pip install -r requirements.txt -r requirements-dev.txt
pip install -e .
cp .env.example .env        # add your ANTHROPIC_API_KEY

uvicorn server.main:app --reload      # API on :8000
cd ui && npm install && npm run dev   # UI on :5173, in a second terminal
```

`ANTHROPIC_API_KEY` is the only required setting. Season stats also need PostgreSQL. `scripts/setup_postgres.sh` shows the steps, but it is written for the Amazon Linux server, so adapt it for your machine.

## Test

```bash
ruff check . && ruff format --check .
pytest tests/ -v
```

To check answer quality with real questions, see [eval/README.md](eval/README.md).

## Deploy

The `CD` workflow deploys to EC2, by hand only. Merging a change in `shutdown/` publishes the shutdown page to GitHub Pages. Server setup scripts are in `scripts/`, and infrastructure is in `terraform/`.

See [CHANGELOG.md](CHANGELOG.md) for what changed.
