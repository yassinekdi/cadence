"""uv run python -m unittest cad.test_docs"""
import re, unittest
from .cli import app
from .store import REPO


class Docs(unittest.TestCase):
    def test_every_command_is_documented(self):
        exist = {c.name or c.callback.__name__ for c in app.registered_commands}
        page = (REPO / "docs/design/cad.md").read_text()
        self.assertEqual(set(re.findall(r"^### `cad (\w+)", page, re.M)), exist)


if __name__ == "__main__":
    unittest.main()
