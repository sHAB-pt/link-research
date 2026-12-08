"""Live acceptance test. Use a disposable workspace and retain state across restart."""
import argparse
import hashlib
import io
import http.client
import json
import time
import wave
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

AUTH: dict[str, str] = {}

PAYLOAD = b"LINK Research synthetic smoke test fixture\n"


def audio_fixture():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes([128]) * 80)
    return buffer.getvalue()


def request(base, path, status=200, method="GET", body=None, headers=None, raw=False):
    headers = {**AUTH, **(headers or {})}
    if isinstance(body, dict):
        body = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        response = urlopen(Request(base + path, data=body, headers=headers, method=method), timeout=10)
    except HTTPError as error:
        response = error
    with response:
        content = response.read()
        expected = status if isinstance(status, tuple) else (status,)
        assert response.status in expected, (path, response.status, content[:300])
        if raw:
            return content, response.headers
        return json.loads(content) if content else None


def wait_for_health(base):
    deadline = time.monotonic() + 10
    while True:
        try:
            return request(base, "/api/health")
        except (URLError, ConnectionError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.2)


def verify(base, state):
    case_id, evidence_id = state["case_id"], state["evidence_id"]
    record = request(base, f"/api/cases/{case_id}")
    assert record["title"] == state["title"]
    assert record["story"]["country"] == "Portugal"
    assert record["story"]["category"] == "Test artifact"
    assert record["story"]["historical_context"] == "Synthetic historical context"
    assert record["story"]["witness_claims"] == "Synthetic claim"
    assert record["story"]["contradictions"] == "Synthetic contradiction"
    assert record["story"]["uncertainty_km"] == 10
    assert record["story"]["timeline"][0]["date"] == "2026-03"
    assert record["story"]["timeline"][1]["date"] == "2026-04-15"
    metadata = request(base, f"/api/evidence?case_id={case_id}")
    assert len(metadata) == 2
    meta = next(item for item in metadata if item["id"] == evidence_id)
    assert meta["id"] == evidence_id
    assert meta["sha256"] == hashlib.sha256(PAYLOAD).hexdigest()
    assert meta["size"] == len(PAYLOAD)
    assert meta["filename"] == "fixture.txt"
    assert meta["role"] == "document"
    assert meta["provenance"] == "Locally generated test bytes."
    assert meta["classification"] == "generated material"
    download, headers = request(base, f"/api/evidence/{evidence_id}/download", raw=True)
    assert download == PAYLOAD
    assert headers["Content-Disposition"] == 'attachment; filename="fixture.txt"'
    assert headers["Content-Type"] == "application/octet-stream"
    assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert headers["Cache-Control"] == "no-store"
    request(base, f"/api/evidence/{evidence_id}/image", 415)
    request(base, f"/api/evidence/{evidence_id}/play", 415)
    audio, audio_headers = request(base, f"/api/evidence/{state['audio_id']}/play", raw=True)
    assert audio == audio_fixture() and audio_headers["Content-Type"] == "audio/wav"
    exported = request(base, f"/api/export?case_id={case_id}")
    assert exported["schema_version"] == 4
    assert len(exported["cases"]) == 1
    assert exported["evidence"] == metadata
    assert exported["hypotheses"][0]["title"] == "Testable hypothesis"
    assert exported["sources"][0]["archive"] == "Synthetic archive"
    assert exported["sources"][0]["archive_record_id"] == "TEST-001"
    assert exported["sources"][0]["event_on"] == "2007-01-01"
    assert exported["sources"][0]["captured_on"] == "2026-01-01"
    assert PAYLOAD.decode().strip() not in json.dumps(exported)


