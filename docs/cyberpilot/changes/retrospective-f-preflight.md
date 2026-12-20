# Relocated volume preflight for offline V3 and V4

## Identity and purpose

Cyber Validation, branch `feature/cyber-autotune`, baseline `588d6b21c21089065a7d9165d6e7a438e8aa6297`.
This change checks storage prerequisites for a proposed retrospective using the existing TRAIN and DEV artifacts.
It covers a direct F volume under WSL. It grants no execution, private numerical access, model promotion or vehicle authority.

## Original references

The [CyberPilot repository](https://github.com/rownlvh8875-coder/CyberPilot) at the baseline above contains the
[original storage amendment](empirical-hurdle-stage1-v3-external-storage-amendment.md) and
[V4 executor review](empirical-hurdle-stage1-v4-executor-implementation-review.md).
The implementation reuses the existing MIT-licensed metadata reader, sealed controls, frozen job catalog,
runtime checks and capacity calculations. No external code, submodule, trained model or controller changes apply.

## Changes and expected effect

`tools/cyberpilot/retrospective_f_preflight.py` exposes `inspect_storage` to an external local reviewer.
The reviewer supplies paths and separately pinned identities for the source, causal, derived and two empty output
directories, plus the volume and mount hashes. Check physical disk identity and the filesystem serial outside
this module. Derive expected input identities from verified relocation evidence and allocate distinct outputs.
Keep these inputs and the returned record private.

The function checks the direct mount, paths, runtime and combined capacity before opening the four named V1
JSON controls. Each control is bounded to 4 MiB. It verifies the historical input bindings against both public
policies and rechecks the live mount and layout before returning. No input directory is scanned. It does
not open arrays, discover HOLDOUT, change the original storage rules, create directories, or issue a receipt.
The helper makes no changes to vehicle safety, calibration, actuation, driver monitoring or deployment.

## Regression risk and acceptance

Reject aliases, remounts, nonempty destinations, mismatched metadata and inadequate combined capacity.
Callers must discard stale observations and start a new check after a remount or code change. A successful
storage record still has execution disabled. The execution authority, reviewed storage amendment and
applicable checks for the precise commit remain independent requirements. Roll back by discontinuing this
standalone helper. Existing executors and historical records retain their original behavior.

## Validation method and actual results

- Local synthetic checks in Ubuntu 24.04 with Python 3.12 ran with
  `python -m pytest -q -o addopts= tools/cyberpilot/tests/test_retrospective_f_preflight.py`.
  All seven tests passed, including the negative and no-grant cases. Ruff passed for both Python files.
- No real-data numerical experiment, baseline replay, simulation, shadow deployment or vehicle application
  is part of these tests. No private paths, credentials or experiment outputs are included.

## Handoff

The external reviewer must verify the target commit, CI evidence, local identity pins and authorization scope.
An executor must never accept this preflight report as a trusted authorization. A changed policy or source
binding requires review before any future execution. No model admission or vehicle decision is made.
