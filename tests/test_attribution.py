"""Tests for where a row's failures sat, and for the sentence the slide makes of it.

Two things here are easy to get wrong and silent when wrong: an un-broken-out port
measures as lane 0 and the topology files it under lane 1, and a failing lane the
topology never mentions must be counted as unplaced rather than dropped. Both would
quietly shrink the numbers on a customer-facing slide.
"""

import _bootstrap
from attribution import categorise, summarise, _dut_vendors, _lookup
from summary import _join, _reasoning, _sides, _where
from analysis import TestItem


def ic(switch, port, lane, rx, tx):
    return {"Rx Switch": switch, "Rx Port-Lane": f"{port}-{lane}",
            "Rx Vendor": rx, "Tx Vendor": tx,
            "FEC-BER / T-Code x-axis label": f"{port}-{lane}"}


# switch 0's own optics are the DUT's, read off the topology rather than a name pattern
topology = [ic("SW0", 1, 1, "NW1", "F2"),      # DUT side
            ic("SW0", 1, 2, "NW3", "F1"),
            ic("4-33", 7, 1, "F2", "NW1"),     # Ref, fed by a DUT optic
            ic("4-34", 7, 1, "C8", "A4")]      # Ref-only, no DUT part
assert _dut_vendors(topology) == {"NW1", "NW3"}, _dut_vendors(topology)

table = _lookup(topology)
ours = _dut_vendors(topology)
assert categorise(("0", 1, 1), table, ours) == "dut"
assert categorise(("4-33", 7, 1), table, ours) == "fed"
assert categorise(("4-34", 7, 1), table, ours) == "ref"
assert categorise(("9-99", 1, 1), table, ours) == "unknown", "not in the topology"

# an un-broken-out port measures as lane 0 and the topology calls it lane 1
assert categorise(("4-33", 7, 0), table, ours) == "fed", "lane 0 must find lane 1"

found = summarise({("0", 1, 1), ("4-33", 7, 1), ("9-99", 1, 1)}, topology)
assert found["population"] == {"dut": 2, "fed": 1, "ref": 1}, found["population"]
assert found["failed"]["dut"] == 1
assert found["failed"]["fed"] == 1
assert found["failed"]["unknown"] == 1, "a lane off the topology is unplaced, not gone"
assert found["hit"] == ["0", "4-33", "9-99"], found["hit"]
assert found["clean"] == ["4-34"], found["clean"]

# a topology with no Ref-only lane reports that category as empty rather than missing,
# so the sentence can leave it out instead of claiming nothing failed there
no_control = [ic("SW0", 1, 1, "NW1", "F2"), ic("4-33", 7, 1, "F2", "NW1")]
found = summarise(set(), no_control)
assert found["population"]["ref"] == 0, found["population"]
assert _sides({"dut": 1, "fed": 0, "ref": 0}, found["population"]) == \
    "1 of 1 DUT lanes and none of 1 Ref lanes"

# prose, not a list
assert _join(["a"]) == "a"
assert _join(["a", "b"]) == "a and b"
assert _join(["a", "b", "c"]) == "a, b and c"

# a side the topology has none of is left out, and a side that failed none says so
line = _sides({"dut": 0, "fed": 1, "ref": 0}, {"dut": 320, "fed": 315, "ref": 0})
assert line == "none of 320 DUT lanes and 1 of 315 Ref lanes", line

assert _where(["0"], ["4-33"]) == "On SW0 alone; SW4-33 clean"
assert _where(["0", "4-36"], ["4-33"]) == "All on SW0 and SW4-36; SW4-33 clean"
assert _where(["0"], []) == "On SW0"


def row(label, failures, attribution):
    item = TestItem(label)
    item.failures = failures
    item.attribution = attribution
    return item


# a passing row says so rather than leaving a blank cell
assert _reasoning(row("p", {"flaps": set()}, None)) == "No failures recorded."

# the sentence names what failed, where it sat, and which switches came through clean
item = row("r", {"flaps": {("0", 1, 1), ("4-33", 7, 1)}},
           summarise({("0", 1, 1), ("4-33", 7, 1)}, topology))
text = _reasoning(item)
assert text == ("Link flaps on 1 of 2 DUT lanes, 1 of 1 Ref lanes and none of 1 "
                "Ref-only lanes. All on SW0 and SW4-33; SW4-34 clean."), text

# with nothing placed, the unplaced lanes lead rather than three empty sides
item = row("u", {"flaps": {("9-99", 1, 1)}}, summarise({("9-99", 1, 1)}, topology))
text = _reasoning(item)
assert text.startswith("Link flaps on 1 lane, absent from the topology and not placed."), text

# several metrics are named together, in the order the criteria line uses
item = row("m", {"flaps": {("0", 1, 1)}, "link_up": {("0", 1, 1)}},
           summarise({("0", 1, 1)}, topology))
assert _reasoning(item).startswith("Link-up time and link flaps on "), _reasoning(item)

print("all tests passed")
