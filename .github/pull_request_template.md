## What this changes

<!-- One or two sentences. -->

## Checks

- [ ] `make lint` and `make test` pass
- [ ] A test covers the fix, if this is a fix

## For a new rule

<!-- Delete this section if your pull request doesn't add or change a rule. The full
checklist, with the reasons behind it, is in CONTRIBUTING.md. -->

- [ ] It follows the rules of the experiment: `make test` passes, including
      `tests/test_rules.py` and `tests/test_validity.py`
- [ ] It has no learned weights: its numbers come from chess knowledge, not from a
      training or tuning run
- [ ] `make sprt` against main ends in `H1 (accept)` at [0, +10], or at [-6, +2] for a
      simplification. The output is below.
- [ ] One idea per file, a docstring, and reasons that explain the move to a player

<details><summary>Output of make sprt</summary>

```
paste the last lines here
```

</details>
