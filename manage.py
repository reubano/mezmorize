#!/usr/bin/env python
# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
manage.py
~~~~~~~~~

A script to manage development tasks
"""

import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from os import environ
from pathlib import Path
from subprocess import CalledProcessError, call, check_call
from urllib.request import urlopen

import click

from mezmorize.utils import parse_verbosity

BASEDIR = Path(__file__).parent
PYPROJECT = BASEDIR / "pyproject.toml"
PYPI_RELEASES = "https://pypi.org/pypi/{name}/json"
UV_WINDOW = re.compile(r"(\d+)\s*(day|week)s?")
CAP_OPERATORS = frozenset({"<", "<=", "==", "===", "~="})


@click.group()
@click.version_option()
@click.option(
    "-v",
    "--verbose",
    help="Specify multiple times to increase logging verbosity (overridden by -q)",
    count=True,
)
@click.option("-q", "--quiet", help="Only log errors (overrides -v)", is_flag=True)
@click.pass_context
def manager(ctx, verbose=0, quiet=False):
    """CLI manager."""
    verbose = ctx.params["verbose"]
    environ["VERBOSITY"] = parse_verbosity(verbose, quiet)


def upload_():
    """Upload distribution files"""
    upload_dir = BASEDIR.joinpath("dist", "*")
    url = "https://upload.pypi.org/legacy/"
    check_call(
        f"{sys.executable} -m twine upload --repository-url {url} {upload_dir}",
        shell=True,
    )


def build_():
    """Create a source distribution package"""
    check_call(BASEDIR.joinpath("helpers", "build"))


def clean_():
    """Remove Python file and build artifacts"""
    check_call(BASEDIR.joinpath("helpers", "clean"))


@manager.command()
def check():
    """Check staged changes for lint errors"""
    exit(call(BASEDIR.joinpath("helpers", "check-stage")))


@manager.command()
@click.option("-w", "--where", help="Modules to check")
@click.option("-f", "--fix", help="Fix errors", is_flag=True)
@click.option("-s", "--strict", help="Check with pylint", is_flag=True)
@click.option(
    "-p",
    "--parallel",
    help="Run linter in parallel in multiple processes",
    is_flag=True,
)
def lint(where=None, fix=False, strict=False, parallel=False):
    """Check style with linters"""
    args = "pylint --rcfile=tests/.pylintrc -rn mezmorize"
    args += " -j 0" if parallel else ""
    r_args = "ruff check --fix" if fix else "ruff check"
    r_args += f" {where}" if where else ""

    try:
        check_call([sys.executable, "-m", *r_args.split(" ")])
        check_call([sys.executable, "-m", *args.split(" ")]) if strict else None
    except CalledProcessError as e:
        exit(e.returncode)


@manager.command()
@click.option("-w", "--where", help="Modules to check")
@click.option("-s", "--sort", help="Sort module imports", is_flag=True)
def prettify(where, sort=False):
    """Prettify code with ruff"""
    extra = where.split(" ") if where else []

    try:
        args = [sys.executable, "-m", "ruff", "check", "--select", "I", "--fix"]
        check_call(args + extra) if sort else None
        check_call([sys.executable, "-m", "ruff", "format", *extra])
    except CalledProcessError as e:
        exit(e.returncode)


def _newest_release(name, cutoff):
    """Get a package's newest final release uploaded before `cutoff`, from PyPI."""
    from packaging.version import InvalidVersion, Version

    url = PYPI_RELEASES.format(name=name)

    with urlopen(url, timeout=30) as response:  # noqa: S310 (fixed https URL)
        releases = json.load(response)["releases"]

    newest = None

    for text, files in releases.items():
        try:
            version = Version(text)
        except InvalidVersion:
            continue

        live = [f for f in files if not f.get("yanked")]

        if version.is_prerelease or not live:
            continue

        uploaded = min(datetime.fromisoformat(f["upload_time_iso_8601"]) for f in live)

        if uploaded <= cutoff and (newest is None or version > newest):
            newest = version

    return newest


