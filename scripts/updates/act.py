"""Test main or take an update back: python3 -m updates.act start|take-back

Environment:
    GITHUB_REPOSITORY: OWNER/NAME
    GH_TOKEN: a token with the rights of this one action
    PULLS: with take-back the NUMBER of the update
    WORKFLOWS: with start the file names of the workflows
"""

import os
import sys

from updates.facts import TAKE_BACK
from updates.world import outside


def start(world, workflows, branch):
    """
    Args:
        world: the World to tell.
        workflows: file names of workflows.
        branch: the branch they run on.
    """
    for workflow in workflows:
        world.send("POST", f"actions/workflows/{workflow}/dispatches", {"ref": branch})
        print(f"started {workflow} on {branch}")


def take_back(world, number):
    """
    Args:
        world: the World to tell.
        number: of a merged update.

    Returns:
        The exit code.
    """
    update = world.get(f"pulls/{number}")
    merged, branch = update["merge_commit_sha"], TAKE_BACK + update["head"]["ref"]
    before = world.get(f"git/commits/{merged}")["parents"][0]["sha"]
    title = f"revert: {update['title']}"
    refs = {one["ref"]: one["object"]["sha"] for one in world.rows(f"git/matching-refs/heads/{branch}")}
    ref = f"refs/heads/{branch}"
    if ref not in refs:
        world.send("POST", "git/refs", {"ref": ref, "sha": before})
    if ref not in refs or refs[ref] == before:
        tree = world.get(f"git/commits/{before}")["tree"]["sha"]
        message = f"{title}\n\nMain was red with #{number}."
        commit = world.send("POST", "git/commits", {"message": message, "tree": tree, "parents": [before, merged]})
        world.send("PATCH", f"git/{ref}", {"sha": commit["sha"], "force": False})
    if not world.get(f"actions/workflows/ci.yml/runs?event=workflow_dispatch&branch={branch}")["total_count"]:
        start(world, ("ci.yml",), branch)
    opened = world.send(
        "POST",
        "pulls",
        {
            "title": title,
            "head": branch,
            "base": "main",
            "body": f"Main was red after #{number} merged. This takes the update back.\n\n"
            "No update merges itself until main is green again. When the cause lies elsewhere, "
            "close this pull request without a merge and repair main.",
        },
    )
    print(f"opened #{opened['number']}, which takes #{number} back")
    return 0


def main(action):
    world = outside()
    if action == "start":
        return start(world, os.environ["WORKFLOWS"].split(), "main")
    if action == "take-back":
        return take_back(world, int(os.environ["PULLS"]))
    return __doc__


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
