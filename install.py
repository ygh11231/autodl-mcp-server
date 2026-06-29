#!/usr/bin/env python3
"""AutoDL MCP Server install script for Hermes Agent."""

import os
import sys
import shutil
import subprocess
from pathlib import Path

HERMES_CONFIG = Path.home() / ".hermes" / "config.yaml"
MCP_DIR = Path.home() / ".hermes" / "mcp-servers" / "autodl"
REPO_DIR = Path(__file__).resolve().parent


def print_step(msg):
    print(f"\n  [{msg}]")


def check_deps():
    print_step("Checking Python dependencies")
    try:
        import mcp  # noqa
        import requests  # noqa
        import paramiko  # noqa
    except ImportError as e:
        print(f"  Missing: {e}")
        print("  Installing...")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-r",
             str(REPO_DIR / "requirements.txt")]
        )
        print("  Done.")
    else:
        print("  All dependencies satisfied.")


def copy_files():
    print_step("Copying files to ~/.hermes/mcp-servers/autodl")
    MCP_DIR.mkdir(parents=True, exist_ok=True)
    for f in ["server.py", "autodl_api.py", "ssh_manager.py", "requirements.txt"]:
        shutil.copy2(REPO_DIR / f, MCP_DIR / f)
    print(f"  Files copied to {MCP_DIR}")


def update_hermes_config():
    print_step("Updating Hermes config")
    token = os.environ.get("AUTODL_API_TOKEN", "")

    mcp_entry = f"""
  autodl:
    command: "{sys.executable}"
    args: ["{MCP_DIR / 'server.py'}"]
    env:
      AUTODL_API_TOKEN: "{token}"
"""

    if HERMES_CONFIG.exists():
        content = HERMES_CONFIG.read_text()
        if "autodl:" in content and "mcp_servers:" in content:
            print("  AutoDL MCP already configured in config.yaml")
            return
        if "mcp_servers:" in content:
            # Insert after mcp_servers line
            content = content.replace("mcp_servers:", f"mcp_servers:{mcp_entry}")
        else:
            content += f"\nmcp_servers:{mcp_entry}"
    else:
        content = f"mcp_servers:{mcp_entry}"

    HERMES_CONFIG.write_text(content)
    print(f"  Config updated at {HERMES_CONFIG}")


def main():
    print("AutoDL MCP Server - Hermes Installer")
    print("=" * 40)

    check_deps()
    copy_files()
    update_hermes_config()

    print_step("Done!")
    print(f"""
  Installation complete!

  Next steps:
  1. Set your AutoDL API token:
     export AUTODL_API_TOKEN="your_token"

  2. Restart Hermes Agent

  3. Verify tools are available:
     autodl_list_instances, autodl_stop_instance, autodl_start_instance, ...

  For more details, see: {REPO_DIR / 'README.md'}
""")


if __name__ == "__main__":
    main()
