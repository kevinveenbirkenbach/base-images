"""Judge whether main works at one commit."""

WORKFLOWS = ("ci.yml", "security.yml")
EVENTS = ("push", "schedule", "workflow_dispatch")
RED = ("failure", "timed_out", "startup_failure")
ORDER = ("red", "missing", "running", "unproven", "green")


def on_main(runs, workflow):
    """
    Args:
        runs: at one commit, as GitHub lists them.
        workflow: file name of one workflow.

    Returns:
        Those of the workflow that an event of main started.
    """
    return [
        run
        for run in runs
        if run["path"] == f".github/workflows/{workflow}" and run["head_branch"] == "main" and run["event"] in EVENTS
    ]


def state(runs, workflow):
    """
    Args:
        runs: at one commit, as GitHub lists them.
        workflow: file name of one workflow.

    Returns:
        The word of ORDER for its newest run.
    """
    mine = on_main(runs, workflow)
    if not mine:
        return "missing"
    newest = max(mine, key=lambda run: run["id"])
    if newest["status"] != "completed":
        return "running"
    if newest["conclusion"] in RED:
        return "red"
    return "green" if newest["conclusion"] == "success" else "unproven"


def health(runs):
    """
    Args:
        runs: every run at one commit of main.

    Returns:
        The worst word of ORDER over all workflows.
    """
    return min((state(runs, workflow) for workflow in WORKFLOWS), key=ORDER.index)


def broken(runs):
    """
    Args:
        runs: every run at one commit of main.

    Returns:
        Whether a workflow is red there and never was green.
    """
    return any(
        state(runs, workflow) == "red" and all(run["conclusion"] != "success" for run in on_main(runs, workflow))
        for workflow in WORKFLOWS
    )


def missing(runs):
    """
    Args:
        runs: every run at one commit of main.

    Returns:
        The workflows without a run there.
    """
    return [workflow for workflow in WORKFLOWS if state(runs, workflow) == "missing"]
