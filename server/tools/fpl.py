"""
FPL tools — live data via the official FPL API.

Each public function fetches data from https://fantasy.premierleague.com/api and returns
a trimmed summary dict. Raw API responses are never passed to Claude directly —
they are too large and blow through token limits.

FPL API docs: https://fantasy.premierleague.com/api/bootstrap-static/
"""

import asyncio
import time
from typing import Any

import httpx

from server.config import settings

_FPL_BASE_URL = "https://fantasy.premierleague.com/api"

# Persistent client — one TCP connection pool, reused across all tool calls.
# Created lazily so tests can patch settings before the first call.
_fpl_client: httpx.AsyncClient | None = None


def _get_fpl_client() -> httpx.AsyncClient:
    global _fpl_client
    if _fpl_client is None or _fpl_client.is_closed:
        _fpl_client = httpx.AsyncClient(base_url=_FPL_BASE_URL, timeout=10.0)
    return _fpl_client


_SLOW_CACHE_TTL = 6 * 3600  # 6 hours — for data that updates at most once per gameweek
_MAX_CACHE_ENTRIES = 20  # safety cap; in practice we have ~2 keys
_MISSING = object()  # sentinel — distinguishes absent entry from empty-but-valid cached result
_slow_cache: dict[str, tuple[dict[str, Any], float]] = {}
# Initialised lazily inside a coroutine so the Lock is always bound to a running event loop.
# Creating asyncio.Lock() at import time raises DeprecationWarning in Python 3.10+ and
# fails in 3.12+ when no event loop exists yet.
_slow_cache_lock: asyncio.Lock | None = None


def _get_slow_cache_lock() -> asyncio.Lock:
    global _slow_cache_lock
    if _slow_cache_lock is None:
        _slow_cache_lock = asyncio.Lock()
    return _slow_cache_lock


def _cache_get(key: str) -> Any:
    """Return the cached result for key, or _MISSING sentinel if absent or expired."""
    entry = _slow_cache.get(key, _MISSING)
    if entry is _MISSING:
        return _MISSING
    result, ts = entry
    if time.monotonic() - ts >= _SLOW_CACHE_TTL:
        return _MISSING
    return result


def _cache_set(key: str, result: dict[str, Any]) -> None:
    # Blunt eviction: clear all entries when the cap is hit. Acceptable because
    # we only ever store ~2 keys; the cap exists purely as a safety net.
    if len(_slow_cache) >= _MAX_CACHE_ENTRIES:
        _slow_cache.clear()
    _slow_cache[key] = (result, time.monotonic())


def _find_team(teams: list[dict], name: str) -> dict | None:
    """Find an FPL team by name or short name (case-insensitive substring match)."""
    name_lower = name.lower()
    return next(
        (
            t
            for t in teams
            if name_lower in t["name"].lower() or name_lower in t["short_name"].lower()
        ),
        None,
    )


async def get_fixtures(next_n: int = 10) -> dict:
    """Fetch the next N Premier League fixtures from the FPL API."""
    client = _get_fpl_client()
    bootstrap = await _get_bootstrap()
    team_map = {t["id"]: t["name"] for t in bootstrap["teams"]}

    response = await client.get("/fixtures/")
    response.raise_for_status()
    all_fixtures = response.json()

    upcoming = [
        f for f in all_fixtures if not f.get("started", True) and f.get("event") is not None
    ]
    upcoming.sort(key=lambda f: f.get("kickoff_time") or "")

    fixtures = []
    for f in upcoming[:next_n]:
        fixtures.append(
            {
                "date": (f.get("kickoff_time") or "")[:10],
                "home": team_map.get(f.get("team_h"), ""),
                "away": team_map.get(f.get("team_a"), ""),
                "home_difficulty": f.get("team_h_difficulty"),
                "away_difficulty": f.get("team_a_difficulty"),
            }
        )
    return {"fixtures": fixtures}


async def _new_to_league_this_season(current_teams: list[str]) -> list[str] | None:
    """
    Clubs in this season's FPL bootstrap that were not in last season's teams table.
    Returns None when that can't be worked out (no DB, last season's teams not stored,
    or the diff looks wrong) — "unknown", which is not the same as "nobody was promoted".
    """
    from server.tools.db import execute as _db_execute

    sql = """
        SELECT t.name
        FROM teams t
        JOIN seasons prev ON t.season_id = prev.id
        JOIN seasons cur ON cur.is_current = TRUE
        WHERE prev.start_year = cur.start_year - 1
    """
    result = await _db_execute(sql)
    previous = {row["name"] for row in result.get("rows", [])}
    if len(previous) != len(current_teams):
        return None
    new_teams = sorted(set(current_teams) - previous)
    # Three clubs come up each season; more than that means names changed between seasons.
    if len(new_teams) > 3:
        return None
    return new_teams


async def get_standings() -> dict:
    """Compute current Premier League standings from FPL fixture data."""
    key = "standings"
    async with _get_slow_cache_lock():
        cached = _cache_get(key)
        if cached is not _MISSING:
            return cached  # type: ignore[return-value]

        bootstrap = await _get_bootstrap()
        team_map = {t["id"]: t["name"] for t in bootstrap["teams"]}

        client = _get_fpl_client()
        response = await client.get("/fixtures/")
        response.raise_for_status()
        all_fixtures = response.json()

        finished = [f for f in all_fixtures if f.get("finished")]

        # Accumulate W/D/L/GF/GA per team
        stats: dict[int, dict] = {}
        for tid in team_map:
            stats[tid] = {
                "played": 0,
                "won": 0,
                "drawn": 0,
                "lost": 0,
                "goals_for": 0,
                "goals_against": 0,
            }

        for f in finished:
            h = f.get("team_h")
            a = f.get("team_a")
            hg = f.get("team_h_score") or 0
            ag = f.get("team_a_score") or 0
            if h is None or a is None:
                continue
            for tid in (h, a):
                if tid not in stats:
                    stats[tid] = {
                        "played": 0,
                        "won": 0,
                        "drawn": 0,
                        "lost": 0,
                        "goals_for": 0,
                        "goals_against": 0,
                    }
            stats[h]["played"] += 1
            stats[a]["played"] += 1
            stats[h]["goals_for"] += hg
            stats[h]["goals_against"] += ag
            stats[a]["goals_for"] += ag
            stats[a]["goals_against"] += hg
            if hg > ag:
                stats[h]["won"] += 1
                stats[a]["lost"] += 1
            elif hg < ag:
                stats[a]["won"] += 1
                stats[h]["lost"] += 1
            else:
                stats[h]["drawn"] += 1
                stats[a]["drawn"] += 1

        rows = []
        for tid, s in stats.items():
            pts = s["won"] * 3 + s["drawn"]
            gd = s["goals_for"] - s["goals_against"]
            rows.append(
                {
                    "team": team_map.get(tid, str(tid)),
                    "played": s["played"],
                    "won": s["won"],
                    "drawn": s["drawn"],
                    "lost": s["lost"],
                    "goals_for": s["goals_for"],
                    "goals_against": s["goals_against"],
                    "goal_difference": gd,
                    "points": pts,
                }
            )

        rows.sort(key=lambda r: (-r["points"], -r["goal_difference"], -r["goals_for"]))
        for i, row in enumerate(rows, 1):
            row["rank"] = i

        result: dict[str, Any] = {"standings": rows}
        new_teams = await _new_to_league_this_season(list(team_map.values()))
        if new_teams is not None:
            result["new_to_league_this_season"] = new_teams
        _cache_set(key, result)
        return result


async def get_player_stats(player_name: str) -> dict:
    """Fetch current-season FPL stats for a player from the PostgreSQL database."""
    from server.tools.db import execute as _db_execute

    bootstrap = await _get_bootstrap()
    element = _find_player(bootstrap["elements"], player_name)
    if not element:
        return {"error": f"Player '{player_name}' not found in FPL data"}

    sql = """
        SELECT
            p.web_name,
            t.name AS team,
            p.position,
            ROUND(p.now_cost / 10.0, 1) AS price,
            p.total_points,
            p.minutes,
            p.goals_scored,
            p.assists,
            p.clean_sheets,
            p.goals_conceded,
            p.yellow_cards,
            p.red_cards,
            p.bonus,
            p.form,
            p.points_per_game,
            p.selected_by_percent,
            p.ict_index,
            ROUND(p.expected_goals::numeric, 2) AS xg,
            ROUND(p.expected_assists::numeric, 2) AS xa,
            ROUND(p.expected_goal_involvements::numeric, 2) AS xgi,
            p.status,
            p.news
        FROM players p
        JOIN seasons s ON p.season_id = s.id
        JOIN teams t ON p.team_fpl_id = t.fpl_id AND p.season_id = t.season_id
        WHERE s.is_current = TRUE
          AND p.fpl_id = $1
        LIMIT 1
    """
    result = await _db_execute(sql, (element["id"],))
    rows = result.get("rows", [])
    if not rows:
        return {"error": f"No stats found for '{player_name}' in current season"}
    return {"player_stats": rows[0]}


async def get_player_recent_form(player_name: str, last_n: int = 5) -> dict:
    """
    Fetch a player's recent FPL form — exact FPL points, minutes, goals, assists,
    clean sheets, and bonus per gameweek. Uses the FPL element-summary endpoint so
    all values are official FPL figures, not approximations.
    """
    bootstrap = await _get_bootstrap()
    team_map = {t["id"]: t["name"] for t in bootstrap["teams"]}

    element = _find_player(bootstrap["elements"], player_name)
    if not element:
        return {"error": f"Player '{player_name}' not found in FPL data"}

    client = _get_fpl_client()
    resp = await client.get(f"/element-summary/{element['id']}/")
    resp.raise_for_status()
    history = resp.json().get("history", [])

    recent = history[-last_n:] if len(history) >= last_n else history
    games = [
        {
            "round": gw.get("round"),
            "opponent": team_map.get(gw.get("opponent_team"), f"Team {gw.get('opponent_team')}"),
            "home_away": "H" if gw.get("was_home") else "A",
            "minutes": gw.get("minutes"),
            "goals": gw.get("goals_scored"),
            "assists": gw.get("assists"),
            "clean_sheet": bool(gw.get("clean_sheets")),
            "goals_conceded": gw.get("goals_conceded"),
            "yellow_cards": gw.get("yellow_cards"),
            "red_cards": gw.get("red_cards"),
            "bonus": gw.get("bonus"),
            "total_points": gw.get("total_points"),
        }
        for gw in recent
    ]
    return {
        "player": f"{element['first_name']} {element['second_name']}",
        "web_name": element["web_name"],
        "team": team_map.get(element["team"], ""),
        "recent_form": games,
    }


