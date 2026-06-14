#!/usr/bin/env python3
"""
Lightning AI Studio Automation

Programmatically start/stop a Lightning Studio with GPU and run
the Erdos-Straus hot corridor sieve (sieve_l40s_hot_corridor.py).

Usage:
    export LIGHTNING_API_TOKEN="your_api_token_here"
    python lightning_studio_automation.py --gpu l40s --command "python sieve_l40s_hot_corridor.py survivors.txt --threads 8"

Requirements:
    - requests (in requirements.txt)
    - A valid Lightning AI API token (not the litai LLM SDK)
"""
import os
import sys
import time
import json
import logging
import argparse
from typing import Optional

import requests

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration (adjust these endpoints per Lightning AI platform version)
# ---------------------------------------------------------------------------
LIGHTNING_API_BASE = os.environ.get(
    "LIGHTNING_API_BASE", "https://studio.lightning.ai/api/v1"
)
LIGHTNING_API_TOKEN = os.environ.get("LIGHTNING_API_TOKEN", "")
DEFAULT_GPU_TYPE = "l40s"  # or "a100"
DEFAULT_STUDIO_NAME = "erdos-sieve-runner"
DEFAULT_SLEEP_CHECK = 30  # seconds between status checks


# ---------------------------------------------------------------------------
# Helper: headers for all API calls
# ---------------------------------------------------------------------------
def _headers() -> dict:
    if not LIGHTNING_API_TOKEN:
        raise RuntimeError(
            "LIGHTNING_API_TOKEN environment variable not set. "
            "Get your token from https://lightning.ai/settings/account"
        )
    return {
        "Authorization": f"Bearer {LIGHTNING_API_TOKEN}",
        "Content-Type": "application/json",
    }


# ---------------------------------------------------------------------------
# Studio lifecycle helpers
# ---------------------------------------------------------------------------
def list_studios() -> list:
    """Return list of existing studios (id, name, status)."""
    url = f"{LIGHTNING_API_BASE}/studios"
    resp = requests.get(url, headers=_headers(), timeout=30)
    resp.raise_for_status()
    data = resp.json()
    log.info("Found %d existing studios", len(data))
    return data


def get_studio_by_name(name: str) -> Optional[dict]:
    """Find a studio by name, return its info dict or None."""
    studios = list_studios()
    for s in studios:
        if s.get("name") == name:
            return s
    return None


def create_studio(
    name: str = DEFAULT_STUDIO_NAME,
    gpu_type: str = DEFAULT_GPU_TYPE,
    gpu_count: int = 1,
    disk_size_gb: int = 50,
) -> dict:
    """Create a new Lightning Studio with the given GPU.

    Note: Actual API fields may differ; check Lightning AI documentation.
    This implementation is a best-effort template.
    """
    url = f"{LIGHTNING_API_BASE}/studios"
    payload = {
        "name": name,
        "machine_type": gpu_type,          # "l40s" or "a100"
        "gpu_count": gpu_count,
        "disk_size_gb": disk_size_gb,
        "image": "pytorch/pytorch:latest",  # or a custom Docker image
    }
    log.info("Creating studio '%s' with GPU: %s x%d ...", name, gpu_type, gpu_count)
    resp = requests.post(url, json=payload, headers=_headers(), timeout=60)
    # Handle possible 409 (already exists) or 201
    if resp.status_code == 409:
        log.warning("Studio '%s' already exists, retrieving its info.", name)
        existing = get_studio_by_name(name)
        if existing is None:
            raise RuntimeError("Studio claimed to exist but not found by name.")
        return existing
    resp.raise_for_status()
    new_studio = resp.json()
    log.info("Created studio: id=%s, status=%s", new_studio.get("id"), new_studio.get("status"))
    return new_studio


def get_studio_status(studio_id: str) -> str:
    """Return current status string (e.g., 'running', 'stopped', 'starting')."""
    url = f"{LIGHTNING_API_BASE}/studios/{studio_id}"
    resp = requests.get(url, headers=_headers(), timeout=30)
    resp.raise_for_status()
    return resp.json().get("status", "unknown")


def start_studio(studio_id: str) -> bool:
    """Start a stopped studio. Return True if started successfully."""
    url = f"{LIGHTNING_API_BASE}/studios/{studio_id}/start"
    log.info("Starting studio %s ...", studio_id)
    resp = requests.post(url, headers=_headers(), timeout=60)
    if resp.status_code in (200, 202, 204):
        log.info("Studio start triggered.")
        return True
    log.error("Failed to start studio: HTTP %d - %s", resp.status_code, resp.text)
    return False


