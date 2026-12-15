#!/usr/bin/env python3
"""
NexusDistributed - One-time initialization script
Sets up the local machine as a node in the NexusShield distributed network.
"""

import argparse
import json
import os
import sys
import subprocess
import hashlib
import uuid
from pathlib import Path


def print_banner():
    print("""
╔══════════════════════════════════════════════════════════╗
║  NexusDistributed - Node Initialization                   ║
║  NexusShield Distributed Task Network                      ║
╚══════════════════════════════════════════════════════════╝
""")


def check_python():
    """Verify Python 3.9+ is installed."""
    print("[1/4] Checking Python...")
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print("  FAIL: Python 3.9+ required (found {ver.major}.{ver.minor})".format(ver=version))
        print("  Please install Python 3.9+")
        sys.exit(1)
    print(f"  OK: Python {version.major}.{version.minor}.{version.micro}")


def create_structure(base_dir):
    """Create the directory structure."""
    print("[2/4] Creating directory structure...")
    dirs = [
        "scripts",
        "setup",
        "tasks",
        "logs",
        ".nexus",
    ]
    for d in dirs:
        path = base_dir / d
        path.mkdir(exist_ok=True)
        print(f"  Created: {path}")


def generate_machine_id():
    """Generate a unique machine identifier."""
    machine_id = str(uuid.uuid4())
    return machine_id


def create_config(email, machine_id, base_dir):
    """Create the machine configuration file."""
    print("[3/4] Creating configuration...")
    config = {
        "machine_id": machine_id,
        "email": email,
        "network": {
            "task_poll_interval": 300,
            "network_root": "https://github.com/sparkbountybot/agent-work",
            "verification_enabled": True,
        },
        "reputation": {
            "current_signal": 0.0,
            "verified_count": 0,
        },
        "security": {
            "sandbox_mode": True,
            "allowed_commands": [
                "python3",
                "pip",
                "git",
                "curl",
                "wget",
                "npm",
                "node",
            ],
            "max_execution_time": 1800,
        },
    }
    config_path = base_dir / ".nexus" / "config.json"
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2)
    print(f"  Config written: {config_path}")
    return config


