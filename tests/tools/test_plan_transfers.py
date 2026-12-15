from unittest.mock import AsyncMock, patch

import httpx
import respx

from server.tools import fpl as fpl_mod
from server.tools.fpl import _estimate_free_transfers, plan_transfers

_FPL_BASE = "https://fantasy.premierleague.com/api"


def _el(pid, name, team, pos=3, cost=60, ppg="5.0", form="5.0", status="a", chance=None):
    return {
        "id": pid,
        "web_name": name,
        "team": team,
        "element_type": pos,
        "now_cost": cost,
        "points_per_game": ppg,
        "form": form,
        "status": status,
        "chance_of_playing_next_round": chance,
        "minutes": 900,
    }


def _pick(el, mult=1):
    return {"id": el["id"], "web_name": el["web_name"], "selling_price": el["now_cost"] / 10,
            "multiplier": mult}  # fmt: skip


def _fixtures(gws, teams=(1, 2, 3, 4)):
    out = []
    for gw in gws:
        for h, a in zip(teams[::2], teams[1::2]):
            out.append(
                {
                    "event": gw,
                    "team_h": h,
                    "team_a": a,
                    "team_h_difficulty": 3,
                    "team_a_difficulty": 3,
                }  # fmt: skip
            )
    return out


def _history(transfers_by_gw=None, chips=()):
    weeks = transfers_by_gw or {gw: 0 for gw in range(1, 11)}
    return {
        "current": [{"event": gw, "event_transfers": t} for gw, t in weeks.items()],
        "chips": [{"name": n, "event": gw} for n, gw in chips],
    }


async def _run(elements, squad, *, itb=0.0, fixtures=None, history=None, **kwargs):
    bootstrap = {
        "events": [{"id": gw, "finished": gw <= 10, "is_next": gw == 11} for gw in range(1, 39)],
        "teams": [{"id": i, "name": f"Team{i}", "short_name": f"T{i}"} for i in range(1, 5)],
        "elements": elements,
    }
    fpl_mod._bootstrap_cache = None
    with (
        respx.mock,
        patch(
            "server.tools.fpl.get_my_fpl_team",
            new=AsyncMock(return_value={"squad": squad, "itb": itb}),
        ),
    ):
        respx.get(f"{_FPL_BASE}/bootstrap-static/").mock(
            return_value=httpx.Response(200, json=bootstrap)
        )
        respx.get(f"{_FPL_BASE}/fixtures/").mock(
            return_value=httpx.Response(200, json=fixtures or _fixtures(range(11, 16)))
        )
        respx.get(url__regex=rf"{_FPL_BASE}/entry/\d+/history/").mock(
            return_value=httpx.Response(200, json=history or _history())
        )
        return await plan_transfers(team_id_override=123, **kwargs)


def _transfers(result):
    return [(gw["gameweek"], t["out"], t["in"]) for gw in result["plan"] for t in gw["transfers"]]


async def test_replaces_injured_starter_now_and_rolls_otherwise():
    hurt = _el(1, "Hurt", 1, status="i", chance=0)
    keep = _el(2, "Keep", 2)
    target = _el(10, "Target", 3, ppg="6.0", form="6.0")
    result = await _run([hurt, keep, target], [_pick(hurt), _pick(keep)], free_transfers=1)

    assert _transfers(result) == [(11, "Hurt", "Target")]
    assert result["plan"][0]["hit_cost"] == 0
    assert result["plan"][1]["action"] == "roll"
    assert result["plan"][1]["free_transfers_available"] == 1
    assert result["horizon"] == [11, 12, 13, 14, 15]
    assert result["hit_cost"] == 0
    assert result["net_gain"] == result["projected_gain"] > 0


async def test_takes_hit_only_when_it_clears_the_margin():
    hurt1 = _el(1, "HurtA", 1, status="i", chance=0)
    hurt2 = _el(2, "HurtB", 2, status="i", chance=0)
    big = _el(10, "Big", 3, ppg="7.0", form="7.0")
    big2 = _el(11, "Big2", 4, ppg="7.0", form="7.0")
    els = [hurt1, hurt2, big, big2]

    result = await _run(els, [_pick(hurt1), _pick(hurt2)], free_transfers=1)
    # Both gains (~35 pts over 5 GWs) dwarf a hit, so both moves happen in GW11.
    assert sorted(t[2] for t in _transfers(result) if t[0] == 11) == ["Big", "Big2"]
    assert result["plan"][0]["hit_cost"] == 4
    assert result["hit_cost"] == 4

    # A tiny upgrade is not worth a hit: with 0 FTs it waits for next week's free one.
    meh = _el(3, "Meh", 1, ppg="5.0", form="5.0")
    better = _el(12, "Better", 3, ppg="5.6", form="5.6")
    result = await _run([meh, better], [_pick(meh)], free_transfers=0)
    assert result["hit_cost"] == 0
    assert all(gw != 11 for gw, _, _ in _transfers(result))


