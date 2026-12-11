# msvc-lambda-names

This repo is a test for [symbolicator issue #1723](https://github.com/getsentry/symbolicator/issues/1723).
In that issue, the same C++ function shows up with different names on Windows and on Xbox, so
Sentry puts the crashes into different groups.

## Summary

1. **The name depends on inlining.** For a function defined inside another function, symbolicator
   gives a different name when the compiler inlined it. Both names come from the PDB file:

   | Build | Name from symbolicator |
   |---|---|
   | Not inlined | `` `URGIHandler::SwitchText'::`2'::Local::Run(int) `` |
   | Inlined | `URGIHandler::SwitchText::__l2::Local::Run(int)` |

   This is the same pattern as the screenshot in the issue, where one name has `` `8' `` and the
   other has `__l8`.

2. **Sentry's normal grouping keeps the two names apart.** They get different grouping hashes.
   A leading backtick alone also gives a different hash.

3. **On sentry.io, Seer merged every pair I tested.** Seer is Sentry's similarity matching.
   It merged each pair into one issue, with distances from 0.0012 to 0.0098. Seer accepts a match
   only at 0.01 or less, so the long Unreal-like stack was close to the limit.

4. **Frames named `operator()` don't count for grouping at all.** This covers lambdas and the
   names in the issue screenshot. Sentry ignores these frames with a built-in rule, so their
   names never change the grouping.

So the split in the issue happens when Seer does not merge the two hashes. This test can't show
why Seer didn't merge the customer's events. Sentry's code lists the cases where Seer is skipped
or rejects a match. See test 8.

## The tests

| Test | What it checks | Result file |
|---|---|---|
| 1 | Real symbolicator on real MSVC crash dumps, with and without the PDB | `results/01-symbolicator-frames.txt` |
| 2 | Symbolicator demangling a mangled name when there is no PDB | `results/02-mangled-name-fallback.txt` |
| 3 | Sentry's name trimming code, run locally on every name | `results/03-sentry-grouping.txt` |
| 4 | Real sentry.io: upload the PDBs, send the 4 crash dumps, read the grouping | `results/04-sentry-io.txt` |
| 5 | Test 4 again, with the crashes sent in reverse order | `results/05-sentry-io-order.txt` |
| 6 | Real sentry.io: the exact names from the issue, and long Unreal-like stacks | `results/06-sentry-io-names.txt` |
| 7 | Sentry's symbolication compared with my local symbolicator run | `results/07-local-vs-sentry-symbolication.txt` |
| 8 | When Seer runs and when it accepts a match, read from Sentry's code | `results/08-seer-rules.txt` |

### Setup

- `crash.cpp` defines a struct called `Local` and a lambda inside the method
  `URGIHandler::SwitchText`. Each one crashes on purpose, and the program writes a minidump.
- GitHub Actions builds it on Windows with MSVC 19.52, twice. The `/Od` build has inlining
  off and the `/O2` build has inlining on. Each build crashes once in the struct and once in
  the lambda, which gives 4 minidumps. Workflow: `.github/workflows/build.yml`.
- Local tests use `symbolicli` built from symbolicator commit `4928cc16`, and Sentry code
  from commit `6ed2ec86`.
- The sentry.io tests use 3 new, empty projects with the platform "native", one for each of
  tests 4, 5 and 6.

## Results

### Test 1: symbolicator on the crash dumps

| Crash location | Not inlined | Inlined |
|---|---|---|
| Struct, line 32 | `` `URGIHandler::SwitchText'::`2'::Local::Run(int) `` | `URGIHandler::SwitchText::__l2::Local::Run(int)` |
| Lambda, line 40 | `<lambda_f2fc…>::operator()<int>(int) const` | `URGIHandler::SwitchText::__l2::<lambda_f2fc…>::operator()(int) const` |

The line numbers are the same in both builds. Only the names differ. Without the PDB,
symbolicator marks every frame as `missing` and gives no name.

### Test 2: only the mangled name, no PDB

| Name sent in the event | Name returned by symbolicator |
|---|---|
| `?Run@Local@?1??SwitchText@URGIHandler@@QEAAXH@Z@QEAAXH@Z` | `` `URGIHandler::SwitchText(int)'::`2'::Local::Run(int) `` |
| `??$?RH@<lambda_f2fc…>@@QEBA?A_PH@Z` | The same mangled name, unchanged |

For the struct, demangling gives a third name, with `(int)` inside the quotes. For the lambda,
demangling fails.

### Test 3: Sentry's name trimming, run locally

Sentry trims each function name before grouping. For example, it removes the arguments and
changes `<lambda_f2fc…>` to `<lambda>`. It does not change `` `SwitchText'::`2' `` or
`SwitchText::__l2`, and it does not remove a leading backtick. So the not-inlined and inlined
names stay different after trimming. The demangled name from test 2 trims to the same name as
the not-inlined name.

### Test 4: sentry.io with the crash dumps

Sentry received 4 events and made 2 issues. The inlined and not-inlined crash ended up together
in both issues:

| Crash location | Same grouping hash? | Why they share an issue |
|---|---|---|
| Struct | No: `c26da251…` and `bbe3f239…` | Seer merged them, with a distance of 0.0086. |
| Lambda | Yes: `9c7f3623…` | Sentry ignores the lambda frame with the rule `category:indirection -group`. |

### Test 5: reverse order

The inlined struct crash went first, and the not-inlined one 60 seconds later. The result was
the same as test 4: same two hashes, one issue, Seer merge at 0.0086.

### Test 6: exact names and long stacks

These events contain the function names already, so Sentry does not symbolicate them. Game
frames are marked in-app, like game code in an Unreal project.

| Case | Frames | Same hash? | Same issue? | Seer distance |
|---|---|---|---|---|
| Screenshot names: `` `…SwitchText'::`8'::<T>::operator() `` and `…SwitchText::__l8::<T>::operator()` | 5 | Yes | Yes | Not needed |
| Leading backtick only: `` `FBacktickHelper::Run `` and `FBacktickHelper::Run` | 23 | No | Yes | 0.0012 |
| Struct names, `` `…'::`2' `` and `…::__l2`, in an Unreal-like stack | 24 | No | Yes | 0.0098 |
| Three frames with different names in an Unreal-like stack | 26 | No | Yes | 0.0064 |

The screenshot names end in `operator()`, so Sentry ignores that frame for grouping. The
screenshot cuts the names off after `operator()`, so this test uses the names as far as the
screenshot shows them.

### Test 7: Sentry's symbolication and local symbolicator

The top 3 frames of all 4 crashes have the same names on sentry.io and in my local symbolicator
run. So the local tests show what sentry.io does.

### Test 8: when Seer merges issues

From Sentry's code, Seer runs only for a grouping hash Sentry has not seen before. Sentry skips
Seer when:

- the project doesn't use Seer similarity
- the event has a custom fingerprint
- the stack trace is longer than 7000 tokens
- a rate limit is hit: 5 calls per second per project by default
- a kill switch or circuit breaker is on

When Seer runs, it looks at up to 30 frames and accepts a match only if the distance is 0.01 or
less. These are default values in the code, and sentry.io can change them.

## Why the names differ

MSVC writes two kinds of records into the PDB. Each kind writes a function's local scope in a
different format:

- Procedure records, which `llvm-pdbutil dump -symbols` lists, use `` `SwitchText'::`2' ``.
- Type records, which `llvm-pdbutil dump -types` lists, use `SwitchText::__l2`.

I checked both PDBs from this test with `llvm-pdbutil`, and both contain both formats.

symbolic, the library symbolicator uses to read PDB files, takes the name from a different
record depending on inlining:

- For a function that is not inlined, symbolic uses the name in the procedure record.
  The code is `handle_function` in `symbolic-debuginfo/src/pdb/mod.rs`.
- For an inlined function, symbolic builds the name from the inlinee record. For `Local::Run`
  that record is `LF_MFUNC_ID` with the name `Run` and the class type
  `URGIHandler::SwitchText::__l2::Local`. symbolic joins the class name and the method name.
  The code is `handle_inlinee` in `symbolic-debuginfo/src/pdb/mod.rs`, which calls
  `format_id` in the `pdb-addr2line` crate, version 0.12.1, file `src/type_formatter.rs`.

## What these tests do not show

- They do not show that the Windows and Xbox difference in the issue comes from inlining.
  That cause fits, because the two platforms often use different build settings. I can't
  make Xbox builds, so I can't check it.
- They do not show why Seer did not merge the customer's events. On sentry.io, Seer merged
  every pair I sent. The customer's project, stack traces, settings and the time of the events
  are different, and only Sentry can check them.
- They use one small program, one MSVC version and new, empty Sentry projects.

## Files in this repo

| Path | Contents |
|---|---|
| `crash.cpp`, `.github/workflows/build.yml` | The test program and the Windows build |
| `scripts/run_symbolicator.sh` | Test 1 |
| `scripts/run_mangled_fallback.sh`, `events/` | Test 2 |
| `scripts/grouping_check.py`, `scripts/sentry/` | Test 3, and the Sentry code used in tests 3 and 8 |
| `scripts/send_name_events.py` | Test 6 |
| `results/01-*.txt` to `results/08-*.txt` | The results in plain text |
| `results/raw/` | Full symbolicator output, grouping input and output, mangled names, compiler version and the GitHub run id |
| `results/raw/sentry-io/`, `sentry-io-order/`, `sentry-io-names/` | Tests 4, 5 and 6: events, grouping info and issue hashes from the Sentry API |

The executables, PDB files and minidumps are build artifacts of the GitHub run listed in
`results/raw/github-run-id.txt`. GitHub keeps them until March 2027.

## How to run the tests again

The local tests need a symbolicator checkout built with
`cargo build --release -p symbolicli -p symsorter`, plus `jq` and Python 3.

```bash
gh run download $(cat results/raw/github-run-id.txt) -D out
scripts/run_symbolicator.sh <symbolicator>/target/release
scripts/run_mangled_fallback.sh <symbolicator>/target/release
python3 -I scripts/grouping_check.py scripts/sentry results/raw/grouping-input.json
```

The sentry.io tests need a Sentry project with the platform "native" and its DSN:

```bash
sentry debug-files upload out/noinline/crash.pdb out/noinline/crash.exe out/inline/crash.pdb out/inline/crash.exe
curl -X POST "<minidump endpoint from the DSN>" -F upload_file_minidump=@out/noinline/crash-struct.dmp
python3 -I scripts/send_name_events.py <DSN> results/raw/sentry-io-names/sent-events.json
```
