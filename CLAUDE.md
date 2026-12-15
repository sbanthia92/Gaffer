# The Gaffer

Full system design, decisions and trade-offs: `docs/ARCHITECTURE.md` (update it when the architecture changes).

AI-powered Fantasy Premier League analyst web app. Provides natural language analysis over FPL and World Cup 2026 data via a React chat UI backed by FastAPI and Claude tool-use.

## Stack
- **Language**: Python 3.11+
- **API**: FastAPI (rate-limited via `slowapi` — 10 req/min, 50 req/hour per IP on `/fpl/ask`; plus a Postgres-backed free-tier cap of 5 questions per UTC day — see "Daily question limit")
- **AI**: Anthropic Claude via the `anthropic` SDK (tool-use loop + streaming)
- **Database**: PostgreSQL — current season GW-by-GW stats + past seasons aggregate totals (from FPL `history_past`). Per-fixture data only exists for the current season; historical data is season-level only. The backfill stores points, minutes, goals, assists, clean sheets, goals conceded, cards and bonus for past seasons but **not xG** (FPL returns it; `backfill_player_history` omits it) and leaves `team_fpl_id` 0, so past-season xG and team questions can't be answered. The landing page's example figures are hand-copied from the live FPL API (see the comment above `FEATURES` in `Landing.tsx`) — re-check them when players move, and never put a number on the landing page that no code computes.
- **MCP**: `fpl-context-mcp` subprocess (stdio transport, PyPI package) — provides the `query_historical_stats` tool to Claude
- **Infra**: AWS EC2, Terraform, GitHub Actions CI/CD

## Project structure
```
server/
  main.py              # FastAPI app — /fpl/ask is the main SSE endpoint; MCP session lifecycle
  claude_client.py     # Sport-agnostic Anthropic SDK wrapper; tool-use loop + streaming
  config.py            # All config via pydantic-settings `settings` object
  fpl_cache.py         # In-memory FPL bootstrap cache (player cards)
  logger.py            # Structured logging
  tools/
    fpl.py             # All 19 FPL tool implementations
    db.py              # Internal DB utility (asyncpg pool + execute); NOT a Claude tool
ui/                    # React + Vite + TypeScript frontend
tests/                 # pytest; asyncio_mode = auto
pipeline/              # ETL pipeline for PostgreSQL historical data
scripts/               # EC2 setup, deploy helpers
eval/                  # answer-quality eval, run by hand — see eval/README.md
```

## External MCP package
`fpl-context-mcp` (formerly `sports-context-mcp`) is a standalone MCP server published on PyPI (repo: `https://github.com/sbanthia92/fpl-context-mcp`, listed on Glama). It exposes **one tool**, `query_historical_stats` (read-only SQL, 100-row cap, 10s timeout), and ships its own ingestion CLIs (`fpl-context-ingest-match`, `fpl-context-backfill-history`) that the Gaffer does **not** use — Gaffer's own `pipeline/etl_v2.py` owns the DB writes. Pinned in `requirements.txt` as `fpl-context-mcp>=0.7.1,<0.8`.

Since 0.7.0 there is **no press/news tool and no Pinecone** — dropped because Guardian/BBC terms don't permit that use. Injury/availability comes from FPL's own `players.status`, `chance_of_playing_next_round`, `news`, `news_added` columns.

**Schema contract**: the MCP's tool description embeds a schema description Claude writes SQL against. Gaffer's `db/schema.sql` must stay a superset of the MCP's `db/schema.sql` — when bumping the MCP version, diff the two and add a migration for any new column (as `004_players_news_added.sql` did).

**Module-name collision**: the package installs top-level `server.py` and `config.py` modules into site-packages. Never `import server`/`config` expecting the MCP — the Gaffer's `server/` package shadows it. Don't install `sports-context-mcp` alongside it (same top-level module names).

