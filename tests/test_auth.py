def test_no_header_401(client):
    r = client.get("/api/v1/jobs/abc")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_wrong_token_401(client):
    r = client.get("/api/v1/jobs/abc", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_good_token_passes_auth(client, auth):
    r = client.get("/api/v1/jobs/doesnotexist", headers=auth)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "JOB_NOT_FOUND"
    assert "X-RateLimit-Remaining" in r.headers


def test_rate_limited(client, auth):
    codes = [client.get("/api/v1/jobs/x", headers=auth).status_code for _ in range(7)]
    assert codes[-1] == 429
    r = client.get("/api/v1/jobs/x", headers={**auth, "Accept-Language": "en"})
    assert r.json()["error"]["code"] == "RATE_LIMITED"
