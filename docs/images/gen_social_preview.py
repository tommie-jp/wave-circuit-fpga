#!/usr/bin/env python3
"""Generate the repository image (GitHub social preview) in English and Japanese.

Writes four files next to this script:
    social-preview.svg / .png      English (README.md, GitHub social preview)
    social-preview.ja.svg / .png   Japanese (README.ja.md)

    python3 docs/images/gen_social_preview.py
    python3 docs/images/gen_social_preview.py --svg-only

The convergence curves are the node voltages of the two-resistor divider in
README Fig. 2 (docs/00-readme-figures.en.md). Change both together.

The PNG is rendered by headless Chrome (google-chrome or chromium on PATH,
or the CHROME environment variable). Fonts: Noto Sans CJK JP, DejaVu Sans Mono.
"""

# The SVG markup lines are long by nature; splitting them makes the figure harder to read.
# ruff: noqa: E501

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1280, 640
SHIFT_Y = 40

AMBER = "#f2b134"  # wave a: net -> part
CYAN = "#4cc9f0"  # wave b: part -> net
WHITE = "#f2f5f8"
MUTED = "#a9bcd0"
FAINT = "#5f7891"
GRID = "#16283b"
CHIP = "#0b1622"
EDGE = "#3a5670"
JP = "'Noto Sans CJK JP', sans-serif"
MONO = "'DejaVu Sans Mono', monospace"

# Node voltages per tick, README Fig. 2 (ticks 0..10).
N1 = [
    0.0,
    0.476190,
    0.952381,
    0.963719,
    0.975057,
    0.975327,
    0.975597,
    0.975603,
    0.975609,
    0.975610,
    0.975610,
]
N2 = [
    0.0,
    0.0,
    0.238095,
    0.476190,
    0.481859,
    0.487528,
    0.487663,
    0.487798,
    0.487802,
    0.487805,
    0.487805,
]

TEXT = {
    "en": {
        "sub": [
            "A real-time circuit emulator for FPGA.",
            "Every part is a small simulator;",
            "parts and nets only exchange waves.",
        ],
        "pills": ["Python model", "LTspice-checked", "PoC"],
        "plot": "node voltage per tick",
        "settled": "settled",
        "parallel": "every part and every net computes once per tick, in parallel",
    },
    "ja": {
        "sub": [
            "部品ごとの小さなシミュレータを波でつなぎ、",
            "FPGA の上で電子回路を実時間に動かす。",
            "回路全体の行列はどこにも持たない。",
        ],
        "pills": ["Python の参照モデル", "LTspice と照合", "PoC"],
        "plot": "tick ごとの節点電圧",
        "settled": "落ち着いた",
        "parallel": "1 tick で全部の部品と全部のネットが同時に 1 回ずつ計算する",
    },
}
OUTPUT_STEM = {"en": "social-preview", "ja": "social-preview.ja"}

# The FPGA chip on the left and what is drawn inside it.
CX, CY, CW, CH = 50, 70, 540, 360
NET_Y = 165
BOX_W, BOX_H, NET_R = 78, 54, 25
CHAIN = [
    ("part", "Vs+Rs", 118),
    ("net", "n1", 218),
    ("part", "R0", 318),
    ("net", "n2", 418),
    ("part", "RL", 518),
]
PX0, PX1, PY0, PY1 = 105, 505, 262, 392  # plot area: tick 0..10, 0..1 V


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text_width(text: str, size: float) -> float:
    """Rough width of a line: full width for CJK, about 0.6 em otherwise."""
    return sum(size if ord(ch) > 0x2E7F else size * 0.6 for ch in text)


def background() -> list[str]:
    grid = (
        '<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">'
        f'<path d="M32 0H0V32" fill="none" stroke="{GRID}" stroke-width="1"/></pattern>'
    )
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
        "<defs>",
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#0f2033"/><stop offset="1" stop-color="#050b13"/></linearGradient>',
        grid,
        f'<marker id="ta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M0 0L10 5L0 10z" fill="{AMBER}"/></marker>',
        f'<marker id="tb" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M0 0L10 5L0 10z" fill="{CYAN}"/></marker>',
        "</defs>",
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="url(#bg)"/>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="url(#grid)" opacity="0.7"/>',
    ]


