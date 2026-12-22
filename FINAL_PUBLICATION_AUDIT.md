# Final Publication Audit — LiftLab 2.0

Prepared for a clean publication to a new GitHub repository. No code was pushed
and no remote was configured as part of this work.

---

## 1. Root cause of the DuckDB CI failure

`.github/workflows/ci.yml` runs `python scripts/run_pipeline.py --skip-criteo`,
which failed at the SLA step with:

```
_duckdb.ConnectionException: Can't open a connection to same database file
with a different configuration than existing connections
```

`scripts/run_pipeline.py` opens **one read-write** connection (`con`) at step 3
and keeps it open through steps 4–8. Steps 5, 6 and 7 then called
`sla.run_checks`, `export.export` and `charts.make_all`, each of which opened a
**second, read-only** connection to the *same* database file. Recent DuckDB
refuses a second connection whose configuration (here `read_only=True`) differs
from the connection already open on that file. CI crashed at the first such call
(SLA, step 5); step 6 and step 7 would have failed the same way.

This was never a logic error in the checks — purely a connection-lifecycle
conflict, and version-sensitive (older DuckDB tolerated it, so it surfaced only
once CI installed a newer `duckdb>=1.0` wheel).

## 2. Exact technical fix

Dependency injection of the open connection (preferred approach #1 in the brief):

- `liftlab/sla.py:run_checks`, `liftlab/export.py:export`, and
  `liftlab/charts.py:make_all` each gained an optional `con` parameter.
  - When `con` is supplied (the pipeline passes its open read-write connection),
    the function **reuses** it and does **not** close it. All three only read, so
    reusing a read-write connection is safe.
  - When `con` is `None` (standalone/library use), the function opens a
    **read-only** connection as before and closes it in a `finally:` block, so it
    is released even if a query raises.
- `scripts/run_pipeline.py` now calls `sla.run_checks(db, con=con)`,
  `export.export(db, …, con=con)` and `charts.make_all(db, …, con=con)`.

No database permissions were changed and no safety was weakened; read-only access
is still used wherever a caller does not inject a connection.

**Additional latent bug fixed** (newly reachable once the pipeline got past SLA):
`charts.qini` raised `KeyError: 'Treatment-only'` because its colour map predated
the Phase-4 models. The Qini chart now colours all five models from the validated
palette, uses a legend (five near-overlapping curves read poorly with direct
labels), and uses a `.get()` fallback so an unknown model can never crash it.

## 3. Regression tests added

`tests/test_pipeline.py::test_sla_export_charts_reuse_open_connection` reproduces
the exact pipeline scenario: with a read-write connection open to the warehouse,
it runs the SLA checks, the CSV export (including `write_checks`) and the charts
against the same file, asserts all seven checks pass, runs the checks again
(repeatability), and asserts the injected connection is still usable afterward
(i.e. the functions did not close it). It also calls `run_checks` once more with
no injected connection to prove the standalone read-only path still works.

## 4. Full test-suite results

```
python -m pytest -q   ->   63 passed in 94.27s
```

(62 before this work; +1 regression test.)

## 5. GitHub Actions-equivalent pipeline result

```
python scripts/run_pipeline.py --skip-criteo
  -> exit 0; "done: 11 extracts, 5 charts, SLA all pass"
  -> run a second time: exit 0 (repeatable, no connection conflict)
```

Both commands in `ci.yml` (`pytest -q`, then the pipeline) pass locally on Python
3.12. `requirements.txt` installs everything both steps need (pytest, duckdb,
matplotlib, fastapi, httpx, scikit-uplift, shap). `weekly.yml` runs the full
pipeline (with Criteo); its steps 4–8 share the same connection lifecycle that is
now fixed. The Criteo download + 2M-row fit in `weekly.yml` was **not** re-run
locally this session (it is the long path); it is unchanged and uses the injected
connection throughout.

## 6. Commit attribution findings

- **Author and committer were already clean** on all development commits:
  `Kumar Ayush <ayushofficial621@gmail.com>`. There was no Claude committer.
- The GitHub "yush08 and claude" badge came from a **`Co-Authored-By: Claude …`
  trailer in every commit body** — GitHub reads that trailer and shows the
  co-author. There were seven such commits.
- The fix for the new repository is a fresh-root publication branch whose single
  commit has **no co-author trailer** (see §7). The development history on
  `liftlab-2.0` is preserved as-is and is **not** rewritten.
- New commits created in this work (`b3e453b` on `liftlab-2.0`, and `cb850ea` on
  `publication`) carry **no** Claude author/committer and **no** `Co-Authored-By`
  trailer.

## 7. Clean publication branch

Branch name: **`publication`** — one commit, `cb850ea`, a **fresh root**
(`parents: []`), containing the final verified tree (113 files). No prior history,
so none of the old co-author trailers travel with it.

**How it becomes `main` in your new repository** (you run these — I did not):

```bash
# 1. Create the NEW empty repo on GitHub (no README/.gitignore) via the website.
# 2. Point a remote at the NEW repo. NOTE: an `origin` already exists here and
#    points to the OLD repo (see §11) — use a new name or re-point it:
git checkout publication
git branch -M publication main          # rename the clean branch to main
git remote add newrepo https://github.com/<you>/<new-repo>.git
git push -u newrepo main                # you authenticate here

# (Alternatively keep the branch name and push it as main:)
#   git push -u newrepo publication:main
```

Do not `git push` the `liftlab-2.0` or `master` branches to the new repo if you
want it to contain only the clean history.

## 8. Verified author identity status

- Configured Git identity: `user.name = yush08`, `user.email =
  ayushofficial621@gmail.com`. The publication commit uses this identity for both
  author and committer.
- GitHub links a commit to your profile **by email**. `ayushofficial621@gmail.com`
  must be present and verified under *GitHub → Settings → Emails* for the commit
  to show as yours. I cannot check your GitHub account from here. **Action for
  you:** confirm that email is on your GitHub account; if you prefer a different
  email, run `git config user.email "<the-one-on-your-account>"` and re-create the
  publication commit (I can do the re-create on request — I will not hardcode an
  email).

## 9. Security audit

- **No** `.env`, API keys, passwords, tokens or credentials tracked. The only
  env-like file is `web/.env.local.example`, a template containing a localhost URL.
- **No** `data/` DuckDB file, `.parquet`, `node_modules/`, `web/.next/`,
  virtualenv, or Python caches tracked.
- `.gitignore` covers `data/`, `*.duckdb`, `__pycache__/`, `.venv/`,
  `.pytest_cache/`, `reports/logs/`, `node_modules/`, `web/.next/`; Next.js's own
  `web/.gitignore` additionally ignores `.env*` (so `web/.env.local` is ignored).
- Largest tracked file is 92 KB (`exports/uplift_qini.csv`); no large binaries.
- Nothing untracked-and-unignored sits in the tree, so `git add -A` on the orphan
  branch staged only the 113 intended files.

## 10. Files included and excluded

**Included (113):** `liftlab/` engine, `api/` (FastAPI), `web/` (Next.js source,
no build output), `sql/`, `scripts/`, `tests/`, `docs/`, the ten Markdown guides,
`exports/*.csv` (12 extracts), `reports/` figures + memo + deck + provenance
(manifest/versions), `requirements.txt`, `Makefile`, `.github/workflows/`,
`.gitignore`, `.gitattributes`.

**Excluded (ignored):** the DuckDB warehouse and all raw data under `data/`,
`node_modules/`, `web/.next/`, caches, logs, virtualenvs, real `.env*`.

## 11. Remaining manual steps

1. **Heads-up — an `origin` remote already exists** pointing to the *old* repo
   `https://github.com/yush08/LiftLab.git`. I did not create it and have not
   pushed. For the new repo, add a differently-named remote or re-point `origin`
   (see §7) so you don't push to the old one.
2. Create the new empty GitHub repository on the website.
3. Confirm your account email (§8).
4. Push the clean branch as `main` (§7). You authenticate.
5. CI runs automatically on push; it should be green (both commands pass locally).

### Definition of done — status

- DuckDB connection conflict fixed — **done**.
- Full pipeline (`--skip-criteo`) succeeds — **done** (exit 0, twice).
- All tests pass — **done** (63).
- GitHub Actions commands pass locally — **done**.
- Clean publication branch created — **done** (`publication`, `cb850ea`).
- No Claude co-author in the publication commit — **done**.
- Existing development branch preserved — **done** (`liftlab-2.0`, full history).
- No GitHub remote configured by this work — **done** (pre-existing `origin`
  left untouched; nothing pushed).
