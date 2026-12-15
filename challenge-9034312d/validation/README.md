# Validation harness

Measured, reproducible comparison of this Skill against a **naive baseline**
(the typical no-skill agent output: plain boxes + straight lines, no checks,
no provenance, no exports) on the same spec inputs.

Run (stdlib only):

```bash
cd validation
python3 run_validation.py     # writes results.json + work dirs
```

`results.json` reports, per case: skill status, valid SVG/PNG/PDF exports,
number of checks run, warnings/errors, per-element source coverage, evidence
re-verification counts, and the baseline's file/byte output.

Honesty notes:

- The three specs (`../tests/real_materials/`) are **synthetic stand-ins** — the
  official case materials are not public. They reproduce the same figure
  structures (apparatus / technical route / biological pathway) so the
  machinery comparison is valid, but no platform score is claimed here.
- `baseline.py` uses the same spec, so the diff isolates what the Skill adds
  (layout, ports, legend, checks, provenance, exports, evidence, audit) —
  not extraction quality.
- `DEFECT_LOG.md` lists the 17 defects discovered and fixed across
  iterations, each with its failure mode, evidence and the preventing check.