def chip() -> list[str]:
    out = []
    for i in range(12):  # pins on the top and bottom edges
        x = CX + 30 + i * (CW - 60) / 11 - 5
        out.append(f'<rect x="{x:.1f}" y="{CY - 16}" width="10" height="16" rx="2" fill="{EDGE}"/>')
        out.append(f'<rect x="{x:.1f}" y="{CY + CH}" width="10" height="16" rx="2" fill="{EDGE}"/>')
    out.append(
        f'<rect x="{CX}" y="{CY}" width="{CW}" height="{CH}" rx="14" fill="{CHIP}" stroke="{EDGE}" stroke-width="2"/>'
    )
    out.append(
        f'<text x="{CX + 18}" y="{CY + 30}" font-family="{MONO}" font-size="16" fill="{FAINT}">FPGA</text>'
    )
    return out


def edge_of(kind: str, x: float, toward_right: bool) -> float:
    half = BOX_W / 2 if kind == "part" else NET_R
    return x + half if toward_right else x - half


def network() -> list[str]:
    out = []
    for (k0, _, x0), (k1, _, x1) in pairwise(CHAIN):
        left, right = edge_of(k0, x0, True) + 3, edge_of(k1, x1, False) - 3
        # a: net -> part (amber), b: part -> net (cyan). The arrow colour follows the direction.
        a_to_right = k1 == "part"
        for dy, colour, marker, to_right in (
            (-8, AMBER, "ta", a_to_right),
            (8, CYAN, "tb", not a_to_right),
        ):
            x_from, x_to = (left, right) if to_right else (right, left)
            out.append(
                f'<line x1="{x_from}" y1="{NET_Y + dy}" x2="{x_to}" y2="{NET_Y + dy}" '
                f'stroke="{colour}" stroke-width="3" marker-end="url(#{marker})"/>'
            )
    for kind, label, x in CHAIN:
        if kind == "part":
            out.append(
                f'<rect x="{x - BOX_W / 2}" y="{NET_Y - BOX_H / 2}" width="{BOX_W}" height="{BOX_H}" rx="6" '
                f'fill="#13283d" stroke="{WHITE}" stroke-width="2"/>'
            )
        else:
            out.append(
                f'<circle cx="{x}" cy="{NET_Y}" r="{NET_R}" fill="#13283d" stroke="{WHITE}" stroke-width="2"/>'
            )
        out.append(
            f'<text x="{x}" y="{NET_Y + 6}" text-anchor="middle" font-family="{MONO}" font-size="17" '
            f'fill="{WHITE}">{esc(label)}</text>'
        )
    return out


def plot(caption: str, settled: str) -> list[str]:
    def at(tick: int, volt: float) -> tuple[float, float]:
        return PX0 + (PX1 - PX0) * tick / 10, PY1 - (PY1 - PY0) * volt

    out = [
        f'<line x1="{PX0}" y1="{PY1}" x2="{PX1}" y2="{PY1}" stroke="{EDGE}" stroke-width="1.5"/>',
        f'<text x="{PX0}" y="{PY0 - 14}" font-family="{JP}" font-size="16" fill="{MUTED}">{esc(caption)}</text>',
        f'<text x="{PX0}" y="{PY1 + 20}" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{FAINT}">0</text>',
        f'<text x="{PX1}" y="{PY1 + 20}" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{FAINT}">10 ticks</text>',
    ]
    for values, label in ((N1, "n1"), (N2, "n2")):
        target = values[-1]
        _, ty = at(10, target)
        out.append(
            f'<line x1="{PX0}" y1="{ty:.1f}" x2="{PX1}" y2="{ty:.1f}" stroke="{FAINT}" stroke-width="1" stroke-dasharray="4 4"/>'
        )
        points = " ".join(f"{x:.1f},{y:.1f}" for x, y in (at(t, v) for t, v in enumerate(values)))
        out.append(f'<polyline points="{points}" fill="none" stroke="{WHITE}" stroke-width="2.5"/>')
        for t, v in enumerate(values):
            x, y = at(t, v)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{WHITE}"/>')
        out.append(
            f'<text x="{PX1 + 12}" y="{ty + 5:.1f}" font-family="{MONO}" font-size="16" fill="{WHITE}">{label}</text>'
        )
    x, y = at(7, N1[7])
    out.append(
        f'<text x="{x}" y="{y - 12:.1f}" text-anchor="middle" font-family="{JP}" font-size="14" fill="{MUTED}">{esc(settled)}</text>'
    )
    return out


