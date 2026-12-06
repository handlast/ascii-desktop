"""Species identity gates for semantic glyph volumes."""

from __future__ import annotations

FORMAT = "semantic-identity/1"

_REQUIRED_PARTS = {
    "shark": {
        "body", "head", "dorsal-fin", "tail-fin", "pectoral-fin",
        "gill", "eye",
    },
    "anglerfish": {
        "body", "head", "jaw", "lure-stalk", "lure-bulb", "tooth-0", "eye",
    },
    "lionfish": {
        "body", "head", "body-bands", "pectoral-fan", "spine-0", "eye",
    },
    "puffer": {
        "body", "head", "mouth", "spike-0", "eye",
    },
    "octopus": {
        "body", "head", "arm-0", "arm-7", "eye-left", "eye-right",
    },
    "oarfish": {
        "body", "head", "dorsal-crest", "tail-fin", "lateral-line", "eye",
    },
    "whale": {
        "body", "head", "tail-fluke", "dorsal-fin", "pectoral-fin",
        "ventral-grooves", "tubercles", "eye",
    },
    "blue_whale": {
        "body", "head", "tail-fluke", "dorsal-fin", "pectoral-fin",
        "ventral-grooves", "eye",
    },
    "jellyfish": {
        "bell", "inner-bell", "tentacle-0", "tentacle-7", "oral-arm-0",
    },
    "ray": {
        "body", "head", "wing-left", "wing-right", "tail",
        "cephalic-fin-left", "cephalic-fin-right", "eye-left", "eye-right",
    },
    "tuna": {
        "body", "head", "tail-fin", "dorsal-fin", "anal-fin",
        "finlet-top", "finlet-bottom", "lateral-line", "eye",
    },
    "grouper": {
        "body", "head", "jaw", "mouth", "dorsal-fin", "tail-fin",
        "spots", "gill", "eye",
    },
    "angel": {
        "body", "head", "dorsal-fin", "anal-fin", "pelvic-fin",
        "body-bands", "eye",
    },
    "mandarin": {
        "body", "head", "pectoral-fan", "dorsal-ray-0", "dorsal-ray-5",
        "warning-bands", "turquoise-spots", "eye",
    },
    "minnow": {
        "body", "head", "tail-fin", "dorsal-fin", "pectoral-fin",
        "lateral-stripe", "eye",
    },
    "sardine": {
        "body", "head", "tail-fin", "dorsal-fin", "pectoral-fin",
        "lateral-stripe", "eye",
    },
    "glassfish": {
        "body", "head", "tail-fin", "dorsal-fin", "pectoral-fin",
        "skeleton", "eye",
    },
}


def _part_map(graph):
    return {part["id"]: part for part in graph["parts"]}


def _bounds(parts, identifiers):
    selected = [parts[identifier]["bounds"] for identifier in identifiers]
    return {
        "min": [min(item["min"][axis] for item in selected) for axis in range(2)],
        "max": [max(item["max"][axis] for item in selected) for axis in range(2)],
    }


def _span(bounds, axis):
    return bounds["max"][axis] - bounds["min"][axis]


def _prefix_parts(parts, prefix):
    return sorted(
        identifier for identifier in parts
        if identifier == prefix or identifier.startswith(f"{prefix}-")
    )