async def get_team_recent_fixtures(team_name: str, last_n: int = 5) -> dict:
    """Fetch a team's last N results in the Premier League."""
    bootstrap = await _get_bootstrap()
    team_map = {t["id"]: t["name"] for t in bootstrap["teams"]}

    team = _find_team(bootstrap["teams"], team_name)
    if not team:
        return {"error": f"Team '{team_name}' not found in FPL data"}
    fpl_team_id = team["id"]

    client = _get_fpl_client()
    response = await client.get("/fixtures/")
    response.raise_for_status()
    all_fixtures = response.json()

    finished = [
        f
        for f in all_fixtures
        if f.get("finished") and (f.get("team_h") == fpl_team_id or f.get("team_a") == fpl_team_id)
    ]
    finished.sort(key=lambda f: f.get("kickoff_time") or "", reverse=True)

    fixtures = []
    for f in finished[:last_n]:
        h = f.get("team_h")
        a = f.get("team_a")
        hg = f.get("team_h_score")
        ag = f.get("team_a_score")
        fixtures.append(
            {
                "date": (f.get("kickoff_time") or "")[:10],
                "home": team_map.get(h, ""),
                "away": team_map.get(a, ""),
                "home_goals": hg,
                "away_goals": ag,
                "home_winner": (hg is not None and ag is not None and hg > ag),
                "away_winner": (hg is not None and ag is not None and ag > hg),
            }
        )
    return {"recent_fixtures": fixtures}


async def get_head_to_head(team1_name: str, team2_name: str, last_n: int = 5) -> dict:
    """Fetch head-to-head results between two teams."""
    bootstrap = await _get_bootstrap()
    team_map = {t["id"]: t["name"] for t in bootstrap["teams"]}

    team1 = _find_team(bootstrap["teams"], team1_name)
    if not team1:
        return {"error": f"Team '{team1_name}' not found in FPL data"}
    team2 = _find_team(bootstrap["teams"], team2_name)
    if not team2:
        return {"error": f"Team '{team2_name}' not found in FPL data"}

    id1, id2 = team1["id"], team2["id"]

    client = _get_fpl_client()
    response = await client.get("/fixtures/")
    response.raise_for_status()
    all_fixtures = response.json()

    h2h = [
        f
        for f in all_fixtures
        if f.get("finished")
        and (
            (f.get("team_h") == id1 and f.get("team_a") == id2)
            or (f.get("team_h") == id2 and f.get("team_a") == id1)
        )
    ]
    h2h.sort(key=lambda f: f.get("kickoff_time") or "", reverse=True)

    fixtures = []
    for f in h2h[:last_n]:
        h = f.get("team_h")
        a = f.get("team_a")
        hg = f.get("team_h_score")
        ag = f.get("team_a_score")
        fixtures.append(
            {
                "date": (f.get("kickoff_time") or "")[:10],
                "home": team_map.get(h, ""),
                "away": team_map.get(a, ""),
                "home_goals": hg,
                "away_goals": ag,
                "home_winner": (hg is not None and ag is not None and hg > ag),
                "away_winner": (hg is not None and ag is not None and ag > hg),
            }
        )
    return {"h2h": fixtures}


async def get_team_all_fixtures(team_name: str, next_n: int = 7) -> dict:
    """
    Fetch a team's next N Premier League fixtures.
    Use this to assess fixture congestion and verify double or blank gameweeks.
    """
    bootstrap = await _get_bootstrap()
    team_map = {t["id"]: t["name"] for t in bootstrap["teams"]}

    team = _find_team(bootstrap["teams"], team_name)
    if not team:
        return {"error": f"Team '{team_name}' not found in FPL data"}
    fpl_team_id = team["id"]

    client = _get_fpl_client()
    response = await client.get("/fixtures/")
    response.raise_for_status()
    all_fixtures = response.json()

    upcoming = [
        f
        for f in all_fixtures
        if not f.get("started", True)
        and f.get("event") is not None
        and (f.get("team_h") == fpl_team_id or f.get("team_a") == fpl_team_id)
    ]
    upcoming.sort(key=lambda f: f.get("kickoff_time") or "")

    fixtures = []
    for f in upcoming[:next_n]:
        h = f.get("team_h")
        a = f.get("team_a")
        is_home = h == fpl_team_id
        fixtures.append(
            {
                "date": (f.get("kickoff_time") or "")[:10],
                "competition": "Premier League",
                "home": team_map.get(h, ""),
                "away": team_map.get(a, ""),
                "difficulty": f.get("team_h_difficulty") if is_home else f.get("team_a_difficulty"),
            }
        )
    return {"all_fixtures": fixtures}


async def get_player_vs_opponent(player_name: str, opponent_name: str, last_n: int = 5) -> dict:
    """
    Fetch a player's FPL stats in past games against a specific opponent using
    the PostgreSQL historical database. Returns exact FPL figures: points, bonus,
    clean sheets, goals, assists, minutes per fixture.
    """
    from server.tools.db import execute as _db_execute

    bootstrap = await _get_bootstrap()

    element = _find_player(bootstrap["elements"], player_name)
    if not element:
        return {"error": f"Player '{player_name}' not found in FPL data"}

    opp_lower = opponent_name.lower()
    opp_team = None
    for t in bootstrap["teams"]:
        if opp_lower in t["name"].lower() or opp_lower in t["short_name"].lower():
            opp_team = t
            break

    if not opp_team:
        return {"error": f"Team '{opponent_name}' not found in FPL data"}

    last_n = max(1, min(int(last_n), 20))

    # Join through players/teams by name within each season rather than by ID.
    # The backfill (API-Sports) and current season (FPL API) use different ID systems,
    # so filtering on player_fpl_id / opponent_team_fpl_id directly only returns
    # current-season rows. Name-based joining works across all ID systems.
    player_pattern = f"%{element['web_name']}%"
    opp_pattern = f"%{opp_team['name']}%"
    sql = """
        SELECT
            s.label AS season,
            s.start_year,
            g.gw_number,
            CASE WHEN g.was_home THEN 'H' ELSE 'A' END AS home_away,
            g.minutes,
            g.goals_scored,
            g.assists,
            g.clean_sheets,
            g.goals_conceded,
            g.bonus,
            g.total_points,
            ROUND(g.expected_goals::numeric, 2) AS xg,
            ROUND(g.expected_assists::numeric, 2) AS xa,
            g.starts
        FROM gw_player_stats g
        JOIN seasons s ON g.season_id = s.id
        JOIN players p ON p.season_id = g.season_id AND p.fpl_id = g.player_fpl_id
        JOIN teams opp ON opp.season_id = g.season_id AND opp.fpl_id = g.opponent_team_fpl_id
        WHERE (p.web_name ILIKE $1 OR (p.first_name || ' ' || p.second_name) ILIKE $1)
          AND (opp.name ILIKE $2 OR opp.short_name ILIKE $2)
        ORDER BY s.start_year DESC, g.gw_number DESC
        LIMIT $3
    """
    result = await _db_execute(sql, (player_pattern, opp_pattern, last_n))
    return {
        "player": f"{element['first_name']} {element['second_name']}",
        "opponent": opp_team["name"],
        "games": result.get("rows", []),
        "row_count": result.get("row_count", 0),
    }


