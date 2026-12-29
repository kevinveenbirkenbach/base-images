"""What GitHub answers about main and one update."""

MAIN = "d4" * 20
MERGED = "e5" * 20
WORKFLOWS = ("ci.yml", "security.yml")
OPEN = "pulls?state=open&base=main&direction=asc"
CLOSED = "pulls?state=closed&base=main&sort=updated&direction=desc"


def run(workflow, **facts):
    """
    Args:
        workflow: file name of one.
        facts: what is different from a green run on main.

    Returns:
        The run as GitHub lists it.
    """
    return {
        "id": 1,
        "path": f".github/workflows/{workflow}",
        "head_branch": "main",
        "event": "push",
        "status": "completed",
        "conclusion": "success",
        **facts,
    }


def runs(commit, *found):
    """
    Args:
        commit: of main.
        found: the runs there.

    Returns:
        The two answers that list them.
    """
    return {
        f"actions/workflows/{name}/runs?head_sha={commit}": {
            "workflow_runs": [one for one in found if one["path"].endswith(f"/{name}")]
        }
        for name in WORKFLOWS
    }


def pull(update, **facts):
    """
    Args:
        update: one of the updates in cases.
        facts: what is different from its open pull request.

    Returns:
        The pull request as GitHub describes it.
    """
    known = update["pull"]
    return {
        "number": known["number"],
        "title": "Bump something",
        "user": {"login": known["author"], "id": known["author_id"]},
        "state": known["state"],
        "draft": known["draft"],
        "base": {"ref": known["base"], "repo": {"full_name": known["repository"]}},
        "head": {"ref": known["head"], "sha": known["sha"], "repo": {"full_name": known["head_repository"]}},
        "commits": known["commits"],
        "merged_at": None,
        "merge_commit_sha": None,
        **facts,
    }


def take_backs(update):
    """
    Args:
        update: one of the updates in cases.

    Returns:
        The path that lists what takes it back.
    """
    return f"pulls?state=all&head=someone%3Atake-back%2F{update['pull']['head'].replace('/', '%2F')}"


def green(update):
    """
    Args:
        update: one of the updates in cases.

    Returns:
        The answers by path when main is green.
    """
    number, sha = update["pull"]["number"], update["pull"]["sha"]
    commits = [
        {
            "sha": one["sha"],
            "author": {"login": one["author"]},
            "committer": {"login": one["committer"]},
            "commit": {"verification": {"verified": one["verified"]}},
        }
        for one in update["commits"]
    ]
    checks = [
        {
            "name": one["name"],
            "app": {"slug": one["app"]},
            "head_sha": one["sha"],
            "status": one["status"],
            "conclusion": one["conclusion"],
        }
        for one in update["checks"]
    ]
    return {
        "commits/main": {"sha": MAIN},
        **runs(MAIN, run("ci.yml"), run("security.yml")),
        OPEN: [pull(update)],
        CLOSED: [],
        f"pulls/{number}": pull(update),
        f"pulls/{number}/commits": commits,
        f"pulls/{number} as application/vnd.github.diff": update["diff"],
        f"commits/{sha}/check-runs": {"check_runs": checks},
        f"commits/{sha}/status": {"statuses": [{"context": "app", "state": "success"}]},
        f"compare/{sha}...main": {"files": [{"filename": "README.md"}]},
        take_backs(update): [],
    }


def served(answers):
    """
    Args:
        answers: by path.

    Returns:
        The answers as the stand-in for gh takes them, a list as its first page.
    """
    found = {}
    for path, answer in answers.items():
        counted = [key for key in ("workflow_runs", "check_runs", "statuses") if key in answer]
        page = f"{'&' if '?' in path else '?'}per_page=100&page=1" if counted or isinstance(answer, list) else ""
        total = {"total_count": len(answer[counted[0]])} if counted else {}
        found[f"GET repos/someone/base-images/{path}{page}"] = {**answer, **total} if counted else answer
    return found
