#!/usr/bin/env python3
"""
Kaggle Kernel Push via Python API (bypass broken CLI).

Usage:
    python kaggle_push.py --notebook my_notebook.ipynb --kernel user/kernel-name

Requires:
    - kaggle credentials (set via 'kaggle configure' or environment variables)
    - dependencies: kaggle>=1.5.0
"""

import argparse
import json
import os
import sys
import time

# Use the official kaggle Python library (not CLI)
try:
    import kaggle
    from kaggle.api.kaggle_api_extended import KaggleApi
except ImportError:
    print("Error: kaggle library not installed. Run: pip install kaggle>=1.5.0")
    sys.exit(1)


def get_api() -> KaggleApi:
    """Authenticate and return KaggleApi instance."""
    api = KaggleApi()
    api.authenticate()
    return api


def push_kernel(api: KaggleApi, notebook_path: str, kernel_slug: str, new_title: str = None):
    """
    Push a notebook file to Kaggle as a new kernel or update existing one.

    Args:
        api: Authenticated KaggleApi instance.
        notebook_path: Path to the .ipynb file.
        kernel_slug: Format 'owner/kernel-name' (the kernel identifier).
        new_title: Optional new title for the kernel (if updating).

    Returns:
        Dict with 'error' if failed, or response from API.
    """
    if not os.path.isfile(notebook_path):
        return {"error": f"Notebook file not found: {notebook_path}"}

    # Extract slug parts
    if '/' in kernel_slug:
        parts = kernel_slug.split('/')
        owner = parts[0]
        kernel_name = parts[1]
    else:
        owner = api.get_config_value('username')  # fallback to current user
        kernel_name = kernel_slug

    # Prepare kernel metadata
    # We need to read the notebook to get title, language, etc.
    # Alternatively, we can set them explicitly (default: Python, notebook)
    # For simplicity, assume the notebook metadata is correct.
    with open(notebook_path, 'r', encoding='utf-8') as f:
        notebook_content = json.load(f)

    # Extract title from notebook metadata if available
    title = notebook_content.get('metadata', {}).get('kernelspec', {}).get('display_name', kernel_name)
    language = 'python'  # default
    kernel_type = 'notebook'

    # Build kernel data as required by push_kernel API method
    # The method expects a dict with 'files', 'kernel', and optional 'id', 'title', etc.
    # Reference: https://github.com/Kaggle/kaggle-api/blob/main/kaggle/api/kaggle_api_extended.py
    kernel_data = {
        'id': f"{owner}/{kernel_name}",
        'title': title,
        'language': language,
        'kernel_type': kernel_type,
        'is_private': True,
        'enable_gpu': True,
        'enable_internet': True,
        'files': [
            {
                'path': os.path.basename(notebook_path),
                'content': json.dumps(notebook_content)
            }
        ]
    }

    print(f"Pushing kernel '{kernel_data['id']}' from {notebook_path}...")
    try:
        # kaggle.api.kernels_push posts to /api/v1/kernels/push
        response = api.kernels_push(kernel_data)
        print(f"Successfully pushed kernel. Response: {response}")
        return response
    except Exception as e:
        return {"error": str(e)}


def main():
    parser = argparse.ArgumentParser(
        description="Push a Jupyter notebook to Kaggle as a kernel."
    )
    parser.add_argument(
        '--notebook', '-n',
        required=True,
        help='Path to the .ipynb notebook file'
    )
    parser.add_argument(
        '--kernel', '-k',
        required=True,
        help='Kernel slug in format "owner/kernel-name"'
    )
    parser.add_argument(
        '--title', '-t',
        default=None,
        help='Optional new title for the kernel'
    )
    args = parser.parse_args()

    # Get authenticated API
    api = get_api()

    # Push
    result = push_kernel(api, args.notebook, args.kernel, args.title)

    if isinstance(result, dict) and 'error' in result:
        print(f"Failed: {result['error']}")
        sys.exit(1)
    else:
        print("Kernel pushed successfully.")


if __name__ == '__main__':
    main()
