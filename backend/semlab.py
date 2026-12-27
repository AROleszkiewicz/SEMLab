"""Use SEMLab from Python with backend/ on the module path."""

from pathlib import Path
import cli
import server


class Image:
    def __init__(self, path):
        self.path = Path(path).resolve(strict=True)
        self.request = cli.Local({p.name: p for p in self.path.parent.iterdir() if p.is_file()})
        self.metadata = server.load(self.request, self.path.name)[2]

    def run(self, tool, **params):
        """References are sibling filenames, exactly as in a saved recipe."""
        return server.run_tool(tool, dict(params, image=self.path.name), self.request)


def open(path):
    return Image(path)
