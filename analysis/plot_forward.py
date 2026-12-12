#!/usr/bin/env python3
"""
Draw the forward-test error-by-horizon chart as a standalone SVG (no plotting library needed).

Run:  python3 analysis/plot_forward.py results/forward/forward_departure_by_horizon.csv \
          --title "Departure forecast error" \
          --subtitle "Dec 4-10, 2026 forward test" \
          --out results/forward/departure_by_horizon.svg
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

SERIES = [  # (CSV column, legend label, colour)
    ("MTA", "MTA forecast", "#257de0"),
    ("MTA+station offset", "MTA + per-station offset", "#f47230"),
    ("model", "LightGBM correction", "#00b894"),
]
INK, INK2, GRID = "#191919", "#666666", "#e3e3e3"


def bar(x: float, y: float, w: float, h: float, r: float = 4) -> str:
    """Bar anchored to the baseline with rounded top corners only."""
    r = min(r, w / 2, h)
    return (f'<path d="M{x:.1f},{y + h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} '
            f'H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + h:.1f} Z"')


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("csv", type=Path)
    p.add_argument("--title", default="Forecast error by horizon")
    p.add_argument("--subtitle", default="")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()

    rows = [r for r in csv.DictReader(a.csv.open()) if r["horizon"] != "all"]
    W, H = 720, 380
    left, right, top, base = 70, 690, 118, 318
    ymax = 30 * (int(max(float(r[c]) for r in rows for c, _, _ in SERIES) // 30) + 1)
    sy = (base - top) / ymax
    group = (right - left) / len(rows)
    bw, gap = 30, 2

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" '
           f'aria-labelledby="title desc">',
           f'<title id="title">{a.title}</title>',
           '<desc id="desc">Mean absolute error in seconds for the raw MTA forecast, the MTA forecast '
           'plus a per-station offset learned on training days, and the LightGBM correction, by how '
           'many minutes ahead the forecast was made. The model is lowest in every bucket.</desc>',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           '<g font-family="Helvetica,Arial,sans-serif">',
           f'<text x="24" y="34" font-size="20" font-weight="bold" fill="{INK}">{a.title}</text>',
           f'<text x="24" y="56" font-size="13" fill="{INK2}">{a.subtitle} · mean absolute error, '
           'seconds (lower is better)</text>']
    lx = 24
    for _, label, color in SERIES:
        out.append(f'<rect x="{lx}" y="74" width="12" height="12" rx="2" fill="{color}"/>')
        out.append(f'<text x="{lx + 18}" y="85" font-size="13" fill="{INK}">{label}</text>')
        lx += 18 + 6.9 * len(label) + 28
    for v in range(0, ymax + 1, 30):
        y = base - v * sy
        out.append(f'<line x1="{left}" x2="{right}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}"/>')
        out.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="12" '
                   f'fill="{INK2}">{v}</text>')
    for i, r in enumerate(rows):
        cx = left + group * (i + 0.5)
        x0 = cx - (len(SERIES) * bw + (len(SERIES) - 1) * gap) / 2
        for j, (col, label, color) in enumerate(SERIES):
            v = float(r[col])
            x, h = x0 + j * (bw + gap), v * sy
            out.append(f'{bar(x, base - h, bw, h)} fill="{color}">'
                       f'<title>{r["horizon"]} min · {label}: {v:.1f} s</title></path>')
            if col == "model":
                out.append(f'<text x="{x + bw / 2:.1f}" y="{base - h - 6:.1f}" text-anchor="middle" '
                           f'font-size="12" font-weight="bold" fill="{INK}">{v:.0f}</text>')
        out.append(f'<text x="{cx:.1f}" y="{base + 20}" text-anchor="middle" font-size="13" '
                   f'fill="{INK}">{r["horizon"]} min</text>')
    out.append(f'<text x="{(left + right) / 2:.0f}" y="{base + 44}" text-anchor="middle" '
               f'font-size="12" fill="{INK2}">How far ahead the forecast was made</text>')
    out.append('</g></svg>')
    a.out.write_text("\n".join(out) + "\n")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
