// Release notes shown in the changelog modal. Add a new entry at the top for every PR.
export interface Release {
  version: string;
  date: string;
  added?: string[];
  changed?: string[];
}

export const RELEASES: Release[] = [
  {
    version: "0.125.0",
    date: "1 Jan 2027",
    changed: ["More behind-the-scenes housekeeping. Nothing changes in the app."],
  },
  {
    version: "0.124.0",
    date: "1 Jan 2027",
    changed: ["More behind-the-scenes housekeeping. Nothing changes in the app."],
  },
  {
    version: "0.123.0",
    date: "1 Jan 2027",
    changed: ["More behind-the-scenes housekeeping. Nothing changes in the app."],
  },
  {
    version: "0.122.0",
    date: "1 Jan 2027",
    changed: ["Behind-the-scenes housekeeping. Nothing changes in the app."],
  },
  {
    version: "0.121.0",
    date: "1 Jan 2027",
    changed: [
      "The site's security certificate is now set up to renew by itself, so browsers shouldn't show a \"not secure\" warning again.",
    ],
  },
  {
    version: "0.120.0",
    date: "1 Jan 2027",
    changed: [
      "Price questions now use FPL's own price predictor. Ask who is about to rise or fall, and Gaffer shows how close each player is and what FPL expects at the next update.",
    ],
  },
  {
    version: "0.119.0",
    date: "26 Dec 2026",
    changed: [
      "Rewrote the project's README on GitHub to match the app today. Nothing about how Gaffer works has changed.",
    ],
  },
  {
    version: "0.118.0",
    date: "22 Dec 2026",
    changed: [
      "New colours: black and orange instead of navy. Nothing about how Gaffer works has changed.",
    ],
  },
  {
    version: "0.117.0",
    date: "22 Dec 2026",
    changed: [
      "New look: navy and orange, with a new font. Nothing about how Gaffer works has changed.",
    ],
  },
  {
    version: "0.116.0",
    date: "22 Dec 2026",
    added: [
      "Links to The Gaffer now show a preview image and description when you share them.",
    ],
  },
  {
    version: "0.115.0",
    date: "15 Dec 2026",
    added: [
      "The home page now lists more of what Gaffer can do: mini-league rivals, the transfer planner, the chip planner, price-change watch and expected points.",
    ],
    changed: [
      "Corrected the home page: FPL data is refreshed hourly (it said \"never stale\"), and the example answers' figures were re-checked against FPL data from gameweek 10.",
    ],
  },
  {
    version: "0.114.0",
    date: "15 Dec 2026",
    changed: [
      "Gaffer now finds your mini-leagues from your Team ID, so you can ask \"How am I doing against my rivals?\" without looking up a league ID first.",
      "Removed the \"Sign in with Google\" button. It never worked, and Gaffer doesn't need an account: your chats and Team ID stay in this browser as before.",
    ],
  },
  {
    version: "0.113.0",
    date: "15 Dec 2026",
    added: [
      "Transfer planner: ask Gaffer to plan your next few gameweeks and it maps out which transfers to make each week, when to roll a free transfer, and whether a points hit is worth it, using your budget, free transfers and fixtures.",
    ],
  },
  {
    version: "0.112.0",
    date: "15 Dec 2026",
    added: [
      "Internal: the admin page now shows questions per day, web-search spend, cost per question and the heaviest users. No change to how Gaffer behaves.",
    ],
  },
  {
    version: "0.111.0",
    date: "20 Nov 2026",
    added: [
      "Internal: a set of test questions that checks Gaffer's answers against a frozen copy of the FPL data, so changes that make answers worse can be caught before release. No change to how Gaffer behaves.",
    ],
  },
  {
    version: "0.110.0",
    date: "13 Nov 2026",
    changed: [
      "Removed unverified claims from the landing page (the manager count, captain hit rate and response-time figures) and replaced them with facts about how Gaffer works.",
      "Refreshed the example questions and answers with current players and fixtures, and labelled them as examples.",
      "Clarified what historical data Gaffer holds: season totals for past seasons, with gameweek-by-gameweek detail for this season.",
    ],
  },
  {
    version: "0.109.0",
    date: "12 Nov 2026",
    changed: [
      "A calmer new look: a warm dark theme with a single gold accent, cleaner type, and simple line icons in place of the old comic-book style. Answers now read as clean text in a centred column.",
    ],
  },
  {
    version: "0.108.0",
    date: "28 Oct 2026",
    changed: [
      "Internal: added an architecture document. No change to how Gaffer behaves.",
    ],
  },
  {
    version: "0.107.0",
    date: "26 Oct 2026",
    added: [
      "Mini-league rival analysis: ask how to catch or hold off the managers around you in your league. Gaffer compares your squad with your closest rivals' — who shares your captain, their differentials, yours, and the points gap.",
    ],
  },
  {
    version: "0.106.0",
    date: "26 Oct 2026",
    added: [
      "Your FPL Team ID now follows your account. Sign in on a new device and Gaffer already knows your team, with no need to enter the ID again.",
    ],
    changed: [
      "Signing out now also clears your Team ID from the browser. It comes back when you sign in.",
    ],
  },
  {
    version: "0.104.0",
    date: "26 Oct 2026",
    added: [
      "Price-change predictor: ask who's about to rise or fall in price, or whether to buy a player before he rises. Gaffer ranks players by how many managers are buying or selling them since the last deadline. It's momentum, not a guarantee, and prices only change overnight.",
    ],
  },
  {
    version: "0.103.0",
    date: "26 Oct 2026",
    added: [
      "Chip planner: ask when to play your Bench Boost, Triple Captain or Free Hit and Gaffer ranks the best gameweeks for each chip you still have, based on your squad's double and blank gameweeks and fixture difficulty.",
    ],
  },
  {
    version: "0.102.0",
    date: "26 Oct 2026",
    changed: [
      "Signing out now clears your chats from the browser, so nobody else on a shared computer can read them. They're still saved on your account and return when you sign in again.",
    ],
  },
  {
    version: "0.101.0",
    date: "26 Oct 2026",
    changed: [
      "Internal: fixed a test that failed in CI. No change to how Gaffer behaves.",
    ],
  },
  {
    version: "0.100.0",
    date: "26 Oct 2026",
    changed: [
      "Internal: documented the roadmap of upcoming features. No change to how Gaffer behaves.",
    ],
  },
  {
    version: "0.99.0",
    date: "22 Oct 2026",
    changed: [
      "Fixed long analyses sometimes stopping mid-answer. Gaffer now gets more research steps and, if it still runs out, tells you what data is missing instead of trailing off.",
    ],
  },
  {
    version: "0.98.0",
    date: "22 Oct 2026",
    changed: [
      "Fixed expected-points lookups skipping some players when you ask about a full squad.",
    ],
  },
  {
    version: "0.97.0",
    date: "20 Oct 2026",
    changed: [
      "Internal: restored the admin dashboard, which was failing with a 503 because of a missing log-query permission.",
    ],
  },
  {
    version: "0.96.0",
    date: "20 Oct 2026",
    changed: [
      "Landing page updated: the press-conference feature is now \"Injuries & player news\" (FPL availability data plus live web search), and the free daily question limit is shown.",
    ],
  },
  {
    version: "0.95.0",
    date: "5 Oct 2026",
    changed: [
      "Internal: front-end code cleanup, no visible changes.",
    ],
  },
  {
    version: "0.94.0",
    date: "5 Oct 2026",
    added: [
      "Sign in with Google and your chat history follows you — open The Gaffer on another device and your past chats are there.",
    ],
  },
  {
    version: "0.93.0",
    date: "5 Oct 2026",
    changed: [
      "Internal: accounts and chat history are now included in the nightly backup.",
    ],
  },
  {
    version: "0.92.0",
    date: "5 Oct 2026",
    changed: [
      "Your name in the top bar is now a menu — click it to sign out. The extra Continue button in the top bar is gone.",
    ],
  },
  {
    version: "0.91.0",
    date: "2 Oct 2026",
    changed: [
      "Free use is now limited to 5 questions a day. Sign in with Google to get your own daily allowance instead of sharing one with your network.",
    ],
  },
  {
    version: "0.90.0",
    date: "2 Oct 2026",
    added: [
      "The Gaffer now sees the live league table on every question, so what it says about a club's form, defence and league position comes from this season's results.",
    ],
  },
  {
    version: "0.89.0",
    date: "2 Oct 2026",
    changed: [
      "The Gaffer no longer describes clubs from out-of-date memory (e.g. calling a side \"newly promoted\" when it isn't) — club form and defensive claims now have to come from this season's data.",
    ],
  },
  {
    version: "0.88.0",
    date: "30 Sep 2026",
    changed: [
      "Internal: second fix for nightly database backups.",
    ],
  },
  {
    version: "0.87.0",
    date: "30 Sep 2026",
    changed: [
      "Internal: nightly database backups are working again.",
    ],
  },
  {
    version: "0.86.0",
    date: "30 Sep 2026",
    added: [
      "Live player news — before giving a verdict on a player in your squad or recommending a transfer target, The Gaffer now searches the web for their latest injury, press-conference and rotation news.",
    ],
  },
  {
    version: "0.85.0",
    date: "30 Sep 2026",
    changed: [
      "Stats now come from the fpl-context-mcp server — historical stats queries work reliably again in production.",
      "Injury and availability info now comes straight from FPL's own player status and news flags.",
      "Press-conference search retired — the old news archive is gone.",
    ],
  },
  {
    version: "0.84.0",
    date: "4 Aug 2026",
    changed: [
      "Internal: the app now quietly saves each chat exchange server-side — no visible change yet, just more groundwork for cross-device history.",
    ],
  },
  {
    version: "0.83.0",
    date: "2 Aug 2026",
    added: [
      "Sign in with Google — optional, saves nothing extra yet, but your account will carry your chat history forward once that lands.",
    ],
  },
  {
    version: "0.82.0",
    date: "31 Jul 2026",
    changed: [
      "Internal: the app now quietly remembers your browser between visits, laying more groundwork for saved chat history — nothing changes for you yet.",
    ],
  },
  {
    version: "0.81.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: fixed a database permissions gap that would have exposed new account data to the wrong internal role — caught before it ever reached production.",
    ],
  },
  {
    version: "0.80.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: laid the database groundwork for optional sign-in and saved chat history — nothing changes for you yet.",
    ],
  },
  {
    version: "0.79.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: fixed background job tracking for the hourly data sync, which was silently failing to log its own run history.",
    ],
  },
  {
    version: "0.78.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: added data-integrity checks to the hourly data sync, so a bad or malformed FPL API response can no longer silently corrupt stored data.",
    ],
  },
  {
    version: "0.77.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: fixed the nightly database backup, which was failing its first real run due to a missing database permission.",
    ],
  },
  {
    version: "0.76.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: added nightly automated database backups (pg_dump to S3, 30-day retention).",
    ],
  },
  {
    version: "0.75.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: pinned the production server's AMI in Terraform — it was resolving to \"latest\" on every apply, which was one deploy away from silently replacing the live server and its data.",
    ],
  },
  {
    version: "0.74.0",
    date: "30 Jul 2026",
    changed: [
      "Internal: fixed a missing IAM permission that was silently blocking the hourly ETL heartbeat metric from reaching CloudWatch.",
    ],
  },
  {
    version: "0.73.0",
    date: "20 May 2026",
    changed: [
      "Fixture difficulty now shown from your team's perspective — previously both home and away FDR were returned, leaving ambiguity about which one applied.",
      "Errors during response generation now surface a visible message instead of a silent blank response.",
      "FPL's 3-player-per-club hard limit is now enforced in Claude's transfer logic — it will no longer suggest a fourth player from a club already represented three times in your squad.",
      "Transfer suggestions for players with an FDR 5 next fixture now lead with an explicit difficulty warning.",
    ],
  },
  {
    version: "0.72.0",
    date: "14 May 2026",
    changed: [
      "Historical context feature card updated — mockup query now asks about the reverse fixture (Haaland vs Arsenal) rather than multi-season history, accurately reflecting that per-fixture data is current-season only. Feature description corrected to say GW-by-GW for current season + seasonal totals for prior seasons.",
    ],
  },
  {
    version: "0.71.0",
    date: "13 May 2026",
    changed: [
      "Fixed a crash in the historical backfill — five columns that FPL returns but the database doesn't store were being passed to the INSERT, causing every backfill run to fail with a column error. Backfill now completes cleanly across all historical seasons.",
    ],
  },
  {
    version: "0.70.0",
    date: "13 May 2026",
    changed: [
      "Historical season stats now populated from the FPL API — past seasons' goals, assists, points, and minutes per player are stored in the database using FPL's own player IDs. No third-party API key required. Note: per-fixture historical data (e.g. player vs specific opponent by GW) is not available from FPL and remains current-season-only.",
    ],
  },
  {
    version: "0.69.0",
    date: "13 May 2026",
    changed: [
      "Hero team sheet restored to 11 players (4-3-3: Flekken; Alexander-Arnold, Saliba, Van Dijk, Pedro Porro; Salah, Palmer, Saka; Haaland, Isak, Watkins) — was reverted to 7 by a merge order issue.",
      "Feature chat mockup copy restored to DATA/REASONING format with realistic FPL numbers — the cleaner rewrite landed in v0.56.0 but was also lost to the same merge order issue.",
    ],
  },
  {
    version: "0.68.0",
    date: "13 May 2026",
    changed: [
      "Historical player-vs-opponent queries now correctly search across all three seasons of data — a mismatch between API-Sports IDs (used for historical backfill) and FPL IDs (used for the current season) was silently limiting results to the current season only.",
    ],
  },
  {
    version: "0.67.0",
    date: "13 May 2026",
    changed: [
      "Removed 'The Dressing Room · Live' topbar chips and 'Fanzine · Issue 27' hero sticker — these placeholder strings were reintroduced by a merge order issue and are now permanently removed.",
      "Press feature card now correctly credits The Guardian instead of 'BBC Sport and Sky Sports'.",
    ],
  },
  {
    version: "0.66.0",
    date: "13 May 2026",
    added: [
      "Admin dashboard: Background Jobs section — shows last run time, pass/fail status, duration, and 7-day pass rate for the press ingestion and gameweek-check cron jobs. Jobs failing more than 10% of the time highlight in amber.",
      "Admin dashboard: Data Stores section — shows Postgres row counts (players, finished gameweeks, stat rows, seasons) and Pinecone vector counts by namespace so you can verify data is being ingested correctly.",
    ],
  },
  {
    version: "0.65.0",
    date: "13 May 2026",
    changed: [
      "Internal: removed the broken ingest.yml GitHub Actions workflow. Press ingestion now runs exclusively on the EC2 server via scheduled cron jobs (07:00 and 19:00 UTC daily).",
    ],
  },
  {
    version: "0.64.0",
    date: "11 May 2026",
    added: [
      "Dynamic post-gameweek ETL — the DB sync no longer runs on a fixed Tuesday schedule that breaks during double-gameweek weeks. An hourly poller (pipeline/check_gw_complete.py) checks the FPL API for newly-finished gameweeks and only triggers the full GW stats update when one is detected.",
    ],
  },
  {
    version: "0.63.0",
    date: "11 May 2026",
    changed: [
      "Landing page no longer references bookmaker odds or API-Sports — the 'Live data' feature description and example chat now reflect the FPL-API-only data path introduced in v0.52.0.",
    ],
  },
  {
    version: "0.62.0",
    date: "11 May 2026",
    changed: [
      "Player names are now click-to-reveal links — click any player name in an answer to open a popover showing their photo, team, position, price, form, points, and ownership. Closes on outside click or Escape. Fixes inline chips that were breaking table alignment and interrupting reading flow.",
    ],
  },
  {
    version: "0.61.0",
    date: "11 May 2026",
    changed: [
      "Removed leftover placeholder flavour text from the production UI — the 'The Dressing Room · Live' chip in the landing topbar and chat topbar, plus the 'Fanzine · Issue 27' hero sticker. These were holdovers from the terrace-zine redesign that meant nothing to real users.",
    ],
  },
  {
    version: "0.60.0",
    date: "11 May 2026",
    changed: [
      "CLAUDE.md cleanup — removed stale _CURRENT_SEASON note (constant deleted in v0.52.0; FPL tools derive the season from live bootstrap), corrected tool count from 17 to 15, and fixed search_player reference to search_players_by_criteria.",
    ],
  },
  {
    version: "0.59.0",
    date: "11 May 2026",
    changed: [
      "Landing page STARTING XI team sheet now fields all 11 players (was 7) in a realistic 4-3-3: Flekken; Alexander-Arnold, Saliba, Van Dijk, Pedro Porro; Salah, Palmer, Saka; Haaland, Isak, Watkins.",
    ],
  },
  {
    version: "0.58.0",
    date: "11 May 2026",
    changed: [
      "Player vs opponent history now shows which season each game was from — previously Claude only saw a GW number with no year attached. Results are also ordered correctly across seasons (newest first), so GW1 2025/26 ranks above GW38 2022/23.",
    ],
  },
  {
    version: "0.57.0",
    date: "11 May 2026",
    changed: [
      "Fixture difficulty (FDR) corruption fixed — the ETL was storing each fixture's home- and away-team difficulty ratings swapped, so xPts clean-sheet calculations used the opponent's FDR instead of the player's own team's FDR. Player projections (esp. defenders/keepers) will now reflect the correct fixture difficulty.",
    ],
  },
  {
    version: "0.56.0",
    date: "11 May 2026",
    changed: [
      "Feature mockup copy updated — all 5 landing page chat examples now match real Gaffer output style: bold VERDICT, DATA bullets with realistic numbers, then REASONING. Odds, API-Sports references, and fabricated injury quotes removed.",
    ],
  },
  {
    version: "0.55.0",
    date: "11 May 2026",
    changed: [
      "Latent ETL crash fixed — pipeline/etl_v2.py imported `datetime` as the class but the season-year fallback called `datetime.now(datetime.UTC)`. `UTC` is a module-level constant, not a class attribute, so the fallback path raised AttributeError. Import UTC directly and pass it to datetime.now().",
    ],
  },
  {
    version: "0.54.0",
    date: "11 May 2026",
    changed: [
      "Landing page press source attribution corrected — the press feature card credited BBC Sport and Sky Sports, but both have been retired in favour of The Guardian's Premier League coverage.",
    ],
  },
  {
    version: "0.53.0",
    date: "11 May 2026",
    changed: [
      "'team_id' KeyError fixed — tool dispatch in main.py still referenced team_id/team1_id/team2_id and the removed search_team/get_odds handlers after the v0.52.0 API-Sports removal. Updated to team_name/team1_name/team2_name to match the new FPL-based function signatures.",
    ],
  },
  {
    version: "0.52.0",
    date: "11 May 2026",
    changed: [
      "API-Sports dependency removed — fixtures, standings, recent results, and head-to-head now use the FPL API directly. Standings are computed from completed fixture results. search_team and get_odds removed; team-based tools now take team names instead of numeric IDs. API_SPORTS_KEY is no longer required.",
    ],
  },
  {
    version: "0.51.0",
    date: "11 May 2026",
    changed: [
      "CD pipeline now force-reinstalls sports-context-mcp on every deploy — pip was silently keeping the old version because git-sourced packages appear satisfied even when the upstream repo changes, causing 502s after MCP updates.",
    ],
  },
  {
    version: "0.50.0",
    date: "11 May 2026",
    changed: [
      "Terrace zine UI redesign — complete visual overhaul to a bold fanzine aesthetic: Anton headlines, cream halftone background, hard offset box-shadows, ink-black sidebar with gold accents, stat strip on landing, and rotated sticker chips throughout. Chat page gains a gold top bar, Anton empty-state headline, and a Send ⚽ composer.",
    ],
  },
  {
    version: "0.49.0",
    date: "11 May 2026",
    changed: [
      "Historical stats and injury news now served via MCP — The Gaffer connects to the sports-context-mcp server over stdio at startup. Claude calls query_historical_stats for SQL queries and query_press_conferences for injury news instead of an always-on Pinecone pre-fetch, reducing unnecessary token usage on every request.",
    ],
  },
  {
    version: "0.48.0",
    date: "11 May 2026",
    changed: [
      "Press ingestion upgraded — now pulls full article body from The Guardian content API (not just RSS summaries), giving richer injury and team news context when you ask about players.",
    ],
  },
  {
    version: "0.47.0",
    date: "11 May 2026",
    changed: [
      "MCP server extracted — press conference queries, historical stats queries, and ingestion jobs now live in the standalone sports-context-mcp package, keeping the Gaffer focused on the web app",
    ],
  },
  {
    version: "0.46.0",
    date: "2 May 2026",
    changed: [
      "Sky Sports RSS replaced with The Guardian PL feed — Sky Sports articles had empty descriptions (paywall), so 0 articles were being ingested. The Guardian provides full PL match reports, injury news, and press conference summaries.",
    ],
  },
  {
    version: "0.45.0",
    date: "1 May 2026",
    changed: [
      "Pinecone quota fix — player news vectors now use a stable per-player ID so each ingest run overwrites in place instead of accumulating a new vector per status update",
      "Stale press article cleanup — articles older than 14 days are deleted from Pinecone after each ingest run, preventing unbounded storage growth",
    ],
  },
  {
    version: "0.44.0",
    date: "29 Apr 2026",
    added: [
      "Expected Points (xPts) — transfer targets, captain picks, and start/bench decisions now show projected FPL points with a full breakdown: goals, assists, clean sheet probability, bonus, and saves. DGW players automatically score both fixtures.",
    ],
  },
  {
    version: "0.43.0",
    date: "28 Apr 2026",
    changed: [
      "Cache hit % fixed — was showing over 100% because the denominator excluded cached tokens; now correctly shows the proportion of total tokens served from cache",
    ],
  },
  {
    version: "0.42.0",
    date: "28 Apr 2026",
    changed: [
      "Fixture hallucinations fixed — Claude must now only cite opponents and home/away status from live tool data, never from memory",
      "Defender double-up guard — transfer suggestions no longer recommend a defender or keeper from the same mid/lower-table club you already have covered",
    ],
  },
  {
    version: "0.41.0",
    date: "28 Apr 2026",
    changed: [
      "Removed X-Ray tracing — it had no daemon running and was flooding logs with noise; CloudWatch structured logging covers everything it did",
      "Fewer tool calls on transfer and chip queries — Claude no longer looks up team names it already knows, and batches form checks for all candidates in one go",
    ],
  },
  {
    version: "0.40.0",
    date: "28 Apr 2026",
    changed: [
      "Cleaner server logs — removed X-Ray HTTP patching that was flooding logs with noise, making the admin dashboard metrics unreliable",
    ],
  },
  {
    version: "0.39.0",
    date: "27 Apr 2026",
    changed: [
      "Free Hit transfer advice — when Free Hit is active, The Gaffer now fetches your original squad (from the previous gameweek) so transfer suggestions are against the squad that comes back, not the temporary Free Hit one",
    ],
  },
  {
    version: "0.38.0",
    date: "23 Apr 2026",
    added: [
      "Admin dashboard at /admin — password-protected metrics page showing requests, errors, latency, token usage, cache hit rate, thumbs-down count, and missing photos over 1h/24h/7d windows",
    ],
  },
  {
    version: "0.37.0",
    date: "25 Apr 2026",
    changed: [
      "Player photo fallback — players without a photo now show their initial in a gold avatar instead of a broken/missing image",
    ],
  },
  {
    version: "0.36.0",
    date: "25 Apr 2026",
    added: [
      "Thumbs-down button on every answer — click 👎 to flag a wrong or unhelpful response, describe what went wrong, and submit directly from the chat",
    ],
  },
  {
    version: "0.35.0",
    date: "25 Apr 2026",
    changed: [
      "Token usage logging — every request now logs input/output tokens and cache hits to CloudWatch so API costs are visible per request",
      "Tool-loop turn limit — Claude is now capped at 5 tool-use rounds per request; prevents unbounded API calls if the model gets stuck",
    ],
  },
  {
    version: "0.34.0",
    date: "23 Apr 2026",
    added: [
      "Captain suggester — 'Who should I captain?' now fetches all candidates in one shot instead of querying each player separately",
    ],
  },
  {
    version: "0.33.0",
    date: "23 Apr 2026",
    added: [
      "Mini-league standings — ask 'show me my mini-league' and The Gaffer fetches your standings automatically",
    ],
  },
  {
    version: "0.32.0",
    date: "23 Apr 2026",
    changed: [
      "Faster SQL queries — database now uses a persistent connection pool instead of opening a new connection on every tool call",
    ],
  },
  {
    version: "0.31.0",
    date: "23 Apr 2026",
    changed: [
      "Press ingest fixed — RSS articles were silently filtered as 999 days old due to a Python datetime bug; injury news and manager quotes now flow correctly",
      "Pinecone token usage cut — ingest now skips re-embedding player news that hasn't changed since last run",
    ],
  },
  {
    version: "0.30.0",
    date: "23 Apr 2026",
    changed: [
      "Fixed false blank gameweek reports — Claude now must verify every team flagged as blank via get_team_all_fixtures before reporting it (FPL API holds rearranged fixtures at event=null)",
    ],
  },
  {
    version: "0.29.0",
    date: "23 Apr 2026",
    changed: [
      "Auto-merge now blocked when any CI check is failing — previously a failing UI build was silently ignored",
    ],
  },
  {
    version: "0.28.0",
    date: "22 Apr 2026",
    changed: [
      "Player chips now render inline — photo, team, position, price, form, points, ownership visible directly in the answer",
      "Injury badges on player chips — shows Injured / 75% / Doubt / Susp when relevant",
      "Player card stats now labelled — Form 5.0 · 199 pts · 45.8% owned instead of bare numbers",
    ],
  },
  {
    version: "0.27.0",
    date: "22 Apr 2026",
    changed: [
      "Gameweek schedule now includes fixture difficulty (1–5) for each match — Claude can assess fixture runs without an extra tool call",
      "Fixed false blank gameweek flags for unscheduled future GWs — only genuine blanks are reported now",
    ],
  },
  {
    version: "0.26.0",
    date: "21 Apr 2026",
    changed: [
      "Transfer suggestions now rank by form — in-form players surface first instead of season-long accumulators",
      "Defender/keeper search now includes clean sheets, bonus, and saves so Claude has full scoring context",
    ],
  },
  {
    version: "0.25.0",
    date: "21 Apr 2026",
    changed: [
      "Player stats now use PostgreSQL — accurate season aggregates (points, xG, ownership, form) instead of API-Sports raw data",
      "Bootstrap cache now reused across squad/chip tools — saves 2 redundant API calls per request",
      "Removed search_player tool — get_player_stats now takes a player name directly",
    ],
  },
  {
    version: "0.24.0",
    date: "21 Apr 2026",
    changed: [
      "Player vs opponent stats now use PostgreSQL — exact FPL points, CS, bonus, xG per fixture (was API-Sports raw stats, same hallucination risk as v0.23.0 fix)",
    ],
  },
  {
    version: "0.23.0",
    date: "21 Apr 2026",
    changed: [
      "Player form data now uses FPL API directly — exact GW points, CS, bonus, minutes, and opponents (was using API-Sports which has no FPL data, causing Claude to hallucinate the table values)",
    ],
  },
  {
    version: "0.22.0",
    date: "21 Apr 2026",
    changed: [
      "CD now fires after auto-merged PRs — GitHub suppresses ALL triggers from GITHUB_TOKEN merges; fixed by using a PAT (GH_PAT secret) for the auto-merge call so the push is attributed to a real user",
    ],
  },
  {
    version: "0.21.0",
    date: "21 Apr 2026",
    changed: [
      "CD trigger switched to pull_request:closed + workflow_dispatch (reverted in v0.22.0)",
    ],
  },
  {
    version: "0.20.0",
    date: "21 Apr 2026",
    changed: [
      "V1 removed — V2 (PostgreSQL + live tools + press RAG) is the only version",
      "Faster tool calls — shared HTTP connection pool reused across all concurrent tool calls",
      "Free-Hit and Wildcard squads now always return exactly 2 GKP, 5 DEF, 5 MID, 3 FWD",
      "ETL data freshness — GW stats now update hourly (was silently broken since launch)",
    ],
  },
  {
    version: "0.9.0",
    date: "12 Apr 2026",
    added: [
      "New gold shield logo and amber/gold accent colour throughout the UI",
      "Global left nav with scrollspy — jump to any section from the landing page",
      "Feature panels with live chat mockups showing real example responses",
      "Press conference feature — injury news and manager quotes before you ask",
      "Contact form — get in touch directly from the landing page",
    ],
    changed: [
      "Landing page redesigned with langchain-style feature navigation",
    ],
  },
  {
    version: "0.8.0",
    date: "11 Apr 2026",
    added: [
      "Landing page — new home at the-gaffer.io with features, examples, and onboarding",
      "Dedicated /chat route — landing always at /, chat always at /chat",
      "Press RAG — BBC Sport and Sky Sports articles plus FPL injury updates ingested twice daily",
      "Returning user detection — 'Continue →' skips onboarding if you've chatted before",
    ],
    changed: [
      "V2 (text-to-SQL) is now the default for all users — V1 still available via toggle",
    ],
  },
  {
    version: "0.7.0",
    date: "10 Apr 2026",
    added: [
      "V2 engine — natural language → SQL against a live PostgreSQL database",
      "3 seasons of historical stats (2022–2025) — goals, assists, xG, minutes, clean sheets per GW",
      "Head-to-head player comparisons backed by real match data",
      "Double gameweek detection using live fixture data",
      "Bookmaker odds integration — match winner, BTTS, over 2.5 goals",
    ],
    changed: [
      "Answers are faster and more precise — SQL returns exact numbers, not embeddings",
    ],
  },
  {
    version: "0.6.0",
    date: "9 Apr 2026",
    changed: [
      "Conversation memory — The Gaffer now remembers everything said earlier in the chat",
      "Longer responses — answers no longer cut off mid-sentence",
      "Streaming reliability — tool calls now timeout gracefully instead of hanging",
    ],
  },
  {
    version: "0.5.0",
    date: "9 Apr 2026",
    added: [
      "Chip Advisor — ask when to play your Bench Boost, Triple Captain, Free Hit, or Wildcard",
      "Double & blank gameweek detection — The Gaffer knows which GWs have DGWs and BGWs",
      "Player name tooltips — hover any player name to see team, position, and price",
    ],
    changed: ["Player search now covers all 825 FPL players (up from 400)"],
  },
  {
    version: "0.4.0",
    date: "7 Apr 2026",
    added: [
      "CloudWatch observability — every request and tool call is logged with latency",
      "EC2 User Data bootstrap — new instances configure themselves automatically",
      "Changelog — you're looking at it",
    ],
  },
  {
    version: "0.3.0",
    date: "6 Apr 2026",
    added: [
      "Live status during thinking — see what The Gaffer is doing while it works",
      "Bug report emails via Resend — reports now land reliably",
      "AWS Secrets Manager — secrets managed centrally, no manual server edits",
      "Daily RAG re-ingestion — player data refreshes every night at midnight UTC",
    ],
    changed: ["Removed SES; switched to Resend for email"],
  },
  {
    version: "0.2.0",
    date: "5 Apr 2026",
    added: [
      "SSE streaming — answers appear word by word in real time",
      "RAG pipeline — 1,129 FPL documents in Pinecone for historical context",
      "EC2 hosting at the-gaffer.io with HTTPS via Let's Encrypt",
      "Auto-deploy on merge to main via GitHub Actions",
      "FPL Team ID input with setup instructions",
      "Bug report form",
    ],
  },
  {
    version: "0.1.0",
    date: "5 Apr 2026",
    added: [
      "12 live FPL tools — squad, player stats, form, fixtures, standings, h2h, odds",
      "Claude tool-use loop with parallel execution",
      "React chat UI with session history",
      "Pinecone RAG for top 400 FPL players",
      "Verdict → Data → Reasoning answer structure",
    ],
  },
];
