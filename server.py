#!/usr/bin/env python3
"""
AutoDL MCP Server
=================
MCP server for managing AutoDL GPU cloud instances.
Provides tools for instance lifecycle, SSH access, file transfer, and monitoring.

Install:  pip install mcp requests paramiko scp
Run:      AUTODL_API_TOKEN=your_token python server.py
"""

import os
import sys
import json
from typing import Any

from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
from mcp.types import Tool, TextContent

from autodl_api import AutoDLAPI, AutoDLAPIError
from ssh_manager import SSHManager

# ── Globals ────────────────────────────────────────────────────────

app = Server("autodl-mcp")
api: AutoDLAPI | None = None
ssh = SSHManager()

# ── Helpers ────────────────────────────────────────────────────────

def _get_api() -> AutoDLAPI:
    global api
    if api is None:
        api = AutoDLAPI()
    return api


def _ok(data: Any = None, message: str = "ok") -> list[TextContent]:
    return [TextContent(type="text", text=json.dumps({"success": True, "message": message, "data": data}, ensure_ascii=False, default=str))]


def _err(message: str) -> list[TextContent]:
    return [TextContent(type="text", text=json.dumps({"success": False, "error": message}, ensure_ascii=False))]


def _require_args(args: dict, *keys: str) -> str | None:
    for k in keys:
        if k not in args or (isinstance(args[k], str) and not args[k].strip()):
            return f"Missing required argument: '{k}'"
    return None

# ── Tool Handlers ──────────────────────────────────────────────────

async def handle_list_instances(args: dict) -> list[TextContent]:
    """List all elastic deployments."""
    try:
        deps = _get_api().list_deployments()
        return _ok(deps)
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_get_instance(args: dict) -> list[TextContent]:
    """Get details of a specific deployment."""
    err = _require_args(args, "deployment_uuid")
    if err:
        return _err(err)
    try:
        dep = _get_api().get_deployment(args["deployment_uuid"])
        return _ok(dep)
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_stop_instance(args: dict) -> list[TextContent]:
    """Stop (suspend) a deployment."""
    err = _require_args(args, "deployment_uuid")
    if err:
        return _err(err)
    try:
        _get_api().stop_deployment(args["deployment_uuid"])
        return _ok(message=f"Deployment {args['deployment_uuid']} stopped")
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_start_instance(args: dict) -> list[TextContent]:
    """Start a deployment by setting replicas > 0."""
    err = _require_args(args, "deployment_uuid")
    if err:
        return _err(err)
    replicas = int(args.get("replicas", 1))
    try:
        _get_api().start_deployment(args["deployment_uuid"], replicas)
        return _ok(message=f"Deployment {args['deployment_uuid']} started with {replicas} replica(s)")
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_delete_instance(args: dict) -> list[TextContent]:
    """Permanently delete a deployment."""
    err = _require_args(args, "deployment_uuid")
    if err:
        return _err(err)
    try:
        _get_api().delete_deployment(args["deployment_uuid"])
        return _ok(message=f"Deployment {args['deployment_uuid']} deleted")
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_set_replicas(args: dict) -> list[TextContent]:
    """Set the replica count for a deployment."""
    err = _require_args(args, "deployment_uuid")
    if err:
        return _err(err)
    try:
        replicas = int(args.get("replicas", 1))
        _get_api().set_replicas(args["deployment_uuid"], replicas)
        return _ok(message=f"Replicas set to {replicas} for {args['deployment_uuid']}")
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_list_containers(args: dict) -> list[TextContent]:
    """List containers in a deployment."""
    err = _require_args(args, "deployment_uuid")
    if err:
        return _err(err)
    try:
        status = args.get("status")
        if isinstance(status, str):
            status = [s.strip() for s in status.split(",")]
        containers = _get_api().list_containers(
            args["deployment_uuid"],
            status=status,
        )
        return _ok(containers)
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_stop_container(args: dict) -> list[TextContent]:
    """Stop a specific container."""
    err = _require_args(args, "container_uuid")
    if err:
        return _err(err)
    try:
        _get_api().stop_container(
            args["container_uuid"],
            decrease_replica=args.get("decrease_replica", False),
            no_cache=args.get("no_cache", False),
        )
        return _ok(message=f"Container {args['container_uuid']} stopped")
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_get_container_events(args: dict) -> list[TextContent]:
    """Get events for containers in a deployment."""
    err = _require_args(args, "deployment_uuid")
    if err:
        return _err(err)
    try:
        events = _get_api().get_container_events(
            args["deployment_uuid"],
            container_uuid=args.get("container_uuid", ""),
        )
        return _ok(events)
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_get_gpu_stock(args: dict) -> list[TextContent]:
    """Query GPU stock availability in a region."""
    err = _require_args(args, "region_sign")
    if err:
        return _err(err)
    try:
        stock = _get_api().get_gpu_stock(args["region_sign"])
        return _ok(stock)
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_list_images(args: dict) -> list[TextContent]:
    """List private images."""
    try:
        images = _get_api().list_images(
            page_index=args.get("page_index", 1),
            page_size=args.get("page_size", 10),
        )
        return _ok(images)
    except AutoDLAPIError as e:
        return _err(str(e))


