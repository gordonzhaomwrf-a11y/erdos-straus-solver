#!/usr/bin/env python3
"""
Lightning AI Studio Automation Script

Programmatically starts a Lightning AI Studio, runs the hot corridor sieve
(sieve_l40s_hot_corridor.py), and stops the Studio to avoid idle costs.

Usage:
    export LIGHTNING_API_KEY="your-api-key"
    export LIGHTNING_STUDIO_ID="studio-id"
    python lightning_studio_automation.py [--command "python sieve_l40s_hot_corridor.py survivors.txt --threads 8"]

Requirements:
    requests
"""

import os
import sys
import time
import logging
import argparse
import requests
from typing import Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

# Default Lightning AI API base URL
API_BASE = "https://api.lightning.ai/v1"


def get_env_or_exit(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        log.error(f"Environment variable {key} is not set.")
        sys.exit(1)
    return value


def request_headers() -> dict:
    api_key = get_env_or_exit("LIGHTNING_API_KEY")
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def start_studio(studio_id: str) -> str:
    """Start a Lightning Studio and return its session URL."""
    url = f"{API_BASE}/studios/{studio_id}/start"
    log.info(f"Starting Studio {studio_id}...")
    resp = requests.post(url, headers=request_headers(), timeout=30)
    resp.raise_for_status()
    data = resp.json()
    session_url = data.get("url") or data.get("session_url", "")
    if not session_url:
        log.error(f"Start response does not contain a session URL: {data}")
        sys.exit(1)
    log.info(f"Studio started. Session URL: {session_url}")
    return session_url


def wait_for_studio_ready(session_url: str, timeout: int = 600) -> bool:
    """Poll the session URL until the environment is ready."""
    log.info(f"Waiting for Studio to become ready (timeout={timeout}s)...")
    deadline = time.time() + timeout
    status_url = f"{session_url}/status"  # Assumed endpoint; adjust per actual API
    while time.time() < deadline:
        try:
            resp = requests.get(status_url, headers=request_headers(), timeout=10)
            if resp.status_code == 200:
                status = resp.json().get("state", "")
                if status == "ready":
                    log.info("Studio is ready.")
                    return True
        except requests.RequestException as e:
            log.debug(f"Status check failed: {e}")
        time.sleep(10)
    log.error("Studio did not become ready within timeout.")
    return False


def run_command_in_studio(session_url: str, command: str) -> str:
    """Execute a shell command inside the running Studio and return output."""
    execute_url = f"{session_url}/execute"  # Assumed endpoint
    payload = {"command": command}
    log.info(f"Executing command: {command}")
    resp = requests.post(execute_url, headers=request_headers(), json=payload, timeout=300)
    resp.raise_for_status()
    result = resp.json()
    output = result.get("output", "") or result.get("stdout", "")
    log.info(f"Command output (first 500 chars): {output[:500]}")
    return output


def stop_studio(studio_id: str) -> None:
    """Stop a Lightning Studio to avoid incurring costs."""
    url = f"{API_BASE}/studios/{studio_id}/stop"
    log.info(f"Stopping Studio {studio_id}...")
    resp = requests.post(url, headers=request_headers(), timeout=30)
    if resp.status_code == 200:
        log.info("Studio stopped successfully.")
    else:
        log.warning(f"Stop request returned status {resp.status_code}: {resp.text}")


def main():
    parser = argparse.ArgumentParser(description="Automate Lightning AI Studio to run the hot corridor sieve.")
    parser.add_argument(
        "--command",
        default="python sieve_l40s_hot_corridor.py survivors.txt --threads 8",
        help="Command to execute inside the Studio (default: hot corridor sieve).",
    )
    parser.add_argument(
        "--studio-id",
        default=os.environ.get("LIGHTNING_STUDIO_ID"),
        help="Lightning Studio ID (or set LIGHTNING_STUDIO_ID env var).",
    )
    args = parser.parse_args()

    studio_id = args.studio_id or get_env_or_exit("LIGHTNING_STUDIO_ID")

    # 1. Start Studio
    session_url = start_studio(studio_id)

    # 2. Wait for readiness
    if not wait_for_studio_ready(session_url):
        log.error("Studio not ready, aborting.")
        stop_studio(studio_id)
        sys.exit(1)

    # 3. Execute sieve command
    try:
        output = run_command_in_studio(session_url, args.command)
        # Optionally save output to a file for later analysis
        with open("lightning_sieve_output.txt", "w") as f:
            f.write(output)
        log.info(f"Output saved to lightning_sieve_output.txt")
    except Exception as e:
        log.error(f"Command execution failed: {e}")
    finally:
        # 4. Stop Studio (always attempt to stop to avoid costs)
        stop_studio(studio_id)


if __name__ == "__main__":
    main()