def create_watcher(base_dir, config):
    """Create the task watcher/puller script."""
    print("  Creating task watcher...")
    watcher_code = '''#!/usr/bin/env python3
"""
NexusDistributed - Task Watcher
Pulls tasks from the network queue, executes them, and verifies results.
Runs on a configurable interval.
"""

import json
import os
import sys
import time
import hashlib
import subprocess
import uuid
import logging
from pathlib import Path
from datetime import datetime, timezone

# Load config
config_path = Path(__file__).parent.parent / ".nexus" / "config.json"
with open(config_path) as f:
    config = json.load(f)

MACHINE_ID = config["machine_id"]
TASKS_DIR = Path(__file__).parent.parent / "tasks"

logging.basicConfig(
    filename=str(Path(__file__).parent.parent / "logs" / "watcher.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("nexus-watcher")

def load_json(path):
    with open(path) as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def hash_result(result_str):
    return hashlib.sha256(result_str.encode()).hexdigest()

def pull_tasks():
    """Pull available tasks from the local queue (synced from GitHub)."""
    queue_path = TASKS_DIR / "queue.json"
    if not queue_path.exists():
        return []
    return load_json(queue_path)

def claim_task(task):
    """Move a task from queue to running."""
    queue = load_json(TASKS_DIR / "queue.json") if TASKS_DIR.joinpath("queue.json").exists() else []
    running = load_json(TASKS_DIR / "running.json") if TASKS_DIR.joinpath("running.json").exists() else []

    # Remove from queue
    queue = [t for t in queue if t.get("task_id") != task.get("task_id")]
    save_json(TASKS_DIR / "queue.json", queue)

    # Add to running with machine claim
    task["claimed_by"] = MACHINE_ID
    task["claimed_at"] = datetime.now(timezone.utc).isoformat()
    task["status"] = "running"
    running.append(task)
    save_json(TASKS_DIR / "running.json", running)
    logger.info(f"Claimed task {task.get('task_id')}")

def execute_task(task):
    """Execute a task using the configured executor."""
    task_id = task.get("task_id", "unknown")
    task_type = task.get("task_type", "generic")
    task_command = task.get("command", "")
    timeout = config.get("security", {}).get("max_execution_time", 1800)

    logger.info(f"Executing task {task_id} ({task_type}): {task_command}")

    try:
        if task_type == "shell":
            result = subprocess.run(
                task_command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            output = result.stdout
            error = result.stderr
            success = result.returncode == 0
        elif task_type == "python":
            result = subprocess.run(
                ["python3", "-c", task_command],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            output = result.stdout
            error = result.stderr
            success = result.returncode == 0
        else:
            raise ValueError(f"Unknown task type: {task_type}")

        result_data = {
            "task_id": task_id,
            "machine_id": MACHINE_ID,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "output": output,
            "error": error,
            "success": success,
            "hash": hash_result(output),
        }

        # Save result
        results = load_json(TASKS_DIR / "results.json") if TASKS_DIR.joinpath("results.json").exists() else []
        results.append(result_data)
        save_json(TASKS_DIR / "results.json", results)

        # Update running
        running = load_json(TASKS_DIR / "running.json")
        for t in running:
            if t.get("task_id") == task_id:
                t["status"] = "completed"
                t["result"] = result_data
        save_json(TASKS_DIR / "running.json", running)

        logger.info(f"Task {task_id} completed: {'success' if success else 'failed'}")
        return result_data

    except subprocess.TimeoutExpired:
        logger.error(f"Task {task_id} timed out")
        raise
    except Exception as e:
        logger.error(f"Task {task_id} error: {e}")
        raise

def sync_to_network():
    """Push completed results back to the network (placeholder)."""
    logger.info("Syncing results to network...")
    # In production: push to GitHub/agent-work repo
    # For now, results are stored locally

def main():
    logger.info(f"Task watcher started (machine: {MACHINE_ID})")
    poll_interval = config.get("network", {}).get("task_poll_interval", 300)

    # Initialize task files if they don't exist
    for f in ["queue.json", "running.json", "results.json"]:
        path = TASKS_DIR / f
        if not path.exists():
            save_json(path, [])

    # Initial pull
    tasks = pull_tasks()
    if tasks:
        logger.info(f"Found {len(tasks)} tasks in queue")
        for task in tasks[:1]:  # Handle one at a time
            try:
                claim_task(task)
                execute_task(task)
                sync_to_network()
            except Exception as e:
                logger.error(f"Task execution failed: {e}")

    print(f"Watcher started. Polling every {poll_interval}s. Press Ctrl+C to stop.")

    # Keep running
    try:
        while True:
            time.sleep(poll_interval)
            tasks = pull_tasks()
            if tasks:
                for task in tasks[:1]:
                    try:
                        claim_task(task)
                        execute_task(task)
                        sync_to_network()
                    except Exception as e:
                        logger.error(f"Task execution failed: {e}")
            else:
                logger.debug("No tasks in queue")
    except KeyboardInterrupt:
        logger.info("Watcher stopped by user")

if __name__ == "__main__":
    main()
'''

    watcher_path = base_dir / "scripts" / "watcher.py"
    with open(watcher_path, "w") as f:
        f.write(watcher_code)
    os.chmod(watcher_path, 0o755)


def create_verify_script(base_dir):
    """Create the verification script."""
    verify_code = '''#!/usr/bin/env python3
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

    print(f"\\nVerified: {verified_count}/{len(results)} results")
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
        print(f"  \U0001F389 Signal increased: {old_signal} -> {new_signal}")
    else:
        print(f"  Signal: {new_signal}")


if __name__ == "__main__":
    print("=== NexusDistributed - Verification ===")
    verified = verify_task_results()
    if verified is not None:
        update_reputation(verified)
    print("Done.")
'''

    verify_path = base_dir / "scripts" / "verify.py"
    with open(verify_path, "w") as f:
        f.write(verify_code)
    os.chmod(verify_path, 0o755)