async def handle_get_regions(args: dict) -> list[TextContent]:
    """List available regions."""
    return _ok(AutoDLAPI.REGIONS)


async def handle_ssh_connect(args: dict) -> list[TextContent]:
    """SSH connect to an instance."""
    err = _require_args(args, "session_id", "hostname")
    if err:
        return _err(err)
    try:
        msg = ssh.connect(
            session_id=args["session_id"],
            hostname=args["hostname"],
            port=int(args.get("port", 22)),
            username=args.get("username", "root"),
            password=args.get("password"),
            key_file=args.get("key_file"),
        )
        return _ok(message=msg)
    except Exception as e:
        return _err(f"SSH connection failed: {e}")


async def handle_ssh_disconnect(args: dict) -> list[TextContent]:
    """Disconnect an SSH session."""
    err = _require_args(args, "session_id")
    if err:
        return _err(err)
    try:
        ssh.disconnect(args["session_id"])
        return _ok(message=f"Session {args['session_id']} disconnected")
    except Exception as e:
        return _err(str(e))


async def handle_run_command(args: dict) -> list[TextContent]:
    """Run a command on a remote instance via SSH."""
    err = _require_args(args, "session_id", "command")
    if err:
        return _err(err)
    try:
        result = ssh.run_command(
            args["session_id"],
            args["command"],
            timeout=int(args.get("timeout", 30)),
            workdir=args.get("workdir"),
        )
        return _ok(result)
    except Exception as e:
        return _err(str(e))


async def handle_upload_file(args: dict) -> list[TextContent]:
    """Upload a file to a remote instance via SCP."""
    err = _require_args(args, "session_id", "local_path", "remote_path")
    if err:
        return _err(err)
    try:
        msg = ssh.upload_file(
            args["session_id"],
            args["local_path"],
            args["remote_path"],
        )
        return _ok(message=msg)
    except Exception as e:
        return _err(str(e))


async def handle_download_file(args: dict) -> list[TextContent]:
    """Download a file from a remote instance via SCP."""
    err = _require_args(args, "session_id", "remote_path", "local_path")
    if err:
        return _err(err)
    try:
        msg = ssh.download_file(
            args["session_id"],
            args["remote_path"],
            args["local_path"],
        )
        return _ok(message=msg)
    except Exception as e:
        return _err(str(e))


async def handle_check_gpu(args: dict) -> list[TextContent]:
    """Check GPU status on a remote instance."""
    err = _require_args(args, "session_id")
    if err:
        return _err(err)
    try:
        result = ssh.check_gpu(args["session_id"])
        return _ok(result)
    except Exception as e:
        return _err(str(e))


async def handle_check_logs(args: dict) -> list[TextContent]:
    """Check logs on a remote instance."""
    err = _require_args(args, "session_id")
    if err:
        return _err(err)
    try:
        result = ssh.check_logs(
            args["session_id"],
            log_path=args.get("log_path", "/root"),
            tail_lines=int(args.get("tail_lines", 50)),
        )
        return _ok(result)
    except Exception as e:
        return _err(str(e))


async def handle_list_ssh_connections(args: dict) -> list[TextContent]:
    """List active SSH connections."""
    return _ok(ssh.list_connections())


# ── Tool Definitions ──────────────────────────────────────────────