def _measurements(graph):
    parts = _part_map(graph)
    primary_id = "body" if "body" in parts else "bell"
    head_id = "head" if "head" in parts else primary_id
    body = parts[primary_id]["bounds"]
    head = parts[head_id]["bounds"]
    anatomy = graph["anatomy"]
    centerline = anatomy["centerline"]
    center_variation = max(item[1] for item in centerline) - min(
        item[1] for item in centerline
    )
    protection = [
        identifier for identifier, part in parts.items()
        if part["role"] == "protection"
    ]
    limbs = [
        identifier for identifier, part in parts.items()
        if part["role"] == "limb"
    ]
    teeth = _prefix_parts(parts, "tooth")
    spines = _prefix_parts(parts, "spine")
    spikes = _prefix_parts(parts, "spike")
    arms = _prefix_parts(parts, "arm")
    tentacles = _prefix_parts(parts, "tentacle")
    oral_arms = _prefix_parts(parts, "oral-arm")
    dorsal_rays = _prefix_parts(parts, "dorsal-ray")
    measurements = {
        "body_aspect": anatomy["body_aspect"],
        "body_height": _span(body, 1),
        "head_height": _span(head, 1),
        "centerline_variation_over_length": (
            center_variation / max(1e-9, anatomy["length"])
        ),
        "protection_part_count": len(protection),
        "limb_part_count": len(limbs),
        "teeth_count": len(teeth),
        "spine_count": len(spines),
        "spike_count": len(spikes),
        "arm_count": len(arms),
        "tentacle_count": len(tentacles),
        "oral_arm_count": len(oral_arms),
        "dorsal_ray_count": len(dorsal_rays),
        "body_depth_over_length": (
            anatomy["maximum_depth"] / max(1e-9, anatomy["length"])
        ),
    }
    for identifier, part in parts.items():
        bounds = part["bounds"]
        measurements[f"{identifier}.up_over_body"] = (
            bounds["max"][1] - body["max"][1]
        ) / max(1e-9, measurements["body_height"])
        measurements[f"{identifier}.down_over_body"] = (
            body["min"][1] - bounds["min"][1]
        ) / max(1e-9, measurements["body_height"])
        measurements[f"{identifier}.span_over_body_height"] = (
            _span(bounds, 1) / max(1e-9, measurements["body_height"])
        )
        measurements[f"{identifier}.span_over_body_depth"] = (
            _span(bounds, 2) / max(1e-9, anatomy["maximum_depth"])
        )
        measurements[f"{identifier}.front_over_head"] = (
            bounds["max"][0] - head["max"][0]
        ) / max(1e-9, _span(head, 0))
        measurements[f"{identifier}.offset_over_head"] = (
            (bounds["min"][0] + bounds["max"][0])
            - (head["min"][0] + head["max"][0])
        ) / max(1e-9, 2.0 * _span(head, 0))
    if "body-bands" in parts:
        measurements["body_bands.span_over_body"] = (
            _span(parts["body-bands"]["bounds"], 0)
            / max(1e-9, _span(body, 0))
        )
    if "warning-bands" in parts:
        measurements["warning-bands.span_over_body"] = (
            _span(parts["warning-bands"]["bounds"], 0)
            / max(1e-9, _span(body, 0))
        )
    if "dorsal-crest" in parts:
        measurements["dorsal-crest.span_over_body"] = (
            _span(parts["dorsal-crest"]["bounds"], 0)
            / max(1e-9, _span(body, 0))
        )
    if "pectoral-fan" in parts:
        measurements["pectoral-fan.span_over_body_height"] = (
            _span(parts["pectoral-fan"]["bounds"], 1)
            / max(1e-9, measurements["body_height"])
        )
    if arms:
        arm_bounds = _bounds(parts, arms)
        measurements["arms.down_over_body"] = (
            body["min"][1] - arm_bounds["min"][1]
        ) / max(1e-9, measurements["body_height"])
    lower_limbs = tentacles + oral_arms
    if lower_limbs:
        limb_bounds = _bounds(parts, lower_limbs)
        measurements["tentacles.down_over_body"] = (
            body["min"][1] - limb_bounds["min"][1]
        ) / max(1e-9, measurements["body_height"])
    if spines:
        spine_bounds = _bounds(parts, spines)
        measurements["spines.up_over_body"] = (
            spine_bounds["max"][1] - body["max"][1]
        ) / max(1e-9, measurements["body_height"])
        measurements["spines.down_over_body"] = (
            body["min"][1] - spine_bounds["min"][1]
        ) / max(1e-9, measurements["body_height"])
    if spikes:
        spike_bounds = _bounds(parts, spikes)
        measurements["spikes.up_over_body"] = (
            spike_bounds["max"][1] - body["max"][1]
        ) / max(1e-9, measurements["body_height"])
        measurements["spikes.down_over_body"] = (
            body["min"][1] - spike_bounds["min"][1]
        ) / max(1e-9, measurements["body_height"])
    wings = _prefix_parts(parts, "wing")
    if wings:
        wing_bounds = _bounds(parts, wings)
        measurements["wings.span_over_body_width"] = (
            _span(wing_bounds, 1) / max(1e-9, _span(body, 0))
        )
    if "tail" in parts:
        measurements["tail.extension_over_body_width"] = (
            body["min"][0] - parts["tail"]["bounds"]["min"][0]
        ) / max(1e-9, _span(body, 0))
    return measurements


