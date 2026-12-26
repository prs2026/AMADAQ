import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from tools import build_wiki


class Wiki(unittest.TestCase):
    def test_pages_and_links(self):
        pages = build_wiki.build()  # also checks every local link
        self.assertIn("[Before you wire](Before-you-wire)", pages["Home.md"])
        self.assertIn("blob/main/README.md#set-up-on-a-new-computer", pages["cDAQ-9189.md"])
        self.assertFalse([n for n, t in pages.items() if ".md)" in t.replace("README.md)", "").replace("docs/daqpad6016.md)", "")])


if __name__ == "__main__":
    unittest.main()
