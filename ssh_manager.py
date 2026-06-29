"""
SSH Manager for AutoDL instances
=================================
Manages SSH connections to AutoDL GPU instances using paramiko.
"""

import os
import paramiko
from scp import SCPClient
from typing import Optional


class SSHManager:
    """Manages SSH connections to remote instances."""

    def __init__(self):
        self._connections: dict[str, paramiko.SSHClient] = {}

    def connect(
        self,
        session_id: str,
        hostname: str,
        port: int = 22,
        username: str = "root",
        password: Optional[str] = None,
        key_file: Optional[str] = None,
        timeout: int = 15,
    ) -> str:
        """Establish an SSH connection and store it under session_id."""
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        connect_kwargs = {
            "hostname": hostname,
            "port": port,
            "username": username,
            "timeout": timeout,
        }
        if password:
            connect_kwargs["password"] = password
        if key_file:
            connect_kwargs["key_filename"] = os.path.expanduser(key_file)

        client.connect(**connect_kwargs)

        # Close any existing connection with this session_id
        self.disconnect(session_id)
        self._connections[session_id] = client
        return f"Connected to {username}@{hostname}:{port}"

    def disconnect(self, session_id: str) -> bool:
        """Close and remove an SSH connection."""
        client = self._connections.pop(session_id, None)
        if client:
            try:
                client.close()
            except Exception:
                pass
            return True
        return False

    def _get_client(self, session_id: str) -> paramiko.SSHClient:
        client = self._connections.get(session_id)
        if not client:
            raise ConnectionError(
                f"No active SSH session '{session_id}'. "
                f"Use autodl_ssh_connect first."
            )
        # Test if transport is still alive
        transport = client.get_transport()
        if transport is None or not transport.is_active():
            self.disconnect(session_id)
            raise ConnectionError(
                f"SSH session '{session_id}' is no longer active. "
                f"Reconnect with autodl_ssh_connect."
            )
        return client

    def run_command(
        self,
        session_id: str,
        command: str,
        timeout: int = 30,
        workdir: Optional[str] = None,
    ) -> dict:
        """Run a command on the remote host. Returns stdout, stderr, exit_code."""
        client = self._get_client(session_id)

        if workdir:
            command = f"cd {workdir} && {command}"

        _, stdout, stderr = client.exec_command(command, timeout=timeout)
        exit_code = stdout.channel.recv_exit_status()

        return {
            "stdout": stdout.read().decode("utf-8", errors="replace"),
            "stderr": stderr.read().decode("utf-8", errors="replace"),
            "exit_code": exit_code,
        }

    def upload_file(
        self,
        session_id: str,
        local_path: str,
        remote_path: str,
    ) -> str:
        """Upload a local file/directory to the remote host via SCP."""
        client = self._get_client(session_id)
        with SCPClient(client.get_transport()) as scp:
            scp.put(local_path, remote_path, recursive=True)
        return f"Uploaded {local_path} -> {remote_path}"

    def download_file(
        self,
        session_id: str,
        remote_path: str,
        local_path: str,
    ) -> str:
        """Download a remote file/directory to local via SCP."""
        client = self._get_client(session_id)
        with SCPClient(client.get_transport()) as scp:
            scp.get(remote_path, local_path, recursive=True)
        return f"Downloaded {remote_path} -> {local_path}"

    def check_gpu(self, session_id: str) -> dict:
        """Check GPU status on the remote host."""
        result = self.run_command(session_id, "nvidia-smi --query-gpu=index,name,temperature.gpu,utilization.gpu,memory.used,memory.total --format=csv,noheader 2>/dev/null || echo 'nvidia-smi not found'")
        return result

    def check_logs(
        self,
        session_id: str,
        log_path: str = "/root",
        tail_lines: int = 50,
    ) -> dict:
        """Tail recent log files on the remote host."""
        result = self.run_command(
            session_id,
            f"find {log_path} -maxdepth 2 -name '*.log' -o -name '*.out' -o -name '*.txt' 2>/dev/null | head -20",
        )
        return result

    def list_connections(self) -> list[dict]:
        """List all active SSH connections."""
        result = []
        for sid, client in list(self._connections.items()):
            transport = client.get_transport()
            active = transport is not None and transport.is_active()
            result.append({
                "session_id": sid,
                "active": active,
            })
        return result
