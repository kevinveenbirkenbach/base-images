"""Decide whether to merge an update, test main, take an update back or wait: python3 -m updates.decide

Environment:
    GITHUB_REPOSITORY: OWNER/NAME
    GH_TOKEN: a token that only reads

Outputs:
    action, main, pulls and workflows: the outputs of a step; the reasons go to the log
"""

import sys

from updates.facts import facts_of, take_backs
from updates.health import WORKFLOWS, broken, health, missing
from updates.verdict import UPDATERS, reasons
from updates.world import Unanswered, outside


def say(text):
    print(text, file=sys.stderr)


def runs_at(world, commit):
    """
    Args:
        world: the World to ask.
        commit: of main.

    Returns:
        The runs of every workflow that tests main there.
    """
    paths = [f"actions/workflows/{workflow}/runs?head_sha={commit}" for workflow in WORKFLOWS]
    return [run for path in paths for run in world.pages(path, "workflow_runs")]


def culprit(world):
    """
    Args:
        world: the World to ask.

    Returns:
        The number of the newest update when it broke main and nobody was asked
        to take it back yet, else None.
    """
    closed = world.rows("pulls?state=closed&base=main&sort=updated&direction=desc")
    merged = [one for one in closed if one["merged_at"] and one["user"]["login"] in UPDATERS]
    updates = [one for one in merged if one["head"]["ref"].startswith(UPDATERS[one["user"]["login"]]["branch"])]
    if not updates:
        return None
    newest = max(updates, key=lambda one: one["merged_at"])
    if not broken(runs_at(world, newest["merge_commit_sha"])) or take_backs(world, newest["head"]["ref"]):
        return None
    return newest["number"]


def accepted(world, main):
    """
    Args:
        world: the World to ask.
        main: the state of main.

    Yields:
        NUMBER:COMMIT of every update that merges itself, the commit is the tested one.
    """
    for one in world.rows("pulls?state=open&base=main&direction=asc"):
        if one["user"]["login"] not in UPDATERS:
            continue
        facts = facts_of(world, one["number"], main)
        refused = reasons(facts)
        say(f"#{one['number']} {one['title']}: {'stays open' if refused else 'merges itself'}")
        for reason in refused:
            say(f"  - {reason}")
        if not refused:
            yield f"{one['number']}:{facts['pull']['sha']}"


def decide(world):
    """
    Args:
        world: the World to ask.

    Returns:
        The outputs of the step as a dict.
    """
    commit = world.get("commits/main")["sha"]
    runs = runs_at(world, commit)
    main = health(runs)
    say(f"main is {main} at {commit}")
    outputs = {"action": "wait", "main": commit}
    if main == "missing":
        return {**outputs, "action": "start", "workflows": " ".join(missing(runs))}
    if main == "red":
        number = culprit(world)
        return {**outputs, "action": "take-back", "pulls": number} if number else outputs
    if main == "green":
        pulls = " ".join(accepted(world, main))
        return {**outputs, "action": "merge", "pulls": pulls} if pulls else outputs
    return outputs


def main():
    world = outside()
    try:
        outputs = decide(world)
    except (Unanswered, AttributeError, KeyError, TypeError) as error:
        say(f"::error::no answer, so nothing merges itself: {error!r}")
        return 1
    for name, value in outputs.items():
        print(f"{name}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