## MCP client wiring
At startup, `server/main.py` launches the `fpl-context-mcp` console script (next to `sys.executable`, falling back to `PATH`) as a stdio subprocess and stores the `ClientSession` in `app.state.mcp_session`. Tool definitions are fetched at startup and merged with FPL tool definitions before being passed to Claude. When Claude calls `query_historical_stats`, `_v2_handler` routes through the MCP session. **Env gotcha**: the MCP stdio client only forwards a safe subset of env vars (`HOME`, `PATH`, …) to the subprocess — `DATABASE_URL` must be passed explicitly via `StdioServerParameters(env=...)`, otherwise the tool silently has no DSN in production (this was broken until v0.85.0). The DB connection pool (`db_tool`) is kept alive separately for FPL tools that use hard-coded SQL internally (`get_player_stats`, `get_player_vs_opponent`, `get_player_xpts`).

## Web search (player news)
Claude gets Anthropic's server-side `web_search_20260209` tool (`claude_client.WEB_SEARCH_TOOL`, appended in `main.py`, `max_uses: 5`, billed per search). The system prompt's PLAYER NEWS rule limits it to players Claude gives a verdict on (squad players being assessed + recommended transfer targets). Nothing is stored — this replaced the press RAG for licensing reasons. **Loop gotchas** in `claude_client.ask()`: `pause_turn` must be handled by appending the assistant content and re-calling (no user message); and when the last `messages.create` turn contains `server_tool_use` blocks, its text is emitted directly — the final `messages.stream` call uses `tool_choice: none` and would regenerate the answer without those search results. The `_20260209` variant needs Sonnet/Opus 4.6+; drop to `web_search_20250305` if `_MODEL` ever moves to an older model.

## Dev commands
```bash
# Lint + format (must pass before every commit)
ruff check . && ruff format .

# Tests
pytest tests/ -v

# UI lint (not run in CI — keep it clean by hand)
cd ui && npx eslint .

# Run server locally
uvicorn server.main:app --reload --port 8000

# Answer-quality eval (real model calls, ~$5–12 — run by hand, not in CI; needs a throwaway Postgres)
python -m eval.run --database-url postgresql://postgres@localhost:5433/postgres
```

## Git workflow
- **Always branch from main**: `git checkout -b fix/description origin/main`
- **One branch = one PR** — never push to a merged branch
- **Never reuse a merged branch** — create a fresh one from `origin/main`
- **Before pushing**: `git pull --rebase origin main`; use `--force-with-lease` after a rebase
- **PR per fix** — if "and" appears in your commit message, split into two PRs
- **Delete branch after merge**: `git push origin --delete <branch>` once the PR is merged

## Every PR checklist
Every PR — no matter how small — must include all four of these:
1. **Bump the minor version** (`0.x.0 → 0.x+1.0`) in `CHANGELOG.md`
2. **Add a `CHANGELOG.md` entry** under the new version with what changed and why
3. **Update `CLAUDE.md`** if the change affects conventions, architecture, domain knowledge, or known gotchas
4. **Update the UI changelog** — add a new entry at the top of `RELEASES` in `ui/src/releases.ts` (its own module, not `ChangelogModal.tsx` — a component file that also exports a constant fails `react-refresh/only-export-components`). `ChangelogModal.tsx` renders it and `Landing.tsx` reads `RELEASES[0].version` for the "What's new in vX.Y.Z →" button, so no separate version update is needed.

## Commit conventions (conventional commits)
- `feat:` — new user-facing behaviour
- `fix:` — bug fix
- `chore:` — formatting, CI, deps, tooling — no behaviour change
- `refactor:` — code restructure, no behaviour change
- `docs:` — documentation only

Be accurate — don't use `feat:` for a bug fix just because it involves new code.

## UI theme
Warm-black, single gold accent, Inter only. Colours/radii are CSS custom properties in `ui/src/index.css` (`--bg`, `--surface`, `--line`, `--text`, `--text-muted`, `--accent`, ...) — use them, never hard-code hex in component CSS. The legacy names (`--paper`, `--ink`, `--gold`, ...) are aliases kept so older CSS resolves; **`--ink` is now the light text colour**, so never use it as a dark fill. Style: 1px hairline borders, soft shadows, no hard offset shadows, no halftone, no all-caps display type, line icons from `ui/src/icons.tsx` instead of emoji.