async def get_my_fpl_team(team_id_override: int | None = None) -> dict:
    """
    Fetch the user's current FPL squad and active chip from the official FPL API.
    Returns player names, positions, selling price, and captain/vice-captain picks.
    team_id_override takes precedence over the FPL_TEAM_ID env var.
    """
    team_id = team_id_override or settings.fpl_team_id
    if not team_id:
        return {"error": "FPL_TEAM_ID is not set in config."}

    client = _get_fpl_client()
    bootstrap_data = await _get_bootstrap()

    # Find the current gameweek
    current_gw = next(
        (e["id"] for e in bootstrap_data["events"] if e["is_current"]),
        None,
    )
    if not current_gw:
        # Fall back to next gameweek if between gameweeks
        current_gw = next(
            (e["id"] for e in bootstrap_data["events"] if e["is_next"]),
            1,
        )

    # Build player ID → enriched map
    position_map = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}
    team_map = {t["id"]: t["name"] for t in bootstrap_data["teams"]}
    player_map = {
        p["id"]: {
            "name": f"{p['first_name']} {p['second_name']}",
            "web_name": p.get("web_name"),
            "team": team_map.get(p["team"], ""),
            "position": position_map.get(p["element_type"], ""),
            "now_cost": p.get("now_cost", 0) / 10,
            "event_points": p.get("event_points", 0),
            "total_points": p.get("total_points", 0),
            "points_per_game": p.get("points_per_game", "0"),
            "form": p.get("form", "0"),
            "minutes": p.get("minutes", 0),
            "status": p.get("status"),  # a=available d=doubtful i=injured s=suspended
            "news": p.get("news") or None,
            "chance_of_playing_this_round": p.get("chance_of_playing_this_round"),
            "chance_of_playing_next_round": p.get("chance_of_playing_next_round"),
            "selected_by_percent": p.get("selected_by_percent"),
            "transfers_in_event": p.get("transfers_in_event", 0),
            "transfers_out_event": p.get("transfers_out_event", 0),
            "expected_goals": p.get("expected_goals"),
            "expected_assists": p.get("expected_assists"),
            "expected_goal_involvements": p.get("expected_goal_involvements"),
            "ict_index": p.get("ict_index"),
        }
        for p in bootstrap_data["elements"]
    }

    # Fetch picks and entry info concurrently
    picks_resp, entry_resp = await asyncio.gather(
        client.get(f"/entry/{team_id}/event/{current_gw}/picks/"),
        client.get(f"/entry/{team_id}/"),
    )
    picks_resp.raise_for_status()
    entry_resp.raise_for_status()
    picks_data = picks_resp.json()
    entry_data = entry_resp.json()

    # The user's own classic leagues. FPL marks system leagues (Overall, country, club,
    # "Gameweek 1") "s" and private ones "x"; keep everything that isn't a system league.
    my_leagues = [
        {
            "id": lg["id"],
            "name": lg["name"],
            "entry_rank": lg.get("entry_rank"),
            "entry_last_rank": lg.get("entry_last_rank"),
        }
        for lg in entry_data.get("leagues", {}).get("classic", [])
        if lg.get("league_type") != "s"
    ]

    entry_history = picks_data.get("entry_history", {})

    squad = []
    for pick in picks_data.get("picks", []):
        pid = pick["element"]
        info = player_map.get(pid, {})
        squad.append(
            {
                "id": pid,
                "name": info.get("name"),
                "web_name": info.get("web_name"),
                "team": info.get("team"),
                "position": info.get("position"),
                "selling_price": pick.get("selling_price", 0) / 10,
                "now_cost": info.get("now_cost"),
                "multiplier": pick.get("multiplier"),  # 2=captain, 3=TC, 0=benched
                "is_captain": pick.get("is_captain"),
                "is_vice_captain": pick.get("is_vice_captain"),
                "event_points": info.get("event_points"),
                "total_points": info.get("total_points"),
                "points_per_game": info.get("points_per_game"),
                "form": info.get("form"),
                "minutes": info.get("minutes"),
                "status": info.get("status"),
                "news": info.get("news"),
                "chance_of_playing_this_round": info.get("chance_of_playing_this_round"),
                "selected_by_percent": info.get("selected_by_percent"),
                "transfers_in_event": info.get("transfers_in_event"),
                "transfers_out_event": info.get("transfers_out_event"),
                "expected_goals": info.get("expected_goals"),
                "expected_assists": info.get("expected_assists"),
                "expected_goal_involvements": info.get("expected_goal_involvements"),
                "ict_index": info.get("ict_index"),
            }
        )

    active_chip = picks_data.get("active_chip")

    result: dict = {
        "gameweek": current_gw,
        "active_chip": active_chip,
        "itb": entry_history.get("bank", 0) / 10,
        "squad_value": entry_history.get("value", 0) / 10,
        "transfers_made_this_gw": entry_history.get("event_transfers", 0),
        "transfers_cost_this_gw": entry_history.get("event_transfers_cost", 0),
        "squad": squad,
        "my_leagues": my_leagues,
    }

    # Free Hit is active: the current squad is temporary. Fetch GW-1 picks so
    # Claude can advise on transfers against the squad that will be restored.
    if active_chip == "freehit" and current_gw > 1:
        try:
            orig_resp = await client.get(f"/entry/{team_id}/event/{current_gw - 1}/picks/")
            orig_resp.raise_for_status()
            orig_data = orig_resp.json()
            orig_squad = []
            for pick in orig_data.get("picks", []):
                pid = pick["element"]
                info = player_map.get(pid, {})
                orig_squad.append(
                    {
                        "id": pid,
                        "name": info.get("name"),
                        "web_name": info.get("web_name"),
                        "team": info.get("team"),
                        "position": info.get("position"),
                        "selling_price": pick.get("selling_price", 0) / 10,
                        "now_cost": info.get("now_cost"),
                        "multiplier": pick.get("multiplier"),
                        "is_captain": pick.get("is_captain"),
                        "is_vice_captain": pick.get("is_vice_captain"),
                        "total_points": info.get("total_points"),
                        "form": info.get("form"),
                        "status": info.get("status"),
                        "news": info.get("news"),
                        "expected_goal_involvements": info.get("expected_goal_involvements"),
                        "ict_index": info.get("ict_index"),
                    }
                )
            orig_history = orig_data.get("entry_history", {})
            result["free_hit_note"] = (
                f"Free Hit is active in GW{current_gw}. The squad above is the temporary "
                f"Free Hit squad. Your original squad (restored after GW{current_gw}) is "
                f"in original_squad. Use original_squad for transfer planning."
            )
            result["original_squad"] = orig_squad
            result["original_itb"] = orig_history.get("bank", 0) / 10
        except Exception:
            result["free_hit_note"] = (
                f"Free Hit is active in GW{current_gw}. Could not fetch original squad "
                f"from GW{current_gw - 1} — ask the user to list their original players."
            )

    return result


_POSITION_MAP = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}
_POSITION_IDS = {"GKP": 1, "DEF": 2, "MID": 3, "FWD": 4}


def _find_player(elements: list[dict], name: str) -> dict | None:
    """Find a player in the bootstrap elements list by name.

    Match priority (stops at first hit):
      1. Exact web_name match (case-insensitive) — "Son" → Son Heung-min, not Johnson
      2. Exact full-name match (case-insensitive)
      3. web_name starts-with match
      4. Substring match in web_name or full name (last resort)
    """
    q = name.strip().lower()
    for p in elements:
        if p["web_name"].lower() == q:
            return p
    full_name = lambda p: f"{p['first_name']} {p['second_name']}".lower()  # noqa: E731
    for p in elements:
        if full_name(p) == q:
            return p
    for p in elements:
        if p["web_name"].lower().startswith(q):
            return p
    for p in elements:
        if q in p["web_name"].lower() or q in full_name(p):
            return p
    return None


# ── Bootstrap cache (prices/positions from live FPL API) ──────────────────────
import time as _time  # noqa: E402

_bootstrap_cache: dict | None = None
_bootstrap_ts: float = 0
_BOOTSTRAP_TTL = 3600  # 1 hour


async def _get_bootstrap(max_age: float = _BOOTSTRAP_TTL) -> dict:
    global _bootstrap_cache, _bootstrap_ts
    if _bootstrap_cache is None or _time.monotonic() - _bootstrap_ts > max_age:
        r = await _get_fpl_client().get("/bootstrap-static/")
        r.raise_for_status()
        _bootstrap_cache = r.json()
        _bootstrap_ts = _time.monotonic()
    return _bootstrap_cache


async def search_players_by_criteria(
    position: str | None = None,
    max_price: float | None = None,
    min_price: float | None = None,
    top_n: int = 10,
) -> dict:
    """Search FPL players by position and/or price using live FPL data."""
    data = await _get_bootstrap()
    elements = data.get("elements", [])
    teams = {t["id"]: t["short_name"] for t in data.get("teams", [])}

    results = []
    for p in elements:
        price = p["now_cost"] / 10
        pos_id = p.get("element_type")

        if position and _POSITION_IDS.get(position.upper()) != pos_id:
            continue
        if max_price is not None and price > max_price:
            continue
        if min_price is not None and price < min_price:
            continue

        results.append(
            {
                "name": p["web_name"],
                "team": teams.get(p["team"], ""),
                "position": _POSITION_MAP.get(pos_id, ""),
                "price": price,
                "total_points": p.get("total_points", 0),
                "event_points": p.get("event_points", 0),
                "points_per_game": p.get("points_per_game", "0.0"),
                "form": p.get("form", "0.0"),
                "minutes": p.get("minutes", 0),
                "goals_scored": p.get("goals_scored", 0),
                "assists": p.get("assists", 0),
                "clean_sheets": p.get("clean_sheets", 0),
                "bonus": p.get("bonus", 0),
                "saves": p.get("saves", 0),
                "expected_goals": p.get("expected_goals"),
                "expected_assists": p.get("expected_assists"),
                "expected_goal_involvements": p.get("expected_goal_involvements"),
                "ict_index": p.get("ict_index"),
                "selected_by_percent": p.get("selected_by_percent", "0.0"),
                "transfers_in_event": p.get("transfers_in_event", 0),
                "transfers_out_event": p.get("transfers_out_event", 0),
                "status": p.get("status"),
                "news": p.get("news") or None,
                "chance_of_playing_this_round": p.get("chance_of_playing_this_round"),
            }
        )

    # Sort by form descending — transfer recommendations need in-form players first,
    # not season-long accumulators who may have gone cold.
    results.sort(key=lambda x: float(x["form"] or 0), reverse=True)
    return {"players": results[:top_n], "total_found": len(results)}


async def get_chip_status(team_id_override: int | None = None) -> dict:
    """
    Return which FPL chips the user has already used and which are still available.
    Uses /api/entry/{team_id}/history/ for chip history and bootstrap for current GW.
    """
    team_id = team_id_override or settings.fpl_team_id
    if not team_id:
        return {"error": "FPL_TEAM_ID is not set in config."}

    client = _get_fpl_client()
    bootstrap_data = await _get_bootstrap()

    history_resp = await client.get(f"/entry/{team_id}/history/")
    history_resp.raise_for_status()
    history_data = history_resp.json()

    current_gw = next(
        (e["id"] for e in bootstrap_data["events"] if e["is_current"]),
        next((e["id"] for e in bootstrap_data["events"] if e["is_next"]), 1),
    )

    all_chips = history_data.get("chips", [])

    # Wildcard: one per half-season (GW1-19 = first half, GW20-38 = second half)
    all_wc = [c for c in all_chips if c["name"] == "wildcard"]
    wc1_used = next((c["event"] for c in all_wc if c["event"] <= 19), None)
    wc2_used = next((c["event"] for c in all_wc if c["event"] >= 20), None)

    # TC, Bench Boost, Free Hit reset after GW19 in the 2024/25 season.
    # A chip is only considered spent if it was used in GW20+ (post-reset).
    # Uses before the reset are preserved for display but don't block availability.
    _RESET_GW = 19

    def _chip_status(api_name: str) -> dict:
        uses = [c["event"] for c in all_chips if c["name"] == api_name]
        pre_reset = [gw for gw in uses if gw <= _RESET_GW]
        post_reset = [gw for gw in uses if gw > _RESET_GW]
        if current_gw > _RESET_GW:
            # Only post-reset use counts as spending the chip
            available = len(post_reset) == 0
            used_in_gw = post_reset[0] if post_reset else None
        else:
            available = len(uses) == 0
            used_in_gw = uses[0] if uses else None
        result: dict = {"available": available, "used_in_gw": used_in_gw}
        if pre_reset and current_gw > _RESET_GW:
            result["used_pre_reset_in_gw"] = pre_reset[0]
        return result

    chips = {
        "wildcard_1": {
            "available": wc1_used is None and current_gw <= 19,
            "used_in_gw": wc1_used,
            "window": "GW1–19",
        },
        "wildcard_2": {
            "available": wc2_used is None and current_gw >= 20,
            "used_in_gw": wc2_used,
            "window": "GW20–38",
        },
        "triple_captain": _chip_status("3xc"),
        "bench_boost": _chip_status("bboost"),
        "free_hit": _chip_status("freehit"),
    }

    return {"current_gameweek": current_gw, "chips": chips}


