"""Run the browser receipt test with a real restart in an isolated PostgreSQL schema."""

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def ready(origin, worker):
    deadline = time.monotonic() + 150
    while worker.poll() is None and time.monotonic() < deadline:
        try:
            with urlopen(origin + "/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (URLError, OSError):
            time.sleep(0.25)
    raise RuntimeError("The isolated test API did not become ready")


def stop(worker):
    if worker and worker.poll() is None:
        worker.terminate()
        try:
            worker.wait(10)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()


def main():
    raw_url = os.getenv("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env.neon.test").get(
        "TEST_DATABASE_URL"
    )
    try:
        parsed = make_url(raw_url or "")
    except Exception:
        raise SystemExit("Configure an isolated PostgreSQL *_test database") from None
    if parsed.drivername != "postgresql+psycopg" or not (parsed.database or "").endswith("_test"):
        raise SystemExit("Configure an isolated PostgreSQL *_test database")

    work = ROOT / "tmp"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pg-browser-supervisor-", dir=work) as directory:
        manifest = Path(directory) / "schemas.txt"
        signal = Path(directory) / "restart"
        api_port = available_port()
        web_port = available_port()
        while web_port == api_port:
            web_port = available_port()
        origin = f"http://127.0.0.1:{api_port}"
        env = dict(
            os.environ,
            TEST_DATABASE_URL=raw_url,
            OPSLEDGER_TEST_API_PORT=str(api_port),
            OPSLEDGER_TEST_API=origin,
            OPSLEDGER_TEST_WEB_PORT=str(web_port),
            OPSLEDGER_TEST_WEB=f"http://127.0.0.1:{web_port}",
            OPSLEDGER_TEST_SCHEMA_MANIFEST=str(manifest),
            OPSLEDGER_TEST_RESTART_SIGNAL=str(signal),
            OPSLEDGER_TEST_REPORT="../tmp/part2-postgres-restart.json",
            OPSLEDGER_TEST_OUTPUT="../tmp/part2-postgres-restart-results",
        )
        env.pop("CI", None)
        env.pop("OPSLEDGER_TEST_REUSE_SCHEMA", None)
        command = [sys.executable, "backend/scripts/frontend_test_server.py"]
        npm = ["cmd.exe", "/d", "/c", "npm.cmd"] if os.name == "nt" else ["npm"]
        suite = [
            *npm,
            "run",
            "test:e2e",
            "--workspace",
            "frontend",
            "--",
            "tests/financial-review.spec.ts",
            "--grep",
            "PostgreSQL receipt",
        ]
        worker, browser = None, None
        try:
            worker = subprocess.Popen(command, cwd=ROOT, env=env)
            ready(origin, worker)
            browser = subprocess.Popen(suite, cwd=ROOT, env=env)
            while browser.poll() is None:
                if signal.exists():
                    schema = manifest.read_text(encoding="ascii").splitlines()[-1]
                    stop(worker)
                    signal.unlink()
                    worker = subprocess.Popen(
                        command,
                        cwd=ROOT,
                        env={**env, "OPSLEDGER_TEST_REUSE_SCHEMA": schema},
                    )
                    ready(origin, worker)
                time.sleep(0.2)
            return browser.returncode
        finally:
            stop(browser)
            stop(worker)
            if manifest.exists():
                schemas = set(manifest.read_text(encoding="ascii").splitlines())
                if any(not re.fullmatch(r"browser_[0-9a-f]{32}", name) for name in schemas):
                    raise ValueError("Unrecognized browser test schema")
                admin = create_engine(parsed)
                try:
                    with admin.begin() as db:
                        for name in schemas:
                            db.execute(text(f'DROP SCHEMA IF EXISTS "{name}" CASCADE'))
                finally:
                    admin.dispose()
                print(f"Cleaned {len(schemas)} isolated browser schemas")


if __name__ == "__main__":
    raise SystemExit(main())