## Code rules
- Tests: `tests/test_main.py` shares one module-level `TestClient`, so its cookie jar persists across tests — `client.cookies.clear()` before setting a cookie by hand. Dependencies are unpinned (`fastapi>=`), so CI can resolve newer Starlette than a local venv; a test that passes locally and fails in CI → rebuild a fresh venv to reproduce.
- Line length: 100 chars (`ruff` enforces this)
- Config via `settings` only — never `os.environ` directly, never hardcode keys
- Mock all external calls in tests — never hit real APIs
- No speculative files or abstractions — only build what the current task needs

## API versioning
- **V2 is the only version** — V1 was removed; all requests use V2 (PostgreSQL via fpl-context-mcp + live tools)
- Routes scoped by sport: `/fpl/ask`, not generic `/ask`

## FPL domain knowledge
- **Current season**: derived from live FPL bootstrap data; no hardcoded season constant in `server/tools/fpl.py`
- **Chip reset**: TC, Bench Boost, and Free Hit reset after GW19. Chips used in GW1–19 are available again in GW20–38. Only post-reset uses count as spent.
- **Wildcards**: two per season — GW1–19 and GW20–38 — separate API entries, no reset needed
- **FPL chip API names**: `3xc` (Triple Captain), `bboost` (Bench Boost), `freehit` (Free Hit), `wildcard`
- **Pre-fetch**: squad + chips + gameweek_schedule + standings fetched concurrently before calling Claude, injected as a synthetic tool exchange to skip round-1 tool calls. A pre-fetch that raises is dropped; the rest still go through.
- **Transfer rules**: position must be like-for-like (MID→MID only); always pass `position=` to `search_players_by_criteria` when finding replacements
- **Chip planner**: `plan_chips` ranks the remaining GWs in the current chip window (to GW19 before the reset, GW38 after) for each available TC/BB/FH from the *current* squad's fixtures (`_gw_chip_metrics`: ppg x fixtures x FDR ease x availability). It is a heuristic ranking, not a prediction — it misses `event=null` rearranged fixtures and ignores future squad changes, so Claude must cross-check its top GWs with `get_team_all_fixtures`. Wildcard timing is deliberately out of scope. Not pre-fetched.
- **Transfer planner**: `plan_transfers(gameweeks=5, free_transfers=None)` plans the next 2–8 GWs. Per-GW projection = (ppg + form) / 2 x fixture ease x availability (`_projected_points`; injured/suspended count as out all horizon). It scores every affordable like-for-like swap, keeps the best `_MOVE_POOL` (5) non-overlapping ones, then `_best_schedule` tries every subset per GW keyed on (moves done, FTs banked) — exhaustive, so keep the pool small (2^5 subsets). A hit is planned only if it beats 4 + `_HIT_MARGIN` (2); reported costs stay at 4. It never sells a fit player on form 8+ (mirrors the prompt's FORM RESPECT rule). Free transfers come from `_estimate_free_transfers` (replays `/entry/{id}/history/`: entry GW unlimited, +1/week, cap 5, WC/FH weeks keep the count) — an upper bound, because transfers already made for the next deadline aren't public. Gains are front-loaded, so it tends to use FTs early rather than bank them; it puts no value on flexibility. Uses the `id` field on `get_my_fpl_team` squad entries. Not pre-fetched.
- **Price changes**: `get_price_changes` ranks transfer momentum (net transfers since the deadline, and as a % of owners) from the live bootstrap, refetched when older than 5 min (`_get_bootstrap(max_age=)`). It is NOT a prediction — FPL's algorithm is undisclosed — and the prompt/tool description tell Claude never to state a move as fact. There is no transfer history: the hourly snapshot overwrites `players`, so trend-over-time or "progress to threshold" would need a new snapshot table first.
- **Mini-league rivals**: `analyse_mini_league(league_id)` picks the managers ranked nearest the user in `/leagues-classic/{id}/standings/` (page 1 only, i.e. top 50), fetches current-GW picks for them and the user in one `asyncio.gather` (so at most 9 FPL requests, hence `_MAX_RIVALS = 8`), and diffs the starting XIs (`_compare_squads`). Compared squads are *current GW*, not next GW — it ignores transfers still to be made. Failed rival fetches go to `unavailable`, never an error. Not pre-fetched.
- **Fixture source of truth**: `get_team_all_fixtures` wins over `get_gameweek_schedule` when they conflict
- **Player search**: `search_players_by_criteria` returns `team` so Claude can disambiguate players sharing a surname
- **Stale club knowledge**: the model's training data ends a season or more behind the live one, so it will describe clubs from memory (e.g. calling a side "newly promoted" a year late). The system prompt states today's date and a STALE CLUB KNOWLEDGE rule — club form/defence/league-position claims must come from tool results. Keep that rule when editing the prompt, and never hardcode club facts (promoted teams, managers) into it. Two things back the rule up: standings are pre-fetched so the model has current club facts in context, and `get_standings` returns `new_to_league_this_season` (this season's teams minus last season's `teams` rows; omitted when unknown) — the only basis on which Claude may call a club promoted. The eval's `stale-*` must_pass questions test this (`python -m eval.run --only stale-promoted-leeds,stale-promoted-sunderland,stale-season`); run them after changing the prompt, the pre-fetch or `_MODEL`, and add trap clubs when the model's training cutoff moves.
- **Squad composition**: A full FPL squad is exactly 15 players — 2 GKP, 5 DEF, 5 MID, 3 FWD. The starting XI must field at least 1 GKP, 3 DEF, 2 MID, 1 FWD. This is enforced in the system prompt so Free-Hit/Wildcard squads are always structurally valid.

## Auth (Phase 2, in progress)
Schema laid down in `db/migrations/002_auth_tables.sql` (also appended to `db/schema.sql`): `users`, `device_tokens`, `conversations`, `chat_messages`. A `conversation` is owned by exactly one of `user_id` or `device_token` (`conversations_owner_check`), so either can be set once a device merges into an account. These 4 tables are deliberately **not** granted to `gaffer_readonly` or `gaffer_etl` — see the `gaffer_app` role gotcha below. DB access for both device tokens and users lives in `server/app_db.py` (renamed from `device_auth.py` once it grew beyond device tokens) via the `gaffer_app` role (`DATABASE_APP_URL`).

**Anonymous device-token cookie** (shipped): `/fpl/ask` sets a `gaffer_device` cookie (httponly, `secure` in production, `samesite=lax`, 400-day max-age — Chrome's cap) and upserts a `device_tokens` row. If `DATABASE_APP_URL` isn't set, `get_or_create_device_token` falls back to an unpersisted token so local dev works without Postgres configured — the cookie still round-trips, it just isn't tracked server-side. Frontend sends `credentials: "include"` on the `/fpl/ask` call (`ui/src/api.ts`). **`fpl_team_id`** lives in `localStorage` (`ui/src/storage.ts`) and, for signed-in accounts, on `users.fpl_team_id` too (`db/migrations/006_users_fpl_team_id.sql`) — see "Server-side team ID" below.

**Google sign-in** (shipped): `authlib`'s Starlette OAuth client (`server/google_auth.py`) + Starlette's `SessionMiddleware` (signed session cookie, `session_secret_key` setting — falls back to an ephemeral per-process key in dev, must be set via Secrets Manager in prod). `GET /auth/google/login` → `GET /auth/google/callback` upserts a `users` row (keyed on `google_sub`) and, if a `gaffer_device` cookie is present, sets `device_tokens.user_id` to link the anonymous device to the account. `GET /auth/me` / `POST /auth/logout` round it out. `ui/src/AuthStatus.tsx` is a small shared component (used in both the chat sidebar and the landing topbar) showing a "Sign in with Google" link when signed out, or the user's name as a dropdown trigger whose menu holds "Sign out" when signed in (the menu opens upwards in the sidebar footer — `.sidebar` is `overflow: hidden`). **Requires a real Google OAuth Client ID/Secret** (`google_client_id`/`google_client_secret` settings) that doesn't exist yet — the user needs to create one via Google Cloud Console. Redirect URIs to register: `http://localhost:5173/api/auth/google/callback` (dev) and `https://the-gaffer.io/api/auth/google/callback` (prod) — both go through the `/api/` prefix-stripping proxy (`nginx/gaffer.conf`, `ui/vite.config.ts`) even though the FastAPI route itself is `/auth/google/callback`. Also needs `public_base_url` set to `https://the-gaffer.io` in prod (defaults to `http://localhost:5173` for dev) — used to build the exact `redirect_uri` authlib sends to Google. Until the OAuth app + those settings exist, the login button is visible but non-functional in production.

**Chat-history persistence** (shipped): `/fpl/ask` accepts an optional `session_id` (the frontend's per-thread `ChatSession.id`, `crypto.randomUUID()`) and, when present, upserts a `conversations` row keyed on `conversations.client_session_id` (`db/migrations/003_conversations_client_session_id.sql`) and saves the question/answer pair to `chat_messages` — `server/app_db.upsert_conversation`/`save_chat_messages`. Best-effort: a failure only logs `chat_history.persist_failed`, never breaks the chat response. **Ownership**: `client_session_id` is client-supplied, so `upsert_conversation` only updates an existing thread whose `device_token` or `user_id` matches the caller and returns `None` otherwise (nothing saved). **Read path — signed-in accounts only**: `GET /fpl/conversations` (50 most recent threads + messages) and `DELETE /fpl/conversations/{client_session_id}`, both 401 when signed out and both scoped by `app_db._OWNED_BY_USER` (`user_id` matches, or the thread's device is linked to the account). `merge_device_into_user` backfills `conversations.user_id` at sign-in so pre-sign-in chats travel with the account. Anonymous history is deliberately never read back from the server — the device cookie outlives a sign-out on a shared computer. **Frontend**: `localStorage` (`ui/src/storage.ts`) is still the working store; `App.tsx` fetches server history on mount and `mergeServerSessions` folds it in (server-only threads added; for a thread in both, more messages wins; local title kept). Signing out clears the browser's stored chats (`clearLocalChats` in `ui/src/storage.ts`, called from `AuthStatus.tsx`) and reloads the page — the merged server threads would otherwise stay readable on a shared computer. Anonymous chats never synced to the server are lost at that point.

**Daily question limit** (shipped): `/fpl/ask` allows `settings.daily_question_limit` (5) questions per UTC day, enforced by `_enforce_daily_limit` in `server/main.py` via `app_db.count_question` and the `daily_question_counts` table (`db/migrations/005_daily_question_counts.sql`). Keyed `user:<id>` when signed in, else `ip:<salted sha256 of the client IP>` — IP rather than the device cookie because the cookie can be cleared. Lives in Postgres, not `slowapi`, because the service runs `--workers 2` (each worker would keep its own in-memory count) and restarts on every deploy. **Fails open** on any counter error and is skipped entirely when `DATABASE_APP_URL` is unset. **Exempt** (not counted at all): a signed-in Google account whose verified email is in `daily_limit_exempt_emails` (`DAILY_LIMIT_EXEMPT_EMAILS` in Secrets Manager, comma-separated — never hardcode an email), or a request sending the admin password as HTTP Basic auth (for scripts that call a live deployment; the eval runs in-process with no app DB, so the limit is skipped there). Unlike `/admin`, an unset `admin_password` does NOT open the bypass. `app_db.count_question` returns the total *including* the current question, so the check is `total <= limit` — not an off-by-one. `tests/conftest.py` resets the `slowapi` limiter between tests — `/fpl/ask` tests share its 10/minute bucket.

**Server-side team ID** (shipped): `PUT /fpl/team-id` saves it for the signed-in user (401 signed out); `GET /auth/me` returns `fpl_team_id` when set, and that read is best-effort (try/except) so sign-in status survives a missing column. `storage.syncFplTeamId()` runs on the chat and landing pages: the account's ID wins when present, else a local one is pushed up (this migrates existing users). `/fpl/ask` still takes `fpl_team_id` from the request body — the server never injects the stored one, the UI hydrates it. Sign-out clears the local copy with the chats (`clearLocalChats`).

**Still to come**: encrypted BYOK API-key storage gated on sign-in (Phase 3).

## Roadmap (potential next features)
Ordered roughly by effort-to-value. Not commitments — pick, then build as its own PR.
- **Planned / half-built**: Google OAuth app + `public_base_url` (sign-in is non-functional in prod without them); BYOK encrypted API-key storage (Phase 3, see Auth); World Cup 2026 tools (`server/tools/` is FPL-only today).
- **New features**: injury/availability alerts for signed-in users (FPL `news` + `chance_of_playing_next_round`); shareable read-only conversation links; paid tier raising `daily_question_limit` (`count_question` would need to read a plan).
- **Quality / ops**: measure eval noise (`--repeats 5`) and gate CI on the eval for answer-affecting PRs; fix `get_my_fpl_team`'s `my_leagues` filter (keeps `league_type == "c"`, but real private leagues are `"x"`, so it is always empty — the eval's `league-mini-league-implicit` fails on it); run UI lint (`npx eslint .`) in CI.

## Eval suite (`eval/`)
Measures answer quality: questions in `eval/questions.yaml` run through the real app in-process against a frozen world, graded in code. Design and decisions: `eval/README.md`.
- **Frozen world, not mocks**: FPL responses are replayed from `eval/snapshots/<name>/fpl.json.gz` (re-record only deliberately: `python -m eval.record`); the stats DB is rebuilt from the same snapshot by running `pipeline/etl_v2` with its fetches answered from it (`eval/build_db.py`); managers and mini-leagues are synthetic (`eval/managers.py`), never real data.
- **It patches module attributes**, so renaming any of these breaks it: `fpl._fpl_client`, `fpl._bootstrap_cache`/`_slow_cache`, `claude_client.datetime`, `claude_client.WEB_SEARCH_TOOL`, `main._fpl_tool_handler`, `main.limiter`, `anthropic.AsyncAnthropic` (as looked up by `claude_client`), `etl_v2._fpl_get`/`_cw`. `tests/test_eval.py` covers the replay but not every patch — after touching these, run one question for real.
- **No temperature**: `anthropic` 2.x (API `2026-10-21`) rejects `temperature`, so answers vary run to run; measure noise with `--repeats` before trusting a single flip.
- **Answer keys are computed** from the snapshot in `eval/keys.py` — never type an expected answer into `questions.yaml`.
- **`db/schema.sql` creates `pg_trgm` after the index that needs it** (works in prod only because the extension already exists); `build_db.py` creates the extension first.

## Admin usage stats
`/admin` reads CloudWatch Logs Insights, not Postgres: `/admin/dashboard` (totals for 1h/24h/7d) and `/admin/usage` (per UTC day + top 20 askers). Cost is estimated from `claude.tokens` (tokens + `web_searches`) at the list prices in `main._TOKEN_PRICE` / `_WEB_SEARCH_PRICE` — update them when `claude_client._MODEL` changes. Top askers group `ask.start` by its `user` field (the daily-limit key from `_usage_key`), which only exists from v0.112.0 on. Insights names a `by bin(1d)` column `bin(1d)`; read it by that name.

## Streaming / X-Ray gotcha
The FastAPI middleware ends the X-Ray segment as soon as `StreamingResponse` is returned — **before** the async generator starts yielding SSE events. Never put `xray_recorder.in_subsegment()` calls inside `_generate()` — they throw "Already ended segment" errors.

## Agentic PR pipeline
Three Claude GitHub Actions workflows in `.github/workflows/`:
- **`claude-pr-review.yml`** — fires on PR open/push; runs `.github/scripts/pr_review.py` which classifies each file via Haiku (trivial/minor/significant), reviews minor files with Haiku and significant files with Sonnet, skips lock/binary/generated files and docs-only PRs, caps diffs at ~4 000 tokens, posts a single roll-up summary comment. A finding is only posted if it answers yes to: (1) is the change not doing what it's intended to do? or (2) will it break something in production causing a bad customer experience? Sets `claude-review` commit status (`success` when no issues, `failure` when issues found). Configure `claude-review` as a required status check in branch protection to block merges.
- **`claude-ci-fix.yml`** — fires when CI fails on a branch; investigates logs, pushes a minimal fix commit; tracks attempts via `ci-fix-attempt-N` labels; stops after 3 attempts
- **`claude-interactive.yml`** — fires on `@claude` mentions in PR/issue comments

Review conventions live in `REVIEW.md` at the repo root. Update it when conventions change.
Required secret: `ANTHROPIC_API_KEY` (set via GitHub repo settings → Secrets).

## Deployment
- **Production**: AWS EC2 (single instance), nginx reverse proxy (`proxy_read_timeout 300s`), systemd service
- **CI/CD**: GitHub Actions — CI on every PR targeting main, auto-deploy to EC2 on merge to main
- **Secrets**: AWS Secrets Manager (`gaffer/production`) — fetched at startup when `ENVIRONMENT=production`. No `.env` file on EC2.
- **SSH to EC2**: `ssh -i ~/.ssh/gaffer_ec2 ec2-user@the-gaffer.io`
- **ETL crons**: managed by `cronie` (must be installed via `sudo dnf install -y cronie && sudo systemctl enable --now crond`). All cron commands require `ENVIRONMENT=production` prefix — cron doesn't inherit the shell environment so Secrets Manager is skipped without it. Reinstall with `bash scripts/setup_cron.sh`. Three EC2 cron jobs: hourly snapshot, hourly `check_gw_complete` poll (fires `etl_v2 --mode=gw` only when a new gameweek finishes), and a daily DB backup (02:15 UTC — see below). The twice-daily press ingestion cron was removed in v0.85.0 along with the press pipeline — remove it from any live crontab by hand (see the `add_job` gotcha below). **Gotcha**: `setup_cron.sh`'s `add_job` matches by exact command string, so renaming/replacing a cron command (as happened when the old Tuesday-only GW cron was replaced by `check_gw_complete` in #159) does not remove the stale line — re-running the script only *adds* the new one. Always diff `crontab -l` against the script after a cron command changes and manually remove anything superseded. This drift was found in practice on 2026-07-30 — the live crontab was still running the old weekly GW cron months after #159 shipped the replacement.
- **DB backups**: `pipeline/backup_db.py` runs nightly (02:15 UTC), dumps via `DATABASE_URL` (read-only role — a backup never needs write access), gzips, uploads to S3 bucket `gaffer-db-backups-<account-id>` (terraform-managed, 30-day lifecycle expiration, no manual cleanup needed). **Excludes the 4 auth tables and their `<table>_id_seq` sequences** (`--exclude-table`; excluding a table does not exclude its sequence) because `gaffer_readonly` has no grants on them — without the exclusion `pg_dump` aborts on `LOCK TABLE users` (this silently broke every backup from #177 until v0.87.0; any new table revoked from `gaffer_readonly` must be added to `_EXCLUDED_TABLES` in `backup_db.py`). Those tables are instead dumped by a **second `pg_dump` in the same job, as `gaffer_app`** (`DATABASE_APP_URL`, `--table` per entry in `_EXCLUDED_TABLES`, owned sequences come along) to `db-backups/gaffer-auth-<ts>.sql.gz` — so `_EXCLUDED_TABLES` is both the exclude list for the main dump and the include list for the auth dump, and any new app-owned table must be granted to `gaffer_app` or the auth dump fails. Restore = load the main dump, apply the auth migrations' role/grant statements, then load the auth dump. This is the durability layer for EC2 instance replacement — EBS survives reboots, but a replaced instance gets a brand-new root volume, so this is the only thing that survives that.
- **Job run metrics**: `pipeline/job_metrics.py` provides `record_attempt()` / `record_success()` / `record_failure()` helpers used by `check_gw_complete.py` and `backup_db.py`, and `job_runs` table. **Sync vs async gotcha**: those three functions are synchronous wrappers that call `asyncio.run()` internally — only safe from a synchronous top level. A caller that's already async at the top (`etl_v2.py`'s `main()`) must use the `arecord_attempt()` / `arecord_success()` / `arecord_failure()` coroutines instead and `await` them directly; calling the sync wrappers from inside a running event loop raises `asyncio.run() cannot be called from a running event loop` — this actually happened in prod (2026-07-30) and silently broke `job_runs` tracking for the snapshot job (the snapshot itself kept working fine, only the tracking around it was dead). The `GET /admin/jobs` endpoint reads `job_runs` and adds Postgres row counts. Migration applied on EC2 (2026-07-30): `db/migrations/001_job_runs.sql`.
- **ETL data integrity**: a 200 OK from the FPL API only proves the fetch succeeded, not that the write was correct. `etl_v2.py`'s hourly snapshot calls `_validate_snapshot()` after every upsert — compares player/team/fixture row counts against the source bootstrap payload, and spot-checks that the top scorer's `total_points` survived the write path unchanged. Raises (and records a `job_runs` failure) on any mismatch instead of silently completing with corrupted data.
- **DB role permissions gotcha**: the app-facing Postgres roles (`gaffer_readonly`, used via `DATABASE_URL`; `gaffer_etl`, used via `DATABASE_ETL_URL`) only have `USAGE` on the `public` schema, not `CREATE` — Postgres 15+ default. Any new table/view (migrations, `db/schema.sql` additions like `player_xpts`) must be applied as the `postgres` superuser, then explicitly `GRANT`ed to whichever role needs it (and `ALTER ... OWNER TO gaffer_etl` for anything a cron job needs to `REFRESH`/write). There's no stored superuser password — `pg_hba.conf` requires `md5` for every connection including local socket, so gaining superuser access means temporarily adding a `local all postgres trust` line, reloading Postgres, doing the change, then reverting and reloading again. **Sequences need their own grant**: table `SELECT` doesn't imply sequence `SELECT` — `pg_dump` (used by `backup_db.py`) reads every serial/identity column's backing sequence and fails with `permission denied for sequence ...` without it. Fixed on prod (2026-07-30) via `GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO gaffer_readonly` plus `ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT SELECT ON SEQUENCES TO gaffer_readonly` so future tables' sequences don't hit this again. **`gaffer_app` role**: the 4 auth tables (`users`, `device_tokens`, `conversations`, `chat_messages`, added in `db/migrations/002_auth_tables.sql`) hold PII and, eventually, encrypted API keys — they are intentionally granted only to a new `gaffer_app` role, never to `gaffer_readonly` (which backs the `query_database` tool Claude uses to write arbitrary SQL) or `gaffer_etl`. Set `gaffer_app`'s real password via Secrets Manager before wiring `DATABASE_APP_URL` — the migration ships with a placeholder password that must be rotated on apply. **Default-privilege trap**: `scripts/setup_postgres.sh` set `ALTER DEFAULT PRIVILEGES IN SCHEMA public` for the `postgres` role, auto-granting `gaffer_readonly` SELECT and `gaffer_etl` SELECT/INSERT/UPDATE on *every* new table — since migrations run as `postgres` via the superuser bypass, any new table silently inherits those grants unless explicitly `REVOKE`d. `002_auth_tables.sql` does this for the 4 auth tables; any future table that must stay off-limits to those roles needs the same explicit revoke.
- **Console-added IAM permissions get wiped by `terraform apply`**: `aws_iam_role_policy.gaffer_cloudwatch` is managed in `terraform/main.tf`, so anything added to it by hand in the AWS console shows up as drift and is removed on the next apply. That is how the admin dashboard lost `logs:StartQuery`/`logs:GetQueryResults` (it runs CloudWatch Logs Insights queries) and returned 503 until v0.97.0. Any permission the app needs belongs in terraform; read the plan's IAM diff before applying and treat removed actions as "what uses this?", not "unused".
- **EC2 AMI is pinned** (`var.ec2_ami_id` in `terraform/variables.tf`), not resolved via a `most_recent = true` data source. That pattern re-resolves on every `terraform plan`/`apply` and will silently force-replace the running instance (new instance, new root EBS volume, production Postgres data gone) the moment AWS publishes a newer Amazon Linux 2023 AMI — this happened in practice on 2026-07-30. Only bump `ec2_ami_id` as a deliberate migration, with a DB backup/snapshot taken first. Always run `terraform plan` and check for `must be replaced` on `aws_instance.gaffer` before `apply`.