async def get_gameweek_schedule(next_n: int = 8) -> dict:
    """
    Return the upcoming N gameweeks with fixture counts per team.
    Flags double gameweeks (team plays twice) and blank gameweeks (team doesn't play).
    """
    key = f"gameweek_schedule_{next_n}"
    async with _get_slow_cache_lock():
        cached = _cache_get(key)
        if cached is not _MISSING:
            return cached  # type: ignore[return-value]

        data = await _get_bootstrap()
        events = data.get("events", [])
        team_map = {t["id"]: t["short_name"] for t in data.get("teams", [])}

        current_gw = next((e["id"] for e in events if e["is_current"]), None)
        next_gw = next((e["id"] for e in events if e["is_next"]), None)
        start_gw = current_gw or next_gw or 1
        upcoming = [e for e in events if e["id"] >= start_gw][:next_n]

        fixtures_resp = await _get_fpl_client().get("/fixtures/")
        fixtures_resp.raise_for_status()
        all_fixtures = fixtures_resp.json()

        fixtures_by_gw: dict[int, list] = {}
        for f in all_fixtures:
            gw = f.get("event")
            if gw is None:
                continue
            fixtures_by_gw.setdefault(gw, []).append(f)

        schedule = []
        all_team_ids = set(team_map.keys())

        for event in upcoming:
            gw_id = event["id"]
            gw_fixtures = fixtures_by_gw.get(gw_id, [])

            team_fixture_count: dict[int, int] = {}
            gw_fixture_list = []
            for f in gw_fixtures:
                h = f.get("team_h")
                a = f.get("team_a")
                if h:
                    team_fixture_count[h] = team_fixture_count.get(h, 0) + 1
                if a:
                    team_fixture_count[a] = team_fixture_count.get(a, 0) + 1
                gw_fixture_list.append(
                    {
                        "home": team_map.get(h, "?"),
                        "away": team_map.get(a, "?"),
                        "home_difficulty": f.get("team_h_difficulty"),
                        "away_difficulty": f.get("team_a_difficulty"),
                    }
                )

            double_gw_teams = [team_map[tid] for tid, cnt in team_fixture_count.items() if cnt >= 2]
            # Only flag blanks when the GW has fixtures assigned — if no fixtures exist yet
            # the GW is simply unscheduled, not a genuine blank gameweek.
            blank_gw_teams = (
                [team_map[tid] for tid in all_team_ids if team_fixture_count.get(tid, 0) == 0]
                if gw_fixtures
                else []
            )

            entry: dict = {
                "gameweek": gw_id,
                "deadline": event.get("deadline_time", "")[:16],
                "fixtures": gw_fixture_list,
                "double_gameweek_teams": sorted(double_gw_teams),
                "blank_gameweek_teams": sorted(blank_gw_teams),
                "is_double_gw": len(double_gw_teams) > 0,
                "is_blank_gw": len(blank_gw_teams) > 0,
            }
            # Rearranged fixtures are held at event=null until officially confirmed,
            # so blank_gw_teams can contain false positives. Attach a warning inline
            # so Claude sees it adjacent to the data and knows to verify.
            if blank_gw_teams:
                entry["blank_gw_warning"] = (
                    "UNVERIFIED — the FPL API holds rearranged fixtures at event=null, "
                    "so these teams may have a fixture not counted here. "
                    "You MUST call get_team_all_fixtures for every team listed in "
                    "blank_gameweek_teams before reporting them as blank."
                )
            schedule.append(entry)

        result = {"gameweek_schedule": schedule}
        _cache_set(key, result)
        return result


# Last gameweek of the first chip half; TC/BB/FH unused by then are lost at the reset.
_CHIP_RESET_GW = 19
_LAST_GW = 38


def _fixture_ease(difficulty: int | None) -> float:
    """FDR 3 = 1.0; easier fixtures weigh more, harder less."""
    return (6 - difficulty) / 3 if difficulty else 1.0


def _availability(player: dict, first_gw: bool) -> float:
    status = player.get("status")
    if status in ("i", "s", "u"):
        return 0.0
    chance = player.get("chance_of_playing_this_round")
    if status == "d" and first_gw and chance is not None:
        return chance / 100
    return 1.0


def _gw_chip_metrics(
    squad: list[dict], team_ids: dict[str, int], gw_fixtures: list[dict], first_gw: bool
) -> dict:
    """Score one gameweek for TC / BB / FH from the squad's fixtures that week."""
    difficulties: dict[int, list] = {}
    for f in gw_fixtures:
        difficulties.setdefault(f["team_h"], []).append(f.get("team_h_difficulty"))
        difficulties.setdefault(f["team_a"], []).append(f.get("team_a_difficulty"))

    rows = []
    for p in squad:
        diffs = difficulties.get(team_ids.get(p.get("team") or ""), [])
        ppg = float(p.get("points_per_game") or 0)
        score = ppg * sum(_fixture_ease(d) for d in diffs) * _availability(p, first_gw)
        rows.append(
            {
                "name": p.get("web_name") or p.get("name"),
                "fixtures": len(diffs),
                "benched": p.get("multiplier") == 0,
                "score": round(score, 2),
            }
        )

    best = max(rows, key=lambda r: r["score"], default=None)
    return {
        "bench_boost_score": round(sum(r["score"] for r in rows if r["benched"]), 2),
        "triple_captain_score": best["score"] if best else 0,
        "triple_captain_pick": best["name"] if best else None,
        "free_hit_score": sum(1 for r in rows if not r["benched"] and r["fixtures"] == 0),
        "double_gw_players": [r["name"] for r in rows if r["fixtures"] >= 2],
        "blank_gw_starters": [r["name"] for r in rows if not r["benched"] and r["fixtures"] == 0],
    }


async def plan_chips(team_id_override: int | None = None) -> dict:
    """
    Rank the remaining gameweeks in the current chip window for the user's available
    Triple Captain, Bench Boost and Free Hit, from their current squad's fixtures.
    """
    squad_data, chip_data = await asyncio.gather(
        get_my_fpl_team(team_id_override), get_chip_status(team_id_override)
    )
    for data in (squad_data, chip_data):
        if "error" in data:
            return data

    bootstrap = await _get_bootstrap()
    events = bootstrap["events"]
    team_ids = {t["name"]: t["id"] for t in bootstrap["teams"]}
    upcoming = [e["id"] for e in events if not e.get("finished")]
    if not upcoming:
        return {"error": "No gameweeks left this season."}
    window_end = _CHIP_RESET_GW if upcoming[0] <= _CHIP_RESET_GW else _LAST_GW
    horizon = [gw for gw in upcoming if gw <= window_end]

    fixtures_resp = await _get_fpl_client().get("/fixtures/")
    fixtures_resp.raise_for_status()
    fixtures_by_gw: dict[int, list] = {}
    for f in fixtures_resp.json():
        if f.get("event") is not None:
            fixtures_by_gw.setdefault(f["event"], []).append(f)

    # Free Hit active: the visible squad is temporary, plan from the one that returns.
    squad = squad_data.get("original_squad") or squad_data["squad"]
    gameweeks = {
        gw: {
            "gameweek": gw,
            **_gw_chip_metrics(squad, team_ids, fixtures_by_gw[gw], gw == horizon[0]),
        }
        for gw in horizon
        if gw in fixtures_by_gw
    }

    chips_in = chip_data["chips"]
    score_keys = {
        "triple_captain": "triple_captain_score",
        "bench_boost": "bench_boost_score",
        "free_hit": "free_hit_score",
    }
    chips: dict[str, dict] = {}
    for chip, key in score_keys.items():
        status = chips_in[chip]
        if not status["available"]:
            chips[chip] = {"available": False, "used_in_gw": status["used_in_gw"]}
            continue
        ranked = sorted(gameweeks.values(), key=lambda g: g[key], reverse=True)
        chips[chip] = {
            "available": True,
            "must_use_by_gw": window_end,
            "best_gameweeks": [{"gameweek": g["gameweek"], "score": g[key]} for g in ranked[:3]],
        }

    return {
        "current_gameweek": chip_data["current_gameweek"],
        "window": {"from": horizon[0], "to": window_end},
        "chips": chips,
        "gameweeks": list(gameweeks.values()),
        "method": (
            "Scores use the CURRENT squad only: points-per-game x number of fixtures x "
            "fixture ease x availability. Bench Boost sums the current bench; Triple "
            "Captain is the best single player; Free Hit counts starters with no fixture. "
            "Higher is better. Fixtures the FPL API holds at event=null (rearranged) are "
            "missing, so verify any double or blank with get_team_all_fixtures. Treat as "
            "a ranking to sanity-check, not a guarantee: squad changes before the chosen "
            "gameweek shift the numbers."
        ),
    }


# Multi-gameweek transfer planner
_MAX_FREE_TRANSFERS = 5  # most free transfers a manager can bank
_HIT_COST = 4
# Projections are noisy, so a hit is only planned when it clears its cost by this margin.
# Reported costs stay at the real 4 points.
_HIT_MARGIN = 2.0
_MIN_MOVE_GAIN = 2.0  # a move must project at least this much over the horizon to be planned
_MOVE_POOL = 5  # best non-overlapping moves the timing search chooses from
_MAX_PER_CLUB = 3
_PLANNER_HORIZON = (2, 8)
# Outfield bench players come on now and then; a benched keeper almost never plays.
_BENCH_WEIGHT = 0.3
_FORM_KEEP = 8.0  # the prompt's FORM RESPECT rule: never sell a fit player above this form
_MIN_MINUTES_SHARE = 0.4  # transfer targets need this share of possible minutes so far


def _estimate_free_transfers(history: dict) -> int:
    """
    Free transfers for the next deadline, replayed from the manager's GW history.
    The entry GW is unlimited; afterwards +1 a week, unused ones roll over (max 5),
    and a Wildcard or Free Hit week keeps the count unchanged. Transfers already
    made for the next deadline are not public, so this is an upper bound.
    """
    chip_gws = {
        c["event"] for c in history.get("chips", []) if c.get("name") in ("wildcard", "freehit")
    }
    weeks = sorted(history.get("current", []), key=lambda w: w["event"])
    ft = 0
    for i, week in enumerate(weeks):
        if i == 0:
            ft = 1
        elif week["event"] in chip_gws:
            continue
        else:
            ft = min(_MAX_FREE_TRANSFERS, max(0, ft - week.get("event_transfers", 0)) + 1)
    return max(ft, 1)


