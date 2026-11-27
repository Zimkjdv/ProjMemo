from contextlib import ExitStack, closing, contextmanager
import asyncio
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import sys
import threading
import time

import httpx
import pytest

from app import launcher
from app.database_lock import DatabaseLockError, reserve_database

ROOT = Path(__file__).resolve().parents[1]


def test_non_windows_loop_policy_is_unchanged(monkeypatch):
    original = asyncio.get_event_loop_policy()
    monkeypatch.setattr(launcher.sys, "platform", "linux")
    with launcher.server_loop_policy():
        assert asyncio.get_event_loop_policy() is original
    assert asyncio.get_event_loop_policy() is original


def test_dev_source_copy_does_not_require_git_or_test_directories(tmp_path, monkeypatch):
    import uvicorn.supervisors
    (tmp_path / "app").mkdir()
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher.sys, "platform", "linux")  # Only inspect config/watcher inputs here.
    seen = {}
    class FakeReload:
        def __init__(self, config, target, sockets):
            seen["config"] = config
        def run(self):
            pass
    monkeypatch.setattr(uvicorn.supervisors, "ChangeReload", FakeReload)
    with closing(launcher.bind_local_socket(0, 0)) as reserved:
        assert launcher.serve(reserved, development=True) == 0
    assert seen["config"].reload_dirs == [tmp_path / "app"]
    assert seen["config"].reload_excludes == []


@pytest.mark.parametrize("value", ["0", "65536", "bad", "8000 & echo unsafe", "-1"])
def test_invalid_environment_port_is_not_executed(monkeypatch, value):
    monkeypatch.setenv("PROJMEMO_PORT", value)
    with pytest.raises(SystemExit) as error:
        launcher.arguments([])
    assert error.value.code == 2


def test_bounded_range_and_fixed_host_worker(monkeypatch):
    monkeypatch.setenv("PROJMEMO_PORT", "8123")
    args = launcher.arguments([])
    assert (args.port, args.port_end, args.dev) == (8123, 8222, False)
    args = launcher.arguments(["--port", "65535", "--dev"])
    assert (args.port, args.port_end, args.dev) == (65535, 65535, True)
    for invalid in (["--port", "8000", "--port-end", "8100"], ["--port-end", "8122"], ["--host", "0.0.0.0"], ["--workers", "2"]):
        with pytest.raises(SystemExit):
            launcher.arguments(invalid)


def test_bound_socket_stays_exclusive_and_exhaustion_is_clear():
    with closing(launcher.bind_local_socket(0, 0)) as reserved:
        port = reserved.getsockname()[1]
        with closing(socket.socket()) as competitor:
            with pytest.raises(OSError):
                competitor.bind(("127.0.0.1", port))
        with pytest.raises(RuntimeError, match="No available local port"):
            launcher.bind_local_socket(port, port)


def test_normal_mode_passes_same_socket_and_forces_single_worker(monkeypatch):
    import uvicorn

    seen = {}

    class FakeServer:
        started = True

        def __init__(self, config):
            seen["config"] = config

        def run(self, *, sockets):
            seen["sockets"] = sockets

    monkeypatch.setenv("WEB_CONCURRENCY", "8")
    monkeypatch.setattr(uvicorn, "Server", FakeServer)
    with closing(launcher.bind_local_socket(0, 0)) as reserved:
        assert launcher.serve(reserved) == 0
        assert seen["sockets"] == [reserved]
        assert seen["config"].host == "127.0.0.1"
        assert seen["config"].workers == 1
        assert seen["config"].reload is False
        assert seen["config"].access_log is False


def test_dependency_failure_is_clear_without_exception_content(monkeypatch, capsys):
    def fail(_name):
        raise ImportError("fixture-sensitive-value")

    monkeypatch.setattr(launcher.importlib, "import_module", fail)
    assert launcher.check_dependencies() is False
    output = capsys.readouterr().err
    assert "setup-local.bat" in output
    assert "fixture-sensitive-value" not in output


def test_database_reservation_uses_resolved_paths_and_does_not_create_database(tmp_path):
    database = tmp_path / "fixture.db"
    alias = tmp_path / ".." / tmp_path.name / database.name
    with reserve_database(database):
        with pytest.raises(DatabaseLockError, match=r"\[DATABASE_IN_USE\]"):
            reserve_database(alias)
        with reserve_database(database.with_name("other.db")):
            assert not database.exists()
    with reserve_database(alias):
        assert not database.exists()


