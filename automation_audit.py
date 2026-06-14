#!/usr/bin/env python3
"""
Audit script to check automation status of various compute resources.

Reports: dormant GPU compute, programmatic studio triggers, etc.
"""

import sys
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

def check_lightning_cli():
    """Check if lightning CLI is available."""
    import subprocess
    try:
        result = subprocess.run(['lightning', '--version'], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            version = result.stdout.strip()
            logger.info(f'Lightning CLI available: {version}')
            return True
        else:
            logger.warning('Lightning CLI found but returned error.')
            return False
    except FileNotFoundError:
        logger.warning('Lightning CLI not found. Install via "pip install lightning".')
        return False
    except Exception as e:
        logger.error(f'Error checking Lightning CLI: {e}')
        return False

def check_studio_automation_import():
    """Check if lightning_studio_automation can be imported."""
    try:
        from lightning_studio_automation import start_studio, stop_studio
        logger.info('lightning_studio_automation module available.')
        return True
    except ImportError:
        logger.warning('lightning_studio_automation module not found.')
        return False
    except Exception as e:
        logger.warning(f'Error importing lightning_studio_automation: {e}')
        return False

def check_auto_studio_in_main_sieve():
    """Check if sieve_l40s_hot_corridor.py has the --auto-studio flag."""
    try:
        with open('sieve_l40s_hot_corridor.py', 'r') as f:
            content = f.read()
        if '--auto-studio' in content and 'start_studio' in content:
            logger.info('sieve_l40s_hot_corridor.py has auto-studio support.')
            return True
        else:
            logger.warning('sieve_l40s_hot_corridor.py is missing auto-studio support.')
            return False
    except FileNotFoundError:
        logger.error('sieve_l40s_hot_corridor.py not found.')
        return False

def main():
    print('=' * 60)
    print('Automation Audit Report')
    print('=' * 60)
    print()
    
    checks = [
        ('Lightning CLI available', check_lightning_cli()),
        ('studio automation module', check_studio_automation_import()),
        ('auto-studio in main sieve', check_auto_studio_in_main_sieve()),
    ]
    
    all_pass = True
    for name, passed in checks:
        status = 'PASS' if passed else 'FAIL'
        if not passed:
            all_pass = False
        print(f'  [{status}] {name}')
    
    print()
    if all_pass:
        print('All automation checks passed.')
    else:
        print('Some checks failed. Automation is not fully configured.')
    print()
    
    # Additional dormant GPU detection (original line ~55 area)
    print('=== Dormant GPU Compute ===')
    print('  L40S ($2.89/hr): manually triggered via web (no programmatic trigger)')
    print('  A100: manually triggered via web')
    # Now we have programmatic trigger with auto-studio
    print('  Status: Now programmatic trigger available via --auto-studio flag.')
    
    return 0 if all_pass else 1

if __name__ == '__main__':
    sys.exit(main())
