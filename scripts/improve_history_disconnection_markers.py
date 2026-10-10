
"""
SmartHatch History Graph Disconnection Markers

Adds visible red dashed markers to environmental
history graphs.

Also ensures hardware sensor disconnections do not
incorrectly interrupt simulated data series.

Safety:
- Checks exact HTML/JavaScript sections
- Validates Jinja template syntax
- Creates a backup before applying changes
- Does not modify SQLite or heater controls
"""

import argparse
import shutil

from datetime import datetime
from pathlib import Path
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[1]

TARGET = (
    ROOT
    / "dashboard"
    / "templates"
    / "environment_history.html"
)

BACKUP_ROOT = ROOT / "metadata" / "backups"


CSS_OLD = """        .demo { background: #ea8a18; }"""

CSS_NEW = """        .demo { background: #ea8a18; }

        .outage {
            background: repeating-linear-gradient(
                90deg,
                #dc2626 0 5px,
                transparent 5px 9px
            );
        }"""


LEGEND_OLD = """            <span>
                <i class="swatch demo"></i>
                SIMULATED DATA
            </span>
        </div>"""

LEGEND_NEW = """            <span>
                <i class="swatch demo"></i>
                SIMULATED DATA
            </span>
            <span>
                <i class="swatch outage"></i>
                Sensor Disconnection
            </span>
        </div>"""


MARKER_OLD = """    const outages = points
        .filter(p => p.sensor_status === "unavailable")
        .map(p => Date.parse(p.timestamp))
        .filter(Number.isFinite);

    for (const mode of ["hardware", "demo"]) {"""


MARKER_NEW = """    const outages = points
        .filter(p => p.sensor_status === "unavailable")
        .map(p => Date.parse(p.timestamp))
        .filter(Number.isFinite);

    // Highlight intervals containing sensor failures.

    for (const outageTime of outages) {
        if (outageTime < start || outageTime > end) {
            continue;
        }

        const markerX = x(outageTime);

        const line = svgElement("line", {
            x1: markerX,
            y1: top,
            x2: markerX,
            y2: top + plotHeight,
            stroke: "#dc2626",
            "stroke-width": 1.8,
            "stroke-dasharray": "5 5",
            opacity: 0.8
        }, svg);

        const tooltip = svgElement("title", {}, line);

        tooltip.textContent =
            "Sensor unavailable in interval: " +
            chartTime(new Date(outageTime));
    }

    for (const mode of ["hardware", "demo"]) {"""


GAP_OLD = """                const outageBetween = outages.some(t =>
                    t >= previous.time && t <= time
                );"""

GAP_NEW = """                const outageBetween =
                    mode === "hardware" && outages.some(t =>
                        t >= previous.time && t <= time
                    );"""


MESSAGE_OLD = """    if (outages.length) {
        message.textContent =
            `${outages.length} aggregated disconnection ` +
            `marker(s) recorded in this time range.`;
    }"""

MESSAGE_NEW = """    if (outages.length) {
        message.textContent =
            `${outages.length} disconnection interval(s) ` +
            `shown as red dashed vertical markers.`;
    }"""


def replace_exact(source, old, new, expected, name):

    count = source.count(old)

    if count != expected:
        raise RuntimeError(
            f"{name}: expected {expected} matches, "
            f"found {count}. No changes applied."
        )

    return source.replace(old, new)


def prepare_update():

    if not TARGET.is_file():
        raise FileNotFoundError(TARGET)

    source = TARGET.read_text(
        encoding="utf-8"
    )

    if "Sensor Disconnection" in source:
        raise RuntimeError(
            "Graph markers appear to be integrated already."
        )

    updated = replace_exact(
        source,
        CSS_OLD,
        CSS_NEW,
        1,
        "Marker styling"
    )

    updated = replace_exact(
        updated,
        LEGEND_OLD,
        LEGEND_NEW,
        2,
        "Graph legends"
    )

    updated = replace_exact(
        updated,
        MARKER_OLD,
        MARKER_NEW,
        1,
        "Disconnection markers"
    )

    updated = replace_exact(
        updated,
        GAP_OLD,
        GAP_NEW,
        1,
        "Hardware disconnection gaps"
    )

    updated = replace_exact(
        updated,
        MESSAGE_OLD,
        MESSAGE_NEW,
        1,
        "Disconnection explanation"
    )

    Environment().parse(updated)

    return updated


def main():

    parser = argparse.ArgumentParser()

    actions = parser.add_mutually_exclusive_group(
        required=True
    )

    actions.add_argument(
        "--check",
        action="store_true"
    )

    actions.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    print()
    print("=== SmartHatch Graph Marker Improvement ===")
    print()

    updated = prepare_update()

    print("[OK] Environment History template found")
    print("[OK] Two graph legends prepared")
    print("[OK] Red disconnection markers prepared")
    print("[OK] Hardware-only gap handling prepared")
    print("[OK] Jinja template syntax valid")

    if args.check:

        print()
        print("RESULT: CHECK PASSED")
        print("No files were modified.")
        return

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    BACKUP_ROOT.mkdir(
        parents=True,
        exist_ok=True
    )

    backup = BACKUP_ROOT / (
        f"environment_history_before_markers_{timestamp}.html"
    )

    shutil.copy2(TARGET, backup)

    try:

        TARGET.write_text(
            updated,
            encoding="utf-8"
        )

    except Exception:

        shutil.copy2(
            backup,
            TARGET
        )

        raise

    print()
    print("Backup saved:", backup)
    print("RESULT: INTEGRATION APPLIED")
    print("No database records were modified.")


if __name__ == "__main__":
    main()
