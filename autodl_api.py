"""
AutoDL REST API Client
=======================
Wrapper for AutoDL cloud GPU platform REST API.
Base URL: https://api.autodl.com
"""

import os
import requests
from typing import Optional


class AutoDLAPIError(Exception):
    """Raised on AutoDL API errors."""
    def __init__(self, message: str, status_code: int = 0):
        self.status_code = status_code
        super().__init__(message)


class AutoDLAPI:
    """Client for AutoDL REST API."""

    BASE_URL = "https://api.autodl.com"

    REGIONS = {
        "西北企业区(推荐)": "westDC2",
        "西北B区": "westDC3",
        "北京A区": "beijingDC1",
        "北京B区": "beijingDC2",
        "L20专区(原北京C区)": "beijingDC4",
        "V100专区(原华南A区)": "beijingDC3",
        "内蒙A区": "neimengDC1",
        "佛山区": "foshanDC1",
        "重庆A区": "chongqingDC1",
        "3090专区": "yangzhouDC1",
        "内蒙B区": "neimengDC3",
    }

    GPU_TYPES = [
        "RTX 4090", "RTX 4080", "RTX 3090", "RTX 3080", "RTX 3070",
        "V100", "A100", "H100", "L20", "L40",
    ]

    def __init__(self, token: Optional[str] = None):
        self.token = token or os.environ.get("AUTODL_API_TOKEN", "")
        if not self.token:
            raise AutoDLAPIError(
                "AUTODL_API_TOKEN not set. "
                "Get your token from https://www.autodl.com -> 控制台 -> 设置 -> 开发者Token"
            )
        self.headers = {
            "Authorization": self.token,
            "Content-Type": "application/json",
        }

    def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        url = f"{self.BASE_URL}{endpoint}"
        try:
            resp = requests.request(method, url, headers=self.headers,
                                    timeout=30, **kwargs)
            resp.raise_for_status()
            data = resp.json()
        except requests.exceptions.Timeout:
            raise AutoDLAPIError(f"Request timeout: {method} {endpoint}")
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else 0
            detail = ""
            try:
                detail = e.response.json().get("msg", str(e))
            except Exception:
                detail = str(e)
            raise AutoDLAPIError(f"HTTP {status}: {detail}", status_code=status)
        except requests.exceptions.RequestException as e:
            raise AutoDLAPIError(f"Request failed: {e}")

        if data.get("code") != "Success":
            raise AutoDLAPIError(
                f"API error: {data.get('msg', 'unknown')} "
                f"(code={data.get('code', '?')})"
            )
        return data

    # ── Instance / Deployment Management ──────────────────────────

    def list_deployments(self) -> list[dict]:
        """List all elastic deployments."""
        data = self._request("GET", "/api/v1/dev/deployment/list")
        return data.get("data", {}).get("list", [])

    def get_deployment(self, deployment_uuid: str) -> dict:
        """Get a single deployment's details."""
        deployments = self.list_deployments()
        for dep in deployments:
            if dep.get("deployment_uuid") == deployment_uuid:
                return dep
        raise AutoDLAPIError(f"Deployment {deployment_uuid} not found")

    def create_deployment(
        self,
        name: str,
        image_uuid: str,
        gpu_type: str = "RTX 4090",
        gpu_num: int = 1,
        region: str = "westDC2",
        cmd: str = "sleep 100",
        replica_num: int = 1,
        deployment_type: str = "ReplicaSet",
        cpu_num: int = 4,
        memory_size: int = 32,
        price_from: int = 10,
        price_to: int = 9000,
        reuse_container: bool = True,
        env_vars: Optional[dict[str, str]] = None,
    ) -> str:
        """Create a new elastic deployment."""
        data = {
            "name": name,
            "deployment_type": deployment_type,
            "replica_num": replica_num,
            "reuse_container": reuse_container,
            "container_template": {
                "dc_list": [region],
                "gpu_name_set": [gpu_type],
                "gpu_num": gpu_num,
                "cuda_v_from": 113,
                "cuda_v_to": 128,
                "cpu_num_from": cpu_num,
                "cpu_num_to": cpu_num + 4,
                "memory_size_from": memory_size,
                "memory_size_to": memory_size + 16,
                "cmd": cmd,
                "price_from": price_from,
                "price_to": price_to,
                "image_uuid": image_uuid,
            },
        }
        if env_vars:
            data["container_template"]["env_vars"] = env_vars

        resp = self._request("POST", "/api/v1/dev/deployment", json=data)
        dep_uuid = resp.get("data", {}).get("deployment_uuid")
        if not dep_uuid:
            raise AutoDLAPIError("Deployment created but no UUID returned")
        return dep_uuid

    def stop_deployment(self, deployment_uuid: str) -> bool:
        """Stop (suspend) a deployment."""
        self._request(
            "PUT", "/api/v1/dev/deployment/operate",
            json={"deployment_uuid": deployment_uuid, "operate": "stop"},
        )
        return True

    def start_deployment(self, deployment_uuid: str, replicas: int = 1) -> bool:
        """Start a deployment by setting replica count > 0."""
        return self.set_replicas(deployment_uuid, replicas)

    def set_replicas(self, deployment_uuid: str, replicas: int) -> bool:
        """Set the replica count for a deployment."""
        self._request(
            "PUT", "/api/v1/dev/deployment/replica_num",
            json={"deployment_uuid": deployment_uuid, "replica_num": replicas},
        )
        return True

    def delete_deployment(self, deployment_uuid: str) -> bool:
        """Permanently delete a deployment."""
        self._request(
            "DELETE", "/api/v1/dev/deployment",
            json={"deployment_uuid": deployment_uuid},
        )
        return True

    # ── Container Management ──────────────────────────────────────

    def list_containers(
        self,
        deployment_uuid: str,
        status: Optional[list[str]] = None,
        page_index: int = 1,
        page_size: int = 100,
    ) -> list[dict]:
        """List containers in a deployment."""
        body = {
            "deployment_uuid": deployment_uuid,
            "status": status or ["running"],
            "page_index": page_index,
            "page_size": page_size,
        }
        resp = self._request(
            "POST", "/api/v1/dev/deployment/container/list", json=body
        )
        return resp.get("data", [])

    def stop_container(
        self,
        container_uuid: str,
        decrease_replica: bool = False,
        no_cache: bool = False,
        cmd_before_shutdown: str = "sleep 5",
    ) -> bool:
        """Stop a specific container."""
        self._request(
            "POST", "/api/v1/dev/deployment/container/stop",
            json={
                "deployment_container_uuid": container_uuid,
                "decrease_one_replica_num": decrease_replica,
                "no_cache": no_cache,
                "cmd_before_shutdown": cmd_before_shutdown,
            },
        )
        return True

    def get_container_events(
        self,
        deployment_uuid: str,
        container_uuid: str = "",
        page_index: int = 0,
        page_size: int = 10,
    ) -> list[dict]:
        """Get events for containers in a deployment."""
        body = {
            "deployment_uuid": deployment_uuid,
            "deployment_container_uuid": container_uuid,
            "page_index": page_index,
            "page_size": page_size,
        }
        resp = self._request(
            "POST", "/api/v1/dev/deployment/container/event/list", json=body
        )
        return resp.get("data", {}).get("list", [])

    # ── GPU Stock & Images ────────────────────────────────────────

    def get_gpu_stock(
        self,
        region_sign: str,
        cuda_v_from: int = 117,
        cuda_v_to: int = 128,
    ) -> list[dict]:
        """Query GPU stock availability in a region."""
        resp = self._request(
            "POST", "/api/v1/dev/machine/region/gpu_stock",
            json={
                "region_sign": region_sign,
                "cuda_v_from": cuda_v_from,
                "cuda_v_to": cuda_v_to,
            },
        )
        data = resp.get("data", [])
        flat = []
        for item in data:
            if isinstance(item, dict):
                for gpu_type, info in item.items():
                    flat.append({"gpu_type": gpu_type, **(info or {})})
        return flat

    def list_images(self, page_index: int = 1, page_size: int = 10) -> list[dict]:
        """List private images."""
        resp = self._request(
            "POST", "/api/v1/dev/image/private/list",
            json={"page_index": page_index, "page_size": page_size},
        )
        return resp.get("data", {}).get("list", [])

    def get_scheduling_blacklist(self, deployment_uuid: str) -> list[str]:
        """Get active scheduling blacklist entries."""
        resp = self._request(
            "GET", "/api/v1/dev/deployment/scheduling/blacklist",
            params={},
        )
        return resp.get("data", [])

    def set_scheduling_blacklist(
        self,
        deployment_uuid: str,
        expire_in_minutes: int,
        comment: str,
    ) -> bool:
        """Add a scheduling blacklist entry."""
        self._request(
            "POST", "/api/v1/dev/deployment/scheduling/blacklist",
            json={
                "deployment_uuid": deployment_uuid,
                "expire_in_minutes": expire_in_minutes,
                "comment": comment,
            },
        )
        return True
