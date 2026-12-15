#!/usr/bin/env python3
"""
NexusDistributed - Reputation Management
Tracks and displays contributor reputation signals.
"""

import json
import sys
from pathlib import Path


def load_json(path):
    with open(path) as f:
        return json.load(f)


def display_status():
    config_path = Path(__file__).parent.parent / ".nexus" / "config.json"
    if not config_path.exists():
        print("No configuration found. Run initialize.py first.")
        return

    config = load_json(config_path)
    results_path = Path(__file__).parent.parent / "tasks" / "results.json"
    results = load_json(results_path) if results_path.exists() else []

    signal = config["reputation"]["current_signal"]
    verified = config["reputation"]["verified_count"]
    machine_id = config["machine_id"]

    # Determine tier
    if signal >= 2.0:
        tier = "TRUSTED NODE (can create tasks)"
    elif signal >= 1.0:
        tier = "SENIOR NODE (all tasks)"
    elif signal >= 0.5:
        tier = "ESTABLISHED NODE (most tasks)"
    else:
        tier = "NEW NODE (basic tasks only)"

    print(f"""
╔══════════════════════════════════════════╗
║       NexusDistributed - Reputation       ║
╠══════════════════════════════════════════╣
║  Machine:       {machine_id[:12]}...          ║
║  Signal:        {signal}               ║
║  Verified:      {verified} results               ║
║  Tier:          {tier}            ║
╠══════════════════════════════════════════╣
║  0.0 - NEW NODE: basic tasks              ║
║  0.5 - ESTABLISHED: 3+ verified results   ║
║  1.0 - SENIOR: 10+ verified results       ║
║  2.0 - TRUSTED: can create tasks          ║
╚══════════════════════════════════════════╝
""")

    # Show recent results
    if results:
        recent = results[-5:]
        print(f"Recent results ({len(recent)} of {len(results)} total):")
        for r in recent:
            status = "OK" if r.get("success") else "FAIL"
            print(f"  [{status}] {r.get('task_id', 'unknown')}: {r.get('timestamp', '')[:19]}")


if __name__ == "__main__":
    display_status()
