from __future__ import annotations

from typing import Any

from conftest import Api, check_error, check_json

FULL = {"language": "hi", "name": "  Meena ", "age_range": "35_44", "occupation": "Teacher",
        "life_stage": "parent", "answer_length": "short", "about_me": "I teach primary school."}


def test_get_profile_defaults(api: Api) -> None:
    token = api.signup(language="ta")
    p = check_json(api.client.get("/v1/profile", headers=api.h(token)), 200, "Profile")
    assert p["language"] == "ta"
    for f in ("name", "age_range", "occupation", "life_stage", "answer_length", "about_me"):
        assert p[f] is None


def test_put_full_then_partial_then_null_clears(api: Api) -> None:
    token = api.signup()
    p = check_json(api.client.put("/v1/profile", json=FULL, headers=api.h(token)), 200, "Profile")
    assert p["name"] == "Meena" and p["language"] == "hi" and p["answer_length"] == "short"
    first_updated = p["updated_at"]
    p = check_json(api.client.put("/v1/profile", json={"occupation": "Principal"}, headers=api.h(token)),
                   200, "Profile")
    assert p["occupation"] == "Principal"
    assert p["name"] == "Meena" and p["about_me"] == "I teach primary school." and p["language"] == "hi"
    assert p["updated_at"] > first_updated
    p = check_json(api.client.put("/v1/profile", json={"name": None, "about_me": "   "}, headers=api.h(token)),
                   200, "Profile")
    assert p["name"] is None and p["about_me"] is None and p["occupation"] == "Principal"
    p = check_json(api.client.put("/v1/profile", json={}, headers=api.h(token)), 200, "Profile")
    assert p["occupation"] == "Principal"
    me = check_json(api.client.get("/v1/me", headers=api.h(token)), 200, "User")
    assert me["profile"] == check_json(api.client.get("/v1/profile", headers=api.h(token)), 200, "Profile")


def test_put_validation(api: Api) -> None:
    token = api.signup()
    cases: list[tuple[dict[str, Any], str]] = [
        ({"language": "xx"}, "language"),
        ({"language": None}, "language"),
        ({"about_me": "a" * 501}, "about_me"),
        ({"name": "n" * 61}, "name"),
        ({"occupation": "o" * 81}, "occupation"),
        ({"age_range": "30s"}, "age_range"),
        ({"life_stage": "astronaut"}, "life_stage"),
        ({"answer_length": "huge"}, "answer_length"),
        ({"name": 42}, "name"),
    ]
    for body, field in cases:
        err = check_error(api.client.put("/v1/profile", json=body, headers=api.h(token)), 400, "invalid_request")
        assert field in err["error"]["details"]["fields"], (body, err)
    # nothing changed
    p = check_json(api.client.get("/v1/profile", headers=api.h(token)), 200, "Profile")
    assert p["language"] == "en" and p["name"] is None
    # trimming happens before the length check
    ok = check_json(api.client.put("/v1/profile", json={"about_me": "  " + "a" * 500 + "  "}, headers=api.h(token)),
                    200, "Profile")
    assert ok["about_me"] == "a" * 500
    check_error(api.client.put("/v1/profile", content=b"[1, 2]", headers=api.h(token)), 400, "invalid_request")
    check_error(api.client.put("/v1/profile", content=b"{oops", headers=api.h(token)), 400, "invalid_request")


def test_delete_clears_optional_keeps_language(api: Api) -> None:
    token = api.signup()
    check_json(api.client.put("/v1/profile", json=FULL, headers=api.h(token)), 200, "Profile")
    p = check_json(api.client.delete("/v1/profile", headers=api.h(token)), 200, "Profile")
    assert p["language"] == "hi"
    for f in ("name", "age_range", "occupation", "life_stage", "answer_length", "about_me"):
        assert p[f] is None


def test_profile_passed_to_pipeline(api: Api) -> None:
    token = api.signup()
    check_json(api.client.put("/v1/profile", json=FULL, headers=api.h(token)), 200, "Profile")
    events = api.ask_ok(token)
    assert events[0][1]["language"] == "hi"
    prof = api.pipeline.requests[-1].profile
    assert prof.language == "hi" and prof.name == "Meena" and prof.age_range == "35_44"
    assert prof.answer_length == "short" and prof.about_me == "I teach primary school."
