#!/usr/bin/env python3
"""Offline reference scorer for programmatic-ads product selection.

Inputs must be PRE-NORMALIZED: every feature is already a number from 0 to 1,
scaled upstream with frozen reference scales. This script does not normalize
features. It makes no network calls and performs no Treasure Data reads or
writes. It only reads --input and --policy and creates a new --output file.

Scores are unitless weighted averages used for ranking and thresholds. They are
not probabilities and make no claim of sales or ad uplift.

Rules per objective:
  - A missing or None component gives score None and reason insufficient_features.
    Missing components are never dropped, so the score is never reweighted.
  - Ineligible rows keep a computed score for diagnostics, get priority 0 and
    reason ineligible (insufficient_features if their score is None).
  - Eligible rows with score >= threshold are ranked by score (descending), then
    product_key (ascending). The top floor(max_priority_share * eligible_count)
    are selected. The eligible count includes rows whose score is None.
  - Other eligible rows get below_threshold or capacity_limit.
"""
import argparse
import json
import math
import re
import sys
from fractions import Fraction

NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]*")
RESERVED_FIELDS = ("eligible", "product_key")


def validate_policy(policy):
    """Raise ValueError unless policy is valid. Returns None on success."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be a JSON object")
    if not _is_text(policy.get("policy_version")):
        raise ValueError("policy_version must be a nonblank string")
    objectives = policy.get("objectives")
    if not isinstance(objectives, list) or not objectives:
        raise ValueError("objectives must be a nonempty list")
    names = set()
    for objective in objectives:
        if not isinstance(objective, dict):
            raise ValueError("each objective must be a JSON object")
        name = objective.get("name")
        if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
            raise ValueError(f"objective name must match [a-z][a-z0-9_]*, got {name!r}")
        if name in names:
            raise ValueError(f"duplicate objective name {name!r}")
        names.add(name)
        _validate_objective(objective)


def score_products(rows, policy):
    """Score rows for every objective. Returns one dict per input row, in input order.

    Each dict has product_key, <objective>_score (float or None),
    <objective>_priority (1 if selected, else 0), <objective>_reason, and
    policy_version.
    """
    validate_policy(policy)
    objectives = policy["objectives"]
    _validate_rows(rows, objectives)
    results = [{"product_key": row["product_key"]} for row in rows]
    for objective in objectives:
        name = objective["name"]
        scores = [_objective_score(row, objective) for row in rows]
        reasons = _reasons(rows, scores, objective)
        for result, score, reason in zip(results, scores, reasons):
            result[f"{name}_score"] = score
            result[f"{name}_priority"] = 1 if reason == "selected" else 0
            result[f"{name}_reason"] = reason
    for result in results:
        result["policy_version"] = policy["policy_version"]
    return results


def _validate_objective(objective):
    name = objective["name"]
    _unit_interval(objective.get("threshold"), f"{name}.threshold")
    _unit_interval(objective.get("max_priority_share"), f"{name}.max_priority_share")
    components = objective.get("components")
    if not isinstance(components, list) or not components:
        raise ValueError(f"{name}.components must be a nonempty list")
    fields = set()
    for component in components:
        if not isinstance(component, dict):
            raise ValueError(f"{name}: each component must be a JSON object")
        field = component.get("field")
        if not _is_text(field):
            raise ValueError(f"{name}: component field must be a nonblank string")
        if field in RESERVED_FIELDS or field in fields:
            raise ValueError(f"{name}: field {field!r} is reserved or duplicated")
        fields.add(field)
        weight = _finite_number(component.get("weight"), f"{name}.{field}.weight")
        if weight < 0:
            raise ValueError(f"{name}.{field}.weight must not be negative")
    weight_sum = sum(float(c["weight"]) for c in components)
    if not math.isfinite(weight_sum) or weight_sum <= 0:
        raise ValueError(f"{name}: component weights must sum to a finite value above 0")


def _validate_rows(rows, objectives):
    if not isinstance(rows, list):
        raise ValueError("rows must be a JSON array")
    fields = sorted({c["field"] for o in objectives for c in o["components"]})
    keys = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"row {index} must be a JSON object")
        key = row.get("product_key")
        if not _is_text(key):
            raise ValueError(f"row {index}: product_key must be a nonblank string")
        if key in keys:
            raise ValueError(f"duplicate product_key {key!r}")
        keys.add(key)
        if not isinstance(row.get("eligible"), bool):
            raise ValueError(f"{key!r}: eligible must be true or false")
        for field in fields:
            value = row.get(field)
            if value is not None:
                _unit_interval(value, f"{key!r}.{field}")


def _objective_score(row, objective):
    """Weighted average of the component values, or None if any component is missing."""
    components = objective["components"]
    values = [row.get(c["field"]) for c in components]
    if any(value is None for value in values):
        return None
    weight_sum = sum(float(c["weight"]) for c in components)
    total = sum(float(c["weight"]) * float(v) for c, v in zip(components, values))
    return total / weight_sum


def _reasons(rows, scores, objective):
    """One reason per row for a single objective. Priority is 1 only for 'selected'."""
    threshold = float(objective["threshold"])
    eligible_count = sum(1 for row in rows if row["eligible"])
    # Use the share as the decimal the author wrote (repr), so 0.57 * 100 is 57, not 56.
    capacity = math.floor(Fraction(repr(float(objective["max_priority_share"]))) * eligible_count)
    candidates = [
        i for i, row in enumerate(rows)
        if row["eligible"] and scores[i] is not None and scores[i] >= threshold
    ]
    candidates.sort(key=lambda i: (-scores[i], rows[i]["product_key"]))
    selected = set(candidates[:capacity])
    reasons = []
    for i, row in enumerate(rows):
        if scores[i] is None:
            reasons.append("insufficient_features")
        elif not row["eligible"]:
            reasons.append("ineligible")
        elif i in selected:
            reasons.append("selected")
        elif scores[i] < threshold:
            reasons.append("below_threshold")
        else:
            reasons.append("capacity_limit")
    return reasons


def _is_text(value):
    return isinstance(value, str) and value.strip() != ""


def _finite_number(value, label):
    """Return value as a finite float. Booleans and non-numbers are rejected."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number, got {value!r}")
    try:
        number = float(value)
    except OverflowError:
        number = math.inf
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite, got {value!r}")
    return number


