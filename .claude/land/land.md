# mezmorize: land notes

## Before the gates

- The user edits and stages files while you work. Never use `git stash`,
  `git stash pop`, `git checkout`, `git reset`, or `git restore` on the working
  tree. Re-read a file right before editing it, and if it changed under you,
  keep the user's version and adapt.
- `.venv` is a symlink to `~/.virtualenvs/mezmorize`, the user's shell venv. Run
  tools as `uv run --no-sync ...` or `.venv/bin/python -m ...`. To sync, use
  `.venv/bin/python manage.py upgrade` (the daily upgrade step runs it), which
  points uv at the venv's real path; a bare `uv sync` or `uv run` goes through
  `.venv`, and if uv rebuilds the venv there it replaces the symlink with a plain
  folder (fix with `ln -sfn ~/.virtualenvs/mezmorize .venv`). A rebuild itself
  is harmless.
- Package code (`mezmorize/`) ships in the wheel and must run on Python 3.10
  (`requires-python >= 3.10.14`): no 3.11+ syntax or stdlib at import time
  (`tomllib`, `datetime.UTC`, `typing.Self`, exception groups). `manage.py` is
  dev-only (not in the wheel; run it as `uv run manage.py`) but the dev venv may
  be 3.10 too, so import 3.11-only modules inside its functions, as
  `manage.gen_cap_warnings` does.
- Published metadata is a public contract. Don't change `dependencies` or the
  `optional` extra (names, floors, caps) without asking the user; dev tooling
  lives in dependency groups and may change freely.
- Don't mention other projects in comments, configs, or docs; give the local
  reason instead.

## Gates

- `prettify` runs `ruff format` over the Python files; the tree is already
  formatted, so a diff from it comes from the change being landed.
- `bandit` is ruff's `S` rules only. Fix findings, or add a `# noqa: Sxxx`
  with the reason on the line (or a per-file ignore in `pyproject.toml` for
  tests and examples). The full `ruff check` has 8 older bugbear (`B`) errors;
  don't fix them as part of an unrelated change.
- `audit` covers every locked dependency, dev groups included. Fix a finding by
  upgrading, raising a floor, or (for a dev tool) a `python_version` marker, as
  the tox entries have; for the runtime dependencies or the `optional` extra,
  ask the user first.
- `tests` runs doctests in `mezmorize/` plus `tests/` (174 tests, about 2
  minutes; `pytest -n 4` takes about 30 seconds). The root `conftest.py` starts
  private `redis-server` and `memcached` processes on free ports before
  collection and stops them afterwards; without a binary, that backend's tests
  skip (54 tests run with neither). Report the count: a run that silently lost
  the backend tests still passes.
- Dependencies have floors but no upper caps; don't add one unless a release
  is shown to break, and say which. When a floor changes or a cache dependency
  moves, run the optional `floors` gate (`all --floors`: `tox -e floors`, the
  suite on 3.10 at `--resolution lowest-direct`).
- tox (`[tool.tox]` in `pyproject.toml`, via tox-uv) has an env per Python
  (`py310`–`py314`, `pypy312`) plus `lint` and `floors`; `uv run --no-sync
  manage.py test -t` runs them all, `uv run --no-sync manage.py test -e ENV`
  one. Each env starts its own servers, so `tox -p` is safe.
- `mezmorize/lib/` may hold a stray, gitignored site-packages tree; pytest skips
  it through `norecursedirs`. Don't delete it without asking.

## Commit plan

- Do not commit and do not stage: the user commits. Present the plan as the
  files and hunks for each commit, with proposed messages.
- Commit subjects start with a tag: `[NEW]` (new feature), `[ENH]`
  (enhancement), `[FIX]` (bug fix), followed by a short imperative summary. A
  body explains why, as bullets or a short paragraph. Version bumps are a
  separate commit: `Bump to version X.Y.Z`.
- Keep `uv.lock` in the same commit as the `pyproject.toml` change it follows.
- There is no changelog file; commit messages are the record.

## Report

- Say how many tests ran (174 means the backend tests ran), and
  list any pre-existing failures separately from new ones.
- Confirm no commits were made.
