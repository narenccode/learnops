"""Compare two course models: structure, rules and points (FR-C-05; checker design §3.7).

Sections are matched by `number` and activities by `idnumber`, never by `cmid` or by position.
Numeric ids, and `source`, are ignored; a date inside an unlock rule is part of the rule and is
compared. What one model cannot say is listed as "not compared", never as equal or different.
Both models must already be valid B2 models, with numbers read as exact decimals.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from contracts.availability import PREVIOUS_ACTIVITY, resolve_previous_cmid

from course_rules.result import Item

Model = Mapping[str, Any]
ADDED, REMOVED, CHANGED, MOVED = "added", "removed", "changed", "moved"
# Why a field was not compared.
NOT_STATED = "not_stated"
INPUT_KINDS_DIFFER = "input_kinds_differ"
REFERENCE_UNRESOLVED = "reference_unresolved"
DATABASE_ID = "database_id_ignored"
FLAGS = ("view", "submit", "use_grade", "pass_grade")


@dataclass(frozen=True)
class Difference:
    kind: str
    item: Item | None  # None: the course as a whole
    field: str
    a: Any = None
    b: Any = None


@dataclass(frozen=True)
class Skipped:
    item: Item | None
    field: str
    reason: str


@dataclass
class Comparison:
    differences: list[Difference] = field(default_factory=list)
    unmatched_a: list[Item] = field(default_factory=list)
    unmatched_b: list[Item] = field(default_factory=list)
    not_compared: list[Skipped] = field(default_factory=list)

    @property
    def equal(self) -> bool:
        return not (self.differences or self.unmatched_a or self.unmatched_b)


@dataclass(frozen=True)
class _Activity:
    item: Item
    data: Mapping[str, Any]
    section_index: int
    index: int


def compare(a: Model, b: Model) -> Comparison:
    result = Comparison()
    _course(a, b, result)
    _sections(a, b, result)
    _activities(a, b, result)
    _completion_and_badges(a, b, result)
    return result


# --- course and sections --------------------------------------------------------------------


def _course(a: Model, b: Model, result: Comparison) -> None:
    left, right = a["course"], b["course"]
    for name in ("fullname", "completion_enabled", "total_points"):
        _known(result, None, f"course.{name}", left.get(name), right.get(name))


def _sections(a: Model, b: Model, result: Comparison) -> None:
    left = _by_number(a, result.unmatched_a)
    right = _by_number(b, result.unmatched_b)
    kinds = {a["source"]["kind"], b["source"]["kind"]}
    for number in sorted(left.keys() | right.keys()):
        if number not in right:
            item = _section_item(left[number][1])
            result.differences.append(Difference(REMOVED, item, "section"))
            continue
        if number not in left:
            item = _section_item(right[number][1])
            result.differences.append(Difference(ADDED, item, "section"))
            continue
        (i, old), (j, new) = left[number], right[number]
        item = _section_item(new)
        _value(result, item, "title", old.get("title"), new.get("title"))
        _known(result, item, "visible", old["visible"], new["visible"])
        # A backup has no section idnumber (decision 0003), so there it says nothing.
        ids = old["idnumber"], new["idnumber"]
        if "mbz" in kinds:
            _known(result, item, "idnumber", *ids)
        else:
            _value(result, item, "idnumber", *ids)
        _availability(result, item, (a, i, None, old), (b, j, None, new))


def _by_number(
    model: Model, unmatched: list[Item]
) -> dict[int, tuple[int, Mapping[str, Any]]]:
    counts = Counter(section["number"] for section in model["sections"])
    found: dict[int, tuple[int, Mapping[str, Any]]] = {}
    for index, section in enumerate(model["sections"]):
        if counts[section["number"]] > 1:
            unmatched.append(_section_item(section))
        else:
            found[section["number"]] = (index, section)
    return found


def _section_item(section: Mapping[str, Any]) -> Item:
    return Item(section["number"], section.get("idnumber"), section.get("title"))


# --- activities -----------------------------------------------------------------------------


def _all_activities(model: Model) -> list[_Activity]:
    return [
        _Activity(
            Item(section["number"], activity["idnumber"], activity.get("title")),
            activity,
            s,
            i,
        )
        for s, section in enumerate(model["sections"])
        for i, activity in enumerate(section["activities"])
    ]


def _activities(a: Model, b: Model, result: Comparison) -> None:
    left, right = _all_activities(a), _all_activities(b)
    # An idnumber that is missing, or used twice in either model, cannot be matched.
    unusable: set[str | None] = {None}
    for found in (left, right):
        counts = Counter(x.item.idnumber for x in found)
        unusable |= {key for key, count in counts.items() if count > 1}
    result.unmatched_a += [x.item for x in left if x.item.idnumber in unusable]
    result.unmatched_b += [x.item for x in right if x.item.idnumber in unusable]
    old = {x.item.idnumber: x for x in left if x.item.idnumber not in unusable}
    new = {x.item.idnumber: x for x in right if x.item.idnumber not in unusable}
    for key, x in old.items():
        if key not in new:
            result.differences.append(Difference(REMOVED, x.item, "activity"))
    same_kind = a["source"]["kind"] == b["source"]["kind"]
    if not same_kind:
        result.not_compared.append(Skipped(None, "media_refs", INPUT_KINDS_DIFFER))
    for key, y in new.items():
        if key not in old:
            result.differences.append(Difference(ADDED, y.item, "activity"))
            continue
        x = old[key]
        if x.item.section != y.item.section:
            result.differences.append(
                Difference(MOVED, y.item, "section", x.item.section, y.item.section)
            )
        _fields(result, a, x, b, y)
        if same_kind:
            _known(
                result,
                y.item,
                "media_refs",
                x.data.get("media_refs"),
                y.data.get("media_refs"),
            )
    _order(result, old, new)


def _fields(result: Comparison, a: Model, x: _Activity, b: Model, y: _Activity) -> None:
    item = y.item
    for name in ("type", "title"):
        _value(result, item, name, x.data.get(name), y.data.get(name))
    for name in ("visible", "marking_workflow"):
        _known(result, item, name, x.data.get(name), y.data.get(name))
    _value(
        result,
        item,
        "completion",
        _completion(x.data["completion"]),
        _completion(y.data["completion"]),
    )
    _grade(result, item, x.data["grade_item"], y.data["grade_item"])
    old, new = x.data.get("marking_table"), y.data.get("marking_table")
    if old is None or new is None:
        _known(result, item, "marking_table", old, new)
    else:
        for name in ("present", "points_total"):
            _value(result, item, f"marking_table.{name}", old.get(name), new.get(name))
    _availability(
        result,
        item,
        (a, x.section_index, x.index, x.data),
        (b, y.section_index, y.index, y.data),
    )


def _completion(rule: Mapping[str, Any]) -> dict[str, Any]:
    """A builder may leave out a condition that is off, so absent means false."""
    return {
        "tracking": rule["tracking"],
        **{k: bool(rule.get(k, False)) for k in FLAGS},
    }


def _grade(result: Comparison, item: Item, old: Any, new: Any) -> None:
    if old is None or new is None:
        _value(result, item, "grade_item", old, new)  # null means no grade
        return
    _value(result, item, "grade_item.max_grade", old["max_grade"], new["max_grade"])
    _known(result, item, "grade_item.type", old.get("type"), new.get("type"))


def _order(
    result: Comparison,
    old: Mapping[str | None, _Activity],
    new: Mapping[str | None, _Activity],
) -> None:
    """Activities that stayed in their section but changed their order in it."""
    stayed = [k for k in old if k in new and old[k].item.section == new[k].item.section]
    for number in sorted({old[k].item.section for k in stayed}):
        before = [k for k in stayed if old[k].item.section == number]
        after = sorted(before, key=lambda k: new[k].index)
        kept = _common(before, after)
        for key in after:
            if key not in kept:
                result.differences.append(
                    Difference(
                        MOVED,
                        new[key].item,
                        "order",
                        before.index(key) + 1,
                        after.index(key) + 1,
                    )
                )


def _common(a: Sequence[str | None], b: Sequence[str | None]) -> set[str | None]:
    """One longest common subsequence, so that one moved item is reported, not all."""
    best: list[list[list[str | None]]] = [
        [[] for _ in range(len(b) + 1)] for _ in range(len(a) + 1)
    ]
    for i, first in enumerate(a):
        for j, second in enumerate(b):
            if first == second:
                best[i + 1][j + 1] = [*best[i][j], first]
            else:
                best[i + 1][j + 1] = max(best[i][j + 1], best[i + 1][j], key=len)
    return set(best[len(a)][len(b)])


# --- unlock rules ---------------------------------------------------------------------------

Holder = tuple[Model, int, int | None, Mapping[str, Any]]


def _availability(result: Comparison, item: Item, old: Holder, new: Holder) -> None:
    flags: set[str] = set()
    left = _portable(old, old[3]["availability"], flags)
    right = _portable(new, new[3]["availability"], flags)
    for reason in sorted(flags):
        result.not_compared.append(Skipped(item, "availability", reason))
    if REFERENCE_UNRESOLVED not in flags:
        _value(result, item, "availability", left, right)


def _portable(holder: Holder, node: Any, flags: set[str]) -> Any:
    """The rule with each activity reference written as an idnumber of its own model."""
    if isinstance(node, list):
        return [_portable(holder, child, flags) for child in node]
    if not isinstance(node, dict):
        return node
    copy = {key: _portable(holder, value, flags) for key, value in node.items()}
    if node.get("type") == "completion" and "cm" in node:
        model, section_index, index, _ = holder
        cm = node["cm"]
        if cm == PREVIOUS_ACTIVITY:
            cm = resolve_previous_cmid(dict(model), section_index, index)
        idnumber = _idnumber_of(model, cm)
        if idnumber is None:
            flags.add(REFERENCE_UNRESOLVED)
        copy["cm"] = idnumber
    elif "type" in node and "id" in node:
        # A database id (grade item, group, grouping) means nothing in another model.
        flags.add(DATABASE_ID)
        del copy["id"]
    return copy


def _idnumber_of(model: Model, cmid: object) -> str | None:
    """The idnumber behind a cmid, or None when it does not name exactly one activity."""
    found = [x for x in _all_activities(model) if x.data["cmid"] == cmid]
    if len(found) != 1:
        return None
    idnumber = found[0].item.idnumber
    same = [x for x in _all_activities(model) if x.item.idnumber == idnumber]
    return idnumber if len(same) == 1 else None


# --- course completion and badges -----------------------------------------------------------


def _completion_and_badges(a: Model, b: Model, result: Comparison) -> None:
    old, new = a["course_completion"], b["course_completion"]
    if old is None or new is None:
        _known(result, None, "course_completion", old, new)
    else:
        _criteria(result, "course_completion", a, [old], b, [new])
    left, right = a["badges"], b["badges"]
    if left is None or right is None:
        _known(result, None, "badges", left, right)
        return
    names = sorted({badge["name"] for badge in [*left, *right]})
    for name in names:
        ones = [badge for badge in left if badge["name"] == name]
        others = [badge for badge in right if badge["name"] == name]
        label = f"badge '{name}'"
        if len(ones) == len(others):
            _criteria(result, label, a, ones, b, others)
        else:
            kind = ADDED if len(others) > len(ones) else REMOVED
            result.differences.append(Difference(kind, None, label))


def _criteria(
    result: Comparison,
    label: str,
    a: Model,
    old: Sequence[Mapping[str, Any]],
    b: Model,
    new: Sequence[Mapping[str, Any]],
) -> None:
    """Criteria sets under one name (two badges may share it): equal sets are paired first."""
    left = [_identities(a, holder["criteria"]) for holder in old]
    right = [_identities(b, holder["criteria"]) for holder in new]
    if None in left or None in right:
        result.not_compared.append(Skipped(None, label, REFERENCE_UNRESOLVED))
        return
    only_a = [found for found in left if found is not None]
    only_b = [found for found in right if found is not None]
    for found in list(only_a):
        if found in only_b:
            only_a.remove(found)
            only_b.remove(found)
    for one, other in zip(sorted(only_a), sorted(only_b), strict=True):
        _value(result, None, f"{label}.criteria", one, other)


def _identities(
    model: Model, criteria: Sequence[Mapping[str, Any]]
) -> list[list[str]] | None:
    """Each criterion as [type, idnumber], sorted; None when one cannot be named."""
    found: list[list[str]] = []
    for criterion in criteria:
        idnumber = criterion.get("idnumber")
        if idnumber is None and criterion.get("cmid") is not None:
            idnumber = _idnumber_of(model, criterion["cmid"])
            if idnumber is None:
                return None
        found.append([criterion["type"], idnumber or ""])
    return sorted(found)


# --- comparing one value --------------------------------------------------------------------


def _value(result: Comparison, item: Item | None, name: str, a: Any, b: Any) -> None:
    if a != b:
        result.differences.append(Difference(CHANGED, item, name, a, b))


def _known(result: Comparison, item: Item | None, name: str, a: Any, b: Any) -> None:
    """For a field where null or absent means "the source does not say"."""
    if a is None and b is None:
        return
    if a is None or b is None:
        result.not_compared.append(Skipped(item, name, NOT_STATED))
        return
    _value(result, item, name, a, b)
