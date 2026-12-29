"""Updates that merge themselves, for tests that change one fact at a time."""

import copy

from updates.facts import EXPECTED, expected_of

HEAD = "b0" * 20
PINNED = "23" * 20
FOREIGN = "66" * 20

ACTION_DIFF = f"""diff --git a/.github/workflows/security.yml b/.github/workflows/security.yml
index ae5c0ba..18f3378 100644
--- a/.github/workflows/security.yml
+++ b/.github/workflows/security.yml
@@ -72,5 +72,5 @@ jobs:
           persist-credentials: false
 
       - name: "Run the scan"
-        uses: someone/scan-action/upload@{"fa" * 20}  # v2.5.0
+        uses: someone/scan-action/upload@{PINNED}  # v2.6.0
         with:
"""

IMAGE_DIFF = """diff --git a/scripts/build/distros.sh b/scripts/build/distros.sh
index 11d19d2..18f3378 100755
--- a/scripts/build/distros.sh
+++ b/scripts/build/distros.sh
@@ -18,3 +18,3 @@ set -euo pipefail
 : "${BASE_IMAGE_ARCH_ARM64:=menci/archlinuxarm:base}"
-: "${BASE_IMAGE_DEBIAN:=debian:13-slim}"
+: "${BASE_IMAGE_DEBIAN:=debian:14-slim}"
 : "${BASE_IMAGE_UBUNTU:=ubuntu:26.04}"
"""


def checks(author):
    return [
        {
            "name": name,
            "app": "github-actions",
            "sha": HEAD,
            "status": "completed",
            "conclusion": result,
        }
        for name, result in expected_of(author).items()
    ]


def update(author, number, branch, diff):
    """
    Args:
        author: login of the bot.
        number: id of the bot.
        branch: of its pull request.
        diff: of its pull request.

    Returns:
        The facts of an update that merges itself.
    """
    return copy.deepcopy(
        {
            "pull": {
                "number": 15,
                "author": author,
                "author_id": number,
                "state": "open",
                "draft": False,
                "base": "main",
                "repository": "someone/base-images",
                "head": branch,
                "head_repository": "someone/base-images",
                "sha": HEAD,
                "commits": 1,
            },
            "commits": [{"sha": HEAD, "author": author, "committer": "web-flow", "verified": True}],
            "diff": diff,
            "tags": {"someone/scan-action@v2.6.0": PINNED},
            "reports": {PINNED: {"package": [], "commit": []}},
            "expected": expected_of(author),
            "known": EXPECTED["ci.yml"] | EXPECTED["security.yml"],
            "checks": checks(author),
            "statuses": [],
            "latest": HEAD,
            "taken_back": False,
            "main_changed": [],
            "main": "green",
        }
    )


def action():
    return update("dependabot[bot]", 49699333, "dependabot/github_actions/someone/scan-action-2.6.0", ACTION_DIFF)


def distribution():
    return update("github-actions[bot]", 41898282, "bump/debian-14-slim", IMAGE_DIFF)


def report(name, events=(), versions=(), **known):
    """
    Args:
        name: of the action.
        events: of its range, none for a report without one.
        versions: the listed ones.
        known: what GitHub adds to the range.

    Returns:
        A report as the OSV database writes it.
    """
    return {
        "id": "GHSA-test",
        "affected": [
            {
                "package": {"ecosystem": "GitHub Actions", "name": name},
                "ranges": [{"type": "ECOSYSTEM", "events": list(events)}] if events else [],
                "versions": list(versions),
                "database_specific": known,
            }
        ],
    }
