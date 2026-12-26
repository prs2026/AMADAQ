"""Turn the wiki/ folder into pages for GitHub's Wiki tab: python tools/build_wiki.py OUTPUT_FOLDER

The folder is the master copy. .github/workflows/wiki.yml runs this after every push to main.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "https://github.com/prs2026/AMADAQ/blob/main/"
SIDEBAR = (
    (None, ("README", "before-you-wire", "channel-map")),
    ("Sensors", ("thermocouples", "thermistors", "pressure-transducers", "load-cells")),
    ("DAQ hardware", ("daqpad-6016", "cdaq", "scxi")),
    ("Help", ("calibration", "troubleshooting")),
)


def anchors(text):
    text = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.*)", text, re.M)}


def build(source=ROOT / "wiki"):
    """Return {file name: text}. Raises ValueError for a broken link or a page missing from the sidebar."""
    pages = {p.stem: p.read_text(encoding="utf-8") for p in source.glob("*.md")}
    listed = [stem for _, stems in SIDEBAR for stem in stems]
    if sorted(listed) != sorted(pages):
        raise ValueError(f"SIDEBAR and wiki/ differ: {sorted(set(listed) ^ set(pages))}")
    titles = {stem: re.match(r"# (.+)", text)[1].strip() for stem, text in pages.items()}
    names = {stem: "Home" if stem == "README" else title.replace(" ", "-") for stem, title in titles.items()}

    def convert(stem):
        def link(match):
            target, _, anchor = match[1].partition("#")
            if match[1].startswith(("http://", "https://")):
                return match[0]
            path = (source / target).resolve() if target else source / f"{stem}.md"
            if not path.exists() or (anchor and anchor not in anchors(path.read_text(encoding="utf-8"))):
                raise ValueError(f"wiki/{stem}.md: broken link {match[1]}")
            anchor = anchor and "#" + anchor
            if not target:
                return f"]({anchor})"
            if path.parent == source.resolve():
                return f"]({names[path.stem]}{anchor})"
            return f"]({REPO}{path.relative_to(source.resolve().parent).as_posix()}{anchor})"
        body = pages[stem].split("\n", 1)[1].lstrip("\n")  # the Wiki tab shows the title itself
        return re.sub(r"\]\(([^)\s]+)\)", link, body)

    out = {f"{names[stem]}.md": convert(stem) for stem in pages}
    lines = []
    for heading, stems in SIDEBAR:
        lines += [f"\n**{heading}**\n"] if heading else []
        lines += [f"- [{'Home' if stem == 'README' else titles[stem]}]({names[stem]})" for stem in stems]
    out["_Sidebar.md"] = "\n".join(lines).strip() + "\n"
    out["_Footer.md"] = ("Copied automatically from the [wiki folder](https://github.com/prs2026/AMADAQ/tree/main/wiki). "
                         "**Edit the pages there:** changes made here are overwritten.\n")
    return out


if __name__ == "__main__":
    folder = pathlib.Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.md"):
        old.unlink()
    for name, text in build().items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