TOOLS = [
    # ── Instance Management ──
    Tool(
        name="autodl_list_instances",
        description="List all elastic deployments/instances on your AutoDL account. Returns deployment UUID, name, status, replica count, and GPU info.",
        inputSchema={"type": "object", "properties": {}},
    ),
    Tool(
        name="autodl_get_instance",
        description="Get detailed information about a specific deployment/instance by UUID.",
        inputSchema={
            "type": "object",
            "properties": {
                "deployment_uuid": {"type": "string", "description": "Deployment UUID"},
            },
            "required": ["deployment_uuid"],
        },
    ),
    Tool(
        name="autodl_stop_instance",
        description="Stop (suspend) a deployment. This releases the GPU resources but keeps the deployment configuration.",
        inputSchema={
            "type": "object",
            "properties": {
                "deployment_uuid": {"type": "string", "description": "Deployment UUID to stop"},
            },
            "required": ["deployment_uuid"],
        },
    ),
    Tool(
        name="autodl_start_instance",
        description="Start a deployment by setting its replica count > 0. This allocates GPU resources and begins billing.",
        inputSchema={
            "type": "object",
            "properties": {
                "deployment_uuid": {"type": "string", "description": "Deployment UUID to start"},
                "replicas": {"type": "integer", "description": "Number of replicas (default: 1)", "default": 1},
            },
            "required": ["deployment_uuid"],
        },
    ),
    Tool(
        name="autodl_delete_instance",
        description="Permanently delete a deployment. This cannot be undone. The deployment configuration and all associated data will be removed.",
        inputSchema={
            "type": "object",
            "properties": {
                "deployment_uuid": {"type": "string", "description": "Deployment UUID to delete"},
            },
            "required": ["deployment_uuid"],
        },
    ),
    Tool(
        name="autodl_set_replicas",
        description="Set the replica count for a deployment. Use 0 to stop, >0 to start/scale.",
        inputSchema={
            "type": "object",
            "properties": {
                "deployment_uuid": {"type": "string", "description": "Deployment UUID"},
                "replicas": {"type": "integer", "description": "Number of replicas (0 = stopped)", "default": 1},
            },
            "required": ["deployment_uuid", "replicas"],
        },
    ),

    # ── Container Management ──
    Tool(
        name="autodl_list_containers",
        description="List containers in a deployment. Shows container UUID, status, GPU info, and pricing.",
        inputSchema={
            "type": "object",
            "properties": {
                "deployment_uuid": {"type": "string", "description": "Deployment UUID"},
                "status": {"type": "string", "description": "Comma-separated status filter (e.g. 'running,waiting'). Default: running"},
            },
            "required": ["deployment_uuid"],
        },
    ),
    Tool(
        name="autodl_stop_container",
        description="Stop a specific container within a deployment.",
        inputSchema={
            "type": "object",
            "properties": {
                "container_uuid": {"type": "string", "description": "Container UUID to stop"},
                "decrease_replica": {"type": "boolean", "description": "Decrease replica count by 1 (ReplicaSet only)", "default": False},
                "no_cache": {"type": "boolean", "description": "Don't cache container for reuse", "default": False},
            },
            "required": ["container_uuid"],
        },
    ),
    Tool(
        name="autodl_get_container_events",
        description="Get events/logs for containers in a deployment. Useful for debugging startup issues.",
        inputSchema={
            "type": "object",
            "properties": {
                "deployment_uuid": {"type": "string", "description": "Deployment UUID"},
                "container_uuid": {"type": "string", "description": "Optional container UUID to filter"},
            },
            "required": ["deployment_uuid"],
        },
    ),

    # ── GPU Stock & Images ──
    Tool(
        name="autodl_get_gpu_stock",
        description="Query GPU stock availability in a specific region. Use autodl_get_regions to see available region codes.",
        inputSchema={
            "type": "object",
            "properties": {
                "region_sign": {"type": "string", "description": "Region code (e.g. 'westDC2', 'beijingDC1'). Use autodl_get_regions for full list."},
            },
            "required": ["region_sign"],
        },
    ),
    Tool(
        name="autodl_list_images",
        description="List private Docker images available for creating deployments.",
        inputSchema={
            "type": "object",
            "properties": {
                "page_index": {"type": "integer", "description": "Page number (default: 1)", "default": 1},
                "page_size": {"type": "integer", "description": "Items per page (default: 10)", "default": 10},
            },
        },
    ),
    Tool(
        name="autodl_get_regions",
        description="List all available AutoDL regions and their codes. Use the region code with autodl_get_gpu_stock and other region-based tools.",
        inputSchema={"type": "object", "properties": {}},
    ),

    # ── SSH Management ──
    Tool(
        name="autodl_ssh_connect",
        description="Establish an SSH connection to a remote instance. Provide a session_id to reference later. Supports password and key-based auth.",
        inputSchema={
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "A name for this SSH session (used to reference it later)"},
                "hostname": {"type": "string", "description": "Hostname or IP address"},
                "port": {"type": "integer", "description": "SSH port (default: 22)", "default": 22},
                "username": {"type": "string", "description": "SSH username (default: root)", "default": "root"},
                "password": {"type": "string", "description": "SSH password (omit for key-based auth)"},
                "key_file": {"type": "string", "description": "Path to SSH private key file (e.g. ~/.ssh/id_rsa)"},
            },
            "required": ["session_id", "hostname"],
        },
    ),
    Tool(
        name="autodl_ssh_disconnect",
        description="Close an SSH session.",
        inputSchema={
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "SSH session ID to disconnect"},
            },
            "required": ["session_id"],
        },
    ),
    Tool(
        name="autodl_run_command",
        description="Run a shell command on a remote instance via an active SSH session.",
        inputSchema={
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "SSH session ID"},
                "command": {"type": "string", "description": "Shell command to execute"},
                "timeout": {"type": "integer", "description": "Command timeout in seconds (default: 30)", "default": 30},
                "workdir": {"type": "string", "description": "Working directory on the remote host"},
            },
            "required": ["session_id", "command"],
        },
    ),
    Tool(
        name="autodl_upload_file",
        description="Upload a local file or directory to a remote instance via SCP over an active SSH session.",
        inputSchema={
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "SSH session ID"},
                "local_path": {"type": "string", "description": "Local file or directory path"},
                "remote_path": {"type": "string", "description": "Remote destination path"},
            },
            "required": ["session_id", "local_path", "remote_path"],
        },
    ),
    Tool(
        name="autodl_download_file",
        description="Download a file or directory from a remote instance to local via SCP over an active SSH session.",
        inputSchema={
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "SSH session ID"},
                "remote_path": {"type": "string", "description": "Remote file or directory path"},
                "local_path": {"type": "string", "description": "Local destination path"},
            },
            "required": ["session_id", "remote_path", "local_path"],
        },
    ),
    Tool(
        name="autodl_check_gpu",
        description="Check GPU status (nvidia-smi) on a remote instance via an active SSH session.",
        inputSchema={
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "SSH session ID"},
            },
            "required": ["session_id"],
        },
    ),
    Tool(
        name="autodl_check_logs",
        description="Check recent log files on a remote instance via an active SSH session.",
        inputSchema={
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "SSH session ID"},
                "log_path": {"type": "string", "description": "Directory to search for logs (default: /root)", "default": "/root"},
                "tail_lines": {"type": "integer", "description": "Number of lines to tail (default: 50)", "default": 50},
            },
            "required": ["session_id"],
        },
    ),
    Tool(
        name="autodl_list_ssh_connections",
        description="List all active SSH connections and their status.",
        inputSchema={"type": "object", "properties": {}},
    ),
]

