#!/usr/bin/env python3
"""
Plot test error by prediction horizon for the MTA, the fixed-offset baseline and the
model, from a results CSV written by models/train_v0.py.

Run:  python3 analysis/plot_results.py results/frozen/v0_departure_test_mae.csv \
          --out results/figures/error_by_horizon.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

# Categorical slots 1-3 of the validated reference palette (all-pairs CVD-safe).
SERIES = [("MAE MTA", "MTA real-time prediction", "#257de0"),
          ("MAE MTA+fixed", "MTA + fixed offset", "#f47230"),
          ("MAE model", "LightGBM model", "#00b894")]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("csv", type=Path)
    p.add_argument("--out", type=Path, default=Path("results/figures/error_by_horizon.png"))
    p.add_argument("--subtitle", default="Held-out test days Dec 4–6, 2026 · 1/2/3/4/5/6/7 lines · "
                                         "error vs. observed departure")
    args = p.parse_args()

    df = pd.read_csv(args.csv)
    df = df[df["horizon"] != "all"]
    x = range(len(df))
    labels = [f"{h} min" for h in df["horizon"]]

    fig, ax = plt.subplots(figsize=(8, 4.6), dpi=200)
    fig.patch.set_facecolor("white")
    ymax = df[[c for c, _, _ in SERIES]].to_numpy().max() * 1.12
    ends = []
    for col, name, color in SERIES:
        y = df[col].to_numpy()
        ax.plot(x, y, color=color, lw=2, solid_capstyle="round", solid_joinstyle="round", zorder=3)
        ax.scatter(x, y, s=42, color=color, edgecolor="white", linewidth=2, zorder=4)
        ends.append([y[-1], y[-1], f"{name}  {y[-1]:.0f} s"])
    # Spread end labels so none overlap (at least 6% of the axis apart), keeping their order.
    ends.sort(key=lambda e: -e[0])
    gap = 0.06 * ymax
    for i in range(1, len(ends)):
        ends[i][1] = min(ends[i][1], ends[i - 1][1] - gap)
    for value, pos, text in ends:
        ax.annotate(text, (len(df) - 1, value), xytext=(len(df) - 1 + 0.12, pos), textcoords="data",
                    va="center", fontsize=9, color=TEXT)
    ax.set_xticks(list(x), labels, color=TEXT2, fontsize=9)
    ax.set_xlabel("How far ahead the prediction was made", color=TEXT2, fontsize=9)
    ax.set_ylabel("Mean absolute error (seconds)", color=TEXT2, fontsize=9)
    ax.set_ylim(0, ymax)
    ax.tick_params(axis="y", colors=TEXT2, labelsize=9, length=0)
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", color=GRID, lw=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.set_xlim(-0.3, len(df) - 1 + 1.9)   # room for end labels
    fig.text(0.07, 0.95, "Prediction error by horizon: model vs. MTA", fontsize=12, color=TEXT,
             weight="bold", ha="left")
    fig.text(0.07, 0.905, args.subtitle, fontsize=8.5, color=TEXT2, ha="left")
    ax.legend([plt.Line2D([0], [0], color=c, lw=2, marker="o", markersize=6, markeredgecolor="white")
               for _, _, c in SERIES], [n for _, n, _ in SERIES], loc="upper left", frameon=False,
              fontsize=8.5, labelcolor=TEXT)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.85, bottom=0.14)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, facecolor="white")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
