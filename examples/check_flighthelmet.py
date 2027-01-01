"""Check a local checkout of the pinned, CC0 Flight Helmet source.

No downloads are performed. Obtain the source as documented in
docs/gltf-inventory.md, then pass its FlightHelmet.gltf path.
"""
import argparse
import json
from pathlib import Path

from forge.gltf_inventory import inventory


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asset", type=Path)
    parser.add_argument("--asset-root", type=Path)
    args = parser.parse_args(argv)
    expected = json.loads((Path(__file__).resolve().parents[1] / "benchmarks/flighthelmet-source.json").read_text())
    actual = inventory(args.asset, args.asset_root)
    checks = {"source_hash": actual["source"]["sha256"] == expected["source_sha256"],
              "inventory_hash": actual["inventory_sha256"] == expected["inventory_sha256"],
              "delivery_bytes": actual["unique_delivery_bytes"] == expected["unique_delivery_bytes"],
              "core_resources": actual["core_resources_complete"]}
    print(json.dumps({"fixture": expected["name"], "checks": checks,
                      "passed": all(checks.values()), "scope": expected["scope"]}, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
