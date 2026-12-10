import uuid
from datetime import timedelta

from app.db import connect
from app.timeutil import iso, now_utc

PROFILE_A = str(uuid.uuid4())
PROFILE_B = str(uuid.uuid4())


def tab(key, provider="chatgpt", url="https://chatgpt.com/", page_type="home"):
    return {"tab_key": str(key), "provider": provider, "url": url, "page_type": page_type}


def report(client, installation_id, tabs, **extra):
    return client.put(
        f"/api/installations/{installation_id}/snapshot", json={"tabs": tabs, **extra}
    )


def summary(client):
    return client.get("/api/tabs/summary").json()


def age_installation(installation_id, seconds):
    """Pretend the installation last checked in `seconds` ago."""
    db = connect()
    with db:
        db.execute(
            "UPDATE browser_installations SET last_seen_at = ? WHERE id = ?",
            (iso(now_utc() - timedelta(seconds=seconds)), installation_id),
        )
    db.close()


def test_empty_summary(client):
    s = summary(client)
    assert (s["total"], s["chatgpt"], s["claude"], s["reporting_installations"]) == (0, 0, 0, 0)
    assert s["last_report_at"] is None


def test_snapshot_is_counted(client):
    res = report(client, PROFILE_A, [tab(1), tab(2, "claude", "https://claude.ai/new")])
    assert res.status_code == 200
    assert res.json()["tab_count"] == 2
    s = summary(client)
    assert (s["total"], s["chatgpt"], s["claude"], s["reporting_installations"]) == (2, 1, 1, 1)


def test_two_profiles_aggregate_and_tab_ids_may_collide(client):
    # Both profiles have a Chrome tab with ID "1"; they must stay distinct.
    report(client, PROFILE_A, [tab(1)])
    report(client, PROFILE_B, [tab(1, "claude", "https://claude.ai/new"), tab(2, "claude", "https://claude.ai/new")])
    s = summary(client)
    assert (s["total"], s["chatgpt"], s["claude"], s["reporting_installations"]) == (3, 1, 2, 2)


def test_new_snapshot_replaces_old_so_closed_tabs_disappear(client):
    report(client, PROFILE_A, [tab(1), tab(2), tab(3)])
    report(client, PROFILE_A, [tab(1)])
    assert summary(client)["total"] == 1
    report(client, PROFILE_A, [])  # all windows closed
    s = summary(client)
    assert s["total"] == 0
    assert s["reporting_installations"] == 1  # still alive, just no tabs


def test_tab_updates_in_place(client):
    report(client, PROFILE_A, [tab(1, url="https://chatgpt.com/", page_type="home")])
    report(client, PROFILE_A, [tab(1, url="https://chatgpt.com/c/abc", page_type="conversation")])
    assert summary(client)["total"] == 1


def test_same_page_in_many_tabs_counts_tabs_not_accounts(client):
    same = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    report(client, PROFILE_A, [tab(1, "claude", same), tab(2, "claude", same), tab(3, "claude", same)])
    assert summary(client)["claude"] == 3


def test_stale_installation_is_excluded_and_heartbeat_revives_it(client):
    report(client, PROFILE_A, [tab(1)])
    report(client, PROFILE_B, [tab(1, "claude", "https://claude.ai/new")])
    age_installation(PROFILE_B, 3600)  # default timeout is 90s
    s = summary(client)
    assert (s["total"], s["chatgpt"], s["claude"], s["reporting_installations"]) == (1, 1, 0, 1)

    assert client.post(f"/api/installations/{PROFILE_B}/heartbeat").status_code == 204
    assert summary(client)["total"] == 2


def test_heartbeat_for_unknown_installation_is_404(client):
    assert client.post(f"/api/installations/{uuid.uuid4()}/heartbeat").status_code == 404


def test_stale_timeout_is_configurable(client, monkeypatch):
    report(client, PROFILE_A, [tab(1)])
    age_installation(PROFILE_A, 20)
    assert summary(client)["total"] == 1  # 20s < 90s default
    monkeypatch.setenv("BM_STALE_SECONDS", "10")
    s = summary(client)
    assert s["total"] == 0
    assert s["stale_after_seconds"] == 10


def test_very_old_tab_rows_are_pruned(client):
    report(client, PROFILE_A, [tab(1)])
    age_installation(PROFILE_A, 2 * 24 * 3600)
    report(client, PROFILE_B, [])  # any snapshot triggers pruning
    db = connect()
    n = db.execute(
        "SELECT COUNT(*) FROM tab_presence WHERE browser_installation_id = ?", (PROFILE_A,)
    ).fetchone()[0]
    db.close()
    assert n == 0


def test_installations_list(client):
    report(client, PROFILE_A, [tab(1)], label="Work", extension_version="0.2.0")
    report(client, PROFILE_B, [tab(1), tab(2)])
    age_installation(PROFILE_B, 3600)
    by_id = {i["id"]: i for i in client.get("/api/installations").json()}
    assert by_id[PROFILE_A]["reporting"] is True
    assert by_id[PROFILE_A]["label"] == "Work"
    assert by_id[PROFILE_A]["tab_count"] == 1
    assert by_id[PROFILE_B]["reporting"] is False
    assert by_id[PROFILE_B]["tab_count"] == 0


def test_label_is_kept_when_later_snapshots_omit_it(client):
    report(client, PROFILE_A, [], label="Work")
    report(client, PROFILE_A, [])
    assert client.get("/api/installations").json()[0]["label"] == "Work"


def test_validation(client):
    assert report(client, "not-a-uuid", []).status_code == 422
    assert report(client, PROFILE_A, [tab(1), tab(1)]).status_code == 422  # duplicate key
    assert report(client, PROFILE_A, [tab(1, provider="gemini")]).status_code == 422
    assert report(client, PROFILE_A, [{**tab(1), "title": "secret chat title"}]).status_code == 422
    assert report(client, PROFILE_A, [tab(i) for i in range(501)]).status_code == 422


def test_cross_site_write_is_blocked(client):
    res = client.put(
        f"/api/installations/{PROFILE_A}/snapshot",
        json={"tabs": []},
        headers={"Origin": "https://evil.example"},
    )
    assert res.status_code == 403