def _planner_availability(player: dict, gw_index: int) -> float:
    """Chance of playing: FPL's percentage for the next GW, then fit or out."""
    status = player.get("status")
    chance = player.get("chance_of_playing_next_round")
    if gw_index == 0 and chance is not None:
        return chance / 100
    return 1.0 if status in ("a", "d") else 0.0


def _projected_points(
    player: dict, horizon: list[int], difficulties: dict[int, dict[int, list]]
) -> list[float]:
    """Per-GW projection: (ppg + form) / 2 x sum of fixture ease x availability."""
    base = (float(player.get("points_per_game") or 0) + float(player.get("form") or 0)) / 2
    return [
        round(
            base
            * sum(_fixture_ease(d) for d in difficulties.get(gw, {}).get(player["team"], []))
            * _planner_availability(player, i),
            2,
        )
        for i, gw in enumerate(horizon)
    ]


def _move_fits(moves: list[dict], bank: float, club_counts: dict[int, int]) -> bool:
    """Budget and 3-per-club checks with every move in `moves` made."""
    counts = dict(club_counts)
    for m in moves:
        bank += m["sell"] - m["buy"]
        counts[m["out_team"]] -= 1
        counts[m["in_team"]] = counts.get(m["in_team"], 0) + 1
    return bank >= -1e-9 and all(c <= _MAX_PER_CLUB for c in counts.values())


def _best_schedule(
    pool: list[dict], horizon: list[int], free_transfers: int, bank: float, clubs: dict[int, int]
) -> tuple[float, list[int]]:
    """
    Choose which pool moves to make before each deadline. Exhaustive over subsets of the
    pool (at most 2^5) per GW, keyed on (moves done, free transfers banked).
    Returns (best score, mask of moves newly made per GW).
    """
    n = len(pool)
    fits = {
        mask: _move_fits([pool[i] for i in range(n) if mask >> i & 1], bank, clubs)
        for mask in range(1 << n)
    }

    def gain_from(move: dict, idx: int) -> float:
        return sum(move["gains"][idx:])

    # state (done_mask, ft) -> (score, plan)
    states: dict[tuple[int, int], tuple[float, list[int]]] = {(0, free_transfers): (0.0, [])}
    for idx in range(len(horizon)):
        nxt: dict[tuple[int, int], tuple[float, list[int]]] = {}
        for (done, ft), (score, plan) in states.items():
            remaining = [i for i in range(n) if not done >> i & 1]
            for sub in range(1 << len(remaining)):
                new = 0
                for j, i in enumerate(remaining):
                    if sub >> j & 1:
                        new |= 1 << i
                if not fits[done | new]:
                    continue
                k = bin(new).count("1")
                hits = max(0, k - ft)
                value = sum(gain_from(pool[i], idx) for i in range(n) if new >> i & 1)
                value -= hits * (_HIT_COST + _HIT_MARGIN)
                next_ft = min(_MAX_FREE_TRANSFERS, max(0, ft - k) + 1)
                key = (done | new, next_ft)
                cand = (score + value, plan + [new])
                if key not in nxt or cand[0] > nxt[key][0]:
                    nxt[key] = cand
        states = nxt
    return max(states.values(), key=lambda s: s[0])


async def plan_transfers(
    gameweeks: int = 5,
    free_transfers: int | None = None,
    team_id_override: int | None = None,
) -> dict:
    """
    Plan transfers across the next few gameweeks for the user's squad: which moves to
    make, in which gameweek, and whether a points hit is worth it, using free transfers,
    fixtures (FDR, doubles, blanks), form and availability.
    """
    team_id = team_id_override or settings.fpl_team_id
    if not team_id:
        return {"error": "FPL_TEAM_ID is not set in config."}
    gameweeks = max(_PLANNER_HORIZON[0], min(_PLANNER_HORIZON[1], int(gameweeks)))

    squad_data = await get_my_fpl_team(team_id_override)
    if "error" in squad_data:
        return squad_data

    client = _get_fpl_client()
    bootstrap = await _get_bootstrap()
    history_resp, fixtures_resp = await asyncio.gather(
        client.get(f"/entry/{team_id}/history/"), client.get("/fixtures/")
    )
    history_resp.raise_for_status()
    fixtures_resp.raise_for_status()

    events = bootstrap["events"]
    next_gw = next((e["id"] for e in events if e.get("is_next")), None)
    if next_gw is None:
        return {"error": "No upcoming gameweek — the season is over."}
    horizon = [e["id"] for e in events if next_gw <= e["id"] < next_gw + gameweeks]

    difficulties: dict[int, dict[int, list]] = {}
    for f in fixtures_resp.json():
        gw = f.get("event")
        if gw in horizon:
            by_team = difficulties.setdefault(gw, {})
            by_team.setdefault(f["team_h"], []).append(f.get("team_h_difficulty"))
            by_team.setdefault(f["team_a"], []).append(f.get("team_a_difficulty"))

    if free_transfers is None:
        ft = _estimate_free_transfers(history_resp.json())
        ft_source = "estimated from transfer history"
    else:
        ft = max(0, min(_MAX_FREE_TRANSFERS, int(free_transfers)))
        ft_source = "given by the user"

    elements = {p["id"]: p for p in bootstrap["elements"]}
    short = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    # Free Hit active: plan from the squad that returns afterwards.
    squad = squad_data.get("original_squad") or squad_data["squad"]
    bank = squad_data.get("original_itb", squad_data.get("itb", 0))
    owned = {p.get("id") for p in squad}
    clubs: dict[int, int] = {}
    for p in squad:
        el = elements.get(p.get("id"))
        if el:
            clubs[el["team"]] = clubs.get(el["team"], 0) + 1

    finished = sum(1 for e in events if e.get("finished"))
    min_minutes = finished * 90 * _MIN_MINUTES_SHARE
    targets = [
        el
        for el in elements.values()
        if el["id"] not in owned and el.get("status") == "a" and el.get("minutes", 0) >= min_minutes
    ]
    target_proj = {el["id"]: _projected_points(el, horizon, difficulties) for el in targets}

    moves = []
    for p in squad:
        out = elements.get(p.get("id"))
        if not out:
            continue
        if out.get("status") == "a" and float(out.get("form") or 0) >= _FORM_KEEP:
            continue
        benched = p.get("multiplier") == 0
        weight = (0.0 if out["element_type"] == 1 else _BENCH_WEIGHT) if benched else 1.0
        if weight == 0:
            continue
        out_proj = _projected_points(out, horizon, difficulties)
        sell = p.get("selling_price", out["now_cost"] / 10)
        for el in targets:
            if el["element_type"] != out["element_type"] or el["now_cost"] / 10 > sell + bank:
                continue
            gains = [round(weight * (a - b), 2) for a, b in zip(target_proj[el["id"]], out_proj)]
            moves.append(
                {
                    "out": out["web_name"],
                    "out_id": out["id"],
                    "out_team": out["team"],
                    "in": el["web_name"],
                    "in_id": el["id"],
                    "in_team": el["team"],
                    "position": _POSITION_MAP[out["element_type"]],
                    "sell": sell,
                    "buy": el["now_cost"] / 10,
                    "gains": gains,
                    "total": round(sum(gains), 2),
                }
            )
    moves.sort(key=lambda m: m["total"], reverse=True)

    pool: list[dict] = []
    used_out: set[int] = set()
    used_in: set[int] = set()
    for m in moves:
        if len(pool) == _MOVE_POOL or m["total"] < _MIN_MOVE_GAIN:
            break
        if m["out_id"] in used_out or m["in_id"] in used_in:
            continue
        if not _move_fits([*pool, m], bank, clubs):
            continue
        pool.append(m)
        used_out.add(m["out_id"])
        used_in.add(m["in_id"])

    _, schedule = _best_schedule(pool, horizon, ft, bank, clubs) if pool else (0.0, [])
    schedule = schedule or [0] * len(horizon)

    def describe(m: dict, idx: int) -> dict:
        return {
            "out": m["out"],
            "in": m["in"],
            "in_team": short.get(m["in_team"], ""),
            "position": m["position"],
            "sell_price": m["sell"],
            "buy_price": m["buy"],
            "projected_gain": round(sum(m["gains"][idx:]), 1),
        }

    plan = []
    total_gain = total_hits = 0.0
    ft_now = ft
    for idx, gw in enumerate(horizon):
        made = [pool[i] for i in range(len(pool)) if schedule[idx] >> i & 1]
        hits = max(0, len(made) - ft_now) * _HIT_COST
        transfers = [describe(m, idx) for m in made]
        total_gain += sum(t["projected_gain"] for t in transfers)
        total_hits += hits
        plan.append(
            {
                "gameweek": gw,
                "free_transfers_available": ft_now,
                "action": "transfer" if made else "roll",
                "transfers": transfers,
                "hit_cost": hits,
            }
        )
        ft_now = min(_MAX_FREE_TRANSFERS, max(0, ft_now - len(made)) + 1)

    blanks_doubles = {
        gw: {
            "double": sorted(short[t] for t, d in difficulties.get(gw, {}).items() if len(d) > 1),
            "blank": sorted(s for t, s in short.items() if t not in difficulties[gw]),
        }
        for gw in horizon
        if gw in difficulties  # a GW with no fixtures yet is unscheduled, not a full blank
    }

    return {
        "horizon": horizon,
        "free_transfers": {"next_deadline": ft, "source": ft_source},
        "itb": bank,
        "plan": plan,
        "projected_gain": round(total_gain, 1),
        "hit_cost": int(total_hits),
        "net_gain": round(total_gain - total_hits, 1),
        "other_options": [
            {
                "out": m["out"],
                "in": m["in"],
                "in_team": short.get(m["in_team"], ""),
                "position": m["position"],
                "buy_price": m["buy"],
                "projected_gain": m["total"],
            }
            for m in moves[:12]
            if m not in pool
        ][:8],
        "blank_and_double_gameweeks": {
            gw: v for gw, v in blanks_doubles.items() if v["double"] or v["blank"]
        },
        "method": (
            "Heuristic, not a prediction. Each player's projection per gameweek is "
            "(points-per-game + form) / 2 x the ease of each fixture that week (FDR 3 = 1, so "
            "doubles count twice and blanks score 0) x availability. Injured or suspended "
            "players count as out for the whole horizon. Outfield bench players count at 30%, "
            f"a bench keeper at 0. Fit players on form {_FORM_KEEP:.0f}+ are never sold. "
            "Targets must be fit and have played 40% of possible minutes. A hit (-4) is only "
            f"planned when it clears its cost by {_HIT_MARGIN:.0f} points. Free transfers are "
            "an estimate (max 5 banked; Wildcard and Free Hit weeks keep the count) and "
            "ignore transfers already made for the next deadline — ask the user if unsure. "
            "Fixtures held at event=null (rearranged) are missing. Before recommending a "
            "target, check it with get_player_xpts and get_team_all_fixtures."
        ),
    }


