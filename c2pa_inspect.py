#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.10"
# dependencies = ["c2pa-python==0.37.6"]
# ///
"""Validate C2PA manifests and summarize provenance and AI-related assertions."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

import c2pa

DEFAULT_TRUST_ANCHORS = "https://contentcredentials.org/trust/anchors.pem"


def _trust_settings(args: argparse.Namespace) -> c2pa.Settings | None:
    if args.no_trust:
        return None
    if args.trust_anchors:
        anchors = Path(args.trust_anchors).read_text(encoding="utf-8")
    else:
        with urllib.request.urlopen(DEFAULT_TRUST_ANCHORS, timeout=15) as response:
            anchors = response.read().decode("utf-8")
    return c2pa.Settings.from_dict(
        {
            "verify": {"verify_cert_anchors": True},
            "trust": {"trust_anchors": anchors},
        }
    )


def _validation_entries(report: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    entries: list[tuple[str, dict[str, Any]]] = []
    results = report.get("validation_results", {})
    for manifest_result in results.values():
        if not isinstance(manifest_result, dict):
            continue
        for severity in ("failure", "informational", "success"):
            for item in manifest_result.get(severity, []):
                entries.append((severity, item))
    return entries


def _actions(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    store = manifest.get("assertion_store", {})
    actions: list[dict[str, Any]] = []
    for label, assertion in store.items():
        if not label.startswith("c2pa.actions") or not isinstance(assertion, dict):
            continue
        actions.extend(
            item for item in assertion.get("actions", []) if isinstance(item, dict)
        )
    return actions


def summarize(path: Path, report: dict[str, Any]) -> None:
    active_label = report.get("active_manifest")
    manifests = report.get("manifests", {})
    active = manifests.get(active_label, {}) if active_label else {}
    claim = active.get("claim", {})
    signature = active.get("signature", {})
    entries = _validation_entries(report)
    codes = {item.get("code", "") for _, item in entries}
    trusted = "signingCredential.trusted" in codes
    explicitly_untrusted = "signingCredential.untrusted" in codes

    print(path)
    print(f"  validation state: {report.get('validation_state', 'unknown')}")
    print(
        "  signer trust: "
        + ("trusted" if trusted else "untrusted" if explicitly_untrusted else "not established")
    )
    print(f"  active manifest: {active_label or 'none'}")
    print(f"  claim generator: {claim.get('claim_generator', 'unknown')}")
    if signature:
        print(
            "  signature: "
            f"{signature.get('alg', 'unknown')} "
            f"issuer={signature.get('issuer', 'unknown')!r} "
            f"subject={signature.get('common_name', 'unknown')!r} "
            f"time={signature.get('time', 'unknown')}"
        )

    actions = _actions(active)
    if not actions:
        print("  actions: none")
    for action in actions:
        source_type = str(action.get("digitalSourceType", ""))
        ai_marker = (
            " [trained-AI assertion]"
            if "trainedAlgorithmicMedia" in source_type
            else ""
        )
        print(
            "  action: "
            f"{action.get('action', 'unknown')} "
            f"source={source_type or 'unspecified'} "
            f"agent={action.get('softwareAgent', 'unspecified')!r}{ai_marker}"
        )

    problems = [
        (severity, item)
        for severity, item in entries
        if severity in {"failure", "informational"}
    ]
    if not problems:
        print("  validation findings: none")
    for severity, item in problems:
        print(
            f"  {severity}: {item.get('code', 'unknown')} - "
            f"{item.get('explanation', '')}"
        )


def inspect(path: Path, args: argparse.Namespace) -> bool:
    try:
        settings = _trust_settings(args)
        context = c2pa.Context(settings) if settings else c2pa.Context()
        with context, c2pa.Reader(str(path), context=context) as reader:
            report = json.loads(reader.detailed_json())
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            summarize(path, report)
        failures = [
            item
            for severity, item in _validation_entries(report)
            if severity == "failure"
        ]
        if args.no_trust:
            failures = [
                item
                for item in failures
                if item.get("code") != "signingCredential.untrusted"
            ]
        return not failures
    except (c2pa.C2paError, json.JSONDecodeError, OSError) as error:
        print(f"{path}\n  C2PA inspection failed: {error}", file=sys.stderr)
        return False


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("assets", nargs="+", type=Path)
    result.add_argument("--json", action="store_true", help="print full SDK report")
    result.add_argument(
        "--no-trust",
        action="store_true",
        help="validate structure and bindings without the official trust list",
    )
    result.add_argument("--trust-anchors", help="use a PEM trust-anchor file")
    return result


def main() -> int:
    args = parser().parse_args()
    results = [inspect(path, args) for path in args.assets]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
