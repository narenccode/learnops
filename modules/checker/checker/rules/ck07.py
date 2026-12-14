"""CK-07: a protected item that is missing, duplicated or changed (checker design §3.4).

The template course's model is the reference (decision 0003 #21). `cmid`s are turned into
idnumbers inside their own model before anything is compared (decision 0003 #4). B2 holds no body
text or files, so a change to those is not seen.
"""

import json
from collections import Counter
from collections.abc import Collection, Mapping
from typing import Any

from .. import messages
from .ck08 import place
from .items import PROTECTED, Entry, entries
from .references import Activities, criteria_sets
from .result import Result, State

FIELDS = ("type", "title", "visible", "availability", "completion", "grade_item")
# Conditions whose `id` is a database id: it differs between two courses with the same rule.
LOCAL_ID_CONDITIONS = frozenset({"grade", "group", "grouping"})

Criterion = tuple[str, str | None]  # type, and the activity it names


def ck07(
    model: Mapping[str, Any],
    reference: Mapping[str, Any] | None = None,
    protected_idnumbers: Collection[str] = (),
) -> list[Result]:
    if model["source"]["kind"] == "package":
        # A package may not hold a protected item (PRD B1.4), so absence means nothing.
        return [
            _skipped(None, messages.CK07_PACKAGE, "package_model_lacks_data"),
        ]
    protected = dict.fromkeys((*PROTECTED, *sorted(protected_idnumbers)))
    if reference is None and not any(_named(model, i) for i in protected):
        # A course not made from the template, such as the B8.2 sample alone: neither a
        # pass nor an error (guide, PR #61, answer A7).
        return [_skipped(None, messages.CK07_NOT_APPLIED, "no_protected_items")]
    results = [_item(model, reference, idnumber) for idnumber in protected]
    if reference is None:
        results.append(
            _skipped(None, messages.CK07_NO_REFERENCE_CRITERIA, "no_reference_model")
        )
        return results
    return results + _criteria(model, reference)


def _named(model: Mapping[str, Any], idnumber: str) -> list[Entry]:
    return [
        entry
        for entry in entries(model)
        if entry.kind is not None and entry.item.idnumber == idnumber
    ]


def _item(
    model: Mapping[str, Any], reference: Mapping[str, Any] | None, idnumber: str
) -> Result:
    found = _named(model, idnumber)
    if not found:
        return _finding(None, messages.CK07_MISSING.format(idnumber=idnumber))
    entry = found[0]
    if len(found) > 1:
        message = messages.CK07_DUPLICATE.format(idnumber=idnumber, count=len(found))
        return _finding(entry, message)
    if reference is None:
        message = messages.CK07_NO_REFERENCE.format(idnumber=idnumber)
        return _skipped(entry, message, "no_reference_model")
    originals = _named(reference, idnumber)
    if len(originals) != 1:
        message = messages.CK07_NOT_IN_TEMPLATE.format(idnumber=idnumber)
        return _skipped(entry, message, "reference_lacks_item")
    return _compare(
        entry, originals[0], Activities(model), Activities(reference), idnumber
    )


def _compare(
    entry: Entry,
    original: Entry,
    here: Activities,
    there: Activities,
    idnumber: str,
) -> Result:
    changes: list[str] = []
    unread: dict[str, str] = {}  # field -> reason code
    for field in FIELDS:
        old, new = original.data.get(field), entry.data.get(field)
        if field == "availability":
            if _has_local_id(old) or _has_local_id(new):
                unread[field] = "unsupported_condition"
            old, new = _portable(old, there), _portable(new, here)
        elif field == "visible" and (old is None or new is None):
            unread[field] = "null_value"
            continue
        if old != new:
            changes.append(
                messages.CK07_CHANGE.format(field=field, old=_show(old), new=_show(new))
            )
    if changes:
        message = messages.CK07_CHANGED.format(
            idnumber=idnumber, changes="; ".join(changes)
        )
        return _finding(entry, message)
    if unread:
        field, reason = next(iter(unread.items()))
        message = messages.CK07_UNREAD.format(idnumber=idnumber, field=field)
        return _skipped(entry, message, reason)
    return Result("CK-07", State.PASS, entry.item)


def _has_local_id(node: Any) -> bool:
    if isinstance(node, Mapping):
        if node.get("type") in LOCAL_ID_CONDITIONS and "id" in node:
            return True
        return any(_has_local_id(child) for child in node.values())
    return isinstance(node, list) and any(_has_local_id(child) for child in node)