def stop_studio(studio_id: str) -> bool:
    """Stop a running studio. Return True if stop initiated."""
    url = f"{LIGHTNING_API_BASE}/studios/{studio_id}/stop"
    log.info("Stopping studio %s ...", studio_id)
    resp = requests.post(url, headers=_headers(), timeout=60)
    if resp.status_code in (200, 202, 204):
        log.info("Studio stop triggered.")
        return True
    log.error("Failed to stop studio: HTTP %d - %s", resp.status_code, resp.text)
    return False


def wait_for_status(studio_id: str, target_status: str, interval: int = DEFAULT_SLEEP_CHECK, timeout: int = 600):
    """Poll studio status until it reaches target_status or timeout expires."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = get_studio_status(studio_id)
        log.info("  Studio status: %s", status)
        if status == target_status:
            return True
        if status in ("error", "failed"):
            raise RuntimeError(f"Studio entered error status: {status}")
        time.sleep(interval)
    raise TimeoutError(f"Studio did not reach '{target_status}' within {timeout}s")


def run_command(studio_id: str, command: str) -> dict:
    """Execute a shell command inside the studio and return result.

    The API may require an execute endpoint, or you can use SSH.
    Here we assume a generic '/execute' endpoint.
    Replace with actual execution method (e.g., Jupyter API, SSH, or custom agent).
    """
    url = f"{LIGHTNING_API_BASE}/studios/{studio_id}/execute"
    payload = {
        "command": command,
        "timeout": 3600,  # seconds before forced termination
        "workdir": "/app",  # match Dockerfile WORKDIR
    }
    log.info("Running command: %s", command)
    resp = requests.post(url, json=payload, headers=_headers(), timeout=3600)
    resp.raise_for_status()
    result = resp.json()
    log.info("Command finished. Exit code: %s", result.get("exit_code"))
    return result


# ---------------------------------------------------------------------------
# Orchestrated workflow
# ---------------------------------------------------------------------------
def run_sieve_on_lightning(
    gpu_type: str = DEFAULT_GPU_TYPE,
    command: str = "python sieve_l40s_hot_corridor.py survivors.txt --threads 8",
    studio_name: str = DEFAULT_STUDIO_NAME,
    auto_stop: bool = True,
    wait_for_completion: bool = True,
):
    """High-level function: ensure studio exists and is running,
    run the sieve command, and optionally stop the studio.
    """
    # 1. Get or create studio
    studio = get_studio_by_name(studio_name)
    if studio is None:
        studio = create_studio(name=studio_name, gpu_type=gpu_type)
    studio_id = studio["id"]

    # 2. Start if not already running
    status = get_studio_status(studio_id)
    if status in ("stopped", "stopping"):
        start_studio(studio_id)
        log.info("Waiting for studio to become 'running' ...")
        wait_for_status(studio_id, "running")
    elif status == "running":
        log.info("Studio already running.")
    else:
        log.warning("Unexpected studio status: %s. Attempting to start anyway.", status)
        start_studio(studio_id)
        wait_for_status(studio_id, "running")

    # 3. Run the sieve command
    result = run_command(studio_id, command)

    exit_code = result.get("exit_code", -1)
    if exit_code != 0:
        log.error("Sieve command failed with exit code %d", exit_code)
        log.error("Stderr: %s", result.get("stderr", ""))
    else:
        log.info("Sieve completed successfully.")

    # 4. Stop studio if requested
    if auto_stop:
        stop_studio(studio_id)
        log.info("Waiting for studio to stop ...")
        wait_for_status(studio_id, "stopped", timeout=300)
        log.info("Studio stopped. GPU resources released.")

    return result


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Automate Lightning Studio GPU sieve")
    parser.add_argument(
        "--gpu",
        default=DEFAULT_GPU_TYPE,
        choices=["l40s", "a100"],
        help="GPU type to use (default: %(default)s)",
    )
    parser.add_argument(
        "--command",
        default="python sieve_l40s_hot_corridor.py survivors.txt --threads 8",
        help="Command to run inside studio (default: %(default)s)",
    )
    parser.add_argument(
        "--studio-name",
        default=DEFAULT_STUDIO_NAME,
        help="Name of the Lightning Studio (default: %(default)s)",
    )
    parser.add_argument(
        "--no-stop",
        action="store_true",
        help="Do NOT stop the studio after sieve completes (keep for manual inspection)",
    )
    parser.add_argument(
        "--skip-wait",
        action="store_true",
        help="Do NOT wait for command completion (launch and forget)",
    )
    args = parser.parse_args()

    # Validate token presence early
    if not LIGHTNING_API_TOKEN:
        print("ERROR: LIGHTNING_API_TOKEN environment variable is required.")
        sys.exit(1)

    try:
        run_sieve_on_lightning(
            gpu_type=args.gpu,
            command=args.command,
            studio_name=args.studio_name,
            auto_stop=not args.no_stop,
            wait_for_completion=not args.skip_wait,
        )
    except Exception as e:
        log.exception("Automation failed: %s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
