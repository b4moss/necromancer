import json

import pytest

from app.lib import opencloud


PLACEHOLDER_ENDPOINT = "https://example.invalid/dav/spaces/placeholder-space-id$placeholder/"
SECRET_TOKEN = "super-secret-app-token"


def write_opencloud_config(tmp_path, opencloud_section=None):
    if opencloud_section is None:
        opencloud_section = {
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "password": SECRET_TOKEN,
            "upload_folder": "Scans/",
            "delete_after_upload": False,
        }
    data = {"provider": "opencloud", "opencloud": opencloud_section}
    cfg = tmp_path / "upload.json"
    cfg.write_text(json.dumps(data), encoding="utf-8")
    return cfg


def test_load_opencloud_config_ok(tmp_path):
    cfg_path = write_opencloud_config(tmp_path)

    cfg = opencloud.load_opencloud_config(str(cfg_path))
    assert cfg["endpoint"].startswith("https://example.invalid/dav/spaces/")
    assert "$" in cfg["endpoint"]
    assert cfg["upload_folder"] == "Scans/"
    assert cfg["delete_after_upload"] is False


def test_load_opencloud_config_invalid_section(tmp_path):
    cfg_path = tmp_path / "upload.json"
    cfg_path.write_text(json.dumps({"provider": "opencloud", "opencloud": "oops"}), encoding="utf-8")

    with pytest.raises(ValueError):
        opencloud.load_opencloud_config(str(cfg_path))


def test_load_opencloud_config_missing_section(tmp_path):
    cfg_path = tmp_path / "upload.json"
    cfg_path.write_text(json.dumps({"provider": "opencloud"}), encoding="utf-8")

    with pytest.raises(ValueError):
        opencloud.load_opencloud_config(str(cfg_path))


@pytest.mark.parametrize(
    "bad_section",
    [
        {
            # missing password
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "upload_folder": "Scans/",
            "delete_after_upload": False,
        },
        {
            "endpoint": "",
            "username": "user",
            "password": SECRET_TOKEN,
            "upload_folder": "Scans/",
            "delete_after_upload": False,
        },
        {
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "password": SECRET_TOKEN,
            "upload_folder": "Scans/",
            "delete_after_upload": "yes",
        },
    ],
)
def test_load_opencloud_config_missing_or_invalid_keys(tmp_path, bad_section):
    cfg_path = write_opencloud_config(tmp_path, opencloud_section=bad_section)

    with pytest.raises(ValueError):
        opencloud.load_opencloud_config(str(cfg_path))


@pytest.mark.parametrize(
    "status_stdout,expected",
    [
        ("HTTP/1.1 201 Created\n", True),
        ("HTTP/1.1 405 Method Not Allowed\n", True),
        ("HTTP/1.1 409 Conflict\n", False),
        ("HTTP/1.1 401 Unauthorized\n", False),
        ("HTTP/1.1 500 Internal Server Error\n", False),
        ("", False),
    ],
)
def test_create_remote_directory_status_codes(monkeypatch, status_stdout, expected):
    """Single-segment path: one MKCOL; 409 is failure for OpenCloud."""
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
    }

    class DummyResult:
        def __init__(self, stdout):
            self.stdout = stdout
            self.stderr = ""

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(
        opencloud.subprocess,
        "run",
        lambda *a, **k: DummyResult(status_stdout),
    )

    assert opencloud.create_remote_directory("Scans/") is expected


def test_create_remote_directory_creates_parents_first(monkeypatch):
    """Nested path must MKCOL each segment (parent before child)."""
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
    }
    calls = []

    class DummyResult:
        def __init__(self, stdout):
            self.stdout = stdout
            self.stderr = ""

    def fake_run(cmd, **kwargs):
        assert isinstance(cmd, (list, tuple))
        assert kwargs.get("shell") in (None, False)
        url = cmd[-1]
        calls.append(url)
        return DummyResult("HTTP/1.1 201 Created\n")

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", fake_run)

    assert opencloud.create_remote_directory("Scans/20261015110135/") is True
    assert len(calls) == 2
    assert calls[0].endswith("/Scans/")
    assert calls[1].endswith("/Scans/20261015110135/")


