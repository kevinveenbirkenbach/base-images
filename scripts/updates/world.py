"""Ask GitHub, git and the OSV database, and send GitHub what was decided."""

import json
import os
import subprocess
import urllib.error
import urllib.request

SECONDS = 60
ROWS = 100
JSON = "application/vnd.github+json"


class Unanswered(Exception):
    """A question that got no answer, or none that can be read."""


class World:
    """
    Args:
        repository: OWNER/NAME.
        server: where git finds repositories.
        osv: the address of the database.
    """

    def __init__(self, repository, server, osv):
        self.repository = repository
        self.server = server
        self.osv = osv

    def run(self, command, body=None):
        """
        Args:
            command: as a list.
            body: sent as JSON to its input, None for no input.

        Returns:
            What it prints.

        Raises:
            Unanswered: it fails, takes too long or prints no text.
        """
        try:
            done = subprocess.run(
                command,
                input=None if body is None else json.dumps(body),
                stdin=subprocess.DEVNULL if body is None else None,
                capture_output=True,
                text=True,
                timeout=SECONDS,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                check=True,
            )
        except subprocess.CalledProcessError as error:
            raise Unanswered(f"{command[0]}: {error.stderr.strip() or error.stdout.strip()}") from error
        except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError) as error:
            raise Unanswered(str(error)) from error
        return done.stdout

    def text(self, path, accept):
        """
        Args:
            path: below the repository.
            accept: the wanted media type.

        Returns:
            The answer of GitHub as text.
        """
        return self.run(["gh", "api", "-H", f"Accept: {accept}", f"repos/{self.repository}/{path}"])

    def get(self, path):
        """
        Args:
            path: below the repository.

        Returns:
            The answer of GitHub, read as JSON.
        """
        return readable(self.text(path, JSON))

    def rows(self, path):
        """
        Args:
            path: below the repository, of a plain list.

        Returns:
            The list with all its pages.

        Raises:
            Unanswered: the answer is no list.
        """
        found, page = [], 1
        while True:
            rows = self.get(numbered(path, page))
            if not isinstance(rows, list):
                raise Unanswered(f"{path}: no list")
            found += rows
            if len(rows) < ROWS:
                return found
            page += 1

    def pages(self, path, key):
        """
        Args:
            path: below the repository.
            key: of the list in an answer that also counts it.

        Returns:
            The list with all its pages.

        Raises:
            Unanswered: the list ends before its count.
        """
        found, page = [], 1
        while True:
            answer = self.get(numbered(path, page))
            found.extend(answer[key])
            if len(found) >= answer["total_count"]:
                return found
            if not answer[key]:
                raise Unanswered(f"{path}: {len(found)} of {answer['total_count']} answers")
            page += 1

    def send(self, method, path, body):
        """
        Args:
            method: of HTTP.
            path: below the repository.
            body: a dict.

        Returns:
            The answer of GitHub, an empty dict when it says nothing.
        """
        answer = self.run(
            ["gh", "api", "--method", method, f"repos/{self.repository}/{path}", "--input", "-"],
            body,
        )
        return readable(answer) if answer.strip() else {}

    def tag(self, repository, tag):
        """
        Args:
            repository: OWNER/NAME of another repository.
            tag: the name of a tag there.

        Returns:
            The commit it names, empty when there is no such tag.
        """
        names = (f"refs/tags/{tag}^{{}}", f"refs/tags/{tag}")
        answer = self.run(["git", "ls-remote", f"{self.server}/{repository}", *names])
        found = dict(reversed(line.split("\t")) for line in answer.splitlines())
        return next((found[name] for name in names if name in found), "")

    def reports(self, query):
        """
        Args:
            query: a package or a commit, as the OSV database takes it.

        Returns:
            Every report about it.

        Raises:
            Unanswered: the database does not answer, or with something else.
        """
        found, token = [], None
        while True:
            body = {**query, **({"page_token": token} if token else {})}
            request = urllib.request.Request(
                self.osv, json.dumps(body).encode(), {"Content-Type": "application/json"}, method="POST"
            )
            try:
                with urllib.request.urlopen(request, timeout=SECONDS) as reply:
                    answer = readable(reply.read().decode())
            except (OSError, UnicodeDecodeError, urllib.error.URLError) as error:
                raise Unanswered(f"{self.osv}: {error}") from error
            if not isinstance(answer, dict):
                raise Unanswered(f"{self.osv}: {answer!r}")
            found += answer.get("vulns", [])
            token = answer.get("next_page_token")
            if not token:
                return found


def numbered(path, page):
    """
    Args:
        path: below the repository.
        page: the number of the wanted page.

    Returns:
        The path of that page.
    """
    return f"{path}{'&' if '?' in path else '?'}per_page={ROWS}&page={page}"


def readable(text):
    """
    Args:
        text: what should be JSON.

    Returns:
        What it says.

    Raises:
        Unanswered: it is no JSON.
    """
    try:
        return json.loads(text)
    except ValueError as error:
        raise Unanswered(f"no JSON: {text[:80]!r}") from error


def outside():
    """
    Returns:
        The World behind the environment, where GITHUB_REPOSITORY is OWNER/NAME.
    """
    return World(os.environ["GITHUB_REPOSITORY"], "https://github.com", "https://api.osv.dev/v1/query")
