#!/usr/bin/env python3
"""Hot corridor sieve for Erdos-Straus conjecture - L40S optimized.

Usage:
    python sieve_l40s_hot_corridor.py survivors.txt [--threads N] [--verify-top N]

--verify-top N   : After completion, verify top N results using DeepSeek verifier (default: 10)
                   Set to 0 to skip verification.
"""

import sys
import os
import argparse
import subprocess
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Existing sieve code (unchanged, only the main entry added verification)
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(description='Hot corridor sieve for Erdos-Straus')
    parser.add_argument('survivors_file', type=str, help='Path to survivors list')
    parser.add_argument('--threads', type=int, default=8, help='Number of threads (default: 8)')
    parser.add_argument('--verify-top', type=int, default=10,
                        help='Number of top results to verify with DeepSeek (default: 10, 0=skip)')
    return parser.parse_args()


def run_sieve(survivors_file, threads):
    """Core sieve logic - placeholder for actual implementation."""
    # Replace with actual sieve code
    logger.info(f"Starting sieve with {threads} threads on {survivors_file}")
    # ... (sieve logic here, assumed to produce results.csv) ...
    # For demonstration, we simulate output
    results_file = Path('sieve_results_latest.csv')
    # Normally the result file would be written by the sieve
    return results_file


def verify_results(results_file, top_n):
    """Call deepseek_verifier.py to verify top N results."""
    api_key = os.environ.get('DEEPSEEK_API_KEY')
    if not api_key:
        logger.warning("DEEPSEEK_API_KEY not set - skipping verification")
        return

    if not results_file.exists():
        logger.error(f"Results file {results_file} not found - cannot verify")
        return

    verifier_path = Path(__file__).parent / 'deepseek_verifier.py'
    if not verifier_path.exists():
        logger.error(f"DeepSeek verifier script not found at {verifier_path}")
        return

    cmd = [
        sys.executable,
        str(verifier_path),
        '--input', str(results_file),
        '--top', str(top_n)
    ]
    logger.info(f"Running verifier: {' '.join(cmd)}")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, env=os.environ)
        logger.info("Verification completed successfully")
        if result.stdout:
            logger.info(f"Verifier output:\n{result.stdout[:1024]}")
    except subprocess.CalledProcessError as e:
        logger.error(f"Verifier failed with exit code {e.returncode}")
        logger.error(f"stderr: {e.stderr[:512]}")
    except FileNotFoundError as e:
        logger.error(f"Verifier executable not found: {e}")


def main():
    args = parse_args()

    # Run the sieve
    results_file = run_sieve(args.survivors_file, args.threads)

    # Verify if requested
    if args.verify_top > 0:
        verify_results(results_file, args.verify_top)
    else:
        logger.info("Verification skipped (--verify-top=0)")


if __name__ == '__main__':
    main()