def test_upload_file_to_opencloud_success_201(monkeypatch, tmp_path):
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
    }

    class DummyResult:
        def __init__(self):
            self.stdout = "HTTP/1.1 201 Created\n"
            self.stderr = ""
            self.returncode = 0

    file_path = tmp_path / "test.txt"
    file_path.write_text("hello", encoding="utf-8")

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", lambda *a, **k: DummyResult())

    assert opencloud.upload_file_to_opencloud(str(file_path)) is True


def test_upload_file_to_opencloud_success_204(monkeypatch, tmp_path):
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
    }

    class DummyResult:
        def __init__(self):
            self.stdout = "HTTP/1.1 204 No Content\n"
            self.stderr = ""
            self.returncode = 0

    file_path = tmp_path / "test.txt"
    file_path.write_text("hello", encoding="utf-8")

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", lambda *a, **k: DummyResult())

    assert opencloud.upload_file_to_opencloud(str(file_path)) is True


def test_upload_file_to_opencloud_default_remote_path(monkeypatch, tmp_path):
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
    }
    seen = {}

    class DummyResult:
        def __init__(self):
            self.stdout = "HTTP/1.1 201 Created\n"
            self.stderr = ""
            self.returncode = 0

    def fake_run(cmd, **kwargs):
        seen["url"] = cmd[-1]
        return DummyResult()

    file_path = tmp_path / "scan.jpg"
    file_path.write_text("img", encoding="utf-8")

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", fake_run)

    assert opencloud.upload_file_to_opencloud(str(file_path)) is True
    assert seen["url"].endswith("/Scans/scan.jpg")


def test_upload_file_to_opencloud_missing_file(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(
        opencloud,
        "load_opencloud_config",
        lambda: {
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "password": SECRET_TOKEN,
            "upload_folder": "Scans/",
        },
    )

    ok = opencloud.upload_file_to_opencloud(str(tmp_path / "no.txt"))
    captured = capsys.readouterr()
    assert ok is False
    assert "not found" in captured.out


def test_upload_file_to_opencloud_http_error(monkeypatch, tmp_path):
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
    }

    class DummyResult:
        def __init__(self):
            self.stdout = "HTTP/1.1 403 Forbidden\n"
            self.stderr = ""
            self.returncode = 0

    file_path = tmp_path / "test.txt"
    file_path.write_text("hello", encoding="utf-8")

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", lambda *a, **k: DummyResult())

    assert opencloud.upload_file_to_opencloud(str(file_path)) is False


def test_upload_directory_to_opencloud_basic(monkeypatch, tmp_path):
    local_dir = tmp_path / "scan"
    local_dir.mkdir()
    (local_dir / "a.jpg").write_text("a", encoding="utf-8")
    (local_dir / "b.jpg").write_text("b", encoding="utf-8")

    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
        "delete_after_upload": False,
    }

    uploaded = []

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud, "create_remote_directory", lambda remote_dir: True)
    monkeypatch.setattr(
        opencloud,
        "upload_file_to_opencloud",
        lambda file_path, remote_path=None: uploaded.append((file_path, remote_path)) or True,
    )

    ok = opencloud.upload_directory_to_opencloud(str(local_dir), delete_after_upload=False)
    assert ok is True
    assert len(uploaded) == 2


def test_upload_directory_to_opencloud_create_remote_dir_fail(monkeypatch, tmp_path):
    local_dir = tmp_path / "scan"
    local_dir.mkdir()
    (local_dir / "a.jpg").write_text("a", encoding="utf-8")

    monkeypatch.setattr(
        opencloud,
        "load_opencloud_config",
        lambda: {
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "password": SECRET_TOKEN,
            "upload_folder": "Scans/",
            "delete_after_upload": False,
        },
    )
    monkeypatch.setattr(opencloud, "create_remote_directory", lambda remote: False)

    assert opencloud.upload_directory_to_opencloud(str(local_dir)) is False


def test_upload_directory_to_opencloud_no_files(monkeypatch, tmp_path):
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    monkeypatch.setattr(
        opencloud,
        "load_opencloud_config",
        lambda: {
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "password": SECRET_TOKEN,
            "upload_folder": "Scans/",
            "delete_after_upload": False,
        },
    )
    monkeypatch.setattr(opencloud, "create_remote_directory", lambda remote: True)

    assert opencloud.upload_directory_to_opencloud(str(empty_dir)) is False


