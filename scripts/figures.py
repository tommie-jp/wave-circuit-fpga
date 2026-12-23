"""Draw the figures of the fences in docs/ and point to them so GitHub can show them.

GitHub does not draw ```circuit, ```graph, ```scope or ```plantuml fences. This script
renders every such fence in docs/*.md to an SVG under docs/out/<kind>/ and writes one image
line right after the fence (the first three with tommie-fence, the last with the plantuml
command). It also writes a label comment as the first line inside the fence
(``# 回路図 (tommie-fence の circuit フェンス)``), because GitHub does not show the language
of a fence either. Files named ``*.en.md`` get English labels. The image lines and the
labels are written here; do not edit them by hand.

Run from the project root (after ``npm install``):

    .venv/bin/python -m scripts.figures           draw the figures, rewrite the image lines
    .venv/bin/python -m scripts.figures --check   exit 1 if an image line is out of date
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
OUT_DIR_NAME = "out"
# What the figure is: the alt text of the image line and the first word of the label line.
FIGURE_NAMES = {
    "ja": {
        "circuit": "回路図",
        "graph": "グラフ",
        "scope": "オシロスコープの画面",
        "plantuml": "図",
    },
    "en": {
        "circuit": "Schematic",
        "graph": "Graph",
        "scope": "Oscilloscope screen",
        "plantuml": "Diagram",
    },
}
KINDS = tuple(FIGURE_NAMES["ja"])
ENGLISH_SUFFIX = ".en"
# The circuit SVG needs its TeX fonts embedded, or GitHub shows broken glyphs for ohm and micro.
RENDER_OPTIONS = {"circuit": ("--embed-fonts",), "graph": (), "scope": ()}
GENERATED_SUFFIXES = (".svg", ".tex")

# CommonMark: up to 3 spaces, then 3 or more backticks or tildes. The first word is the kind.
_OPEN = re.compile(r"^( {0,3})(`{3,}|~{3,})\s*([^\s`]*)")
_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*$")
_FIGURE_LINE = re.compile(rf"^ *!\[[^\]]*\]\({OUT_DIR_NAME}/(?:{'|'.join(KINDS)})/[^)\s]+\.svg\)$")
# The label line in either language, so a label in the wrong language is replaced too.
_TOOL = r"(?:tommie-fence|PlantUML)"
_LABEL_LINE = re.compile(rf"^ *[#'] .+ \((?:{_TOOL} の \S+ フェンス|{_TOOL} \S+ fence)\)$")


@dataclass(frozen=True)
class Fence:
    """A fence that becomes a figure. ``open`` and ``close`` are 0-based line indexes."""

    kind: str
    open: int
    close: int
    indent: str = ""


@dataclass(frozen=True)
class _Opened:
    kind: str
    line: int
    indent: str
    marker: str


def _closes(line: str, opened: _Opened) -> bool:
    """A closing fence uses the same character, at least as many times, and no info string."""
    match = _CLOSE.match(line)
    if match is None:
        return False
    marker = match.group(1)
    return marker[0] == opened.marker[0] and len(marker) >= len(opened.marker)


def find_fences(lines: list[str]) -> list[Fence]:
    """Closed figure fences (```circuit, ```graph, ```scope, ```plantuml), in order.

    Other fences are skipped over whole, so a figure fence shown inside one is not taken.
    """
    fences: list[Fence] = []
    opened: _Opened | None = None
    for index, line in enumerate(lines):
        if opened is None:
            match = _OPEN.match(line)
            if match:
                indent, marker, kind = match.groups()
                opened = _Opened(kind, index, indent, marker)
            continue
        if _closes(line, opened):
            if opened.kind in KINDS:
                fences.append(Fence(opened.kind, opened.line, index, opened.indent))
            opened = None
    return fences


def figure_paths(base: str, fences: list[Fence]) -> list[str]:
    """Where the CLI writes each figure, relative to docs/.

    The name follows the CLI: the file name alone when the file has one fence of that
    kind, otherwise ``-1``, ``-2`` ... in order.
    """
    totals = {kind: sum(fence.kind == kind for fence in fences) for kind in KINDS}
    seen = dict.fromkeys(KINDS, 0)
    paths = []
    for fence in fences:
        seen[fence.kind] += 1
        name = base if totals[fence.kind] == 1 else f"{base}-{seen[fence.kind]}"
        paths.append(f"{OUT_DIR_NAME}/{fence.kind}/{name}.svg")
    return paths


def _without_figure_lines(lines: list[str]) -> list[str]:
    """Drop the image lines written earlier.

    The blank line before one goes too, but only in the shape this script writes
    (closing fence, blank line, image line); a blank line the writer put there stays.
    """
    drop = set()
    for index, line in enumerate(lines):
        if not _FIGURE_LINE.match(line):
            continue
        drop.add(index)
        written_here = index >= 2 and lines[index - 1] == "" and _CLOSE.match(lines[index - 2])
        if written_here:
            drop.add(index - 1)
    return [line for index, line in enumerate(lines) if index not in drop]


def _without_label_lines(lines: list[str]) -> list[str]:
    """Drop the label lines written earlier: only the first line inside a figure fence."""
    drop = {
        fence.open + 1
        for fence in find_fences(lines)
        if fence.open + 1 < fence.close and _LABEL_LINE.match(lines[fence.open + 1])
    }
    return [line for index, line in enumerate(lines) if index not in drop]


def _language(base: str) -> str:
    return "en" if base.endswith(ENGLISH_SUFFIX) else "ja"


def label_line(fence: Fence, language: str) -> str:
    name = FIGURE_NAMES[language][fence.kind]
    # a comment of the fence's own language
    mark, tool = ("'", "PlantUML") if fence.kind == "plantuml" else ("#", "tommie-fence")
    if language == "en":
        return f"{fence.indent}{mark} {name} ({tool} {fence.kind} fence)"
    return f"{fence.indent}{mark} {name} ({tool} の {fence.kind} フェンス)"


def with_figures(text: str, base: str) -> str:
    """The text with a label line inside and one image line right after every figure fence."""
    lines = _without_label_lines(_without_figure_lines(text.split("\n")))
    fences = find_fences(lines)
    language = _language(base)
    names = FIGURE_NAMES[language]
    label_after = {fence.open: label_line(fence, language) for fence in fences}
    image_after = {
        fence.close: f"{fence.indent}![{names[fence.kind]}]({path})"
        for fence, path in zip(fences, figure_paths(base, fences), strict=True)
    }
    result: list[str] = []
    for index, line in enumerate(lines):
        result.append(line)
        if index in label_after:
            result.append(label_after[index])
        if index in image_after:
            result.extend(["", image_after[index]])
    return "\n".join(result)


def _cli(kind: str) -> Path:
    path = ROOT / "node_modules" / f"{kind}-fence" / "dist" / "cli.cjs"
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing: run `npm install` in {ROOT} first")
    return path


def _render_plantuml(sources: list[Path], out_dir: Path) -> None:
    """One SVG a plantuml fence, named as figure_paths names them."""
    command = shutil.which("plantuml")
    if command is None:
        raise FileNotFoundError("plantuml is missing: it draws the ```plantuml fences")
    for path in sources:
        lines = path.read_text(encoding="utf-8").split("\n")
        fences = find_fences(lines)
        for fence, relative in zip(fences, figure_paths(path.stem, fences), strict=True):
            if fence.kind != "plantuml":
                continue
            run = subprocess.run(
                [command, "-tsvg", "-nometadata", "-charset", "UTF-8", "-pipe"],
                input="\n".join(lines[fence.open + 1 : fence.close]),
                capture_output=True,
                encoding="utf-8",
                timeout=120,
                check=False,
            )
            if run.returncode != 0:
                reason = run.stderr.strip()
                raise RuntimeError(f"plantuml could not draw {path.stem}:\n{reason}")
            (out_dir / Path(relative).name).write_text(run.stdout, encoding="utf-8")


def _render(kind: str, sources: list[Path]) -> None:
    """Draw into a scratch directory first, so a failed run leaves the old figures in place."""
    out_dir = DOCS_DIR / OUT_DIR_NAME / kind
    with tempfile.TemporaryDirectory() as scratch:
        if sources and kind == "plantuml":
            _render_plantuml(sources, Path(scratch))
        elif sources:
            command = ["node", str(_cli(kind)), "render", *map(str, sources), "--out", scratch]
            run = subprocess.run(
                [*command, *RENDER_OPTIONS[kind]],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if run.returncode != 0:
                reason = run.stderr.strip()
                raise RuntimeError(f"{kind}-fence could not draw the figures:\n{reason}")
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.iterdir():
            if old.suffix in GENERATED_SUFFIXES:
                old.unlink()
        for drawn in Path(scratch).glob("*.svg"):  # the circuit CLI also writes .tex; leave it
            shutil.move(drawn, out_dir / drawn.name)


def _missing_figures(documents: dict[Path, str]) -> list[str]:
    missing = []
    for path, text in documents.items():
        for relative in figure_paths(path.stem, find_fences(text.split("\n"))):
            if not (DOCS_DIR / relative).is_file():
                missing.append(f"{path.name}: {relative}")
    return missing


def main(arguments: list[str]) -> int:
    unknown = [argument for argument in arguments if argument != "--check"]
    if unknown:
        print(f"unknown argument: {' '.join(unknown)} (only --check is accepted)", file=sys.stderr)
        return 2
    documents = {path: path.read_text(encoding="utf-8") for path in sorted(DOCS_DIR.glob("*.md"))}
    updated = {path: with_figures(text, path.stem) for path, text in documents.items()}
    stale = [path for path in documents if documents[path] != updated[path]]

    if "--check" in arguments:
        problems = [f"{path.name}: image or label lines are out of date" for path in stale]
        problems += _missing_figures(updated)
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            print("run: .venv/bin/python -m scripts.figures", file=sys.stderr)
        return 1 if problems else 0

    try:
        for kind in KINDS:
            sources = [
                path
                for path, text in updated.items()
                if any(fence.kind == kind for fence in find_fences(text.split("\n")))
            ]
            _render(kind, sources)
    # node or a CLI is missing, a fence is broken, or plantuml does not come back
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(error, file=sys.stderr)
        return 1
    for path in stale:
        path.write_text(updated[path], encoding="utf-8")
    missing = _missing_figures(updated)
    for problem in missing:
        print(f"not drawn: {problem}", file=sys.stderr)
    print(f"image lines rewritten in {len(stale)} file(s)")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
