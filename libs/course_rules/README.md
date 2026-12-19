# `libs/course_rules`: the shared course rule library

The checker's rules CK-01 to CK-13 on a B2 course model, and the builder that makes that model from a
Course Studio package (FR-C-01, FR-C-03; Course Studio design item 10). Owned by Module 2. The Course
Checker uses it; Course Studio is meant to use it for validation on save (FR-S-03) and **does not
call it yet**.

The B1 package rules are not here. They stay in `libs/contracts`.

## Use

With `libs` on the import path:

```python
from contracts import DirectorySource
from course_rules import State, build_package_model, run_rules

built = build_package_model(DirectorySource(folder), "Asia/Kolkata")  # the site time zone
findings = [r for r in run_rules(built.model) if r.state is State.FINDING]
```

- `run_rules(model, reference=None, protected_idnumbers=(), as_of=None)` returns results in rule
  order. `reference` is the template course's model (CK-07); `as_of` is the date CK-01 judges dates
  against, today if omitted. It raises `InvalidModel` for a model that is not valid B2.
- A result is a finding or `not checked`. No finding does not mean that every rule was checked.
- `build_package_model` raises `PackageInvalid` for a package that fails B1, and `ValueError` for an
  unknown time zone. `built.unresolved` lists `unlock.after` names that no activity has.
- Read a model from JSON with `parse_model`, so that points stay exact.

The library only reads: it writes no files and makes no network calls, so there is nothing to undo.
Every string it produces is in `messages.py`. It imports `libs/contracts` and PyYAML, and no module.

`contracts.course_rules` is a different thing (the B1 rules): import this library as `course_rules`
from `libs`, never with `libs/contracts` itself on the path.

## Test

```
pytest libs/course_rules modules/checker/tests
mypy --strict libs/course_rules
```

The rule tests stay in `modules/checker/tests/rules` and `tests/builders`.