def create(base):
    health = wait_for_health(base)
    assert health["status"] == "ok" and health["version"] == "0.2.1"
    html, headers = request(base, "/", raw=True)
    assert b"<title>LINK Research</title>" in html
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    before = request(base, "/api/dashboard")["counts"]
    assert before == {"cases": 2, "evidence": 0, "hypotheses": 0, "sources": 0}
    seeds = {case["title"]: case["story"] for case in request(base, "/api/cases")}
    assert set(seeds) == {"Jonathan Reed / LINK Artifact", "CARET / Isaac"}
    assert seeds["Jonathan Reed / LINK Artifact"]["timeline"][0]["classification"] == "unverified claim"
    assert seeds["CARET / Isaac"]["latitude"] is None
    assert {story["topic"] for story in seeds.values()} == {"Reported glyphs"}
    request(base, "/api/cases", 403, "POST", {"title": "Blocked"}, {"Origin": "https://example.invalid"})
    request(base, "/api/cases", 403, "POST", {"title": "Blocked"}, {"Sec-Fetch-Site": "cross-site"})
    request(base, "/api/cases", 400, headers={"Host": "example.invalid"}, raw=True)
    request(base, "/api/cases", 422, "POST", {"title": "  "})
    temporary = request(base, "/api/cases", 201, "POST", {"title": "Temporary"})
    request(base, f"/api/cases/{temporary['id']}", 204, "DELETE")
    request(base, f"/api/cases/{temporary['id']}", 404)

    case = request(base, "/api/cases", 201, "POST", {"title": "Smoke fixture"})
    case_url = f"/api/cases/{case['id']}"
    title = "Synthetic acceptance fixture"
    updated = request(base, case_url, 200, "PUT", {"title": title, "status": "closed"})
    assert updated["status"] == "closed"
    story = {
        "country": "Portugal", "region": "Lisbon", "latitude": 38.7, "longitude": -9.1,
        "location_note": "Synthetic test marker.", "topic": "Synthetic test",
        "category": "Test artifact", "uncertainty_km": 10,
        "historical_context": "Synthetic historical context", "witness_claims": "Synthetic claim",
        "contradictions": "Synthetic contradiction",
        "timeline": [{"date": "2026-04-15", "title": "Second event"},
                     {"date": "2026-03", "title": "First event"}],
    }
    request(base, case_url, 422, "PUT", {"title": title, "story": {"latitude": 25}})
    request(base, case_url, 422, "PUT", {"title": title, "story": {"uncertainty_km": 10}})
    request(base, case_url, 422, "PUT", {"title": title, "story": {
        "timeline": [{"date": "2026-02-31", "title": "Impossible date"}],
    }})
    request(base, case_url, 200, "PUT", {"title": title, "status": "closed", "story": story})
    request(base, case_url, 200, "PUT", {"title": title, "status": "closed"})
    request(base, case_url + "/hypotheses", 201, "POST", {"title": "Testable hypothesis"})
    request(base, case_url + "/sources", 422, "POST", {"title": "Bad URL", "url": "javascript:alert(1)"})
    request(base, case_url + "/sources", 422, "POST", {
        "title": "Synthetic credential check", "url": "https://example:placeholder@example.invalid/",
    })
    request(base, case_url + "/sources", 201, "POST", {
        "title": "Reserved example URL", "url": "https://example.invalid/",
        "captured_on": "2026-01-01", "event_on": "2007-01-01",
        "archive": "Synthetic archive", "archive_record_id": "TEST-001",
    })

    query = urlencode({
        "filename": "../../fixture.txt", "provenance": "Locally generated test bytes.",
        "classification": "generated material", "role": "document",
    })
    path = case_url + "/evidence?" + query
    request(base, path, 422, "POST", b"")
    request(base, f"/api/cases/{uuid4()}/evidence?{query}", 404, "POST", PAYLOAD)
    parsed = urlsplit(base)
    with_connection = http.client.HTTPConnection(parsed.netloc, timeout=10)
    try:
        with_connection.putrequest("POST", path)
        with_connection.putheader("Content-Length", str(health["upload_limit"] + 1))
        for key, value in AUTH.items():
            with_connection.putheader(key, value)
        with_connection.endheaders()
        with with_connection.getresponse() as response:
            assert response.status == 413
    finally:
        with_connection.close()

    evidence = request(base, path, 201, "POST", PAYLOAD, {"Origin": base})
    request(base, "/api/evidence/not-a-uuid/download", 422)
    request(base, "/api/evidence/%2e%2e/download", 422)
    request(base, f"/api/evidence/{uuid4()}/download", 404)
    request(base, case_url, 409, "DELETE")
    after = request(base, "/api/dashboard")["counts"]
    assert after == {key: count + 1 for key, count in before.items()}
    audio_query = urlencode({"filename": "synthetic.wav", "provenance": "Synthetic audio fixture.",
                             "classification": "generated material"})
    audio = request(base, case_url + "/evidence?" + audio_query, 201, "POST", audio_fixture())
    return {"case_id": case["id"], "evidence_id": evidence["id"], "audio_id": audio["id"], "title": title}


def sign_in(base, username, password):
    AUTH.clear()
    response, headers = request(base, "/api/session", 200, "POST",
                                {"username": username, "password": password}, raw=True)
    identity = json.loads(response)
    cookie = headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    AUTH.update({"Cookie": cookie.split(";", 1)[0], "X-Link-CSRF": identity["csrf"]})
    return identity


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["create", "verify"])
    parser.add_argument("state", type=Path)
    parser.add_argument("--url", default="http://localhost:18080")
    parser.add_argument("--password-file", type=Path, required=True)
    args = parser.parse_args()
    wait_for_health(args.url)
    sign_in(args.url, "test-administrator", args.password_file.read_text().strip())
    state = create(args.url) if args.phase == "create" else json.loads(args.state.read_text())
    verify(args.url, state)
    if args.phase == "create":
        args.state.write_text(json.dumps(state))
    print(f"PASS {args.phase}")