# Only for the fallback ranking (no FPL predictor): below this net transfer count a % of a tiny
# ownership base is noise, so unnamed rankings skip the player.
_MIN_NET_TRANSFERS = 10_000
_PRICE_DATA_MAX_AGE = 300  # transfer counts move fast; refetch rather than use the 1h cache


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _price_prediction(p: dict, next_update: str | None) -> dict:
    """
    FPL's own Price Change Predictor for one player, {} when FPL gives no numbers.
    Percentages are signed (+ rise, - fall); past 100 means a change is expected.
    """
    progress = _as_float(p.get("price_change_percent"))
    projections = p.get("price_change_projections") or []
    nearest = min(projections, key=lambda x: x.get("offset", 0), default={})
    predicted = _as_float(nearest.get("projected_percent"))
    score = predicted if predicted is not None else progress
    if score is None:
        return {}

    locked_until = p.get("price_change_locked_until")
    # Both are UTC ISO timestamps, so they compare as strings.
    if locked_until and (not next_update or locked_until > next_update):
        outlook = "locked"
    elif score > 100:
        outlook = "rise expected"
    elif score < -100:
        outlook = "fall expected"
    else:
        outlook = "no change expected at next update"
    return {
        "progress_pct": progress,
        "predicted_pct_at_next_update": predicted,
        "outlook": outlook,
        "locked_until": locked_until,
    }


def _prediction_score(entry: dict) -> float:
    predicted = entry.get("predicted_pct_at_next_update")
    return predicted if predicted is not None else entry.get("progress_pct") or 0.0


async def get_price_changes(
    direction: str = "both", top_n: int = 10, player_names: list[str] | None = None
) -> dict:
    """
    Players closest to a price rise or fall, from FPL's own Price Change Predictor.
    If FPL stops publishing it, falls back to ranking by transfer momentum (net transfers
    as a share of owners).
    """
    data = await _get_bootstrap(max_age=_PRICE_DATA_MAX_AGE)
    elements = data.get("elements", [])
    teams = {t["id"]: t["short_name"] for t in data.get("teams", [])}
    total_players = data.get("total_players") or 0
    config = data.get("game_config") or {}
    next_update = next(iter((config.get("settings") or {}).get("price_change_deadlines") or []), "")
    has_predictor = any(_price_prediction(p, next_update) for p in elements)

    def summarise(p: dict) -> dict:
        net = (p.get("transfers_in_event") or 0) - (p.get("transfers_out_event") or 0)
        owners = float(p.get("selected_by_percent") or 0) / 100 * total_players
        entry = {
            "name": p["web_name"],
            "team": teams.get(p["team"], ""),
            "position": _POSITION_MAP.get(p.get("element_type"), ""),
            "price": p["now_cost"] / 10,
            "ownership_pct": float(p.get("selected_by_percent") or 0),
            "transfers_in": p.get("transfers_in_event") or 0,
            "transfers_out": p.get("transfers_out_event") or 0,
            "net_transfers": net,
            "price_change_this_gw": (p.get("cost_change_event") or 0) / 10,
            "price_change_this_season": (p.get("cost_change_start") or 0) / 10,
            "status": p.get("status"),
        }
        if owners:
            entry["net_pct_of_owners"] = round(net / owners * 100, 2)
        return entry | _price_prediction(p, next_update)

    if has_predictor:
        note = (
            "progress_pct is FPL's own Price Change Predictor: how far the player is towards "
            "a rise (+) or fall (-) now. predicted_pct_at_next_update is where FPL expects "
            "that to be at the next daily price update. Past 100 (or -100) a change is "
            "expected, not guaranteed: later transfers can still undo it. 'locked' means the "
            "price can't move at the next update."
        )
    else:
        note = (
            "FPL is not publishing price predictions right now, so this is only net transfers "
            "since the last deadline. Treat it as momentum, not a prediction. Bigger "
            "net_transfers and net_pct_of_owners = more pressure; a player who already moved "
            "(price_change_this_gw != 0) has partly released it."
        )
    base: dict = {"note": note}
    if has_predictor:
        base["next_price_update"] = next_update or None
        base["predictor_last_updated"] = (config.get("status") or {}).get(
            "price_change_last_updated"
        )

    if player_names:
        found, not_found = [], []
        for name in player_names:
            el = _find_player(elements, name)
            (found if el else not_found).append(summarise(el) if el else name)
        result: dict = {"players": found, **base}
        if not_found:
            result["not_found"] = not_found
        return result

    movers = [summarise(p) for p in elements if p.get("status") != "u"]
    if has_predictor:
        movers = [m for m in movers if m.get("outlook") != "locked"]
        score = _prediction_score
    else:
        movers = [m for m in movers if abs(m["net_transfers"]) >= _MIN_NET_TRANSFERS]

        def score(m: dict) -> float:
            return m.get("net_pct_of_owners", 0)

    def top(rising: bool) -> list[dict]:
        side = [m for m in movers if (score(m) > 0 if rising else score(m) < 0)]
        side.sort(key=lambda m: abs(score(m)), reverse=True)
        return side[:top_n]

    result = base
    if direction in ("rise", "both"):
        result["likely_risers"] = top(True)
    if direction in ("fall", "both"):
        result["likely_fallers"] = top(False)
    return result


_MAX_RIVALS = 8
_LIST_CAP = 6


def _compare_squads(mine: dict, rival: dict, names: dict[int, str]) -> dict:
    """Starters each side owns that the other doesn't, plus captain/chip, for one rival."""

    def starters(picks: dict) -> set[int]:
        return {p["element"] for p in picks["picks"] if p["position"] <= 11}

    def owned(picks: dict) -> set[int]:
        return {p["element"] for p in picks["picks"]}

    def captain(picks: dict) -> int | None:
        return next((p["element"] for p in picks["picks"] if p["is_captain"]), None)

    cap = captain(rival)
    return {
        "captain": names.get(cap),
        "same_captain_as_you": cap is not None and cap == captain(mine),
        "active_chip": rival.get("active_chip"),
        "their_differentials": sorted(names[e] for e in starters(rival) - owned(mine))[:_LIST_CAP],
        "your_differentials": sorted(names[e] for e in starters(mine) - owned(rival))[:_LIST_CAP],
    }


async def analyse_mini_league(
    league_id: int, rival_count: int = 5, team_id_override: int | None = None
) -> dict:
    """
    Compare the user's current gameweek squad with their closest mini-league rivals:
    captain overlap, each rival's differentials, players the whole group owns that the
    user doesn't, and the user's own unique picks.
    """
    team_id = team_id_override or settings.fpl_team_id
    if not team_id:
        return {"error": "FPL_TEAM_ID is not set in config."}
    rival_count = min(max(rival_count, 1), _MAX_RIVALS)

    client = _get_fpl_client()
    bootstrap, standings_resp = await asyncio.gather(
        _get_bootstrap(), client.get(f"/leagues-classic/{league_id}/standings/")
    )
    standings_resp.raise_for_status()
    standings = standings_resp.json()

    events = bootstrap["events"]
    gw = next(
        (e["id"] for e in events if e["is_current"]),
        next((e["id"] for e in events if e["is_next"]), 1),
    )
    names = {p["id"]: p["web_name"] for p in bootstrap["elements"]}

    results = standings.get("standings", {}).get("results", [])
    me = next((r for r in results if r["entry"] == team_id), None)
    others = [r for r in results if r["entry"] != team_id]
    if me:
        # The fight that matters is the managers just above and below you.
        others.sort(key=lambda r: abs(r["rank"] - me["rank"]))
    rivals = sorted(others[:rival_count], key=lambda r: r["rank"])
    if not rivals:
        return {"error": "No other managers found in that league."}

    entries = [team_id, *(r["entry"] for r in rivals)]
    responses = await asyncio.gather(
        *(client.get(f"/entry/{e}/event/{gw}/picks/") for e in entries),
        return_exceptions=True,
    )
    picks: dict[int, dict] = {}
    for entry, resp in zip(entries, responses, strict=True):
        if isinstance(resp, httpx.Response) and resp.status_code == 200:
            picks[entry] = resp.json()
    if team_id not in picks:
        return {"error": f"Could not fetch your GW{gw} picks."}

    mine = picks[team_id]
    compared = []
    unavailable = []
    for r in rivals:
        if r["entry"] not in picks:
            unavailable.append(r.get("player_name"))
            continue
        compared.append(
            {
                "manager": r.get("player_name"),
                "team_name": r.get("entry_name"),
                "rank": r.get("rank"),
                "points_vs_you": (r.get("total") or 0) - (me.get("total") or 0) if me else None,
                **_compare_squads(mine, picks[r["entry"]], names),
            }
        )

    rival_picks = [picks[r["entry"]] for r in rivals if r["entry"] in picks]
    my_starters = {p["element"] for p in mine["picks"] if p["position"] <= 11}
    my_owned = {p["element"] for p in mine["picks"]}
    owners: dict[int, int] = {}
    for rp in rival_picks:
        for el in {p["element"] for p in rp["picks"] if p["position"] <= 11}:
            owners[el] = owners.get(el, 0) + 1
    majority = len(rival_picks) / 2
    rival_squads = [{p["element"] for p in rp["picks"]} for rp in rival_picks]

    return {
        "league_name": standings.get("league", {}).get("name"),
        "gameweek": gw,
        "your_rank": me.get("rank") if me else None,
        "your_captain": names.get(
            next((p["element"] for p in mine["picks"] if p["is_captain"]), None)
        ),
        "rivals": compared,
        "rivals_with_same_captain": sum(1 for c in compared if c["same_captain_as_you"]),
        "owned_by_most_rivals_not_you": sorted(
            names[e] for e, n in owners.items() if n > majority and e not in my_owned
        )[:_LIST_CAP],
        "your_unique_starters": sorted(
            names[e] for e in my_starters if not any(e in sq for sq in rival_squads)
        )[:_LIST_CAP],
        **({"unavailable": unavailable} if unavailable else {}),
        "note": (
            "Compared on current-gameweek squads; the top 50 of the league table is the "
            "most that is checked. A differential is a starter one side owns and the other "
            "doesn't. When ahead protect with shared picks, when chasing back differentials."
            + (
                ""
                if me
                else " You were not in the checked part of the table, so rivals are the leaders."
            )
        ),
    }


