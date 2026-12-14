"""Tests for the summary table's verdicts.

A wrong verdict is the worst failure this project can have: the slide says PASS in green
and nobody opens the charts behind it. So these pin down the boundary of every spec, the
two readings that are not failures (an unmeasured null, a saturated BER counter), and the
rule that one row may cover several captures.
"""

import _bootstrap
from analysis import (TestItem, capture_failures, criteria_line, row_label)
from charts import SATURATED_BER, SPEC_BER, SPEC_LINK_UP_RESET_S, SPEC_TCODE


def lane(switch="0", port=1, lane_no=1, **extra):
    record = {"switch": switch, "port": port, "lane": lane_no}
    record.update(extra)
    return record


def measurements(test_type="soak", **sections):
    data = {"meta": {"test_type": test_type}, "flaps": None, "ber": None,
            "tcode": None, "uncorrected_cw": None, "link_up": None}
    data.update(sections)
    return data


# a flap limit of zero is passed only by staying at zero
found = capture_failures(measurements(flaps=[lane(count=0), lane(port=2, count=1)]), None)
assert len(found["flaps"]) == 1, found
assert found["flaps"][0]["port"] == 2

# null is "not measured", and must not read as a failure or as a clean zero
found = capture_failures(measurements(flaps=[lane(count=None)]), None)
assert found["flaps"] == []

# BER is stated as "< 2E-6", so exactly the limit fails
found = capture_failures(measurements(ber=[lane(values=[SPEC_BER])]), None)
assert len(found["ber"]) == 1
found = capture_failures(measurements(ber=[lane(values=[SPEC_BER / 2])]), None)
assert found["ber"] == []

# a saturated counter is not a reading, and is dropped here as it is on the chart
found = capture_failures(measurements(ber=[lane(values=[SATURATED_BER])]), None)
assert found["ber"] == [], "a saturated BER counter is not a failure"

# one bad repeat fails the lane even where the others pass
found = capture_failures(measurements(tcode=[lane(values=[1, 2, SPEC_TCODE])]), None)
assert len(found["tcode"]) == 1

# uncorrected codewords are stated as "= 0", so zero passes and one fails
found = capture_failures(measurements(uncorrected_cw=[lane(values=[0])]), None)
assert found["uncorrected_cw"] == []
found = capture_failures(measurements(uncorrected_cw=[lane(values=[1])]), None)
assert len(found["uncorrected_cw"]) == 1

# link-up is held to the reset spec on a reset and the shorter shut spec otherwise
found = capture_failures(measurements("reset", link_up=[lane(values=[25.0])]), None)
assert found["link_up"] == [], "25s passes the 30s reset spec"
found = capture_failures(measurements("shut_no-shut", link_up=[lane(values=[25.0])]), None)
assert len(found["link_up"]) == 1, "25s fails the 20s shut spec"
found = capture_failures(measurements("reset",
                                      link_up=[lane(values=[SPEC_LINK_UP_RESET_S])]), None)
assert len(found["link_up"]) == 1, "exactly the limit is not '< 30 s'"

# a metric the config left out is not judged, so the verdict matches what the deck shows
data = measurements(flaps=[lane(count=5)], tcode=[lane(values=[99])])
found = capture_failures(data, ["flaps"])
assert "tcode" not in found, found
assert len(found["flaps"]) == 1

# a metric the capture never measured is absent rather than empty
found = capture_failures(measurements(flaps=[lane(count=0)]), None)
assert "link_up" not in found

# the criteria line names only what was judged, in the order the reference deck uses
line = criteria_line(["flaps", "ber", "tcode", "uncorrected_cw"], {"test_type": "soak"})
assert line == ("Pre-FEC/FEC_BER < 2E-6; T-code < 6; uncorrected codewords = 0; "
                "no link flaps"), line
line = criteria_line(["flaps", "link_up"], {"test_type": "reset"})
assert line == "Link up < 30 s; no link flaps", line
line = criteria_line(["flaps", "link_up"], {"test_type": "shut_no-shut_all_lanes_dut"})
assert line == "Link up < 20 s; no link flaps", line

# one row covers several captures, and fails if any of them did
item = TestItem("Shut / no-shut - DUT / Ref")
item.add_capture(measurements("shut", flaps=[lane(count=0)]), None)
assert item.passed()
item.add_capture(measurements("shut", flaps=[lane(count=3)]), None)
assert not item.passed(), "a Ref failure must fail the row its DUT half passed"
assert item.result() == "FAIL"
assert item.failing_lanes() == 1

# the criteria name every metric either half was judged on, not just the last half's
item = TestItem("Reset - DUT / Ref")
item.add_capture(measurements("reset", flaps=[lane(count=0)],
                              link_up=[lane(values=[1.0])]), None)
item.add_capture(measurements("reset", flaps=[lane(count=0)]), None)
assert item.criteria == "Link up < 30 s; no link flaps", item.criteria

# a lane that fails two metrics is one failing lane, not two
item = TestItem("Reset - DUT / Ref")
item.add_capture(measurements("reset", flaps=[lane(count=2)],
                              link_up=[lane(values=[99.0])]), None)
assert item.failing_lanes() == 1, "one lane failing two metrics is one lane"
assert len(item.failures["flaps"]) == 1
assert len(item.failures["link_up"]) == 1

# both halves of a row measure the whole rack, so the same lane arrives twice
item = TestItem("Reset - DUT / Ref")
item.add_capture(measurements("reset", flaps=[lane(count=2)]), None)
item.add_capture(measurements("reset", flaps=[lane(count=5)]), None)
assert item.failing_lanes() == 1, "the same lane in the DUT and Ref captures is one lane"

# different lanes still count separately, on any of switch, port or lane
item = TestItem("Reset - DUT / Ref")
item.add_capture(measurements("reset", flaps=[lane(count=1),
                                              lane(lane_no=2, count=1),
                                              lane(port=2, count=1),
                                              lane(switch="4-33", count=1)]), None)
assert item.failing_lanes() == 4, item.failing_lanes()

# the row's own count is distinct lanes, while each metric keeps its own
item = TestItem("Soak")
item.add_capture(measurements(flaps=[lane(count=1), lane(port=2, count=1)],
                              tcode=[lane(values=[99])]), None)
assert item.failing_lanes() == 2, "two lanes, one of which failed twice"
assert len(item.failures["flaps"]) == 2
assert len(item.failures["tcode"]) == 1

# the row is named by the config, never guessed from the testcase name
assert row_label({"name": "Shut No-Shut Lane 1-1 Ref",
                  "summary_row": "Shut / no-shut - independent 1-1"}) == \
    "Shut / no-shut - independent 1-1"
assert row_label({"name": "Soak"}) == "Soak", "no summary_row means the row is its own"

print("all tests passed")
