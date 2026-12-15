#!/usr/bin/env python3
"""
NexusDistributed - Task Verification
Verifies results by checking output hashes and running validation checks.
"""

import json
import hashlib
import sys
from pathlib import Path


def load_json(path):
    with open(path) as f:
        return json.load(f)


def hash_result(result_str):
    return hashlib.sha256(result_str.encode()).hexdigest()


def verify_task_results():
    """Verify all completed task results."""
    results_path = Path(__file__).parent.parent / "tasks" / "results.json"
    if not results_path.exists():
        print("No results to verify.")
        return

    results = load_json(results_path)
    verified_count = 0

    for result in results:
        if not result.get("success"):
            print(f"  [SKIP] Task {result['task_id']}: not successful")
            continue

        # Verify hash
        expected_hash = hash_result(result.get("output", ""))
        actual_hash = result.get("hash", "")

        if expected_hash == actual_hash:
            print(f"  [OK]   Task {result['task_id']}: verified (hash match)")
            verified_count += 1
        else:
            print(f"  [FAIL] Task {result['task_id']}: hash mismatch!")

    print(f"\nVerified: {verified_count}/{len(results)} results")
    return verified_count


def update_reputation(verified_count):
    """Update reputation based on verified results."""
    config_path = Path(__file__).parent.parent / ".nexus" / "config.json"
    with open(config_path) as f:
        config = json.load(f)

    current = config["reputation"]["current_signal"]
    old_signal = current

    # Reputation tiers
    if verified_count >= 10:
        new_signal = 1.0
    elif verified_count >= 3:
        new_signal = 0.5
    else:
        new_signal = 0.0

    config["reputation"]["current_signal"] = new_signal
    config["reputation"]["verified_count"] = verified_count

    with open(config_path, "w") as f:
        json.dump(config, f, indent=2)

    if new_signal > old_signal:
        print(f"  🎉 Signal increased: {old_signal} -> {new_signal}")
    else:
        print(f"  Signal: {new_signal}")


if __name__ == "__main__":
    print("=== NexusDistributed - Verification ===")
    verified = verify_task_results()
    if verified is not None:
        update_reputation(verified)
    print("Done.")
