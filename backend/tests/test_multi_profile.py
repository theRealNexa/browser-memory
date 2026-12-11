"""Backend-side versions of the milestone's Task 6 scenarios.

Each "profile" is a separate browser installation ID reporting to the same backend,
exactly as two Chrome profiles with the extension installed would.
"""

import uuid
from datetime import timedelta

from app.db import connect
from app.timeutil import iso, now_utc

PROFILE_A = str(uuid.uuid4())
PROFILE_B = str(uuid.uuid4())

GPT = "https://chatgpt.com/"
CLAUDE = "https://claude.ai/new"


def tab(key, provider, url):
    return {"tab_key": str(key), "provider": provider, "url": url, "page_type": "home"}


def gpt(key):
    return tab(key, "chatgpt", GPT)


def claude(key):
    return tab(key, "claude", CLAUDE)


def report(client, profile, tabs):
    res = client.put(f"/api/installations/{profile}/snapshot", json={"tabs": tabs})
    assert res.status_code == 200


def counts(client):
    s = client.get("/api/tabs/summary").json()
    return s["total"], s["chatgpt"], s["claude"], s["reporting_installations"]


def go_silent(profile, seconds):
    db = connect()
    with db:
        db.execute(
            "UPDATE browser_installations SET last_seen_at = ? WHERE id = ?",
            (iso(now_utc() - timedelta(seconds=seconds)), profile),
        )
    db.close()


def test_1_one_profile_one_chatgpt_tab(client):
    report(client, PROFILE_A, [gpt(1)])
    assert counts(client) == (1, 1, 0, 1)


def test_2_second_profile_with_two_claude_tabs(client):
    report(client, PROFILE_A, [gpt(1)])
    report(client, PROFILE_B, [claude(1), claude(2)])
    assert counts(client) == (3, 1, 2, 2)


def test_3_both_profiles_with_both_providers(client):
    report(client, PROFILE_A, [gpt(1), claude(2)])
    report(client, PROFILE_B, [gpt(1), gpt(2), claude(3)])
    assert counts(client) == (5, 3, 2, 2)


def test_4_closing_a_tab_decreases_the_count(client):
    report(client, PROFILE_A, [gpt(1), gpt(2)])
    report(client, PROFILE_B, [claude(1)])
    assert counts(client)[0] == 3
    report(client, PROFILE_A, [gpt(1)])  # tab 2 closed
    assert counts(client) == (2, 1, 1, 2)


def test_5_closing_a_window_removes_its_tabs(client):
    # Profile A has two windows; tabs 1-2 are in window 1, tabs 3-4 in window 2.
    report(client, PROFILE_A, [gpt(1), claude(2), gpt(3), claude(4)])
    assert counts(client)[0] == 4
    report(client, PROFILE_A, [gpt(1), claude(2)])  # window 2 closed
    assert counts(client) == (2, 1, 1, 1)


def test_6_stopped_profile_expires_without_affecting_the_other(client):
    report(client, PROFILE_A, [gpt(1), gpt(2)])
    report(client, PROFILE_B, [claude(1)])
    assert counts(client) == (3, 2, 1, 2)
    go_silent(PROFILE_B, 300)  # B's Chrome profile was closed, no more check-ins
    assert counts(client) == (2, 2, 0, 1)


def test_6b_profile_that_returns_is_counted_again(client):
    report(client, PROFILE_B, [claude(1)])
    go_silent(PROFILE_B, 300)
    assert counts(client)[0] == 0
    report(client, PROFILE_B, [claude(1)])  # profile reopened
    assert counts(client)[0] == 1


def test_7_same_account_in_many_tabs_counts_tabs(client):
    chat = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    report(client, PROFILE_A, [tab(1, "claude", chat), tab(2, "claude", chat)])
    report(client, PROFILE_B, [tab(1, "claude", chat)])
    assert counts(client) == (3, 0, 3, 2)


def test_account_registry_does_not_affect_tab_counts(client):
    report(client, PROFILE_A, [gpt(1)])
    before = counts(client)
    acct = client.post(
        "/api/accounts",
        json={"provider": "chatgpt", "email": "user@example.com", "display_name": "Personal"},
    ).json()
    assert counts(client) == before
    client.delete(f"/api/accounts/{acct['id']}")
    assert counts(client) == before