def _check(checks, identifier, passed, actual, expected):
    checks.append({
        "id": identifier,
        "passed": bool(passed),
        "actual": round(actual, 4) if isinstance(actual, float) else actual,
        "expected": expected,
    })


def _species_checks(species, measurements, checks):
    if species == "shark":
        _check(checks, "body-aspect", measurements["body_aspect"] >= 2.5,
               measurements["body_aspect"], ">= 2.5")
        _check(checks, "dorsal-fin-height",
               measurements["dorsal-fin.up_over_body"] >= 0.15,
               measurements["dorsal-fin.up_over_body"], ">= 0.15 body height")
        _check(checks, "tail-fin-height",
               measurements["tail-fin.span_over_body_height"] >= 0.8,
               measurements["tail-fin.span_over_body_height"],
               ">= 0.8 body height")
        _check(checks, "forward-eye",
               measurements["eye.offset_over_head"] >= 0.04,
               measurements["eye.offset_over_head"],
               ">= 0.04 head span toward head")
    elif species == "anglerfish":
        _check(checks, "round-body", measurements["body_aspect"] <= 1.4,
               measurements["body_aspect"], "<= 1.4")
        _check(checks, "dorsal-lure",
               measurements["lure-stalk.up_over_body"] >= 0.20,
               measurements["lure-stalk.up_over_body"], ">= 0.20 body height")
        _check(checks, "luminous-bulb",
               measurements["lure-bulb.up_over_body"] >= 0.20,
               measurements["lure-bulb.up_over_body"], ">= 0.20 body height")
        _check(checks, "lower-jaw",
               measurements["jaw.down_over_body"] >= 0.04,
               measurements["jaw.down_over_body"], ">= 0.04 body height")
        _check(checks, "six-teeth", measurements["teeth_count"] >= 6,
               measurements["teeth_count"], ">= 6")
    elif species == "lionfish":
        _check(checks, "deep-body",
               1.5 <= measurements["body_aspect"] <= 2.3,
               measurements["body_aspect"], "1.5..2.3")
        _check(checks, "radial-spines",
               measurements["spines.up_over_body"] >= 0.18
               and measurements["spines.down_over_body"] >= 0.18,
               [
                   measurements["spines.up_over_body"],
                   measurements["spines.down_over_body"],
               ],
               "both >= 0.18 body height")
        _check(checks, "fang-fin",
               measurements["pectoral-fan.span_over_body_height"] >= 1.2,
               measurements["pectoral-fan.span_over_body_height"],
               ">= 1.2 body height")
        _check(checks, "warning-bands",
               measurements["body_bands.span_over_body"] >= 0.45,
               measurements["body_bands.span_over_body"],
               ">= 0.45 body span")
    elif species == "puffer":
        _check(checks, "inflated-body",
               measurements["body_aspect"] <= 1.1,
               measurements["body_aspect"], "<= 1.1")
        _check(checks, "radial-spikes",
               measurements["spike_count"] >= 18
               and measurements["spikes.up_over_body"] >= 0.10
               and measurements["spikes.down_over_body"] >= 0.10,
               [
                   measurements["spike_count"],
                   measurements["spikes.up_over_body"],
                   measurements["spikes.down_over_body"],
               ],
               ">= 18 and protrusion both >= 0.10")
    elif species == "octopus":
        _check(checks, "eight-arms", measurements["arm_count"] == 8,
               measurements["arm_count"], "== 8")
        _check(checks, "arms-below-mantle",
               measurements["arms.down_over_body"] >= 0.10,
               measurements["arms.down_over_body"], ">= 0.10 body height")
        _check(checks, "round-mantle",
               measurements["body_aspect"] <= 1.15,
               measurements["body_aspect"], "<= 1.15")
    elif species == "oarfish":
        _check(checks, "ribbon-body",
               measurements["body_aspect"] >= 3.2,
               measurements["body_aspect"], ">= 3.2")
        _check(checks, "wavy-centerline",
               measurements["centerline_variation_over_length"] >= 0.10,
               measurements["centerline_variation_over_length"], ">= 0.10")
        _check(checks, "long-dorsal-crest",
               measurements["dorsal-crest.span_over_body"] >= 0.80,
               measurements["dorsal-crest.span_over_body"],
               ">= 0.80 body span")
    elif species == "whale":
        _check(checks, "stocky-long-body",
               measurements["body_aspect"] >= 3.2,
               measurements["body_aspect"], ">= 3.2")
        _check(checks, "broad-fluke",
               measurements["tail-fluke.span_over_body_depth"] >= 1.0,
               measurements["tail-fluke.span_over_body_depth"],
               ">= 1.0 body depth")
        _check(checks, "long-pectoral-fin",
               measurements["pectoral-fin.span_over_body_height"] >= 0.70,
               measurements["pectoral-fin.span_over_body_height"],
               ">= 0.70 body height")
    elif species == "blue_whale":
        _check(checks, "blue-ribbon-body",
               measurements["body_aspect"] >= 4.2,
               measurements["body_aspect"], ">= 4.2")
        _check(checks, "blue-wide-fluke",
               measurements["tail-fluke.span_over_body_depth"] >= 1.15,
               measurements["tail-fluke.span_over_body_depth"],
               ">= 1.15 body depth")
        _check(checks, "small-swept-fin",
               measurements["dorsal-fin.span_over_body_height"] <= 0.55,
               measurements["dorsal-fin.span_over_body_height"],
               "<= 0.55 body height")
    elif species == "jellyfish":
        _check(checks, "eight-tentacles",
               measurements["tentacle_count"] == 8,
               measurements["tentacle_count"], "== 8")
        _check(checks, "oral-arms",
               measurements["oral_arm_count"] >= 4,
               measurements["oral_arm_count"], ">= 4")
        _check(checks, "pendant-tentacles",
               measurements["tentacles.down_over_body"] >= 0.60,
               measurements["tentacles.down_over_body"],
               ">= 0.60 body height")
        _check(checks, "wide-bell",
               measurements["body_aspect"] <= 1.20,
               measurements["body_aspect"], "<= 1.20")
    elif species == "ray":
        _check(checks, "flat-disc",
               measurements["body_depth_over_length"] <= 0.24,
               measurements["body_depth_over_length"], "<= 0.24")
        _check(checks, "broad-wings",
               measurements["wings.span_over_body_width"] >= 1.35,
               measurements["wings.span_over_body_width"],
               ">= 1.35 body width")
        _check(checks, "whip-tail",
               measurements["tail.extension_over_body_width"] >= 1.20,
               measurements["tail.extension_over_body_width"],
               ">= 1.20 body width")
    elif species == "tuna":
        _check(checks, "streamlined-body",
               measurements["body_aspect"] >= 2.5,
               measurements["body_aspect"], ">= 2.5")
        _check(checks, "swept-dorsal",
               measurements["dorsal-fin.up_over_body"] >= 0.15,
               measurements["dorsal-fin.up_over_body"],
               ">= 0.15 body height")
        _check(checks, "crescent-tail",
               measurements["tail-fin.span_over_body_height"] >= 0.75,
               measurements["tail-fin.span_over_body_height"],
               ">= 0.75 body height")
    elif species == "grouper":
        _check(checks, "heavy-body",
               1.20 <= measurements["body_aspect"] <= 1.85,
               measurements["body_aspect"], "1.20..1.85")
        _check(checks, "wide-mouth",
               measurements["jaw.down_over_body"] >= 0.04,
               measurements["jaw.down_over_body"],
               ">= 0.04 body height")
        _check(checks, "rounded-dorsal",
               measurements["dorsal-fin.up_over_body"] >= 0.16,
               measurements["dorsal-fin.up_over_body"],
               ">= 0.16 body height")
    elif species == "angel":
        _check(checks, "compressed-diamond",
               measurements["body_aspect"] <= 1.15,
               measurements["body_aspect"], "<= 1.15")
        _check(checks, "tall-dorsal",
               measurements["dorsal-fin.up_over_body"] >= 0.18,
               measurements["dorsal-fin.up_over_body"],
               ">= 0.18 body height")
        _check(checks, "deep-anal",
               measurements["anal-fin.down_over_body"] >= 0.18,
               measurements["anal-fin.down_over_body"],
               ">= 0.18 body height")
        _check(checks, "warning-bands",
               measurements["body_bands.span_over_body"] >= 0.35,
               measurements["body_bands.span_over_body"],
               ">= 0.35 body span")
    elif species == "mandarin":
        _check(checks, "compact-body",
               1.00 <= measurements["body_aspect"] <= 1.60,
               measurements["body_aspect"], "1.00..1.60")
        _check(checks, "six-dorsal-rays",
               measurements["dorsal_ray_count"] == 6,
               measurements["dorsal_ray_count"], "== 6")
        _check(checks, "fan-fin",
               measurements["pectoral-fan.span_over_body_height"] >= 1.2,
               measurements["pectoral-fan.span_over_body_height"],
               ">= 1.2 body height")
        _check(checks, "ornate-bands",
               measurements["warning-bands.span_over_body"] >= 0.30,
               measurements["warning-bands.span_over_body"],
               ">= 0.30 body span")
    elif species in {"minnow", "sardine", "glassfish"}:
        _check(checks, "slender-school-body",
               measurements["body_aspect"] >= 2.20,
               measurements["body_aspect"], ">= 2.20")
        _check(checks, "school-tail",
               measurements["tail-fin.span_over_body_height"] >= 0.40,
               measurements["tail-fin.span_over_body_height"],
               ">= 0.40 body height")


def evaluate(asset):
    """Return a machine-readable species identity report for one asset."""
    graph = asset.document["semantic_graph"]
    checks = []
    present = {part["id"] for part in graph["parts"]}
    required = _REQUIRED_PARTS[asset.species]
    missing = required - present
    _check(checks, "semantic-parts", not missing, sorted(present), sorted(required))
    measurements = _measurements(graph)
    _species_checks(asset.species, measurements, checks)
    return {
        "format": FORMAT,
        "species": asset.species,
        "lod": asset.lod,
        "passed": all(item["passed"] for item in checks),
        "missing_parts": sorted(missing),
        "measurements": {
            key: round(value, 4) if isinstance(value, float) else value
            for key, value in measurements.items()
        },
        "checks": checks,
    }


def enforce(asset):
    report = evaluate(asset)
    if not report["passed"]:
        failures = [
            item["id"] for item in report["checks"] if not item["passed"]
        ]
        raise ValueError(
            f"{asset.species}/{asset.lod} 物种身份门禁失败: {failures}"
        )
    return asset, report
