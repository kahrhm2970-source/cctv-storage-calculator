#!/usr/bin/env python3
"""Educational offline CCTV storage and bandwidth calculator.

Reads a CSV of camera groups (name,count,bitrate_mbps,hours_per_day,
motion_percent) and estimates total recording bandwidth and storage for a
given retention period, with an optional RAID level and safety margin.
No network access and no connection to any real camera system.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path

SECONDS_PER_DAY = 86_400
BITS_PER_BYTE = 8
BYTES_PER_GB = 1_000_000_000  # decimal GB, as disk vendors label capacity
BYTES_PER_TB = 1_000_000_000_000

RAID_USABLE = {0: 1.0, 1: 0.5, 5: None, 6: None, 10: 0.5}  # 5/6 depend on disk count


@dataclass(frozen=True)
class CameraGroup:
    name: str
    count: int
    bitrate_mbps: float
    hours_per_day: float = 24.0
    motion_percent: float = 100.0

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("camera group name must not be empty")
        if self.count <= 0:
            raise ValueError(f"{self.name}: count must be positive")
        if self.bitrate_mbps <= 0:
            raise ValueError(f"{self.name}: bitrate_mbps must be positive")
        if not 0 < self.hours_per_day <= 24:
            raise ValueError(f"{self.name}: hours_per_day must be in (0, 24]")
        if not 0 < self.motion_percent <= 100:
            raise ValueError(f"{self.name}: motion_percent must be in (0, 100]")

    @property
    def peak_mbps(self) -> float:
        """Bandwidth if every camera in the group streams at once."""
        return self.count * self.bitrate_mbps

    @property
    def daily_bytes(self) -> float:
        effective_seconds = (
            self.hours_per_day * 3600 * self.motion_percent / 100.0
        )
        return (
            self.count
            * self.bitrate_mbps
            * 1_000_000
            / BITS_PER_BYTE
            * effective_seconds
        )


def load_groups(path: str | Path) -> list[CameraGroup]:
    groups: list[CameraGroup] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"name", "count", "bitrate_mbps"}
        if reader.fieldnames is None or not required.issubset(
            {f.strip() for f in reader.fieldnames}
        ):
            raise ValueError(
                "CSV must have columns: name,count,bitrate_mbps"
                "[,hours_per_day,motion_percent]"
            )
        for line, row in enumerate(reader, start=2):
            try:
                group = CameraGroup(
                    name=(row.get("name") or "").strip(),
                    count=int(row["count"]),
                    bitrate_mbps=float(row["bitrate_mbps"]),
                    hours_per_day=float(row.get("hours_per_day") or 24),
                    motion_percent=float(row.get("motion_percent") or 100),
                )
                group.validate()
            except (TypeError, ValueError) as exc:
                raise ValueError(f"line {line}: {exc}") from exc
            groups.append(group)
    if not groups:
        raise ValueError("CSV contains no camera groups")
    return groups


def usable_fraction(raid: int | None, disks: int | None) -> float:
    """Fraction of raw disk capacity usable under the chosen RAID level."""
    if raid is None:
        return 1.0
    if raid not in RAID_USABLE:
        raise ValueError("supported RAID levels: 0, 1, 5, 6, 10")
    if raid in (5, 6):
        parity = 1 if raid == 5 else 2
        if disks is None or disks <= parity:
            raise ValueError(f"RAID {raid} needs more than {parity} disks")
        return (disks - parity) / disks
    if raid in (1, 10) and (disks is None or disks < 2 or disks % 2):
        raise ValueError(f"RAID {raid} needs an even disk count >= 2")
    return RAID_USABLE[raid]  # type: ignore[return-value]


@dataclass(frozen=True)
class Estimate:
    cameras: int
    peak_mbps: float
    daily_tb: float
    retention_days: int
    usable_tb: float
    raw_tb: float
    disks_needed: int | None


def estimate(
    groups: list[CameraGroup],
    retention_days: int,
    raid: int | None = None,
    disks: int | None = None,
    disk_tb: float | None = None,
    margin_percent: float = 10.0,
) -> Estimate:
    if retention_days <= 0:
        raise ValueError("retention_days must be positive")
    if margin_percent < 0:
        raise ValueError("margin_percent must not be negative")
    daily_bytes = sum(g.daily_bytes for g in groups)
    usable_bytes = daily_bytes * retention_days * (1 + margin_percent / 100.0)
    fraction = usable_fraction(raid, disks)
    raw_bytes = usable_bytes / fraction
    disks_needed = None
    if disk_tb is not None:
        if disk_tb <= 0:
            raise ValueError("disk_tb must be positive")
        disks_needed = math.ceil(raw_bytes / (disk_tb * BYTES_PER_TB))
        # RAID 5/6/10 minimums still apply to the final array.
        minimum = {5: 3, 6: 4, 10: 4, 1: 2}.get(raid or -1, 1)
        disks_needed = max(disks_needed, minimum)
        if raid in (1, 10) and disks_needed % 2:
            disks_needed += 1
    return Estimate(
        cameras=sum(g.count for g in groups),
        peak_mbps=sum(g.peak_mbps for g in groups),
        daily_tb=daily_bytes / BYTES_PER_TB,
        retention_days=retention_days,
        usable_tb=usable_bytes / BYTES_PER_TB,
        raw_tb=raw_bytes / BYTES_PER_TB,
        disks_needed=disks_needed,
    )


def render(groups: list[CameraGroup], est: Estimate) -> str:
    lines = [
        "CCTV storage estimate (educational, offline)",
        "=" * 44,
    ]
    for g in groups:
        lines.append(
            f"- {g.name}: {g.count} cam x {g.bitrate_mbps:g} Mbps, "
            f"{g.hours_per_day:g} h/day, motion {g.motion_percent:g}% "
            f"-> {g.daily_bytes / BYTES_PER_GB:.1f} GB/day"
        )
    lines += [
        "",
        f"Cameras total        : {est.cameras}",
        f"Peak bandwidth       : {est.peak_mbps:.1f} Mbps",
        f"Recording per day    : {est.daily_tb:.2f} TB",
        f"Retention            : {est.retention_days} days",
        f"Usable storage needed: {est.usable_tb:.2f} TB (incl. margin)",
        f"Raw storage needed   : {est.raw_tb:.2f} TB (after RAID)",
    ]
    if est.disks_needed is not None:
        lines.append(f"Disks needed         : {est.disks_needed}")
    lines.append(
        "\nNote: estimate only; real bitrates vary with scene, codec and "
        "settings. Verify against the recorder vendor's calculator."
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="camera groups CSV")
    parser.add_argument("--days", type=int, default=30, help="retention days")
    parser.add_argument("--raid", type=int, choices=[0, 1, 5, 6, 10])
    parser.add_argument("--disks", type=int, help="disk count (for RAID 5/6)")
    parser.add_argument("--disk-tb", type=float, help="size of one disk in TB")
    parser.add_argument("--margin", type=float, default=10.0,
                        help="safety margin percent (default 10)")
    args = parser.parse_args(argv)
    try:
        groups = load_groups(args.csv)
        est = estimate(groups, args.days, args.raid, args.disks,
                       args.disk_tb, args.margin)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(render(groups, est))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
