"""Merge the first update that GitHub takes: python3 -m updates.merge

Environment:
    GITHUB_REPOSITORY: OWNER/NAME
    GH_TOKEN: a token that may write contents and start workflows
    MAIN: the commit of main that was judged
    PULLS: NUMBER:COMMIT for every update that may merge
"""

import os
import re
import sys

from updates.act import start
from updates.health import WORKFLOWS
from updates.world import Unanswered, outside

TESTED = re.compile(r"([1-9][0-9]*):([0-9a-f]{40})")


def merge(world, judged, tested):
    """
    Args:
        world: the World to tell.
        judged: the commit of main that was judged.
        tested: NUMBER:COMMIT of every update that may merge.

    Returns:
        The exit code, 1 when GitHub merged none of them.
    """
    for one in tested:
        if world.get("commits/main")["sha"] != judged:
            print("main moved since it was judged, the next pass looks again")
            return 0
        number, commit = TESTED.fullmatch(one).groups()
        try:
            world.send("PUT", f"pulls/{number}/merge", {"sha": commit, "merge_method": "merge"})
        except Unanswered as error:
            print(f"::error::#{number} stays open, GitHub did not merge it: {error}")
            continue
        print(f"merged #{number} at {commit}")
        start(world, WORKFLOWS, "main")
        return 0
    return 1


def main():
    return merge(outside(), os.environ["MAIN"], os.environ["PULLS"].split())


if __name__ == "__main__":
    sys.exit(main())