def test_upload_directory_to_opencloud_delete_after(monkeypatch, tmp_path):
    local_dir = tmp_path / "scan"
    local_dir.mkdir()
    a = local_dir / "a.jpg"
    a.write_text("a", encoding="utf-8")

    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
        "delete_after_upload": True,
    }

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud, "create_remote_directory", lambda remote_dir: True)
    monkeypatch.setattr(
        opencloud,
        "upload_file_to_opencloud",
        lambda file_path, remote_path=None: True,
    )

    ok = opencloud.upload_directory_to_opencloud(str(local_dir), delete_after_upload=True)
    assert ok is True
    assert not a.exists()
    assert not local_dir.exists()


def test_upload_pdf_to_opencloud_success(monkeypatch, tmp_path):
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
        "delete_after_upload": False,
    }

    class DummyResult:
        def __init__(self):
            self.stdout = "HTTP/1.1 201 Created\n"
            self.stderr = ""
            self.returncode = 0

    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4 dummy")

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", lambda *a, **k: DummyResult())

    assert opencloud.upload_pdf_to_opencloud(str(pdf), delete_after_upload=False) is True


def test_upload_pdf_to_opencloud_delete_after(monkeypatch, tmp_path):
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
        "delete_after_upload": True,
    }

    class DummyResult:
        def __init__(self):
            self.stdout = "HTTP/1.1 201 Created\n"
            self.stderr = ""
            self.returncode = 0

    pdf = tmp_path / "doc2.pdf"
    pdf.write_bytes(b"%PDF-1.4 dummy")

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", lambda *a, **k: DummyResult())

    ok = opencloud.upload_pdf_to_opencloud(str(pdf), delete_after_upload=True)
    assert ok is True
    assert not pdf.exists()


def test_upload_pdf_to_opencloud_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(
        opencloud,
        "load_opencloud_config",
        lambda: {
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "password": SECRET_TOKEN,
            "upload_folder": "Scans/",
            "delete_after_upload": False,
        },
    )

    assert opencloud.upload_pdf_to_opencloud(str(tmp_path / "no.pdf")) is False


@pytest.mark.parametrize(
    "status_stdout,expected",
    [
        ("HTTP/1.1 207 Multi-Status\n", True),
        ("HTTP/1.1 200 OK\n", True),
        ("HTTP/1.1 500 Internal Server Error\n", False),
        ("", False),
    ],
)
def test_test_opencloud_connection_status(monkeypatch, status_stdout, expected):
    class DummyResult:
        def __init__(self):
            self.stdout = status_stdout
            self.stderr = ""
            self.returncode = 0

    monkeypatch.setattr(
        opencloud,
        "load_opencloud_config",
        lambda: {
            "endpoint": PLACEHOLDER_ENDPOINT,
            "username": "user",
            "password": SECRET_TOKEN,
        },
    )
    monkeypatch.setattr(opencloud.subprocess, "run", lambda *a, **k: DummyResult())

    assert opencloud.test_opencloud_connection() is expected


def test_curl_argv_no_shell_no_verbose_preserves_dollar(monkeypatch, capsys):
    """curl must be argv list, without -v, and keep $ in space-id unchanged."""
    cfg = {
        "endpoint": PLACEHOLDER_ENDPOINT,
        "username": "user",
        "password": SECRET_TOKEN,
        "upload_folder": "Scans/",
    }
    captured_cmds = []

    class DummyResult:
        def __init__(self):
            self.stdout = "HTTP/1.1 201 Created\n"
            self.stderr = ""
            self.returncode = 0

    def fake_run(cmd, **kwargs):
        captured_cmds.append((cmd, kwargs))
        assert isinstance(cmd, (list, tuple))
        assert kwargs.get("shell") in (None, False)
        assert "-v" not in cmd
        assert any("$" in str(arg) for arg in cmd)
        return DummyResult()

    monkeypatch.setattr(opencloud, "load_opencloud_config", lambda: cfg)
    monkeypatch.setattr(opencloud.subprocess, "run", fake_run)

    assert opencloud.create_remote_directory("Scans/") is True
    out = capsys.readouterr().out
    assert SECRET_TOKEN not in out
    assert "user:super-secret-app-token" not in out
    assert captured_cmds, "expected at least one curl invocation"