async def test_respects_budget_and_position():
    hurt = _el(1, "Hurt", 1, pos=3, cost=50, status="i", chance=0)
    pricey = _el(10, "Pricey", 3, pos=3, cost=90, ppg="9.0", form="9.0")
    wrong_pos = _el(11, "Striker", 3, pos=4, cost=50, ppg="9.0", form="9.0")
    cheap = _el(12, "Cheap", 3, pos=3, cost=55, ppg="5.0", form="5.0")
    els = [hurt, pricey, wrong_pos, cheap]

    result = await _run(els, [_pick(hurt)], itb=0.5, free_transfers=1)
    assert _transfers(result) == [(11, "Hurt", "Cheap")]

    result = await _run(els, [_pick(hurt)], itb=4.0, free_transfers=1)
    assert _transfers(result) == [(11, "Hurt", "Pricey")]


async def test_respects_three_per_club():
    hurt = _el(1, "Hurt", 1, status="i", chance=0)
    club3 = [_el(20 + i, f"Own{i}", 3) for i in range(3)]
    star = _el(10, "Star", 3, ppg="9.0", form="9.0")  # 4th from club 3: not allowed
    other = _el(11, "Other", 4, ppg="6.0", form="6.0")
    squad = [_pick(hurt)] + [_pick(p) for p in club3]
    result = await _run([hurt, *club3, star, other], squad, free_transfers=1)

    assert ("Hurt", "Star") not in [(o, i) for _, o, i in _transfers(result)]
    assert (11, "Hurt", "Other") in _transfers(result)


async def test_never_sells_in_form_player_or_bench_keeper():
    hot = _el(1, "Hot", 1, ppg="6.0", form="9.0")
    bench_gk = _el(2, "BenchGK", 2, pos=1, ppg="1.0", form="0.0")
    better = _el(10, "Better", 3, ppg="12.0", form="12.0")
    better_gk = _el(11, "BetterGK", 4, pos=1, ppg="6.0", form="6.0")
    result = await _run(
        [hot, bench_gk, better, better_gk], [_pick(hot), _pick(bench_gk, mult=0)], free_transfers=2
    )
    assert _transfers(result) == []
    assert all(gw["action"] == "roll" for gw in result["plan"])


async def test_reports_blanks_and_doubles():
    hurt = _el(1, "Hurt", 1, status="i", chance=0)
    target = _el(10, "Target", 3)
    fixtures = _fixtures([11, 13, 14, 15]) + _fixtures([12], teams=(1, 2)) * 2
    result = await _run([hurt, target], [_pick(hurt)], fixtures=fixtures, free_transfers=1)

    assert result["blank_and_double_gameweeks"] == {
        12: {"double": ["T1", "T2"], "blank": ["T3", "T4"]}
    }


async def test_estimates_free_transfers_from_history():
    result = await _run([_el(1, "A", 1)], [_pick(_el(1, "A", 1))])
    # 9 weeks rolled after the entry week, capped at 5
    assert result["free_transfers"] == {
        "next_deadline": 5,
        "source": "estimated from transfer history",
    }


def test_estimate_free_transfers_rules():
    # entry GW1 -> 1; GW2 rolled -> 2; GW3 two transfers -> 1; GW4 wildcard keeps 1;
    # GW5 three transfers (two hits) -> 1
    history = _history({1: 15, 2: 0, 3: 2, 4: 8, 5: 3}, chips=[("wildcard", 4)])
    assert _estimate_free_transfers(history) == 1
    assert _estimate_free_transfers(_history({1: 0, 2: 0, 3: 0})) == 3
    # entered late (first week is GW7): unlimited that week, so one FT after it
    assert _estimate_free_transfers(_history({7: 10})) == 1


async def test_clamps_inputs_and_errors_without_team_id():
    result = await _run([_el(1, "A", 1)], [_pick(_el(1, "A", 1))], gameweeks=20, free_transfers=9)
    assert len(result["horizon"]) == 8
    assert result["free_transfers"]["next_deadline"] == 5

    with patch.object(fpl_mod.settings, "fpl_team_id", None):
        assert "error" in await plan_transfers()
