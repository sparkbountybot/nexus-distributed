#!/usr/bin/env python3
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