HANDLERS = {
    "autodl_list_instances": handle_list_instances,
    "autodl_get_instance": handle_get_instance,
    "autodl_stop_instance": handle_stop_instance,
    "autodl_start_instance": handle_start_instance,
    "autodl_delete_instance": handle_delete_instance,
    "autodl_set_replicas": handle_set_replicas,
    "autodl_list_containers": handle_list_containers,
    "autodl_stop_container": handle_stop_container,
    "autodl_get_container_events": handle_get_container_events,
    "autodl_get_gpu_stock": handle_get_gpu_stock,
    "autodl_list_images": handle_list_images,
    "autodl_get_regions": handle_get_regions,
    "autodl_ssh_connect": handle_ssh_connect,
    "autodl_ssh_disconnect": handle_ssh_disconnect,
    "autodl_run_command": handle_run_command,
    "autodl_upload_file": handle_upload_file,
    "autodl_download_file": handle_download_file,
    "autodl_check_gpu": handle_check_gpu,
    "autodl_check_logs": handle_check_logs,
    "autodl_list_ssh_connections": handle_list_ssh_connections,
}


# ── MCP Server Entry Point ────────────────────────────────────────

@app.list_tools()
async def list_tools() -> list[Tool]:
    return TOOLS


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    handler = HANDLERS.get(name)
    if not handler:
        return _err(f"Unknown tool: {name}")
    try:
        return await handler(arguments)
    except AutoDLAPIError as e:
        return _err(str(e))
    except Exception as e:
        return _err(f"Unexpected error: {type(e).__name__}: {e}")


async def main():
    from mcp.server.stdio import stdio_server

    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="autodl-mcp",
                server_version="1.0.0",
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
