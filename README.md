# msvc-lambda-names

End-to-end test for https://github.com/getsentry/symbolicator/issues/1723
(same C++ frame grouped differently depending on platform).

## Short answer

The same crash line gets different function names from symbolicator, depending on
**whether the function was inlined**. Both names come from the same PDB file.
Sentry's grouping does not treat them as the same, so they end up in different groups.

## What was tested

1. `crash.cpp` crashes inside a struct (`Local::Run`) and a lambda, both defined inside
   `URGIHandler::SwitchText`. It writes a minidump when it crashes.
2. GitHub Actions builds it with real MSVC (19.52) on Windows, twice:
   `/Od` (no inlining) and `/O2` (inlining). Each build crashes once in the struct and once
   in the lambda. Workflow: `.github/workflows/build.yml`.
3. The 4 minidumps are symbolicated with real symbolicator (`symbolicli --offline`,
   symbolicator `master` at `9dd4f08f`), with the PDB and without it.
   Script: `scripts/run_symbolicator.sh`.
4. Events that only carry the mangled name (no PDB) are symbolicated, to test the
   demangling fallback. Script: `scripts/run_mangled_fallback.sh`, events in `events/`.
5. All names are passed through Sentry's own `trim_function_name()`, which grouping uses for
   native frames. Script: `scripts/grouping_check.py`, Sentry code copied in `scripts/sentry/`
   (commit in `scripts/sentry/SENTRY_COMMIT.txt`).

## Results

### 1. Same crash line, different names (`results/01-symbolicator-frames.txt`)

| Crash in | Not inlined (`/Od`) | Inlined (`/O2`) |
|---|---|---|
| struct, line 32 | `` `URGIHandler::SwitchText'::`2'::Local::Run(int) `` | `URGIHandler::SwitchText::__l2::Local::Run(int)` |
| lambda, line 40 | `<lambda_f2fc…>::operator()<int>(int) const` | `URGIHandler::SwitchText::__l2::<lambda_f2fc…>::operator()(int) const` |

This is the same pattern as the screenshot in the issue (`` `…'::`8' `` vs `__l8`).

Without the PDB, every frame is `missing` (no name at all).

### 2. No PDB, only the mangled name (`results/02-mangled-name-fallback.txt`)

| Sent by SDK | What symbolicator returns |
|---|---|
| `?Run@Local@?1??SwitchText@URGIHandler@@QEAAXH@Z@QEAAXH@Z` | `` `URGIHandler::SwitchText(int)'::`2'::Local::Run(int) `` |
| `??$?RH@<lambda_f2fc…>@@QEBA?A_PH@Z` | not demangled, returned unchanged |

So demangling gives a third form (with `(int)` inside the quotes).

### 3. Sentry grouping (`results/03-sentry-grouping.txt`)

| Compared | Same name for grouping? |
|---|---|
| struct: not inlined vs inlined | **no** |
| struct: not inlined vs demangled | yes |
| struct: inlined vs demangled | **no** |
| lambda: not inlined vs inlined | **no** |
| lambda: not inlined vs mangled | **no** |
| screenshot names from the issue | **no** |
| `` `someFunction `` vs `someFunction` | **no** |

Sentry's trimming turns `<lambda_HASH>` into `<lambda>` and template arguments into `<T>`,
but it does not touch the `` `X'::`N' `` vs `X::__lN` difference.

## Why it happens

- **Not inlined:** symbolic uses the procedure record name (`S_GPROC32`) from the PDB.
  MSVC writes local scopes there as `` `Func'::`N' ``.
  Code: `symbolic-debuginfo/src/pdb/mod.rs`, `handle_function`.
- **Inlined:** symbolic builds the name from the inlinee id record (`LF_MFUNC_ID`): the parent
  class name from the type records plus `::` plus the method name. MSVC writes local scopes in
  type records as `Func::__lN`.
  Code: `symbolic-debuginfo/src/pdb/mod.rs`, `handle_inlinee` → `pdb-addr2line` 0.12.1,
  `src/type_formatter.rs`, `IdData::MemberFunction`.
- **Inlined lambdas** also lose the template arguments (`operator()<int>` becomes `operator()`)
  and gain the scope prefix, which the non-inlined name does not have.

Both forms exist in every MSVC PDB. `llvm-pdbutil dump -symbols` shows the backtick form,
and `llvm-pdbutil dump -types` shows the `__lN` form.

## What this does not prove

- That the Windows vs Xbox difference in the customer's case is inlining. That is likely
  (different build settings per platform), but Xbox builds can't be made here.
- Whether Sentry's similarity (fuzzy) matching ran for the customer's events. Only Sentry can
  check that.

## Files

- `crash.cpp`, `.github/workflows/build.yml`: test program and Windows build
- `scripts/`: everything used to run the tests
- `events/`: event JSONs used for the mangled-name test
- `results/0*.txt`: readable results
- `results/raw/`: full symbolicator JSON output, grouping input/output, mangled names,
  compiler version, GitHub run id (binaries, PDBs and minidumps are in that run's artifacts)

## Reproduce

```bash
gh run download $(cat results/raw/github-run-id.txt) -D out
scripts/run_symbolicator.sh   <symbolicator>/target/release
scripts/run_mangled_fallback.sh <symbolicator>/target/release
python3 -I scripts/grouping_check.py scripts/sentry results/raw/grouping-input.json
```