# Tool definitions in Anthropic tool-use format.
async def get_mini_league_standings(league_id: int, top_n: int = 20) -> dict:
    """Fetch standings for a classic FPL mini-league by ID."""
    client = _get_fpl_client()
    resp = await client.get(f"/leagues-classic/{league_id}/standings/")
    resp.raise_for_status()
    data = resp.json()

    league_info = data.get("league", {})
    results = []
    for entry in data.get("standings", {}).get("results", [])[:top_n]:
        results.append(
            {
                "rank": entry.get("rank"),
                "last_rank": entry.get("last_rank"),
                "manager": entry.get("player_name"),
                "team_name": entry.get("entry_name"),
                "total_points": entry.get("total"),
                "gw_points": entry.get("event_total"),
            }
        )

    return {
        "league_name": league_info.get("name"),
        "league_id": league_info.get("id"),
        "standings": results,
        "has_more": data.get("standings", {}).get("has_next", False),
    }


async def get_captain_options(player_names: list[str]) -> dict:
    """
    Batch-fetch captaincy analysis for up to 8 players concurrently.
    Returns last-5-GW points, form, ownership, next fixture + difficulty for each.
    Use this instead of calling get_player_recent_form repeatedly per candidate.
    """
    bootstrap = await _get_bootstrap()
    team_short = {t["id"]: t["short_name"] for t in bootstrap["teams"]}

    events = bootstrap.get("events", [])
    next_gw = next((e["id"] for e in events if e["is_next"]), None)
    current_gw = next((e["id"] for e in events if e["is_current"]), None)
    target_gw = next_gw or ((current_gw + 1) if current_gw else 1)

    client = _get_fpl_client()

    # Fetch next-GW fixtures once to build team → fixture lookup
    fix_resp = await client.get("/fixtures/", params={"event": target_gw})
    fix_resp.raise_for_status()
    team_fixture: dict[int, dict] = {}
    for f in fix_resp.json():
        h, a = f.get("team_h"), f.get("team_a")
        if h:
            team_fixture[h] = {
                "opponent": team_short.get(a, ""),
                "difficulty": f.get("team_h_difficulty"),
                "home_away": "H",
            }
        if a:
            team_fixture[a] = {
                "opponent": team_short.get(h, ""),
                "difficulty": f.get("team_a_difficulty"),
                "home_away": "A",
            }

    candidates = [
        el for name in player_names[:8] if (el := _find_player(bootstrap["elements"], name))
    ]
    not_found = [n for n in player_names[:8] if not _find_player(bootstrap["elements"], n)]

    async def _fetch(el: dict) -> tuple[dict, list[int]]:
        resp = await client.get(f"/element-summary/{el['id']}/")
        resp.raise_for_status()
        history = resp.json().get("history", [])
        pts = [gw["total_points"] for gw in history[-5:]]
        return el, pts

    summaries = await asyncio.gather(*(_fetch(el) for el in candidates), return_exceptions=True)

    results = []
    for item in summaries:
        if isinstance(item, Exception):
            continue
        el, pts = item
        fix = team_fixture.get(el["team"], {})
        results.append(
            {
                "name": el["web_name"],
                "team": team_short.get(el["team"], ""),
                "form": el.get("form"),
                "ownership": el.get("selected_by_percent"),
                "price": el.get("now_cost", 0) / 10,
                "status": el.get("status"),
                "chance_of_playing_this_round": el.get("chance_of_playing_this_round"),
                "last_5_gw_points": pts,
                "last_5_total": sum(pts),
                "next_fixture_opponent": fix.get("opponent"),
                "next_fixture_difficulty": fix.get("difficulty"),
                "next_fixture_home_away": fix.get("home_away"),
            }
        )

    results.sort(key=lambda x: x["last_5_total"], reverse=True)
    return {
        "gameweek": target_gw,
        "captain_options": results,
        "not_found": not_found,
    }


async def get_player_xpts(
    player_names: list[str] | None = None,
    position: str | None = None,
    top_n: int = 10,
) -> dict:
    """Return expected FPL points for the next GW from the player_xpts materialized view."""
    from server.tools import db as db_tool

    where_parts: list[str] = []
    params: list = []

    if player_names:
        ilike_clauses = []
        for name in player_names:
            params.append(f"%{name}%")
            ilike_clauses.append(f"web_name ILIKE ${len(params)}")
        where_parts.append(f"({' OR '.join(ilike_clauses)})")

    if position:
        params.append(position.upper())
        where_parts.append(f"position = ${len(params)}")

    # Named lookups must not be cut off by top_n: a 15-man squad would lose players past
    # the 10th. Leave headroom for names that match more than one player.
    limit = max(top_n, len(player_names) * 2) if player_names else top_n
    params.append(limit)
    limit_ph = f"${len(params)}"
    where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

    sql = f"""
        SELECT
            web_name, position, team_name,
            ROUND(now_cost / 10.0, 1)    AS price,
            xpts,
            xpts_goals, xpts_assists, xpts_cs, xpts_saves, xpts_bonus, xpts_minutes,
            status, chance_of_playing_next_round,
            opponents, fdrs, home_flags,
            gw_number, sample_gws,
            ROUND(avg_xg::NUMERIC, 3)    AS avg_xg_per_start,
            ROUND(avg_xa::NUMERIC, 3)    AS avg_xa_per_start,
            ROUND(avg_minutes::NUMERIC)  AS avg_minutes_per_start
        FROM player_xpts
        {where_sql}
        ORDER BY xpts DESC
        LIMIT {limit_ph}
    """

    result = await db_tool.execute(sql, tuple(params))
    if result.get("error"):
        return result

    players = []
    for row in result.get("rows", []):
        opponents = row.get("opponents") or []
        fdrs = row.get("fdrs") or []
        home_flags = row.get("home_flags") or []
        fixtures = [
            {"opponent": opp, "fdr": fdr, "is_home": home}
            for opp, fdr, home in zip(opponents, fdrs, home_flags)
        ]
        players.append(
            {
                "name": row["web_name"],
                "position": row["position"],
                "team": row["team_name"],
                "price": row["price"],
                "xpts": row["xpts"],
                "breakdown": {
                    "goals": row["xpts_goals"],
                    "assists": row["xpts_assists"],
                    "clean_sheet": row["xpts_cs"],
                    "saves": row["xpts_saves"],
                    "bonus": row["xpts_bonus"],
                    "minutes": row["xpts_minutes"],
                },
                "fixtures": fixtures,
                "status": row["status"],
                "chance_of_playing": row["chance_of_playing_next_round"],
                "sample_gws": row["sample_gws"],
                "avg_xg_per_start": row["avg_xg_per_start"],
                "avg_xa_per_start": row["avg_xa_per_start"],
                "avg_minutes_per_start": row["avg_minutes_per_start"],
            }
        )

    returned = [p["name"].lower() for p in players]
    not_found = [n for n in player_names or [] if not any(n.lower() in r for r in returned)]

    return {
        "gameweek": result["rows"][0]["gw_number"] if result["rows"] else None,
        "players": players,
        **(
            {
                "not_found": not_found,
                "not_found_note": (
                    "No xPts row — usually no starts in the last 5 GWs, or unavailable. "
                    "Say so rather than retrying."
                ),
            }
            if not_found
            else {}
        ),
        "note": (
            "xpts = expected FPL points based on last-5-GW xG/xA rates + FDR-derived CS "
            "probability + avg bonus. DGW players reflect both fixtures."
        ),
    }


