import json
import urllib.error

import pytest

from cibus_budget import fetch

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
