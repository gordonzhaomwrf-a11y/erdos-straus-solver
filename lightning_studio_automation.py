#!/usr/bin/env python3
"""Programmatic Lightning Studio automation for GPU sieve.

Provides start_studio() and stop_studio() which use the Lightning CLI
(lightning run studio / lightning stop studio) to manage compute instances
without requiring a web interface.

Usage:
    from lightning_studio_automation import start_studio, stop_studio
    start_studio('my-project', instance_type='gpu_l40s')
    # ... run sieve ...
    stop_studio('my-project')
"""

import subprocess
import sys
import time
import logging

logger = logging.getLogger(__name__)

# Mapping from friendly names to Lightning instance types
INSTANCE_TYPES = {
    'l40s': 'gpu_l40s',
    'a100': 'gpu_a100',
    't4': 'gpu_t4',
    'v100': 'gpu_v100',
}

DEFAULT_NAME = 'erdos-straus-sieve-studio'


def _run_lightning_cmd(cmd, timeout=120):
    """Run a Lightning CLI command and return (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired as e:
        logger.error(f'Lightning CLI command timed out: {" ".join(cmd)}')
        return -1, '', str(e)
    except FileNotFoundError:
        logger.error('Lightning CLI not found. Is the "lightning" package installed?')
        return -2, '', 'lightning CLI not found'


def start_studio(
    name: str = DEFAULT_NAME,
    instance_type: str = 'l40s',
    project: str = None,
    wait_for_ready: bool = True,
    timeout_minutes: int = 10,
) -> bool:
    """Start a Lightning Studio with the given specification.

    Args:
        name: Name of the studio (project slug).
        instance_type: GPU type; one of 'l40s', 'a100', 't4', 'v100'.
        project: Optional project name. If None, uses the default project.
        wait_for_ready: If True, poll until studio status is 'running'.
        timeout_minutes: Maximum time to wait for ready state.

    Returns:
        True if the studio started successfully (or was already running).
    """
    instance = INSTANCE_TYPES.get(instance_type.lower(), instance_type)
    cmd = ['lightning', 'run', 'studio', name, '--instance', instance]
    if project:
        cmd.extend(['--project', project])

    logger.info(f'Starting Lightning Studio: {" ".join(cmd)}')
    rc, stdout, stderr = _run_lightning_cmd(cmd, timeout=30)
    if rc != 0:
        # If the studio already exists, we might still be able to use it.
        # Check if error indicates 'already exists'
        if 'already exists' in stderr.lower() or 'already exists' in stdout.lower():
            logger.info('Studio already exists, proceeding.')
            # Still attempt to ensure it's running by running again (idempotent)
        else:
            logger.error(f'Failed to start studio: {stderr}')
            return False

    if wait_for_ready:
        logger.info(f'Waiting for studio to be ready (timeout={timeout_minutes} min)...')
        start_time = time.time()
        while time.time() - start_time < timeout_minutes * 60:
            status_rc, status_stdout, status_stderr = _run_lightning_cmd(
                ['lightning', 'studio', 'status', name], timeout=15
            )
            if status_rc == 0 and 'running' in status_stdout.lower():
                logger.info('Studio is running.')
                return True
            # Also check if studio is in 'stopped' or 'failed' state
            if 'stopped' in status_stdout.lower() or 'failed' in status_stdout.lower():
                logger.warning(f'Studio state: {status_stdout.strip()}')
                # Re-attempt start
                _run_lightning_cmd(cmd, timeout=30)
            time.sleep(10)
        logger.warning('Timeout waiting for studio to be ready.')
        return False

    return True


def stop_studio(name: str = DEFAULT_NAME) -> bool:
    """Stop a running Lightning Studio.

    Args:
        name: Name of the studio to stop.

    Returns:
        True if the studio was stopped (or not running).
    """
    cmd = ['lightning', 'stop', 'studio', name]
    logger.info(f'Stopping Lightning Studio: {" ".join(cmd)}')
    rc, stdout, stderr = _run_lightning_cmd(cmd, timeout=30)
    if rc != 0 and 'not found' not in (stdout + stderr).lower():
        logger.error(f'Failed to stop studio: {stderr}')
        return False
    logger.info('Studio stopped.')
    return True


def get_studio_status(name: str = DEFAULT_NAME) -> str:
    """Return the current status of a studio."""
    cmd = ['lightning', 'studio', 'status', name]
    rc, stdout, stderr = _run_lightning_cmd(cmd, timeout=15)
    if rc != 0:
        return 'unknown'
    return stdout.strip()


if __name__ == '__main__':
    # Simple CLI for manual testing
    import argparse
    parser = argparse.ArgumentParser(description='Lightning Studio automation')
    subparsers = parser.add_subparsers(dest='command')
    start_parser = subparsers.add_parser('start')
    start_parser.add_argument('--name', default=DEFAULT_NAME)
    start_parser.add_argument('--instance', default='l40s', choices=INSTANCE_TYPES.keys())
    start_parser.add_argument('--project')
    start_parser.add_argument('--no-wait', action='store_false', dest='wait')

    stop_parser = subparsers.add_parser('stop')
    stop_parser.add_argument('--name', default=DEFAULT_NAME)

    status_parser = subparsers.add_parser('status')
    status_parser.add_argument('--name', default=DEFAULT_NAME)

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    if args.command == 'start':
        success = start_studio(args.name, args.instance, args.project, args.wait)
        sys.exit(0 if success else 1)
    elif args.command == 'stop':
        success = stop_studio(args.name)
        sys.exit(0 if success else 1)
    elif args.command == 'status':
        print(get_studio_status(args.name))
    else:
        parser.print_help()
        sys.exit(1)
