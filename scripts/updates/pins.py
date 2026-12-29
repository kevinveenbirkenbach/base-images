"""Read the version pins a diff moves, and every line it changes that is none."""

import re
from dataclasses import dataclass

DISTROS = "scripts/build/distros.sh"
FILE = re.compile(r"diff --git a/(\S+) b/(\S+)", re.ASCII)
WORKFLOW = re.compile(r"\.github/workflows/[\w.-]+\.ya?ml", re.ASCII)
QUIET = re.compile(r"index [0-9a-f]+\.\.[0-9a-f]+ 100(?:644|755)|--- a/\S+|\+\+\+ b/\S+", re.ASCII)
HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@.*", re.ASCII)
ACTION = re.compile(
    r"(?P<before>\s*(?:- )?uses: (?P<name>[\w.-]+/[\w.-]+(?:/[\w.-]+)*))@"
    r"(?P<commit>[0-9a-f]{40})(?P<after>\s+# )(?P<version>v?\d+(?:\.\d+)*)",
    re.ASCII,
)
IMAGE = re.compile(
    r'(?P<before>: "\$\{BASE_IMAGE_(?:DEBIAN|UBUNTU|FEDORA|CENTOS):=(?P<name>[\w.-]+(?:/[\w.-]+)*):[a-z]*)'
    r'(?P<version>\d+(?:\.\d+)*)(?P<after>(?:-[a-z]+)?\}")',
    re.ASCII,
)


@dataclass(frozen=True)
class Pin:
    """
    Args:
        kind: action or image.
        path: of its file.
        name: of the action or the image.
        old: the version before, as written.
        new: the version after, as written.
        commit: the pinned one, empty for an image.
    """

    kind: str
    path: str
    name: str
    old: str
    new: str
    commit: str = ""

    @property
    def repository(self):
        return "/".join(self.name.split("/")[:2])


def numbers(version):
    """
    Args:
        version: a dotted number with or without a leading v.

    Returns:
        Its numbers, without the zeros at the end.
    """
    parts = [int(part) for part in version.removeprefix("v").split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return parts


def moved(path, old, new):
    """
    Args:
        path: of the file.
        old: a removed line, None for no line.
        new: the line in its place, None for no line.

    Returns:
        The Pin that goes up there, or None.
    """
    if old is None or new is None:
        return None
    if WORKFLOW.fullmatch(path):
        kind, pattern = "action", ACTION
    elif path == DISTROS:
        kind, pattern = "image", IMAGE
    else:
        return None
    was, now = pattern.fullmatch(old), pattern.fullmatch(new)
    if not was or not now or any(was[part] != now[part] for part in ("before", "after")):
        return None
    if numbers(now["version"]) <= numbers(was["version"]):
        return None
    return Pin(kind, path, now["name"], was["version"], now["version"], now.groupdict().get("commit", ""))


def pairs(lines):
    """
    Args:
        lines: the changed lines of one hunk.

    Yields:
        Each removed line with the line that took its place.
    """
    removed, added = [], []
    for line in [*lines, " "]:
        if added and not line.startswith("+"):
            yield from match(removed, added)
            removed, added = [], []
        if line.startswith("-"):
            removed.append(line[1:])
        elif line.startswith("+"):
            added.append(line[1:])
        elif removed:
            yield from match(removed, added)
            removed, added = [], []


def match(removed, added):
    if len(removed) == len(added):
        yield from zip(removed, added, strict=True)
    else:
        yield from ((line, None) for line in removed)
        yield from ((None, line) for line in added)


def end_of(lines, at, old, new):
    """
    Args:
        lines: all lines.
        at: the first one of a hunk.
        old: how many old lines the hunk has.
        new: how many new lines the hunk has.

    Returns:
        The first line behind it.
    """
    while (old > 0 or new > 0) and at < len(lines) and not lines[at].startswith("\\"):
        old -= not lines[at].startswith("+")
        new -= not lines[at].startswith("-")
        at += 1
    return at


def counted(named):
    """
    Args:
        named: how many lines the head of a hunk names for one side, None without a number.

    Returns:
        That many as a number; git names none when it is one line.
    """
    if named is None:
        return 1
    return int(named)


def changed(lines):
    """
    Args:
        lines: of a diff.

    Yields:
        Path, old and new line of each change; what stands outside of a hunk counts as old.
    """
    path, at = "", 0
    while at < len(lines):
        line, at = lines[at], at + 1
        name, hunk = FILE.fullmatch(line), HUNK.fullmatch(line)
        if name and name[1] == name[2]:
            path = name[1]
        elif hunk:
            end = end_of(lines, at, counted(hunk[1]), counted(hunk[2]))
            yield from ((path, was, now) for was, now in pairs(lines[at:end]))
            at = end
        elif not QUIET.fullmatch(line):
            yield "", line, None


def changes(diff):
    """
    Args:
        diff: the output of git diff.

    Returns:
        The pins it moves and the lines that are no pin.
    """
    pins, foreign = [], []
    for path, was, now in changed(diff.removesuffix("\n").split("\n") if diff else []):
        pin = moved(path, was, now)
        if pin:
            pins.append(pin)
        else:
            line = was if now is None else now
            foreign.append(f"{path}: {line}" if path else line)
    return pins, foreign
