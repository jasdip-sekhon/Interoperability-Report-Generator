"""One chart per switch, split again past MAX_X_AXIS_ENTRIES_PER_CHART - a rack has
hundreds of interconnects, so a single axis is unreadable."""

from plotting import Plots
from output import output_path

plots = Plots()


def _fail_colors(values, keys, limit):
    """One colour per key, the limit colour where the value is over the limit. A limit
    of zero is a pass or fail for each entry rather than a line to approach, so the
    entries that failed are what the chart has to show."""
    colors = []
    for key in keys:
        value = values.get(key)
        if value is not None and value > limit:
            colors.append(plots.style["LIMIT_COLOR"])
        else:
            colors.append(plots.style["DEFAULT_COLOR"])
    return colors


def _split_by_switch(keys, labels):
    """[(switch, keys, labels)] - one x axis per switch, in first-seen order."""
    order = []
    keys_by_switch = {}
    labels_by_switch = {}
    for i in range(len(keys)):
        switch = keys[i][0]
        if switch not in keys_by_switch:
            order.append(switch)
            keys_by_switch[switch] = []
            labels_by_switch[switch] = []
        keys_by_switch[switch].append(keys[i])
        labels_by_switch[switch].append(labels[i])

    axes = []
    for switch in order:
        axes.append((switch, keys_by_switch[switch], labels_by_switch[switch]))
    return axes


def _chunks(keys, labels):
    """Split one switch's x axis into chart-sized chunks."""
    per_chart = plots.style["MAX_X_AXIS_ENTRIES_PER_CHART"]
    chunks = []
    for start in range(0, len(keys), per_chart):
        chunks.append((keys[start:start + per_chart], labels[start:start + per_chart]))
    return chunks


def _draw_per_switch(draw, values, keys, labels, meta, stem, metric, ylabel,
                     out_dir, spec_max=None, spec_unit=None, fail_above=None,
                     log=False):
    """One chart per switch, split past the axis limit and titled by its metric alone -
    the switch and its device are fields, for the deck to head the whole slide once."""
    drawn = []
    for switch, switch_keys, switch_labels in _split_by_switch(keys, labels):
        chunks = _chunks(switch_keys, switch_labels)
        device = _switch_info(meta, switch)[1]
        number = 1
        for chunk_keys, chunk_labels in chunks:
            chart_title = metric
            name = f"{stem}_sw{switch}.png"
            if len(chunks) > 1:
                # a part is a slice of this switch's own axis, carried as a field so the
                # deck can count slides or defer to this, but never show both
                chart_title = f"{metric} (part {number} of {len(chunks)})"
                name = f"{stem}_sw{switch}_p{number}.png"
            colors = None
            if fail_above is not None:
                colors = _fail_colors(values, chunk_keys, fail_above)
            draw(values, chunk_keys, chunk_labels, title="", ylabel=ylabel,
                 out_path=output_path(name, out_dir), spec_max=spec_max,
                 spec_unit=spec_unit, colors=colors, log=log)
            drawn.append({"file": name, "title": chart_title, "scope": switch,
                          "metric": metric, "device": device,
                          "part": number, "of": len(chunks)})
            number = number + 1
    return drawn


def _switch_info(meta, switch):
    """(limits, device) for one switch, the device being its model and address - both
    missing is normal for a device the capture did not describe."""
    info = meta["switches"].get(switch)
    if info is None:
        info = {}
    device = info.get("device_model")
    if device is None:
        device = "unknown"
    address = info.get("device_ip")
    if address is not None:
        device = f"{device} — {address}"
    return info, device
