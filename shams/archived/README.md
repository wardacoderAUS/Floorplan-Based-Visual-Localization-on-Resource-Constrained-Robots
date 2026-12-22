# Archived

Earlier tries of the harness, each kept **complete and unchanged**: code, scripts, report, every result and log, and the analysis that led to the next
one. The current harness is always in [`../harness/`](../harness/).

| Folder | What it is | Why it was replaced |
|---|---|---|
| [`harness-first-try/`](harness-first-try/) | the first complete harness, run on the Raspberry Pi 5 with test programs and ORB-SLAM3 | its explanation of *why* time is spent was wrong; the folder shows how we noticed, proved and explained it |

| File | What it does |
|---|---|
| `archive_harness.sh` | keeps a complete copy of the harness before a new try changes it |
| `make_manifest.sh` | lists every file of an archived try with its checksum; `--check` verifies that nothing is missing or changed |

## Rules

1. Nothing is deleted. A new try starts only after the current one has been archived.
2. A try is archived **whole**: the complete `harness/` folder with its experiments, not a selection.
3. Archived files are not edited. Explanations are added beside them (`README.md`, `proof/`).

## Archiving a try

```bash
cd shams
bash archived/archive_harness.sh harness-second-try        # copies the last commit, writes MANIFEST.sha256
```

Then write its `README.md`. It must answer:

1. What was the goal, and what did we expect before the runs?
2. What was measured, how, and by which rules? Which functions do it?
3. Setup, conditions and exact commands
4. All results, each traced to its raw file
5. Which results agree or disagree with something known independently, and what is that reference?
6. How was each error proved, what caused it, which other explanations were considered? (measured, proved, inferred or hypothesis)
7. What is still valid, what is not, and what was not recorded?
8. What changes in the next try, and how will we know that it worked?

Finally run `bash archived/make_manifest.sh <name>` again, so that the list includes the new files.

## Comparing tries

| Compare | How |
|---|---|
| results | `python3 harness/reproducibility/compare_tries.py <results A> <results B>` |
| code | `diff archived/harness-first-try/harness/pmu_harness/pmu.c harness/pmu_harness/pmu.c` |
| method | [`harness/pmu_harness/CHANGES.md`](../harness/pmu_harness/CHANGES.md): we used to / now we / why |
