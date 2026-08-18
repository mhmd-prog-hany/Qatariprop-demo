"""
infrastructure/smart_property/vendors/tuya.py
================================================
Real Tuya Cloud (IoT Core) API client.

Covers the most common smart-lock / smart-plug / sensor vendors sold in Qatar
that ship under the Tuya-powered umbrella (many "Smart Life" / "Tuya Smart"
white-label locks). Implements:

  - HMAC-SHA256 request signing (Tuya Cloud API "sign" algorithm)
  - Access token acquisition + caching
  - Device status query
  - Device command dispatch (lock/unlock, on/off, etc.)

Credentials (client_id/client_secret + data-center base URL) are configured
per-company via environment variables / company settings — never hard-coded.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from datetime import UTC, datetime, timedelta

import httpx

logger = logging.getLogger(__name__)

# Tuya regional data-center endpoints.
DATA_CENTERS = {
    "eu": "https://openapi.tuyaeu.com",
    "us": "https://openapi.tuyaus.com",
    "cn": "https://openapi.tuyacn.com",
    "in": "https://openapi.tuyain.com",
}


class TuyaAPIError(Exception):
    pass


class TuyaClient:
    """Thin, dependency-free Tuya Cloud API client (signs+calls REST directly,
    no Tuya SDK dependency needed)."""

    def __init__(self, client_id: str, client_secret: str, data_center: str = "eu"):
        if not client_id or not client_secret:
            raise TuyaAPIError("Tuya client_id / client_secret not configured.")
        self.client_id = client_id
        self.client_secret = client_secret
        self.base_url = DATA_CENTERS.get(data_center, DATA_CENTERS["eu"])
        self._token: str | None = None
        self._token_expires_at: datetime | None = None

    # ------------------------------------------------------------------
    # Signing (Tuya Cloud "sign" algorithm — HMAC-SHA256, uppercase hex)
    # ------------------------------------------------------------------

    def _sign(self, method: str, path: str, body: str, t: str, nonce: str = "",
              access_token: str = "") -> str:
        content_sha256 = hashlib.sha256(body.encode()).hexdigest()
        string_to_sign = "\n".join([method.upper(), content_sha256, "", path])
        sign_str = self.client_id + access_token + t + nonce + string_to_sign
        return hmac.new(
            self.client_secret.encode(), sign_str.encode(), hashlib.sha256
        ).hexdigest().upper()

    def _headers(self, method: str, path: str, body: str = "", access_token: str = "") -> dict:
        t = str(int(time.time() * 1000))
        sign = self._sign(method, path, body, t, access_token=access_token)
        headers = {
            "client_id": self.client_id,
            "sign": sign,
            "t": t,
            "sign_method": "HMAC-SHA256",
            "Content-Type": "application/json",
        }
        if access_token:
            headers["access_token"] = access_token
        return headers

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def _ensure_token(self) -> str:
        now = datetime.now(UTC).replace(tzinfo=None)
        if self._token and self._token_expires_at and now < self._token_expires_at:
            return self._token

        path = "/v1.0/token?grant_type=1"
        headers = self._headers("GET", path)
        resp = httpx.get(f"{self.base_url}{path}", headers=headers, timeout=10.0)
        data = resp.json()
        if not data.get("success"):
            raise TuyaAPIError(f"Tuya token request failed: {data.get('msg')}")
        result = data["result"]
        self._token = result["access_token"]
        self._token_expires_at = now + timedelta(seconds=result.get("expire_time", 7200) - 60)
        return self._token

    # ------------------------------------------------------------------
    # Device operations
    # ------------------------------------------------------------------

    def get_device_status(self, device_id: str) -> list[dict]:
        """Return current data-point status for a device, e.g.
        [{"code": "lock_motor_state", "value": True}, ...]"""
        token = self._ensure_token()
        path = f"/v1.0/devices/{device_id}/status"
        headers = self._headers("GET", path, access_token=token)
        resp = httpx.get(f"{self.base_url}{path}", headers=headers, timeout=10.0)
        data = resp.json()
        if not data.get("success"):
            raise TuyaAPIError(f"Tuya status query failed: {data.get('msg')}")
        return data.get("result", [])

    def send_command(self, device_id: str, commands: list[dict]) -> bool:
        """Send one or more data-point commands, e.g.
        commands=[{"code": "lock_motor_state", "value": True}]  # lock
        commands=[{"code": "lock_motor_state", "value": False}] # unlock
        commands=[{"code": "switch_1", "value": True}]          # smart plug on
        """
        import json as _json
        token = self._ensure_token()
        path = f"/v1.0/devices/{device_id}/commands"
        body = _json.dumps({"commands": commands})
        headers = self._headers("POST", path, body=body, access_token=token)
        resp = httpx.post(f"{self.base_url}{path}", headers=headers, content=body, timeout=10.0)
        data = resp.json()
        if not data.get("success"):
            raise TuyaAPIError(f"Tuya command failed: {data.get('msg')}")
        return True

    def lock(self, device_id: str) -> bool:
        return self.send_command(device_id, [{"code": "lock_motor_state", "value": True}])

    def unlock(self, device_id: str) -> bool:
        return self.send_command(device_id, [{"code": "lock_motor_state", "value": False}])
