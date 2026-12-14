"""Sequence the four stages: captures in, slide deck out. Each stage already runs on
its own; this only orders them and decides where the files go, one folder per report
under output/ so two racks cannot overwrite each other's charts."""

from pathlib import Path
import sys

from console import header, line, margin, say, short_path, warn

PROJECT_ROOT = Path(__file__).parent
# the stages are sibling scripts rather than a package, so they import each other by
# bare name; one sys.path fixup here beats rewriting every import (see tests/_bootstrap)
for folder in ("data", "interconnects", "plotting", "deck"):
    sys.path.insert(0, str(PROJECT_ROOT / folder))

from build_deck import build_deck                      # noqa: E402
from data_to_yml import (data_to_yml, is_current,      # noqa: E402
                         report_cached_capture)
from interconnects_to_yml import interconnects_to_yml  # noqa: E402
from merge_runs import merge_runs                      # noqa: E402
from plotting_runner import generate_plots, load_axis  # noqa: E402
from run_config import config_for                      # noqa: E402
from analysis import collect                           # noqa: E402
from attribution import summarise                      # noqa: E402
from metric_names import METRIC_NAMES                  # noqa: E402

MEASUREMENTS_DIR = PROJECT_ROOT / "data" / "output"
OUTPUT_DIR = PROJECT_ROOT / "output"
INTERCONNECTS_NAME = "interconnects.yml"
OWNER_STAMP_NAME = ".source"


# a name reaches the filesystem through _slug, and windows refuses these outright
ILLEGAL_IN_NAME = r'<>:"/\|?*'


def _slug(name):
    """A testcase or report name as a folder name. Characters windows rejects become
    underscores, since the alternative is the run dying on mkdir partway through."""
    slug = name.strip().lower().replace(" ", "_")
    cleaned = []
    for char in slug:
        if char in ILLEGAL_IN_NAME:
            cleaned.append("_")
        else:
            cleaned.append(char)
    return "".join(cleaned)


def _resolve(path):
    path = Path(path)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def _capture_entries(testcase):
    """[(label, path)] for this testcase - `capture:` and `dut:`/`ref:` cover every
    config but one with more than two runs or labels other than DUT/Ref, which is what
    `captures:` is for, in full."""
    flat = {key for key in ("capture", "dut", "ref") if key in testcase}
    if flat and "captures" in testcase:
        raise ValueError(f"testcase '{testcase['name']}' has both {sorted(flat)} and "
                         f"'captures' - use one or the other, not both.")

    if "capture" in testcase:
        return [(None, testcase["capture"])]
    if flat:
        entries = []
        if "dut" in testcase:
            entries.append(("DUT", testcase["dut"]))
        if "ref" in testcase:
            entries.append(("Ref", testcase["ref"]))
        return entries

    entries = []
    for capture in testcase["captures"]:
        if isinstance(capture, dict):
            entries.append((capture.get("label"), capture["file"]))
        else:
            entries.append((None, capture))
    return entries


def _check_files_exist(config, topology):
    """Every path the config names, before any of it is opened. A config written on
    another machine names that machine's folders, and found here that is one line
    naming the file instead of a traceback out of the spreadsheet reader."""
    missing = []
    if topology is not None and not _resolve(topology).exists():
        missing.append(("topology", topology))
    for testcase in config["testcases"]:
        for _label, path in _capture_entries(testcase):
            if not _resolve(path).exists():
                missing.append((testcase["name"], path))
    if not missing:
        return

    if len(missing) == 1:
        warn("a file this config names is not on this machine:")
    else:
        warn(f"{len(missing)} files this config names are not on this machine:")
    for owner, path in missing:
        line(f"{owner}: {path}")
    raise SystemExit("Nothing was built. Edit those paths to where the spreadsheets are "
                     "on this machine, then run it again.")