def gen_cap_warnings(pyproject=PYPROJECT):
    """Yield each cap or pin that excludes the newest release uv would accept.

    Releases newer than `[tool.uv] exclude-newer` don't count, since uv skips them.
    """
    import tomllib  # Python 3.11+; imported here so `manage` loads on 3.10

    from packaging.requirements import Requirement

    config = tomllib.loads(pyproject.read_text())
    window = config["tool"]["uv"].get("exclude-newer", "0 days")
    count, unit = UV_WINDOW.match(window).groups()
    cutoff = datetime.now(timezone.utc) - timedelta(**{f"{unit}s": int(count)})
    project = config["project"]
    extras = project.get("optional-dependencies", {}).values()
    groups = config.get("dependency-groups", {}).values()
    entries = project["dependencies"] + [
        entry
        for group in [*extras, *groups]
        for entry in group
        if isinstance(entry, str)
    ]

    for entry in entries:
        requirement = Requirement(entry)
        specifier = requirement.specifier
        capped = any(s.operator in CAP_OPERATORS for s in specifier)

        if requirement.url or not capped:
            continue

        try:
            newest = _newest_release(requirement.name, cutoff)
        except OSError as e:
            yield f"couldn't check {requirement.name} on PyPI: {e}"
            continue

        if newest and newest not in specifier:
            yield f"{requirement.name}{specifier} excludes {newest}"


@manager.command()
@click.option(
    "-p", "--package", help="Upgrade only this package (repeatable)", multiple=True
)
@click.option("--sync/--no-sync", help="Sync the environment to the lock", default=True)
def upgrade(package=(), sync=True):
    """Upgrade locked dependencies to the newest versions pyproject.toml allows

    Syncs the dev group and every extra into the environment. Warns about each cap or
    pin that keeps a dependency off its newest release.
    """
    uv = shutil.which("uv")

    if not uv:
        raise click.ClickException("uv not found")

    upgrades = [f"--upgrade-package={name}" for name in package] or ["--upgrade"]
    return_code = call([uv, "lock", *upgrades])

    if sync and not return_code:
        # the real path, so a rebuild can't replace a symlinked .venv with a folder
        env = {**environ, "VIRTUAL_ENV": str(Path(sys.prefix).resolve())}
        args = [uv, "sync", "--active", "--locked", "--all-extras"]
        return_code = call(args, env=env)

    if not return_code:
        for warning in gen_cap_warnings():
            click.echo(f"Warning: {warning}")

    exit(return_code)


@manager.command()
@click.option("-s", "--source", help="the tests to run", default=None)
@click.option("-x", "--stop", help="Stop after first error", is_flag=True)
@click.option("-f", "--failed", help="Run failed tests", is_flag=True)
@click.option("-c", "--cover", help="Add coverage report", is_flag=True)
@click.option("-v", "--verbose", help="Use detailed errors", is_flag=True)
@click.option("-t", "--tox", help="Run every tox env", is_flag=True)
@click.option("-e", "--env", help="Run this tox env (repeatable)", multiple=True)
@click.option(
    "-p", "--parallel", help="Run tests in parallel in multiple processes", is_flag=True
)
def test(source=None, where=None, stop=False, **kwargs):
    """Run pytest tests and doctests, or the tox envs"""
    opts = "-xv" if stop else "-v"
    opts += " --cov=mezmorize" if kwargs.get("cover") else ""
    opts += " --last-failed" if kwargs.get("failed") else ""
    opts += " --numprocesses=auto" if kwargs.get("parallel") else ""
    opts += " --tb=long -ra" if kwargs.get("verbose") else ""
    opts += f" {source}" if source else ""

    envs = kwargs.get("env")

    if kwargs.get("tox") or envs:
        args = [sys.executable, "-m", "tox"]
        args += ["-e", ",".join(envs)] if envs else []
        args += ["-p"] if kwargs.get("parallel") else []
    else:
        args = [sys.executable, "-m", "pytest", *opts.split(" ")]

    try:
        check_call(args)
    except CalledProcessError as e:
        exit(e.returncode)


@manager.command()
def release():
    """Package and upload a release"""
    try:
        clean_()
        build_()
        upload_()
    except CalledProcessError as e:
        exit(e.returncode)


@manager.command()
def build():
    """Create a source distribution and wheel package"""
    try:
        clean_()
        build_()
    except CalledProcessError as e:
        exit(e.returncode)


@manager.command()
def upload():
    """Upload distribution files"""
    try:
        upload_()
    except CalledProcessError as e:
        exit(e.returncode)


@manager.command()
def clean():
    """Remove Python file and build artifacts"""
    try:
        clean_()
    except CalledProcessError as e:
        exit(e.returncode)


if __name__ == "__main__":
    manager()
