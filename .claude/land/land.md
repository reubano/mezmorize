# mezmorize: land notes

## Before the gates

- The user edits and stages files while you work. Never use `git stash`,
  `git stash pop`, `git checkout`, `git reset`, or `git restore` on the working
  tree. Re-read a file right before editing it, and if it changed under you,
  keep the user's version and adapt.
- `.venv` is a symlink to `~/.virtualenvs/mezmorize`, the user's shell venv. Run
  tools as `uv run --no-sync ...` or `.venv/bin/python -m ...`. Never run a bare
  `uv sync` or `uv run` that could rebuild the venv: uv deletes a venv it rejects
  through the symlink. If dependencies must change, preview with
  `uv sync --all-extras --dry-run -v` and stop unless it says
  "Would use project environment at: /Users/reubano/.virtualenvs/mezmorize".
- Package code (`mezmorize/`) and `manage.py` ship in the wheel and must run on
  Python 3.10 (`requires-python >= 3.10.14`): no 3.11+ syntax or stdlib at import
  time (`tomllib`, `datetime.UTC`, `typing.Self`, exception groups). Import
  3.11-only modules inside dev-only functions, as `manage.gen_cap_warnings` does.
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
  raising a dev-group cap or dropping the dependency; for the runtime
  dependencies or the `optional` extra, ask the user first.
- `tests` runs doctests in `mezmorize/` plus `tests/` (54 tests without servers).
  The redis and memcached tests only run when `redis-server` and `memcached`
  are running locally (`mezmorize.utils.pgrep`); `helpers/test-backends
  [PYTHON]` starts both, runs the suite (about 70s), and stops them. It isn't a
  gate while the failures below remain. With them running, these fail
  at HEAD too: the `test_mc_large_value` tests, `test_dict_config[pymemcache]`,
  and (on 3.10/PyPy) `test_redis_url_*`. Report them as pre-existing, not as
  regressions. On Python 3.12+, redis 3.x can't import, so the redis tests don't
  run there at all.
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

- Say which backend tests ran (whether redis and memcached were running), and
  list any pre-existing failures separately from new ones.
- Confirm no commits were made.