def prepare_measurements(testcase, use_cache=True):
    """Convert each capture; returns [(label, measurement yaml)]. Each run is charted
    on its own, since a DUT run and a Ref run reset different hardware and merging
    would seam every time series - the merged yaml is written anyway, for the union."""
    # the configured name, not a guess from the sheets: detection calls every
    # non-reset capture a soak, losing the recovery signal
    test_type = _slug(testcase["name"])
    if "soak" in test_type and "reset" in test_type:
        warn(f"testcase '{testcase['name']}' reads as both a soak and a reset; BER "
             f"will be collected and link-up held to the reset spec")

    converted = []
    paths = []
    labels = []
    for label, capture in _capture_entries(testcase):
        source = _resolve(capture)
        target = MEASUREMENTS_DIR / (source.stem + ".yml")
        if use_cache and is_current(source, target, test_type):
            report_cached_capture(source, target)
        else:
            data_to_yml(source, target, test_type)
        converted.append((label, target))
        paths.append(target)
        # the merge summary should say "DUT"/"Ref", not an internal yaml filename
        if label is None:
            labels.append(target.name)
        else:
            labels.append(label)

    if len(paths) > 1:
        # not cached: it is seconds, and redoing it keeps it true to its inputs
        merged = MEASUREMENTS_DIR / f"{_slug(testcase['name'])}_merged.yml"
        merge_runs(paths, merged, labels, quiet=True)
    return converted


def build_x_axis(topology, report_dir):
    """The topology yaml this report charts against, or None to label from the data;
    nothing is printed here, since the caller announces it once for the whole report."""
    if topology is None:
        return None
    interconnects_yml = report_dir / INTERCONNECTS_NAME
    interconnects_to_yml(_resolve(topology), interconnects_yml)
    return interconnects_yml


def _check_report_owner(report_dir, target):
    """Two configs naming the same report share one output folder, and the second to
    run overwrites the first - its axis, its charts and its deck alike."""
    stamp = report_dir / OWNER_STAMP_NAME
    owner = str(Path(target).resolve())
    if stamp.exists():
        previous = stamp.read_text(encoding="utf-8").strip()
        if previous and previous != owner:
            warn(f"output/{report_dir.name}/ was last written by {short_path(previous)}, "
                 f"which this run overwrites. Two configs naming the same report share "
                 f"one folder; give them different 'report:' names")
    stamp.write_text(owner, encoding="utf-8")


def report_summary(items):
    """The verdict table as the log tells it, so the engineer reads the result before
    opening the deck rather than after. A failure is something to act on, so it is a
    warning; a pass is news only in that it was measured, so it is not."""
    header("Test Result Summary")
    for item in items:
        if item.passed():
            say(f"{item.label}: PASS")
            continue
        counts = []
        for metric in item.failures:
            lanes = len(item.failures[metric])
            if lanes:
                counts.append(f"{METRIC_NAMES[metric]} {lanes}")
        lanes = item.failing_lanes()
        if lanes == 1:
            lane_word = "lane"
        else:
            lane_word = "lanes"
        warn(f"{item.label}: FAIL, {lanes} failing {lane_word} "
             f"({', '.join(counts)})")


def run(target, topology=None, use_cache=True):
    config = config_for(target)
    report = config.get("report")
    if report is None:
        report = "Report"
    if topology is None:                 # the flag overrides the config, not the reverse
        topology = config.get("topology")

    _check_files_exist(config, topology)

    report_dir = OUTPUT_DIR / _slug(report)
    MEASUREMENTS_DIR.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    _check_report_owner(report_dir, target)

    # read once, not per testcase: a concurrent run writing the same path must not be
    # able to change the axis partway through a report
    axis = load_axis(build_x_axis(topology, report_dir))
    if axis is not None:
        margin(f"Interconnect order from {axis['source']}, "
               f"{len(axis['interconnects'])} interconnects")
    # a lane the topology omits is a fact about the topology, true for every testcase
    # that touches it - shared so the first testcase to find it is the only one to say so
    topology_gaps = set()

    manifests = []
    items = {}
    for testcase in config["testcases"]:
        header(testcase["name"])
        for label, measurements in prepare_measurements(testcase, use_cache):
            name = testcase["name"]
            if label:
                name = f"{name} {label}"
            collect(items, testcase, measurements)
            manifests.append(generate_plots(measurements, report_dir / _slug(name),
                                            None, name, testcase.get("metrics"),
                                            axis, topology_gaps))

    summary = list(items.values())
    if axis is not None:
        for item in summary:
            item.attribution = summarise(item.lanes(), axis["interconnects"])
    report_summary(summary)

    header("Deck")
    deck_path = report_dir / f"{_slug(report)}.pptx"
    build_deck(manifests, deck_path, report, summary)
    return deck_path
