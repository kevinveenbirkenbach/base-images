"""Tell which reports of the OSV database cover one version of an action."""

import re
from itertools import zip_longest

from updates.pins import numbers

VERSION = re.compile(r"v?\d+(?:\.\d+)*", re.ASCII)
EVENTS = ("fixed", "introduced", "last_affected")
ENDS = {"<": "fixed", "<=": "last_affected"}
LAST_KNOWN = re.compile(r"(<=?) (v?\d+(?:\.\d+)*)", re.ASCII)


def below(one, other):
    """
    Args:
        one: a version as a list of numbers.
        other: another one.

    Returns:
        Whether the first one is lower.
    """
    for left, right in zip_longest(one, other, fillvalue=0):
        if left != right:
            return left < right
    return False


def in_line(one, other):
    """
    Args:
        one: a version as written.
        other: another one.

    Returns:
        Whether the shorter one names a line that the longer one is part of.
    """
    pairs = zip(one.removeprefix("v").split("."), other.removeprefix("v").split("."), strict=False)
    return all(int(left) == int(right) for left, right in pairs)


def after(kind, covered, version, bound):
    """
    Args:
        kind: of an event.
        covered: whether the version is covered before it.
        version: as written.
        bound: the version of the event.

    Returns:
        Whether the version is covered after it.
    """
    earlier, later = below(numbers(version), numbers(bound)), below(numbers(bound), numbers(version))
    if kind == "introduced":
        return covered or not earlier
    if kind == "fixed":
        return covered and earlier
    return covered and (not later or in_line(bound, version))


def within(version, bound):
    """
    Args:
        version: as written.
        bound: another version.

    Returns:
        Whether the first one names a line and the other a later part of it.
    """
    return in_line(version, bound) and below(numbers(version), numbers(bound))


def comparable(named):
    """
    Args:
        named: kind and version of every event of a range.

    Returns:
        Whether each kind is known and each version can be compared.
    """
    return bool(named) and all(kind in EVENTS and VERSION.fullmatch(text) for kind, text in named)


def inside(version, events, last_known):
    """
    Args:
        version: as written.
        events: of one range.
        last_known: the text GitHub adds to a range without an end.

    Returns:
        Whether the range covers the version, or cannot be compared with it.
    """
    named = [pair for event in events for pair in event.items()]
    if not comparable(named) or any(within(version, text) for _, text in named):
        return True
    ordered = sorted(named, key=lambda pair: (numbers(pair[1]), EVENTS.index(pair[0])))
    limit = LAST_KNOWN.fullmatch(last_known or "")
    if ordered[-1][0] == "introduced" and limit:
        ordered.append((ENDS[limit[1]], limit[2]))
    covered = False
    for kind, text in ordered:
        covered = after(kind, covered, version, text)
    return covered


def is_about(package, names):
    """
    Args:
        package: of a report.
        names: the lower case names of the action.

    Returns:
        Whether the report is about the action.
    """
    ecosystem = package.get("ecosystem", "").split(":")[0]
    return ecosystem == "GitHub Actions" and package.get("name", "").lower() in names


def covers(affected, names, version):
    """
    Args:
        affected: one entry of a report.
        names: the lower case names of the action.
        version: of the action, as written.

    Returns:
        Whether the entry covers that version.
    """
    if not is_about(affected.get("package", {}), names):
        return False
    listed = affected.get("versions") or []
    if any(not VERSION.fullmatch(one) or in_line(one, version) for one in listed):
        return True
    known = affected.get("database_specific", {}).get("last_known_affected_version_range")
    ranges = affected.get("ranges") or []
    return not (ranges or listed) or any(inside(version, one["events"], known) for one in ranges)


def hits(pin, found):
    """
    Args:
        pin: the updated Pin.
        found: the reports about the action and those about the commit.

    Returns:
        The ids of those that cover the new version and were not withdrawn.
    """
    names = {pin.name.lower(), pin.repository.lower()}
    named = [one for one in found["package"] if any(covers(entry, names, pin.new) for entry in one["affected"])]
    return sorted({one["id"] for one in [*named, *found["commit"]] if not one.get("withdrawn")})
