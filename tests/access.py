"""Role, privacy, moderation, upload, and session integration checks."""
import argparse
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import urlencode

from smoke import AUTH, request, sign_in


def verify(base, admin_password):
    def call(path, *args, **kwargs):
        return request(base, "/api/" + path, *args, **kwargs)

    def use(headers):
        AUTH.clear()
        AUTH.update(headers)

    assert call("session") == {"role": "visitor"}
    call("cases", 401, "POST", {"title": "Anonymous fixture"})
    call("export", 401)
    assert len(call("cases")) == 2

    admin = sign_in(base, "test-administrator", admin_password)
    admin_headers = AUTH.copy()
    call("cases", 413, "POST", {"title": "Synthetic oversized JSON", "summary": "x" * (1024 * 1024)})
    assert call("session")["role"] == "administrator"
    passwords = {role: token_urlsafe(24) for role in ("researcher", "peer", "moderator")}
    accounts = {}
    for username, password in passwords.items():
        accounts[username] = call("admin/users", 201, "POST", {
            "username": username, "password": password,
            "role": "moderator" if username == "moderator" else "researcher",
        })["id"]
    call(f"admin/users/{admin['id']}", 409, "PUT", {"role": "researcher", "active": True})

    sign_in(base, "researcher", passwords["researcher"])
    researcher = AUTH.copy()
    call("cases", 403, "POST", {"title": "CSRF", "visibility": "private"}, {"X-Link-CSRF": "invalid"})
    call("admin/users", 403)
    call("moderation", 403)
    call("cases", 403, "POST", {"title": "Unsafe public creation", "visibility": "public"})
    case = call("cases", 201, "POST", {"title": "Synthetic private moderation case", "summary": "<script>fixture</script>"})
    case_path = f"cases/{case['id']}"
    call(case_path + "/hypotheses", 201, "POST", {"title": "Synthetic private hypothesis"})
    call(case_path + "/sources", 201, "POST", {"title": "Synthetic source", "url": "https://example.invalid/"})
    rights = "Synthetic fixture released for the test."
    query = urlencode({"filename": "sample.txt", "provenance": "Generated for this test", "rights": rights,
                       "source_url": "https://example.invalid/sample.txt"})
    evidence_path = f"{case_path}/evidence?{query}"
    call(evidence_path, 415, "POST", b"<svg><script>fixture</script></svg>")
    original = b"synthetic role and moderation test"
    item = call(evidence_path, 201, "POST", original)
    item_path = f"evidence/{item['id']}"
    call(evidence_path, 409, "POST", original)
    assert call(item_path + "/submit", 200, "POST")["publication"] == "pending"
    call(item_path + "/review", 403, "POST", {"decision": "approved"})

    for headers in ({}, None):
        if headers == {}:
            use({})
        else:
            sign_in(base, "peer", passwords["peer"])
        call(case_path, 404)
        for table in ("evidence", "hypotheses", "sources"):
            call(f"{table}?case_id={case['id']}", 404)
        for route in ("download", "image", "play"):
            call(f"{item_path}/{route}", 404)
        assert not any(row["id"] == case["id"] for row in call("dashboard")["recent_cases"])
        assert not any(row["id"] == item["id"] for row in call("evidence"))
        if headers is None:
            call(case_path, 404, "PUT", {"title": "Unauthorized edit"})
            call(f"export?case_id={case['id']}", 404)

    sign_in(base, "moderator", passwords["moderator"])
    moderator = AUTH.copy()
    call(case_path, 404)
    assert any(row["id"] == item["id"] for row in call("moderation"))
    assert call(item_path + "/download", raw=True)[0] == original
    call(item_path + "/review", 422, "POST", {"decision": "rejected"})
    call(item_path + "/review", 200, "POST", {"decision": "rejected", "note": "Synthetic rejection"})
    call(item_path + "/download", 404)

    use(researcher)
    call(item_path + "/rights", 200, "PUT", {"rights": rights, "source_url": "https://example.invalid/revised"})
    call(item_path + "/submit", 200, "POST")
    use(moderator)
    call(item_path + "/review", 200, "POST", {"decision": "approved"})
    use({})
    call(item_path + "/download", 404)
    use(admin_headers)
    call(case_path, 200, "PUT", {"title": case["title"], "summary": case["summary"], "visibility": "public"})
    use({})
    assert call(case_path)["summary"] == case["summary"]
    assert call(item_path + "/download", raw=True)[0] == original
    public = next(row for row in call("evidence") if row["id"] == item["id"])
    assert "review_note" not in public and "submitter_id" not in public

    use(researcher)
    call(case_path, 404, "PUT", {"title": "Edit blocked after publication"})
    call(item_path + "/withdraw", 200, "POST")
    use({})
    call(item_path + "/download", 404)
    use(admin_headers)
    call("admin/platform", 200, "PUT", {"public_enabled": False})
    use({})
    assert call("cases") == []
    use(admin_headers)
    call("admin/platform", 200, "PUT", {"public_enabled": True})
    call(f"admin/users/{accounts['moderator']}", 200, "PUT", {"role": "moderator", "active": False})
    assert "evidence_approved" in {row["action"] for row in call("admin/audit")}
    use(moderator)
    call("moderation", 401)

    # Allow for crossing a fixed-window boundary during prior role checks.
    use({})
    for _ in range(13):
        outcome = call("session", (401, 429), "POST", {"username": "researcher", "password": "intentionally-invalid"})
        if outcome["detail"] == "Request limit exceeded":
            break
    else:
        raise AssertionError("Login attempts were not throttled")
    print("PASS visitor privacy, CSRF, ownership, moderation, duplicate detection, revocation, and rate limiting")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:18080")
    parser.add_argument("--password-file", type=Path, required=True)
    args = parser.parse_args()
    verify(args.url, args.password_file.read_text().strip())