def bottom(parallel: str) -> list[str]:
    return [
        f'<text x="{CX + CW / 2}" y="{CY + CH + 52}" text-anchor="middle" font-family="{JP}" font-size="17" '
        f'fill="{MUTED}">{esc(parallel)}</text>',
        f'<text x="{CX + CW / 2}" y="{CY + CH + 84}" text-anchor="middle" font-family="{MONO}" font-size="16" '
        f'fill="{FAINT}">audio: 48 kHz × 32 ticks = 1.54 M ticks/s</text>',
    ]


def title(sub: list[str], pills: list[str]) -> list[str]:
    left = 650
    out = [
        f'<text x="{left}" y="150" font-family="{MONO}" font-size="22">'
        f'<tspan fill="{AMBER}">a = (v + z·i) / 2</tspan>'
        f'<tspan x="{left + 290}" fill="{CYAN}">b = (v − z·i) / 2</tspan></text>',
        f'<text x="{left}" y="236" font-family="{JP}" font-weight="900" font-size="60" fill="{WHITE}">wave-circuit-fpga</text>',
    ]
    for i, line in enumerate(sub):
        out.append(
            f'<text x="{left}" y="{300 + i * 38}" font-family="{JP}" font-size="25" fill="{MUTED}">{esc(line)}</text>'
        )
    x = left
    for pill in pills:
        width = text_width(pill, 20) + 36
        out.append(
            f'<rect x="{x}" y="440" width="{width:.0f}" height="40" rx="20" fill="none" stroke="{EDGE}" stroke-width="2"/>'
        )
        out.append(
            f'<text x="{x + width / 2:.0f}" y="467" text-anchor="middle" font-family="{JP}" font-weight="500" '
            f'font-size="20" fill="#d6e2ee">{esc(pill)}</text>'
        )
        x += width + 12
    return out


def build_svg(lang: str) -> str:
    text = TEXT[lang]
    # Everything but the background moves down a little, so the empty band is not all at the bottom.
    body = (
        chip()
        + network()
        + plot(text["plot"], text["settled"])
        + bottom(text["parallel"])
        + title(text["sub"], text["pills"])
    )
    parts = [*background(), f'<g transform="translate(0 {SHIFT_Y})">', *body, "</g>", "</svg>"]
    return "\n".join(parts) + "\n"


def find_chrome() -> str:
    for name in [os.environ.get("CHROME", ""), "google-chrome", "chromium", "chromium-browser"]:
        found = shutil.which(name) if name else None
        if found:
            return found
    raise SystemExit("Chrome not found: install google-chrome or chromium, or set CHROME")


def render_png(chrome: str, svg: Path, png: Path) -> None:
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--user-data-dir={profile}",
                f"--window-size={WIDTH},{HEIGHT}",
                f"--screenshot={png}",
                svg.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    if not png.exists():
        raise SystemExit(f"Chrome did not write {png}")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--svg-only", action="store_true", help="write the SVG files only")
    args = parser.parse_args()
    chrome = None if args.svg_only else find_chrome()
    for lang, stem in OUTPUT_STEM.items():
        svg = HERE / f"{stem}.svg"
        svg.write_text(build_svg(lang), encoding="utf-8")
        print(f"wrote {svg.name}")
        if chrome:
            render_png(chrome, svg, HERE / f"{stem}.png")
            print(f"wrote {stem}.png")


if __name__ == "__main__":
    main()
