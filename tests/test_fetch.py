import json
import urllib.error

import pytest

from cibus_budget_pace import fetch

TOKEN = {"cookie": "token_ABC", "value": "x"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    f = tmp_path / "token"
    f.write_text(json.dumps(TOKEN))
    monkeypatch.setattr(fetch, "TOKEN_FILE", f)
    logins = []
    monkeypatch.setattr(fetch, "auto_login", lambda debug=False: logins.append(1) or True)
    return logins


def responses(monkeypatch, *items):
    it = iter(items)

    def call(t):
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(fetch, "_call", call)


def test_ok(env, monkeypatch):
    responses(monkeypatch, {"budget_balance": "123.5"})
    assert fetch.fetch_balance() == 123.5
    assert env == []


def test_expired_body_refreshes_once(env, monkeypatch):
    responses(monkeypatch, {"code": 177, "msg": "no token", "http_code": 401}, {"budget_balance": 60})
    assert fetch.fetch_balance() == 60
    assert len(env) == 1


def test_expired_http_error_refreshes(env, monkeypatch):
    err = urllib.error.HTTPError("u", 401, "x", {}, None)
    responses(monkeypatch, err, {"budget_balance": 5})
    assert fetch.fetch_balance() == 5


def test_still_unauthorized_after_login(env, monkeypatch):
    bad = {"code": 177, "http_code": 401}
    responses(monkeypatch, bad, bad)
    with pytest.raises(SystemExit, match="OTP"):
        fetch.fetch_balance()
    assert len(env) == 1


def test_shape_change_no_relogin(env, monkeypatch):
    responses(monkeypatch, {"balance": 10, "name": "x"})
    with pytest.raises(SystemExit, match="API changed.*balance, name"):
        fetch.fetch_balance()
    assert env == []


def test_other_api_error_no_relogin(env, monkeypatch):
    responses(monkeypatch, {"code": 726, "msg": "Empty values", "http_code": 200})
    with pytest.raises(SystemExit, match="API error: code 726"):
        fetch.fetch_balance()
    assert env == []


def test_server_error_no_relogin(env, monkeypatch):
    responses(monkeypatch, urllib.error.HTTPError("u", 500, "x", {}, None))
    with pytest.raises(SystemExit, match="HTTP 500"):
        fetch.fetch_balance()
    assert env == []


class FakeResp:
    def __init__(self, body):
        self.body = body

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_call_builds_request(monkeypatch):
    seen = {}

    def urlopen(req, timeout):
        seen["req"], seen["timeout"] = req, timeout
        return FakeResp(b'{"budget_balance": 42}')

    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    out = fetch._call({"cookie": "token_abcd-1234", "value": "SECRET"})
    assert out == {"budget_balance": 42}
    req = seen["req"]
    assert req.full_url.endswith("/api/prx_user_info.py?version=0")
    assert req.get_header("Application-id") == "ABCD-1234"  # uppercase app id from cookie name
    assert req.get_header("Cookie") == "token=SECRET"
    assert seen["timeout"] == 30


def test_fetch_balance_via_urlopen_expired_then_ok(env, monkeypatch):
    bodies = iter([b'{"code": 177, "msg": "Can\'t find cookie token", "http_code": 401}',
                   b'{"budget_balance": 77.5}'])
    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda req, timeout: FakeResp(next(bodies)))
    assert fetch.fetch_balance() == 77.5
    assert len(env) == 1  # one silent re-login


def test_fetch_balance_no_token_and_login_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "TOKEN_FILE", tmp_path / "missing")
    monkeypatch.setattr(fetch, "auto_login", lambda debug=False: False)
    with pytest.raises(SystemExit, match="cibus-budget-pace login"):
        fetch.fetch_balance()


def test_login_failures_are_kind_login(env, monkeypatch):
    bad = {"code": 177, "http_code": 401}
    responses(monkeypatch, bad, bad)
    with pytest.raises(fetch.FetchError) as ei:
        fetch.fetch_balance()
    assert ei.value.kind == "login"


def test_other_failures_are_not_kind_login(env, monkeypatch):
    responses(monkeypatch, urllib.error.HTTPError("u", 500, "x", {}, None))
    with pytest.raises(fetch.FetchError) as ei:
        fetch.fetch_balance()
    assert ei.value.kind == "other"


@pytest.fixture
def sleeps(monkeypatch):
    waited = []
    monkeypatch.setattr(fetch.time, "sleep", waited.append)
    return waited


def test_network_down_then_up_retries(env, monkeypatch, sleeps):
    responses(monkeypatch, urllib.error.URLError("no wifi"), TimeoutError(), {"budget_balance": 9})
    assert fetch.fetch_balance(retry=True) == 9
    assert sleeps == [5, 15]
    assert env == []  # no pointless re-login


def test_network_down_gives_up_after_all_delays(env, monkeypatch, sleeps):
    responses(monkeypatch, *[urllib.error.URLError("no wifi")] * 5)
    with pytest.raises(fetch.FetchError, match="not reachable") as ei:
        fetch.fetch_balance(retry=True)
    assert ei.value.kind == "other"
    assert sleeps == list(fetch.RETRY_DELAYS)


def test_no_retry_by_default(env, monkeypatch, sleeps):
    responses(monkeypatch, urllib.error.URLError("no wifi"))
    with pytest.raises(fetch.FetchError, match="not reachable"):
        fetch.fetch_balance()
    assert sleeps == []


def test_server_error_retried(env, monkeypatch, sleeps):
    responses(monkeypatch, urllib.error.HTTPError("u", 503, "x", {}, None), {"budget_balance": 1})
    assert fetch.fetch_balance(retry=True) == 1
    assert sleeps == [5]


def test_client_error_not_retried(env, monkeypatch, sleeps):
    responses(monkeypatch, urllib.error.HTTPError("u", 404, "x", {}, None))
    with pytest.raises(fetch.FetchError, match="HTTP 404"):
        fetch.fetch_balance(retry=True)
    assert sleeps == []


def test_non_json_body_is_transient(env, monkeypatch, sleeps):
    responses(monkeypatch, json.JSONDecodeError("x", "<html>", 0), {"budget_balance": 2})
    assert fetch.fetch_balance(retry=True) == 2


def test_retry_then_expired_still_relogs_once(env, monkeypatch, sleeps):
    responses(monkeypatch, OSError("reset"), {"code": 1, "http_code": 401}, {"budget_balance": 3})
    assert fetch.fetch_balance(retry=True) == 3
    assert len(env) == 1