def _portable(node: Any, activities: Activities) -> Any:
    """The availability tree with every model-local number replaced or removed."""
    if isinstance(node, list):
        return [_portable(child, activities) for child in node]
    if not isinstance(node, Mapping):
        return node
    out = {key: _portable(value, activities) for key, value in node.items()}
    if node.get("type") in LOCAL_ID_CONDITIONS:
        out.pop("id", None)
    cm = node.get("cm")
    # -1 means "the previous activity" and is the same in every model.
    if node.get("type") == "completion" and cm is not None and cm != -1:
        target = activities.by_cmid.get(cm)
        out["cm"] = "(missing activity)" if target is None else _identity(target)
    return out


def _identity(entry: Entry) -> str:
    return entry.item.idnumber or entry.title


def _criterion(criterion: Mapping[str, Any], activities: Activities) -> Criterion:
    cmid = criterion.get("cmid")
    if cmid is None:
        return criterion["type"], criterion.get("idnumber")
    return criterion["type"], _identity(activities.by_cmid[cmid])


def _criteria(model: Mapping[str, Any], reference: Mapping[str, Any]) -> list[Result]:
    here, there = Activities(model), Activities(reference)
    current = _by_name(model)
    results: list[Result] = []
    for key, label in (
        ("course_completion", messages.COURSE_COMPLETION),
        ("badges", messages.BADGES),
    ):
        # Not carried is not the same as none: say that nothing was compared.
        if reference.get(key) is None:
            message = messages.CK07_TEMPLATE_ABSENT.format(what=label)
            results.append(_skipped(None, message, "null_value"))
    # Only what the template has is protected: a course may add badges of its own.
    for name, sets in _by_name(reference).items():
        where = place(name)
        if model.get("course_completion" if name is None else "badges") is None:
            message = messages.CK07_CRITERIA_ABSENT.format(where=where)
            results.append(_skipped(None, message, "null_value"))
            continue
        results.extend(_named_sets(where, sets, current.get(name, []), here, there))
    return results


def _by_name(
    model: Mapping[str, Any],
) -> dict[str | None, list[list[Mapping[str, Any]]]]:
    """Criteria sets by badge name (`None` is course completion). Two badges may share a name."""
    found: dict[str | None, list[list[Mapping[str, Any]]]] = {}
    for name, criteria in criteria_sets(model):
        found.setdefault(name, []).append(list(criteria))
    return found


def _named_sets(
    where: str,
    originals: list[list[Mapping[str, Any]]],
    present: list[list[Mapping[str, Any]]],
    here: Activities,
    there: Activities,
) -> list[Result]:
    """One result per template set. Equal sets are matched first, so their order does not matter."""
    left = list(present)
    results: list[Result] = []
    unmatched: list[list[Mapping[str, Any]]] = []
    for original in originals:
        if any(there.dangling(c) for c in original):
            message = messages.CK07_TEMPLATE_BROKEN.format(where=where)
            results.append(_skipped(None, message, "reference_lacks_item"))
            continue
        for index, candidate in enumerate(left):
            result = _pair(where, original, candidate, here, there)
            if result.state is State.PASS:
                results.append(result)
                del left[index]
                break
        else:
            unmatched.append(original)
    for original in unmatched:
        if left:
            results.append(_pair(where, original, left.pop(0), here, there))
        else:
            results.append(_finding(None, messages.CK07_GONE.format(where=where)))
    return results


def _pair(
    where: str,
    originals: list[Mapping[str, Any]],
    present: list[Mapping[str, Any]],
    here: Activities,
    there: Activities,
) -> Result:
    expected = Counter(_criterion(c, there) for c in originals)
    actual = Counter(_criterion(c, here) for c in present if not here.dangling(c))
    removed, added = expected - actual, actual - expected
    # A criterion that points nowhere is CK-08's alone (design §12 item 25), so it stands in
    # for one template criterion of the same type.
    for broken in (c for c in present if here.dangling(c)):
        for key in removed:
            if key[0] == broken["type"] and removed[key] > 0:
                removed[key] -= 1
                break
    changes = [messages.CK07_REMOVED.format(criterion=_words(k)) for k in +removed]
    changes += [messages.CK07_ADDED.format(criterion=_words(k)) for k in added]
    if not changes:
        return Result("CK-07", State.PASS, None)
    message = messages.CK07_CRITERIA.format(where=where, changes="; ".join(changes))
    return _finding(None, message)


def _words(criterion: Criterion) -> str:
    kind, target = criterion
    return kind if target is None else f"{kind} '{target}'"


def _show(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _finding(entry: Entry | None, message: str) -> Result:
    item = None if entry is None else entry.item
    return Result("CK-07", State.FINDING, item, message, messages.CK07_FIX)


def _skipped(entry: Entry | None, message: str, reason: str) -> Result:
    item = None if entry is None else entry.item
    return Result("CK-07", State.NOT_CHECKED, item, message, reason_code=reason)