# Claude receives these and decides which to call based on the question.
TOOL_DEFINITIONS = [
    {
        "name": "get_my_fpl_team",
        "description": (
            "Get the user's current FPL squad with full player data: names, positions, "
            "teams, selling price, now_cost, event_points, form, total_points, "
            "points_per_game, minutes, xG, xA, xGI, ICT index, ownership %, "
            "injury status/news, chance_of_playing, GW transfer trends, "
            "plus squad-level data: ITB (in the bank), squad value, "
            "transfers made and cost this GW. "
            "Also returns my_leagues — the user's private classic mini-leagues with IDs "
            "needed to call get_mini_league_standings. "
            "Always call this first for any squad, transfer, captaincy, chip, or league question."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_fixtures",
        "description": (
            "Get upcoming Premier League fixtures. "
            "Use this to find who teams are playing next, fixture difficulty, "
            "and schedule context for transfer or captain decisions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "next_n": {
                    "type": "integer",
                    "description": "Number of upcoming fixtures to return. Defaults to 10.",
                    "default": 10,
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_standings",
        "description": (
            "Get current Premier League standings (rank, W/D/L, goals for/against, points). "
            "Use this for context on team form, position, and motivation. "
            "When present, new_to_league_this_season lists the clubs promoted for this "
            "season — any club not in that list is NOT newly promoted."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_player_stats",
        "description": (
            "Get current-season FPL stats for a player: total points, goals, assists, "
            "clean sheets, minutes, bonus, form, xG, xA, xGI, ICT index, price, "
            "ownership, and injury status. Use for captain or transfer decisions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "player_name": {
                    "type": "string",
                    "description": "Player name (web name or full name), e.g. 'Salah' or 'Haaland'.",  # noqa: E501
                }
            },
            "required": ["player_name"],
        },
    },
    {
        "name": "get_player_recent_form",
        "description": (
            "Get a player's recent FPL form — exact FPL points, minutes, goals, assists, "
            "clean sheets, and bonus per gameweek. All values are official FPL figures. "
            "Use this to assess form for captaincy or transfer decisions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "player_name": {
                    "type": "string",
                    "description": "The player's name (web name or full name).",
                },
                "last_n": {
                    "type": "integer",
                    "description": "Number of recent gameweeks to return. Defaults to 5.",
                    "default": 5,
                },
            },
            "required": ["player_name"],
        },
    },
    {
        "name": "get_team_recent_fixtures",
        "description": (
            "Get a team's last N Premier League results. "
            "Use this for opponent form analysis — not just the player's team."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "team_name": {
                    "type": "string",
                    "description": "The team name, e.g. 'Chelsea' or 'Arsenal'.",
                },
                "last_n": {
                    "type": "integer",
                    "description": "Number of recent fixtures to return. Defaults to 5.",
                    "default": 5,
                },
            },
            "required": ["team_name"],
        },
    },
    {
        "name": "get_head_to_head",
        "description": (
            "Get head-to-head results between two teams. "
            "Use this for historical matchup context between the player's team and their opponent."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "team1_name": {
                    "type": "string",
                    "description": "The name of the first team, e.g. 'Chelsea'.",
                },
                "team2_name": {
                    "type": "string",
                    "description": "The name of the second team, e.g. 'Arsenal'.",
                },
                "last_n": {
                    "type": "integer",
                    "description": "Number of recent h2h fixtures to return. Defaults to 5.",
                    "default": 5,
                },
            },
            "required": ["team1_name", "team2_name"],
        },
    },
    {
        "name": "get_team_all_fixtures",
        "description": (
            "Get a team's upcoming Premier League fixtures. "
            "Use this to assess fixture congestion, rotation risk, and to verify double or "
            "blank gameweeks. Use this to cross-check DGW/BGW data from get_gameweek_schedule."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "team_name": {
                    "type": "string",
                    "description": "The team name, e.g. 'Chelsea' or 'Arsenal'.",
                },
                "next_n": {
                    "type": "integer",
                    "description": "Number of upcoming fixtures to return. Defaults to 7.",
                    "default": 7,
                },
            },
            "required": ["team_name"],
        },
    },
    {
        "name": "search_players_by_criteria",
        "description": (
            "Search for FPL players filtered by position and/or price using LIVE FPL data. "
            "ALWAYS use this tool when the user asks for player recommendations by position "
            "or budget (e.g. 'midfielder under £5.8m', 'best cheap defender'). "
            "Never guess player prices or positions from memory — use this tool to get "
            "accurate live prices."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "position": {
                    "type": "string",
                    "enum": ["GKP", "DEF", "MID", "FWD"],
                    "description": "Filter by position. One of: GKP, DEF, MID, FWD.",
                },
                "max_price": {
                    "type": "number",
                    "description": "Maximum price in millions, e.g. 5.8 for £5.8m.",
                },
                "min_price": {
                    "type": "number",
                    "description": "Minimum price in millions, e.g. 5.0 for £5.0m.",
                },
                "top_n": {
                    "type": "integer",
                    "description": "Number of top players to return, ranked by FPL points. Defaults to 10.",  # noqa: E501
                    "default": 10,
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_chip_status",
        "description": (
            "Get the user's FPL chip availability — which chips (Wildcard, Triple Captain, "
            "Bench Boost, Free Hit) have been used and which are still available. "
            "Always call this when the user asks about chip strategy or when to use a chip."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "plan_chips",
        "description": (
            "Rank the remaining gameweeks in the current chip window for the user's available "
            "Triple Captain, Bench Boost and Free Hit chips, based on their squad's double and "
            "blank gameweeks and fixture difficulty. Returns the best 3 gameweeks per chip, "
            "a per-gameweek breakdown and the GW by which each chip must be used. "
            "Call this for 'when should I use my chip', 'best gameweek for Bench Boost / "
            "Triple Captain / Free Hit' or chip-strategy questions, then cross-check the "
            "top gameweeks with get_team_all_fixtures. Wildcard timing is not covered."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "plan_transfers",
        "description": (
            "Plan the user's transfers across the next few gameweeks: which players to sell "
            "and buy, in which gameweek, when to roll a free transfer instead, and whether a "
            "-4 points hit is worth it. Uses their squad, bank, free transfers (estimated "
            "from their history unless given), fixtures (FDR, doubles, blanks), form and "
            "availability, and respects position, budget and the 3-per-club limit. Call this "
            "for 'plan my next few gameweeks', 'should I roll or use my transfer', 'is a hit "
            "worth it', or multi-week transfer questions. It is a heuristic: check the "
            "planned targets with get_player_xpts and get_team_all_fixtures before "
            "recommending them, and say the free-transfer count is an estimate."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "gameweeks": {
                    "type": "integer",
                    "description": "How many gameweeks to plan, 2 to 8. Defaults to 5.",
                    "default": 5,
                },
                "free_transfers": {
                    "type": "integer",
                    "description": (
                        "Free transfers the user has for the next deadline, 0 to 5. Only pass "
                        "it when the user has said; otherwise it is estimated."
                    ),
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_price_changes",
        "description": (
            "Get FPL's own price-change predictions: which players are closest to a price rise "
            "or fall, their progress towards it now, and FPL's predicted progress at the next "
            "daily update (past 100% = change expected). Also gives net transfers since the "
            "last deadline. Call for 'who is about to rise/fall', 'should I buy X before he "
            "rises', or to time a transfer. Pass player_names to check specific players (e.g. "
            "the user's squad or targets). A prediction is not a guarantee — say so, and never "
            "state a future price move as fact."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "enum": ["rise", "fall", "both"],
                    "description": "Which side to rank. Defaults to both.",
                    "default": "both",
                },
                "top_n": {
                    "type": "integer",
                    "description": "Players per side. Defaults to 10.",
                    "default": 10,
                },
                "player_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Check these players instead of ranking the whole game.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "analyse_mini_league",
        "description": (
            "Compare the user's squad with their closest rivals in a classic mini-league: "
            "who shares their captain, each rival's differentials (starters the user lacks), "
            "the user's own differentials, players most rivals own that the user doesn't, "
            "and the points gap to each rival. Call for 'how do I catch / hold off my "
            "rivals', 'differentials in my league' or captain choice in a league context. "
            "The league_id comes from my_leagues in get_my_fpl_team. Rivals are the managers "
            "ranked nearest the user."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "league_id": {
                    "type": "integer",
                    "description": "Classic league id (my_leagues[].id from get_my_fpl_team).",
                },
                "rival_count": {
                    "type": "integer",
                    "description": "Rivals to compare against (1-8). Defaults to 5.",
                    "default": 5,
                },
            },
            "required": ["league_id"],
        },
    },
    {
        "name": "get_gameweek_schedule",
        "description": (
            "Get the upcoming FPL gameweek schedule, flagging which gameweeks have "
            "double gameweeks (a team plays twice) or blank gameweeks (a team doesn't play). "
            "Always call this when the user asks about chip timing, especially Bench Boost, "
            "Triple Captain, Free Hit, or Wildcard timing around DGWs and BGWs. "
            "IMPORTANT LIMITATION: the FPL API sometimes assigns rearranged fixtures "
            "event=null until officially confirmed, which means this tool can under-report "
            "DGWs. Always cross-check by also calling get_team_all_fixtures for any team "
            "you suspect has a double or blank gameweek, to verify their fixture count."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "next_n": {
                    "type": "integer",
                    "description": "Number of upcoming gameweeks to return. Defaults to 8.",
                    "default": 8,
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_player_vs_opponent",
        "description": (
            "Get a player's exact FPL stats (points, bonus, CS, goals, assists, xG, minutes) "
            "in past games against a specific opponent, pulled from the historical database. "
            "Use this for h2h player performance analysis and captaincy decisions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "player_name": {
                    "type": "string",
                    "description": "The player's name (web name or full name).",
                },
                "opponent_name": {
                    "type": "string",
                    "description": "The opponent team's name or short name.",
                },
                "last_n": {
                    "type": "integer",
                    "description": "Number of past games to return. Defaults to 5.",
                    "default": 5,
                },
            },
            "required": ["player_name", "opponent_name"],
        },
    },
    {
        "name": "get_captain_options",
        "description": (
            "Batch-fetch captaincy data for up to 8 players in a single call. "
            "Returns last-5-GW points breakdown, form score, ownership %, price, "
            "next fixture opponent + difficulty (1=easy 5=hard), and injury status for each. "
            "Use this instead of calling get_player_recent_form repeatedly — "
            "it fetches all candidates concurrently and returns them ranked by recent total points. "  # noqa: E501
            "Always call this for captaincy questions with the realistic candidates from the squad."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "player_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "List of player web names to compare (max 8). "
                        "Use the web_name field from get_my_fpl_team."
                    ),
                }
            },
            "required": ["player_names"],
        },
    },
    {
        "name": "get_mini_league_standings",
        "description": (
            "Get standings for a user's FPL classic mini-league. "
            "Use the league IDs from my_leagues in get_my_fpl_team to find the right ID. "
            "Returns rank, last week's rank, manager name, team name, total points, and GW points "
            "for each entry in the league."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "league_id": {
                    "type": "integer",
                    "description": "The FPL league ID from my_leagues in get_my_fpl_team.",
                },
                "top_n": {
                    "type": "integer",
                    "description": "Number of entries to return. Defaults to 20.",
                    "default": 20,
                },
            },
            "required": ["league_id"],
        },
    },
    {
        "name": "get_player_xpts",
        "description": (
            "Return expected FPL points (xPts) for the next gameweek, computed from each "
            "player's last-5-GW xG/xA rates, FDR-based clean sheet probability, and avg bonus. "
            "DGW players automatically score double (both fixtures summed). "
            "Use this for: transfer target ranking, captain comparison by projected output, "
            "lineup decisions (who to start/bench), and differential spotting. "
            "Pass player_names to compare specific players, or omit it to get the top N "
            "by position or overall. Do NOT use query_database for xPts — use this tool."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "player_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "List of player web names to fetch xPts for (e.g. ['Salah', 'Palmer']). "
                        "Omit to return top_n players overall or filtered by position."
                    ),
                },
                "position": {
                    "type": "string",
                    "enum": ["GKP", "DEF", "MID", "FWD"],
                    "description": "Filter by position. Omit for all positions.",
                },
                "top_n": {
                    "type": "integer",
                    "description": "Max players to return. Defaults to 10.",
                    "default": 10,
                },
            },
            "required": [],
        },
    },
]


def get_tool_definitions() -> list[dict]:
    return TOOL_DEFINITIONS