def test_launcher_refuses_reserved_database_before_binding_or_initializing(tmp_path, monkeypatch, capsys):
    database = tmp_path / "fixture.db"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PROJMEMO_DB_PATH", str(database))
    monkeypatch.setattr(launcher, "check_dependencies", lambda: True)

    def unexpected(*_args, **_kwargs):
        pytest.fail("A duplicate launch reached socket binding or the application")

    monkeypatch.setattr(launcher, "bind_local_socket", unexpected)
    monkeypatch.setattr(launcher, "serve", unexpected)
    with reserve_database(database):
        assert launcher.main(["--dev"]) == 2
        assert "[DATABASE_IN_USE]" in capsys.readouterr().err
    assert not database.exists()
    assert not (tmp_path / "logs").exists()


def test_database_reservation_rejects_hard_links_without_opening_sqlite(tmp_path):
    database = tmp_path / "fixture.db"
    database.write_bytes(b"fixture data")
    alias = database.with_name("alias.db")
    try:
        os.link(database, alias)
    except OSError as error:
        pytest.skip(f"Fixture filesystem does not allow hard links: {error}")
    for path in (database, alias):
        with pytest.raises(DatabaseLockError, match=r"\[DATABASE_HARDLINK\]"):
            reserve_database(path)
        assert path.read_bytes() == b"fixture data"
    assert not (tmp_path / ".projmemo-locks").exists()


def test_database_reservation_does_not_use_lock_directory_as_database(tmp_path):
    directory = tmp_path / ".projmemo-locks"
    for path in (directory, directory / "fixture.db"):
        with pytest.raises(DatabaseLockError, match=r"\[DATABASE_LOCK_FAILED\]"):
            reserve_database(path)
    assert not directory.exists()


def _assert_duplicate_is_refused(database, port, *, development=False, batch=False):
    # The existing service owns this port. A duplicate must report its DB
    # before it gets as far as the socket check (even with no alternate port).
    ports = ["--port", str(port), "--port-end", str(port)]
    if batch:
        script = ROOT / ("run-dev.bat" if development else "run-local.bat")
        command = f'cmd.exe /d /s /c ""{script}" {" ".join(ports)}"'
    else:
        command = [sys.executable, "-m", "app.launcher", *ports]
        if development:
            command.append("--dev")
    result = subprocess.run(command, cwd=database.parent, env=os.environ | {
        "PROJMEMO_DB_PATH": str(database), "PIP_NO_INDEX": "1", "PYTHONPATH": str(ROOT),
    }, capture_output=True, text=True, errors="replace", timeout=20)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "[DATABASE_IN_USE]" in result.stderr, result.stdout + result.stderr
    assert "PROJMEMO_DB_PATH" in result.stderr
    assert str(database) not in result.stderr
    assert "http://" not in result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="Windows socket spawn and batch baseline")
@pytest.mark.parametrize("development", [False, True])
@pytest.mark.parametrize("entry", ["module", "batch"])
def test_real_server_reuses_bound_socket_when_first_port_busy(tmp_path, development, entry):
    with closing(launcher.bind_local_socket(0, 0)) as occupied:
        first = occupied.getsockname()[1]
        if first > 65435:
            pytest.skip("Ephemeral port too close to range boundary")
        env = os.environ | {"PROJMEMO_DB_PATH": str(tmp_path / "fixture.db"), "PROJMEMO_PORT": str(first), "PIP_NO_INDEX": "1"}
        command = [sys.executable, "-m", "app.launcher"] + (["--dev"] if development else [])
        directory = ROOT
        if entry == "batch":
            directory = tmp_path / "other working directory with spaces"
            directory.mkdir()
            script = ROOT / ("run-dev.bat" if development else "run-local.bat")
            command = f'cmd.exe /d /s /c ""{script}" --port {first}"'
        process = subprocess.Popen(
            command, cwd=directory, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        lines = queue.Queue()
        output = []

        def collect():
            for line in process.stdout:
                output.append(line)
                lines.put(line)

        reader = threading.Thread(target=collect, daemon=True)
        reader.start()
        try:
            deadline = time.monotonic() + 25
            selected = None
            with httpx.Client(trust_env=False, timeout=0.5) as client:
                while time.monotonic() < deadline:
                    assert process.poll() is None, "".join(output)
                    try:
                        line = lines.get(timeout=0.05)
                        match = re.search(r"http://127\.0\.0\.1:(\d+)/", line)
                        if match:
                            selected = int(match.group(1))
                    except queue.Empty:
                        pass
                    if selected:
                        try:
                            response = client.get(f"http://127.0.0.1:{selected}/")
                            if response.status_code == 200:
                                break
                        except httpx.HTTPError:
                            pass
                else:
                    pytest.fail("Server did not become ready: " + "".join(output))
            assert first < selected <= first + 99
            assert "ProjMemo" in response.text
            assert (tmp_path / "fixture.db").exists()
            with httpx.Client(trust_env=False, timeout=2) as client:
                assert client.get(f"http://127.0.0.1:{selected}/health/ready").json() == {"status": "ready"}
                assert client.get(f"http://127.0.0.1:{selected}/?q=r07-secret-query-fixture").status_code == 200
            # Exercise normal and dev in both directions, including a Windows
            # case/relative spelling of the same file from a different cwd.
            alias = tmp_path / ".." / tmp_path.name / "FIXTURE.DB"
            _assert_duplicate_is_refused(alias, selected, development=not development, batch=entry == "batch")
            with httpx.Client(trust_env=False, timeout=2) as client:
                assert client.get(f"http://127.0.0.1:{selected}/health/ready").status_code == 200
        finally:
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=10)
            process.wait(timeout=10)
            reader.join(timeout=2)
            process.stdout.close()
        assert "r07-secret-query-fixture" not in "".join(output)
        assert "Installing collected packages" not in "".join(output)
        assert "Collecting " not in "".join(output)


