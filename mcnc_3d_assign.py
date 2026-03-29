#!/usr/bin/env python3
"""
Generate a simple 3D interpretation for MCNC .block/.nets benchmarks.

This script keeps the original 2D data and adds a tier assignment z_i
for each block. The baseline assignment balances total area per tier.
"""

import argparse
import csv
import os
import sys
from typing import Dict, List, Tuple


def parse_blocks(path: str):
    outline = None  # (w, h)
    num_blocks = None
    num_terms = None
    blocks = []  # list of dicts {name,w,h,area}
    terminals = []  # list of dicts {name,x,y}

    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("Outline:"):
                parts = line.replace("Outline:", "").split()
                if len(parts) >= 2:
                    outline = (int(parts[0]), int(parts[1]))
                continue
            if line.startswith("NumBlocks:"):
                parts = line.replace("NumBlocks:", "").split()
                if parts:
                    num_blocks = int(parts[0])
                continue
            if line.startswith("NumTerminals:"):
                parts = line.replace("NumTerminals:", "").split()
                if parts:
                    num_terms = int(parts[0])
                continue

            parts = line.split()
            if len(parts) >= 4 and parts[1] == "terminal":
                name = parts[0]
                x = int(parts[2])
                y = int(parts[3])
                terminals.append({"name": name, "x": x, "y": y})
            elif len(parts) >= 3:
                name = parts[0]
                w = int(parts[1])
                h = int(parts[2])
                blocks.append({"name": name, "w": w, "h": h, "area": w * h})

    return outline, num_blocks, num_terms, blocks, terminals


def parse_nets(path: str) -> List[List[str]]:
    nets: List[List[str]] = []
    current: List[str] = []
    in_net = False

    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("NumNets:"):
                continue
            if line.startswith("NetDegree:"):
                if in_net and current:
                    nets.append(current)
                current = []
                in_net = True
                continue
            if in_net:
                current.append(line)

    if in_net and current:
        nets.append(current)

    return nets


def greedy_area_assign(blocks, tiers: int) -> Tuple[Dict[str, int], List[int]]:
    tier_area = [0 for _ in range(tiers)]
    assign: Dict[str, int] = {}

    for b in sorted(blocks, key=lambda x: x["area"], reverse=True):
        t = min(range(tiers), key=lambda i: tier_area[i])
        assign[b["name"]] = t + 1  # 1-based tiers
        tier_area[t] += b["area"]

    return assign, tier_area


def cut_net_stats(nets: List[List[str]], assign: Dict[str, int]) -> Tuple[int, int]:
    total = 0
    cut = 0
    for net in nets:
        tiers = set()
        for pin in net:
            if pin in assign:
                tiers.add(assign[pin])
        if not tiers:
            continue
        total += 1
        if len(tiers) > 1:
            cut += 1
    return cut, total


def write_assign_csv(path: str, blocks, assign: Dict[str, int]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["block", "z"])
        for b in sorted(blocks, key=lambda x: x["name"]):
            writer.writerow([b["name"], assign[b["name"]]])


def write_blocks3d(path: str, outline, num_blocks, num_terms, blocks, terminals, assign, terminal_tier: int) -> None:
    with open(path, "w", encoding="utf-8") as f:
        if outline:
            f.write(f"Outline: {outline[0]} {outline[1]}\n")
        if num_blocks is not None:
            f.write(f"NumBlocks: {num_blocks}\n")
        if num_terms is not None:
            f.write(f"NumTerminals: {num_terms}\n")
        f.write(f"NumTiers: {max(assign.values())}\n\n")

        for b in blocks:
            z = assign[b["name"]]
            f.write(f"{b['name']} {b['w']} {b['h']} {z}\n")
        f.write("\n")
        for t in terminals:
            f.write(f"{t['name']} terminal {t['x']} {t['y']} {terminal_tier}\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a simple 3D tier assignment for MCNC .block/.nets files"
    )
    parser.add_argument("--blocks", required=True, help="Path to .block file")
    parser.add_argument("--nets", help="Path to .nets file (optional, for cut-net stats)")
    parser.add_argument("--tiers", type=int, default=2, help="Number of tiers (k)")
    parser.add_argument("--out-prefix", help="Output prefix (default: blocks basename)")
    parser.add_argument("--emit-3d-blocks", action="store_true", help="Write an extended .block with z tiers")
    parser.add_argument("--terminal-tier", type=int, default=1, help="Tier index for terminals if emitting 3D blocks")

    args = parser.parse_args()

    if args.tiers < 2:
        print("tiers must be >= 2", file=sys.stderr)
        return 2

    outline, num_blocks, num_terms, blocks, terminals = parse_blocks(args.blocks)
    if num_blocks is not None and num_blocks != len(blocks):
        print(f"warning: NumBlocks={num_blocks} but parsed {len(blocks)}", file=sys.stderr)
    if num_terms is not None and num_terms != len(terminals):
        print(f"warning: NumTerminals={num_terms} but parsed {len(terminals)}", file=sys.stderr)

    assign, tier_area = greedy_area_assign(blocks, args.tiers)

    out_prefix = args.out_prefix
    if not out_prefix:
        base = os.path.basename(args.blocks)
        out_prefix = base
        if out_prefix.endswith(".block"):
            out_prefix = out_prefix[: -len(".block")]

    assign_path = f"{out_prefix}.tiers{args.tiers}.assign.csv"
    write_assign_csv(assign_path, blocks, assign)

    cut_info = "(nets not provided)"
    if args.nets:
        nets = parse_nets(args.nets)
        cut, total = cut_net_stats(nets, assign)
        ratio = (cut / total) if total else 0.0
        cut_info = f"{cut} cut nets out of {total} ({ratio:.2%})"

    summary_path = f"{out_prefix}.tiers{args.tiers}.summary.txt"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write(f"blocks: {len(blocks)}\n")
        f.write(f"terminals: {len(terminals)}\n")
        if outline:
            f.write(f"outline: {outline[0]} {outline[1]}\n")
        f.write(f"tiers: {args.tiers}\n")
        f.write("tier_area:\n")
        total_area = sum(tier_area) or 1
        for i, a in enumerate(tier_area, start=1):
            f.write(f"  tier {i}: {a} ({a / total_area:.2%})\n")
        f.write(f"cut_nets: {cut_info}\n")

    if args.emit_3d_blocks:
        blocks3d_path = f"{out_prefix}.tiers{args.tiers}.block3d"
        write_blocks3d(blocks3d_path, outline, num_blocks, num_terms, blocks, terminals, assign, args.terminal_tier)

    print(f"wrote {assign_path}")
    print(f"wrote {summary_path}")
    if args.emit_3d_blocks:
        print(f"wrote {blocks3d_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
