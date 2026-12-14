"""Where a row's failures sat: which side of each link they were on, and which switches
carried them.

The reference deck's reasoning column asks whether the DUT vendor's part is implicated.
On these racks it cannot answer: every lane in both real topologies carries a DUT-vendor
part, so there is no unaffected set to compare against and the answer is yes by
construction. What the measurements do separate is the DUT side from the Ref side at a
known rate, and the switches that failed from the ones that did not - which is what this
reports instead.

Counts only. The wording is the deck's job."""

from x_axis import _topology_key

DUT_SWITCH = "0"


def _dut_vendors(interconnects):
    """Which optic codes are the DUT's, taken from the DUT switch rather than from a
    naming convention - the codes on switch 0 are its optics by definition, and on both
    real topologies they do not appear anywhere else."""
    vendors = set()
    for record in interconnects:
        if _topology_key(record)[0] == DUT_SWITCH:
            vendors.add(str(record["Rx Vendor"]))
    return vendors


def _lookup(interconnects):
    table = {}
    for record in interconnects:
        table[_topology_key(record)] = record
    return table


def _entry_for(table, key):
    entry = table.get(key)
    # an un-broken-out port measures as lane 0 and the topology files it under lane 1
    if entry is None and key[2] == 0:
        entry = table.get((key[0], key[1], 1))
    return entry


def categorise(key, table, dut_vendors):
    """Which side of the link a lane is: the DUT's own optic, a Ref optic fed by one, or
    a Ref link with no DUT part in it."""
    if str(key[0]) == DUT_SWITCH:
        return "dut"
    entry = _entry_for(table, key)
    if entry is None:
        return "unknown"
    if str(entry["Tx Vendor"]) in dut_vendors:
        return "fed"
    return "ref"


def summarise(lanes, interconnects):
    """What the reasoning column needs, as counts: how many lanes of each side failed out
    of how many the topology has, and which switches were hit. A category the topology has
    none of is reported with a population of zero rather than left out, so the deck can
    say the comparison was impossible rather than silently dropping it."""
    table = _lookup(interconnects)
    dut_vendors = _dut_vendors(interconnects)

    population = {"dut": 0, "fed": 0, "ref": 0}
    switches = []
    for key in table:
        population[categorise(key, table, dut_vendors)] += 1
        if key[0] not in switches:
            switches.append(key[0])

    failed = {"dut": 0, "fed": 0, "ref": 0, "unknown": 0}
    hit = []
    for key in lanes:
        failed[categorise(key, table, dut_vendors)] += 1
        if str(key[0]) not in hit:
            hit.append(str(key[0]))

    clean = []
    for switch in switches:
        if switch not in hit:
            clean.append(switch)

    hit.sort()
    clean.sort()
    return {"population": population, "failed": failed, "hit": hit, "clean": clean}
