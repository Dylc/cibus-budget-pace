import os
import stat
import subprocess

import pytest

from cibus_budget_pace import config, fetch


def mode(p):
    return stat.S_IMODE(p.stat().st_mode)


def test_write_private_created_0600_even_with_open_umask(tmp_path):
    old = os.umask(0)
    try:
        config.write_private(tmp_path / "sub" / "f", "x")
    finally:
        os.umask(old)
    assert mode(tmp_path / "sub" / "f") == 0o600
    assert mode(tmp_path / "sub") == 0o700
    assert (tmp_path / "sub" / "f").read_text() == "x"
    assert not (tmp_path / "sub" / "f.tmp").exists()


def test_write_private_tightens_existing_file(tmp_path):
    f = tmp_path / "f"
    f.write_text("old")
    f.chmod(0o644)
    config.write_private(f, "new")
    assert mode(f) == 0o600 and f.read_text() == "new"


def test_write_private_stale_tmp_is_tightened(tmp_path):
    (tmp_path / "f.tmp").write_text("junk")
    (tmp_path / "f.tmp").chmod(0o666)
    config.write_private(tmp_path / "f", "ok")
    assert mode(tmp_path / "f") == 0o600


def test_save_config_and_token_are_private(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FILE", tmp_path / "config.toml")
    monkeypatch.setattr(fetch, "TOKEN_FILE", tmp_path / "token")
    config.save({"time": "08:45"})
    fetch._save_token({"cookie": "token_a", "value": "v"})
    assert mode(tmp_path / "config.toml") == 0o600
    assert mode(tmp_path / "token") == 0o600
    assert config.load() == {"time": "08:45"}


class Run:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def test_keychain_set_password_not_in_argv(monkeypatch):
    monkeypatch.setattr(config, "IS_MAC", True)
    seen = {}

    def run(argv, **kw):
        seen["argv"], seen["input"] = argv, kw.get("input")
        return Run()

    monkeypatch.setattr(subprocess, "run", run)
    config.keychain_set("me@x.com", 'p"a\\ss w0rd')
    assert seen["argv"] == ["security", "-i"]
    assert "ss w0rd" not in " ".join(seen["argv"])
    assert seen["input"] == (f'add-generic-password -U -s "{config.SERVICE}" -a "me@x.com" '
                             '-w "p\\"a\\\\ss w0rd"\n')


@pytest.mark.parametrize("bad", ["a\nb", "a\rb", "a\0b"])
def test_keychain_set_rejects_line_breaks(monkeypatch, bad):
    monkeypatch.setattr(config, "IS_MAC", True)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("must not run"))
    with pytest.raises(ValueError):
        config.keychain_set("u", bad)
    with pytest.raises(ValueError):
        config.keychain_set(bad, "pw")


def test_keychain_set_failure_raises(monkeypatch):
    monkeypatch.setattr(config, "IS_MAC", True)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Run(1, stderr="denied"))
    with pytest.raises(RuntimeError, match="denied"):
        config.keychain_set("u", "p")


@pytest.mark.parametrize("stderr,want", [
    ('keychain: "x"\npassword: "plain pw"\n', "plain pw"),
    ('password: 0xC3BC6EC3AFE282AC  "\\303\\274n\\303\\257\\342\\202\\254"\n', "ünï€"),
    ('password: "dq"uote"\n', 'dq"uote'),
])
def test_keychain_get_parses(monkeypatch, stderr, want):
    monkeypatch.setattr(config, "IS_MAC", True)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Run(0, stderr=stderr))
    assert config.keychain_get("u") == want


def test_keychain_get_missing(monkeypatch):
    monkeypatch.setattr(config, "IS_MAC", True)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Run(44))
    assert config.keychain_get("u") is None


def test_legacy_keys_are_renamed_on_load(tmp_path, monkeypatch):
    f = tmp_path / "config.toml"
    f.write_text("light = 40\nstrong = 70\n")
    monkeypatch.setattr(config, "FILE", f)
    assert config.load() == {"notice": 40, "warning": 70}


def test_coerce_accepts_legacy_key():
    assert config.coerce("light", "40") == 40
    assert config.coerce("critical", "0") == 0


def test_linux_secret_set_password_on_stdin(monkeypatch):
    monkeypatch.setattr(config, "IS_MAC", False)
    seen = {}

    def run(argv, **kw):
        seen["argv"], seen["input"] = argv, kw.get("input")
        return Run()

    monkeypatch.setattr(subprocess, "run", run)
    config.keychain_set("me@x.com", "s3cret pw")
    assert seen["argv"][:2] == ["secret-tool", "store"]
    assert "s3cret" not in " ".join(seen["argv"])
    assert seen["input"] == "s3cret pw"


def test_linux_secret_get_and_missing(monkeypatch):
    monkeypatch.setattr(config, "IS_MAC", False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Run(0, stdout="pw"))
    assert config.keychain_get("u") == "pw"
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Run(1))
    assert config.keychain_get("u") is None

    def boom(*a, **k):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", boom)
    assert config.keychain_get("u") is None  # no secret-tool: fall back to CIBUS_PASS
    with pytest.raises(RuntimeError, match="secret-tool"):
        config.keychain_set("u", "p")