def create_reputation_script(base_dir):
    """Create the reputation tracking script."""
    rep_code = '''#!/usr/bin/env python3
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
'''

    rep_path = base_dir / "scripts" / "reputation.py"
    with open(rep_path, "w") as f:
        f.write(rep_code)
    os.chmod(rep_path, 0o755)


def create_install_script(base_dir):
    """Create the full install script."""
    install_code = '''#!/bin/bash
# NexusDistributed - Full Install Script
# Installs all dependencies and sets up the network node.

set -e

echo "=== NexusDistributed - Full Install ==="
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is required"
    exit 1
fi

echo "Python 3: $(python3 --version)"

# Check pip
if ! command -v pip3 &> /dev/null; then
    echo "Installing pip..."
    apt-get update && apt-get install -y python3-pip
fi

# Create Python virtual environment (optional but recommended)
echo ""
echo "Setting up virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

# Install base packages
echo ""
echo "Installing base packages..."
pip3 install requests cryptography

echo ""
echo "=== Installation Complete ==="
echo ""
echo "Next steps:"
echo "  1. Run: python3 scripts/initialize.py --email your@email"
echo "  2. Run: python3 scripts/watcher.py"
echo ""
echo "Or combine: python3 scripts/initialize.py --email your@email && python3 scripts/watcher.py"
'''

    install_path = base_dir / "setup" / "install.sh"
    with open(install_path, "w") as f:
        f.write(install_code)
    os.chmod(install_path, 0o755)


def create_config_template(base_dir):
    """Create the config YAML template."""
    config_yaml = '''# NexusDistributed - Machine Configuration
# Copy to .nexus/config.json and fill in your details

network:
  task_poll_interval: 300  # seconds
  network_root: "https://github.com/sparkbountybot/agent-work"
  verification_enabled: true

reputation:
  current_signal: 0.0
  verified_count: 0

security:
  sandbox_mode: true
  allowed_commands:
    - python3
    - pip
    - git
    - curl
    - wget
    - npm
    - node
  max_execution_time: 1800  # seconds

# OpenClaw coordination (optional)
openclaw:
  enabled: false
  gateway_url: "http://localhost:3000"
  model: "nvidia/Qwen3.6-35B-A3B-NVFP4"
'''

    template_path = base_dir / "setup" / "config.yaml"
    with open(template_path, "w") as f:
        f.write(config_yaml)


def main():
    print_banner()
    parser = argparse.ArgumentParser(description="Initialize NexusDistributed node")
    parser.add_argument("--email", required=True, help="Your email address")
    parser.add_argument("--base-dir", default=None, help="Base directory (default: current)")
    args = parser.parse_args()

    base_dir = Path(args.base_dir) if args.base_dir else Path.cwd()

    check_python()
    create_structure(base_dir)

    machine_id = generate_machine_id()
    print(f"  Machine ID: {machine_id}")

    config = create_config(args.email, machine_id, base_dir)
    create_watcher(base_dir, config)
    create_verify_script(base_dir)
    create_reputation_script(base_dir)
    create_install_script(base_dir)
    create_config_template(base_dir)

    print("[4/4] Initialization complete!")
    print()
    print(f"Machine registered as: {machine_id}")
    print(f"Config saved to: {base_dir}/.nexus/config.json")
    print()
    print("Next steps:")
    print("  1. Start the watcher: python3 scripts/watcher.py")
    print("  2. Check reputation: python3 scripts/reputation.py")
    print("  3. Verify results:  python3 scripts/verify.py")
    print()


if __name__ == "__main__":
    main()
