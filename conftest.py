"""Start private redis and memcached servers for the test run.

Each pytest process (and each xdist worker) starts its own servers on free
ports, so plain pytest, every tox env, `tox -p`, and `pytest -n` never share a
server, and a test's teardown flush can't wipe another run's keys.

mezmorize decides which backends exist when `mezmorize.utils` is imported, so
the servers start in `pytest_configure`, before collection imports the package.
Their addresses reach it through the variables it already reads (`HEROKU`,
`MEMCACHE_SERVERS`, `REDIS_URL`). A missing `redis-server` or `memcached`
skips that backend's tests, or fails the run when `REQUIRE_BACKENDS` is set.
"""

import atexit
import os
import shutil
import socket
import subprocess  # noqa: S404
import sys
import time

import pytest

# variables that would point mezmorize at some other server
FOREIGN_VARS = (
    "HEROKU",
    "DYNO",
    "MEMCACHIER_SERVERS",
    "MEMCACHIER_USERNAME",
    "MEMCACHIER_PASSWORD",
    "MEMCACHEDCLOUD_SERVERS",
    "MEMCACHEDCLOUD_USERNAME",
    "MEMCACHEDCLOUD_PASSWORD",
    "MEMCACHE_SERVERS",
    "REDIS_URL",
    "REDISTOGO_URL",
    "REDIS_PORT_6379_TCP_ADDR",
)

HOST = "127.0.0.1"
PROCS = []


def free_port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def wait_for(proc, port, name, timeout=10):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"{name} exited with code {proc.returncode}")

        try:
            socket.create_connection((HOST, port), timeout=0.2).close()
        except OSError:
            time.sleep(0.05)
        else:
            return

    raise RuntimeError(f"{name} didn't accept connections on port {port}")


def start(name, args, port):
    proc = subprocess.Popen(  # noqa: S603
        args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    PROCS.append(proc)
    wait_for(proc, port, name)


def stop_servers():
    while PROCS:
        proc = PROCS.pop()
        proc.terminate()

        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


atexit.register(stop_servers)


def start_redis():
    port = free_port()
    args = ["redis-server", "--port", str(port), "--bind", HOST]
    start("redis-server", [*args, "--save", "", "--appendonly", "no"], port)
    return f"redis://{HOST}:{port}"


def start_memcached():
    port = free_port()
    args = ["memcached", "-l", HOST, "-p", str(port), "-U", "0"]

    # memcached refuses to run as root without a user
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        args += ["-u", "root"]

    start("memcached", args, port)
    return f"{HOST}:{port}"


def pytest_configure(config):
    # under xdist the controller runs no tests; each worker starts its own servers
    if config.getoption("numprocesses", None) and not hasattr(config, "workerinput"):
        return

    if "mezmorize.utils" in sys.modules:
        raise pytest.UsageError("mezmorize was imported before the test servers")

    for var in FOREIGN_VARS:
        os.environ.pop(var, None)

    servers = {
        "redis-server": ("REDIS_URL", start_redis),
        "memcached": ("MEMCACHE_SERVERS", start_memcached),
    }
    missing = [name for name in servers if not shutil.which(name)]

    if missing and os.getenv("REQUIRE_BACKENDS"):
        raise pytest.UsageError(f"REQUIRE_BACKENDS is set but {missing} not found")

    for name, (var, starter) in servers.items():
        if name not in missing:
            os.environ[var] = starter()

    os.environ["HEROKU"] = "1"


def pytest_unconfigure(config):
    stop_servers()
