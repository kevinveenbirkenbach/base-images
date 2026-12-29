"""Put stand-ins for programs in front of the PATH."""

import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest import mock

FOLDER = Path(__file__).resolve().parents[1] / "stubs"


class Stubs:
    """
    Args:
        answers: of GitHub by METHOD and path.
        programs: names of further stand-ins.
        env: further environment.
    """

    def __init__(self, answers, *programs, **env):
        self.answers = answers
        self.programs = ("gh", *programs)
        self.env = env

    def __enter__(self):
        self.folder = Path(tempfile.mkdtemp())
        (self.folder / "bin").mkdir()
        for program in self.programs:
            shutil.copy(FOLDER / f"{program}.sh", self.folder / "bin" / program)
        (self.folder / "calls").touch()
        (self.folder / "answers").write_text(json.dumps(self.answers), encoding="utf-8")
        self.patch = mock.patch.dict(
            os.environ,
            {
                "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}",
                "CALLS": str(self.folder / "calls"),
                "ANSWERS": str(self.folder / "answers"),
                "GITHUB_REPOSITORY": "someone/base-images",
                **self.env,
            },
        )
        self.patch.start()
        return self

    def __exit__(self, *_):
        self.patch.stop()
        self.lines = (self.folder / "calls").read_text(encoding="utf-8").splitlines()
        shutil.rmtree(self.folder)

    def calls(self):
        """
        Returns:
            Method, path below the repository and body of every call, once the
            stand-ins are gone.
        """
        found = [json.loads(line) for line in self.lines]
        return [(one["method"], one["path"].removeprefix("repos/someone/base-images/"), one["body"]) for one in found]

    def sent(self):
        return [call for call in self.calls() if call[0] != "GET"]