@contextmanager
def _start_launcher(database, log, port, *, development=False):
    command = [sys.executable, "-m", "app.launcher", "--port", str(port), "--port-end", str(port)]
    if development:
        command.append("--dev")
    env = os.environ | {"PROJMEMO_DB_PATH": str(database), "PIP_NO_INDEX": "1", "PYTHONUTF8": "1"}
    with log.open("wb") as output, subprocess.Popen(command, cwd=ROOT, env=env,
            stdout=output, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=10)
            process.wait(timeout=10)


def _wait_ready(port, log, process):
    deadline = time.monotonic() + 25
    with httpx.Client(trust_env=False, timeout=.5) as client:
        while time.monotonic() < deadline:
            assert process.poll() is None, log.read_text(encoding="utf-8")
            try:
                if client.get(f"http://127.0.0.1:{port}/health/ready").status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(.05)
    pytest.fail(log.read_text(encoding="utf-8"))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process handles and real reload worker")
def test_database_lock_survives_supervisor_crash_and_releases_after_worker_exit(tmp_path):
    import _winapi

    database = tmp_path / "fixture.db"
    log = tmp_path / "dev.log"
    with closing(launcher.bind_local_socket(0, 0)) as first, closing(launcher.bind_local_socket(0, 0)) as second:
        port = first.getsockname()[1]
        other_port = second.getsockname()[1]
    with _start_launcher(database, log, port, development=True) as owner, ExitStack() as handles:
        _wait_ready(port, log, owner)
        output = log.read_text(encoding="utf-8")
        supervisor_pid = int(re.search(r"Started reloader process \[(\d+)\]", output).group(1))
        worker_pid = int(re.search(r"Started server process \[(\d+)\]", output).group(1))
        process_terminate = 0x0001
        supervisor = _winapi.OpenProcess(process_terminate | _winapi.SYNCHRONIZE, False, supervisor_pid)
        handles.callback(_winapi.CloseHandle, supervisor)
        worker = _winapi.OpenProcess(process_terminate | _winapi.SYNCHRONIZE, False, worker_pid)
        handles.callback(_winapi.CloseHandle, worker)

        other_log = tmp_path / "other.log"
        with _start_launcher(database.with_name("other.db"), other_log, other_port) as other:
            _wait_ready(other_port, other_log, other)
            _wait_ready(port, log, owner)

        try:
            _winapi.TerminateProcess(supervisor, 1)
            assert _winapi.WaitForSingleObject(supervisor, 5000) == _winapi.WAIT_OBJECT_0
            with httpx.Client(trust_env=False, timeout=3) as client:
                assert client.get(f"http://127.0.0.1:{port}/health/ready").status_code == 200
            _assert_duplicate_is_refused(database, port)
        finally:
            _winapi.TerminateProcess(worker, 1)
            assert _winapi.WaitForSingleObject(worker, 5000) == _winapi.WAIT_OBJECT_0

    restart_log = tmp_path / "restart.log"
    with _start_launcher(database, restart_log, port) as restarted:
        _wait_ready(port, restart_log, restarted)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows launcher subprocess baseline")
def test_real_startup_failure_is_nonzero_and_never_prints_database_contents(tmp_path):
    secret = "r07-secret-corrupt-database-fixture"
    path = tmp_path / "corrupt.db"
    path.write_bytes(secret.encode())
    with closing(launcher.bind_local_socket(0, 0)) as occupied:
        first = occupied.getsockname()[1]
        result = subprocess.run([sys.executable, "-m", "app.launcher", "--port", str(first)],
            cwd=ROOT, env=os.environ | {"PROJMEMO_DB_PATH": str(path)},
            capture_output=True, text=True, errors="replace", timeout=25)
    assert result.returncode == 3, result.stdout + result.stderr
    assert "DATABASE_INIT_FAILED" in result.stderr
    assert secret not in result.stdout + result.stderr
    assert path.read_bytes() == secret.encode()
