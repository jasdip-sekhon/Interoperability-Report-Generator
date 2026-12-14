"""Whether each test item met its spec, judged from the same measurements the charts
were drawn from. The deck's summary table reports this verdict rather than asserting
one, so a PASS on the slide is a reading and not a claim.

A test item is one row of that table, and may cover more than one capture: the shut
family is written as separate DUT and Ref testcases so the deck sections come out in
order, while the table shows them as one line. The config says which testcases share a
row; nothing here guesses it from their names."""

# sibling scripts, not packages: pipeline.py puts plotting/ on the path. The specs and
# the loader are imported rather than restated, so neither can drift from the charts'.
from charts import (SATURATED_BER, SPEC_BER, SPEC_FLAPS, SPEC_TCODE,
                    SPEC_UNCORRECTED_CW, link_up_spec)
from plotting_runner import load_yaml

# what each metric is called in the criteria line, and how its limit reads there
CRITERIA_ORDER = ("ber", "tcode", "uncorrected_cw", "link_up", "flaps")


def _failing_lanes_above(records, limit):
    """Lanes whose count is over a limit that allows none - a flap or an uncorrected
    codeword is a failure at one, so the limit is passed only by staying at it."""
    failures = []
    for record in records:
        count = record["count"]
        # null is "not measured", which is not the same as measured and found clean
        if count is not None and count > limit:
            failures.append(record)
    return failures


def _failing_lanes_at_or_above(records, limit, drop_at_or_above=None):
    """Lanes with any reading at or above a limit the criteria states as "< limit". A
    metric is sampled repeatedly and one bad repeat is a failure, so the worst reading
    decides the lane rather than the average."""
    failures = []
    for record in records:
        values = record["values"]
        if values is None:
            continue
        for value in values:
            if value is None:
                continue
            # the same saturation the charts drop, so a stuck counter is not a failure
            if drop_at_or_above is not None and value >= drop_at_or_above:
                continue
            if value >= limit:
                failures.append(record)
                break
    return failures


def _values_above(records, limit):
    """Lanes with any reading over a limit of zero - uncorrected codewords, where the
    reading is a list rather than the single count link flaps carry."""
    failures = []
    for record in records:
        values = record["values"]
        if values is None:
            continue
        for value in values:
            if value is not None and value > limit:
                failures.append(record)
                break
    return failures


def capture_failures(measurements, metrics):
    """Which lanes failed, per metric, for the metrics this testcase charts. A metric
    the capture did not measure is absent rather than empty, so a row can tell "nothing
    failed" from "never looked"."""
    meta = measurements["meta"]
    failures = {}

    if _judged("flaps", metrics, measurements):
        failures["flaps"] = _failing_lanes_above(measurements["flaps"], SPEC_FLAPS)
    if _judged("ber", metrics, measurements):
        failures["ber"] = _failing_lanes_at_or_above(measurements["ber"], SPEC_BER,
                                                     drop_at_or_above=SATURATED_BER)
    if _judged("tcode", metrics, measurements):
        failures["tcode"] = _failing_lanes_at_or_above(measurements["tcode"], SPEC_TCODE)
    if _judged("uncorrected_cw", metrics, measurements):
        failures["uncorrected_cw"] = _values_above(measurements["uncorrected_cw"],
                                                   SPEC_UNCORRECTED_CW)
    if _judged("link_up", metrics, measurements):
        failures["link_up"] = _failing_lanes_at_or_above(measurements["link_up"],
                                                         link_up_spec(meta))
    return failures


def _judged(metric, metrics, measurements):
    """A metric counts towards the verdict when the config charts it and the capture
    measured it. Judging one the config left out would fail a testcase on a reading the
    deck never shows."""
    if measurements.get(metric) is None:
        return False
    if metrics is None:
        return True
    return metric in metrics


def _criterion_text(metric, meta):
    if metric == "ber":
        return "Pre-FEC/FEC_BER < 2E-6"
    if metric == "tcode":
        return "T-code < 6"
    if metric == "uncorrected_cw":
        return "uncorrected codewords = 0"
    if metric == "link_up":
        return f"Link up < {link_up_spec(meta):g} s"
    return "no link flaps"


def criteria_line(metrics_judged, meta):
    """The criteria column, built from the metrics actually judged so that the stated
    rule and the applied one cannot drift apart."""
    parts = []
    for metric in CRITERIA_ORDER:
        if metric in metrics_judged:
            parts.append(_criterion_text(metric, meta))
    return "; ".join(parts)


def lane_key(record):
    """The physical lane a record is about. Failures are counted in these rather than in
    records, because one lane reaches a row by more than one route."""
    return (record["switch"], record["port"], record["lane"])


class TestItem:
    """One row of the summary table: a label, what it had to meet, and whether it did."""

    def __init__(self, label):
        self.label = label
        self.criteria = ""
        self.failures = {}          # metric -> the lanes that failed it, deduplicated
        self.attribution = None     # filled in once the topology is known, or left None

    def add_capture(self, measurements, metrics):
        found = capture_failures(measurements, metrics)
        for metric in found:
            if metric not in self.failures:
                self.failures[metric] = set()
            for record in found[metric]:
                self.failures[metric].add(lane_key(record))
        # every metric either half was judged on, not the last half's: a capture missing
        # one would otherwise drop it from the stated criteria while still enforcing it
        self.criteria = criteria_line(self.failures, measurements["meta"])

    def lanes(self):
        """Every lane that failed anything, once each."""
        lanes = set()
        for metric in self.failures:
            lanes.update(self.failures[metric])
        return lanes

    def failing_lanes(self):
        """How many physical lanes failed, counted once each. A lane can fail two of the
        metrics, and a row's DUT and Ref captures both measure the whole rack, so the
        same lane can arrive twice over - it is still one lane, and summing the per-metric
        counts would report a rack as worse than it is."""
        return len(self.lanes())

    def passed(self):
        return self.failing_lanes() == 0

    def result(self):
        if self.passed():
            return "PASS"
        return "FAIL"


def row_label(testcase):
    """Which table row a testcase belongs to. Stated in the config, because the shut
    family's halves are written as separate testcases and their names differ by more
    than a suffix - inferring the pairing is how a plausible but wrong deck gets made."""
    label = testcase.get("summary_row")
    if label is None:
        return testcase["name"]
    return label


def collect(items, testcase, measurements_yml):
    """Fold one capture into its row, creating the row the first time it is seen. Rows
    keep the order the config lists them in, like the deck sections do."""
    label = row_label(testcase)
    if label not in items:
        items[label] = TestItem(label)
    items[label].add_capture(load_yaml(measurements_yml), testcase.get("metrics"))
    return items[label]
