"""Collect the plain inputs of the verdict for one pull request."""

import json
from functools import partial
from pathlib import Path
from urllib.parse import quote

from updates.pins import changes
from updates.verdict import UPDATERS
from updates.world import Unanswered

EXPECTED = json.loads((Path(__file__).parent / "checks.json").read_text(encoding="utf-8"))
TAKE_BACK = "take-back/"
FILES = 300


def pull_of(answer):
    """
    Args:
        answer: a pull request as GitHub describes it.

    Returns:
        What the verdict needs of it; the head repository of a deleted fork is empty.
    """
    return {
        "number": answer["number"],
        "author": answer["user"]["login"],
        "author_id": answer["user"]["id"],
        "state": answer["state"],
        "draft": answer["draft"],
        "base": answer["base"]["ref"],
        "repository": answer["base"]["repo"]["full_name"],
        "head": answer["head"]["ref"],
        "head_repository": (answer["head"]["repo"] or {}).get("full_name", ""),
        "sha": answer["head"]["sha"],
        "commits": answer["commits"],
    }


def commit_of(answer):
    """
    Args:
        answer: a commit as GitHub describes it.

    Returns:
        What the verdict needs of it; somebody without an account is empty.
    """
    return {
        "sha": answer["sha"],
        "author": (answer["author"] or {}).get("login", ""),
        "committer": (answer["committer"] or {}).get("login", ""),
        "verified": answer["commit"]["verification"]["verified"],
    }


def check_of(answer):
    """
    Args:
        answer: a check run as GitHub describes it.

    Returns:
        What the verdict needs of it.
    """
    return {
        "name": answer["name"],
        "app": answer["app"]["slug"],
        "sha": answer["head_sha"],
        "status": answer["status"],
        "conclusion": answer["conclusion"],
    }


def expected_of(author):
    """
    Args:
        author: login of who opened the pull request.

    Returns:
        The wanted result of every check by name, none for somebody who is no update bot.
    """
    workflows = UPDATERS.get(author, {}).get("workflows", ())
    return {name: result for workflow in workflows for name, result in EXPECTED[workflow].items()}


def take_backs(world, branch):
    """
    Args:
        world: the World to ask.
        branch: of an update.

    Returns:
        Every pull request that was opened to take it back.
    """
    owner = world.repository.split("/")[0]
    return world.rows(f"pulls?state=all&head={quote(f'{owner}:{TAKE_BACK}{branch}', safe='')}")


def taken_back(world, branch):
    """
    Args:
        world: the World to ask.
        branch: of an update.

    Returns:
        Whether a pull request takes or took it back.
    """
    return any(one["state"] == "open" or one["merged_at"] for one in take_backs(world, branch))


def main_changed(world, sha):
    """
    Args:
        world: the World to ask.
        sha: a commit.

    Returns:
        The files that main changed since the commit left it.

    Raises:
        Unanswered: GitHub names only the first files.
    """
    files = world.get(f"compare/{sha}...main")["files"]
    if len(files) >= FILES:
        raise Unanswered(f"GitHub names only the first {FILES} files")
    return [name for file in files for name in (file["filename"], file.get("previous_filename")) if name]


def reports_of(world, pin):
    """
    Args:
        world: the World to ask.
        pin: the updated Pin of an action.

    Returns:
        The reports about its name and those about its commit.
    """
    names = sorted({name for full in (pin.name, pin.repository) for name in (full, full.lower())})
    queries = [{"package": {"ecosystem": "GitHub Actions", "name": name}} for name in names]
    return {
        "package": [report for query in queries for report in world.reports(query)],
        "commit": world.reports({"commit": pin.commit}),
    }


def commits_of(world, number):
    """
    Args:
        world: the World to ask.
        number: of the pull request.

    Returns:
        Its commits as commit_of() describes them.
    """
    return [commit_of(one) for one in world.rows(f"pulls/{number}/commits")]


def checks_of(world, sha):
    """
    Args:
        world: the World to ask.
        sha: a commit.

    Returns:
        Its checks as check_of() describes them.
    """
    return [check_of(one) for one in world.pages(f"commits/{sha}/check-runs", "check_runs")]


def statuses_of(world, sha):
    """
    Args:
        world: the World to ask.
        sha: a commit.

    Returns:
        The name and the state of each of its statuses.
    """
    found = world.pages(f"commits/{sha}/status", "statuses")
    return [{"context": one["context"], "state": one["state"]} for one in found]


def answered(question):
    """
    Args:
        question: a function without parameters.

    Returns:
        What it returns, None when there is no answer that can be read.
    """
    try:
        return question()
    except (Unanswered, AttributeError, KeyError, TypeError):
        return None


def known(questions):
    """
    Args:
        questions: functions by name.

    Returns:
        The answers by name, without those that did not come.
    """
    answers = {name: answered(question) for name, question in questions.items()}
    return {name: answer for name, answer in answers.items() if answer is not None}


def facts_of(world, number, main):
    """
    Args:
        world: the World to ask.
        number: of the pull request.
        main: the state of main.

    Returns:
        The facts that verdict.reasons() judges, None for each without an answer.
    """
    facts = {"main": main, "pull": answered(lambda: pull_of(world.get(f"pulls/{number}")))}
    pull = facts["pull"]
    if pull is None:
        return facts
    facts["expected"] = expected_of(pull["author"])
    facts["known"] = {name: result for checks in EXPECTED.values() for name, result in checks.items()}
    facts["commits"] = answered(lambda: commits_of(world, number))
    facts["diff"] = answered(lambda: world.text(f"pulls/{number}", "application/vnd.github.diff"))
    facts["checks"] = answered(lambda: checks_of(world, pull["sha"]))
    facts["statuses"] = answered(lambda: statuses_of(world, pull["sha"]))
    facts["taken_back"] = answered(lambda: taken_back(world, pull["head"]))
    facts["main_changed"] = answered(lambda: main_changed(world, pull["sha"]))
    actions = [pin for pin in changes(facts["diff"] or "")[0] if pin.kind == "action"]
    facts["tags"] = known(
        {f"{pin.repository}@{pin.new}": partial(world.tag, pin.repository, pin.new) for pin in actions}
    )
    facts["reports"] = known({pin.commit: partial(reports_of, world, pin) for pin in actions})
    facts["latest"] = answered(lambda: world.get(f"pulls/{number}")["head"]["sha"])
    return facts