def _unit_interval(value, label):
    number = _finite_number(value, label)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{label} must be between 0 and 1, got {value!r}")
    return number


def _reject_constant(token):
    raise ValueError(f"non-standard JSON constant {token} is not allowed")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle, parse_constant=_reject_constant)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Offline reference scorer for programmatic-ads product selection. "
            "Inputs must be pre-normalized: every feature is a number from 0 to 1 that was "
            "already scaled upstream with frozen reference scales; this script does not "
            "normalize. It makes no network calls and no Treasure Data writes. It reads "
            "--input and --policy and creates a new --output file; an existing output file "
            "is never overwritten. Scores are not probabilities and not uplift estimates."
        ),
    )
    parser.add_argument("--input", required=True, metavar="PATH",
                        help="JSON file holding an array of row objects with pre-normalized features")
    parser.add_argument("--policy", required=True, metavar="PATH",
                        help="JSON file holding the policy object (policy_version, objectives)")
    parser.add_argument("--output", required=True, metavar="PATH",
                        help="new JSON file to create; must not already exist")
    args = parser.parse_args(argv)
    try:
        rows = _read_json(args.input)
        policy = _read_json(args.policy)
        results = score_products(rows, policy)
        with open(args.output, "x", encoding="utf-8") as handle:
            json.dump(results, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
    except FileExistsError:
        print(f"error: refusing to overwrite existing file: {args.output}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
