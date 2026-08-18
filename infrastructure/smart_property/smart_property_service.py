"""
infrastructure/smart_property/smart_property_service.py
========================================================
Smart Property & IoT Platform — Event-Driven Architecture
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import string
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from infrastructure.database.models.enterprise_expansion_models import (
    IoTEventStreamORM,
    SmartAccessEventORM,
    SmartAccessRuleORM,
    SmartAlertORM,
    SmartDeviceORM,
    VendorIntegrationORM,
)

logger = logging.getLogger(__name__)
_NOW = lambda: datetime.now(UTC).replace(tzinfo=None)


def _settings_get(key: str, default: str | None = None) -> str | None:
    """Read vendor credentials from environment when not stored per-device."""
    return os.environ.get(key, default)


def _gen_device_code() -> str:
    chars = string.ascii_uppercase + string.digits
    return "DEV-" + "".join(secrets.choice(chars) for _ in range(10))


# Device type registry — extensible without architecture changes
DEVICE_TYPE_REGISTRY = {
    "smart_lock": {"label": "Smart Lock", "label_ar": "قفل ذكي", "icon": ""},
    "access_controller": {"label": "Access Controller", "label_ar": "وحدة تحكم الوصول", "icon": ""},
    "motion_sensor": {"label": "Motion Sensor", "label_ar": "حساس حركة", "icon": ""},
    "door_sensor": {"label": "Door Sensor", "label_ar": "حساس باب", "icon": ""},
    "camera": {"label": "Security Camera", "label_ar": "كاميرا أمان", "icon": ""},
    "thermostat": {"label": "Smart Thermostat", "label_ar": "منظم حرارة ذكي", "icon": ""},
    "electricity_meter": {"label": "Smart Meter", "label_ar": "عداد ذكي", "icon": ""},
    "water_leak": {"label": "Water Leak Sensor", "label_ar": "حساس تسرب المياه", "icon": ""},
    "smoke_detector": {"label": "Smoke Detector", "label_ar": "كاشف دخان", "icon": ""},
    "intercom": {"label": "Smart Intercom", "label_ar": "انتركم ذكي", "icon": ""},
    "parking_sensor": {"label": "Parking Sensor", "label_ar": "حساس مواقف", "icon": ""},
    "elevator": {"label": "Elevator Controller", "label_ar": "وحدة مصعد", "icon": ""},
    "environmental": {"label": "Environmental Monitor", "label_ar": "مراقب بيئي", "icon": ""},
}


class SmartPropertyService:
    """
    Smart Property & IoT Platform.

    Event-driven architecture: all device events go through
    ingest_iot_event() which processes and dispatches them.
    New device types can be added to DEVICE_TYPE_REGISTRY without
    any architectural changes.
    """

    def __init__(self, session: Session):
        self.session = session

    #  Device Management 

    def add_device(self, owner_id: int, **kwargs) -> SmartDeviceORM:
        if "device_code" not in kwargs or not kwargs["device_code"]:
            kwargs["device_code"] = _gen_device_code()
        device = SmartDeviceORM(owner_id=owner_id, **kwargs)
        self.session.add(device)
        self.session.flush()
        return device

    def list_devices(
        self,
        owner_id: int,
        property_id: int | None = None,
        device_type: str | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[SmartDeviceORM], int]:
        q = self.session.query(SmartDeviceORM).filter_by(owner_id=owner_id)
        if property_id:
            q = q.filter_by(property_id=property_id)
        if device_type:
            q = q.filter_by(device_type=device_type)
        if status:
            q = q.filter_by(status=status)
        total = q.count()
        items = q.order_by(SmartDeviceORM.device_name.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_device(self, owner_id: int, device_id: int) -> SmartDeviceORM | None:
        return self.session.query(SmartDeviceORM).filter_by(id=device_id, owner_id=owner_id).first()

    def update_device(self, owner_id: int, device_id: int, **kwargs) -> SmartDeviceORM | None:
        device = self.get_device(owner_id, device_id)
        if not device:
            return None
        for k, v in kwargs.items():
            if hasattr(device, k):
                setattr(device, k, v)
        device.updated_at = _NOW()
        self.session.flush()
        return device

    def decommission_device(self, owner_id: int, device_id: int) -> bool:
        device = self.get_device(owner_id, device_id)
        if not device:
            return False
        device.is_active = False
        device.status = "decommissioned"
        device.updated_at = _NOW()
        self.session.flush()
        return True

    def update_heartbeat(self, owner_id: int, device_id: int, health_score: int = 100,
                          battery: int | None = None, signal: int | None = None) -> bool:
        device = self.get_device(owner_id, device_id)
        if not device:
            return False
        device.last_heartbeat_at = _NOW()
        device.status = "online"
        device.health_score = health_score
        if battery is not None:
            device.battery_level = battery
        if signal is not None:
            device.signal_strength = signal
        device.updated_at = _NOW()
        self.session.flush()
        return True

    def get_fleet_health(self, owner_id: int) -> dict:
        devices = self.session.query(SmartDeviceORM).filter_by(owner_id=owner_id, is_active=True).all()
        total = len(devices)
        if not total:
            return {
                "total": 0,
                "online": 0,
                "offline": 0,
                "low_battery": 0,
                "avg_health_score": 0,
                "health_pct": 100,
                "active_alerts": 0,
                "by_type": {},
            }
        online = sum(1 for d in devices if d.status == "online")
        offline = sum(1 for d in devices if d.status in ("offline", "unreachable"))
        low_battery = sum(1 for d in devices if d.battery_level is not None and d.battery_level < 20)
        avg_health = round(sum(d.health_score for d in devices) / total)
        alerts = self.session.query(SmartAlertORM).filter_by(owner_id=owner_id, is_resolved=False).count()

        return {
            "total": total,
            "online": online,
            "offline": offline,
            "low_battery": low_battery,
            "avg_health_score": avg_health,
            "health_pct": round((online / total) * 100),
            "active_alerts": alerts,
            "by_type": self._count_by_type(devices),
        }

    def _count_by_type(self, devices: list[SmartDeviceORM]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for d in devices:
            counts[d.device_type] = counts.get(d.device_type, 0) + 1
        return counts

    #  Access Rules 

    def create_access_rule(self, owner_id: int, **kwargs) -> SmartAccessRuleORM:
        rule = SmartAccessRuleORM(owner_id=owner_id, **kwargs)
        self.session.add(rule)
        self.session.flush()
        return rule

    def list_access_rules(
        self, owner_id: int, device_id: int | None = None,
        page: int = 1, page_size: int = 20,
    ) -> tuple[list[SmartAccessRuleORM], int]:
        q = self.session.query(SmartAccessRuleORM).filter_by(owner_id=owner_id)
        if device_id:
            q = q.filter_by(device_id=device_id)
        total = q.count()
        items = q.order_by(SmartAccessRuleORM.rule_name.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_access_rule(self, owner_id: int, rule_id: int) -> SmartAccessRuleORM | None:
        return self.session.query(SmartAccessRuleORM).filter_by(id=rule_id, owner_id=owner_id).first()

    def toggle_access_rule(self, owner_id: int, rule_id: int) -> SmartAccessRuleORM | None:
        rule = self.get_access_rule(owner_id, rule_id)
        if not rule:
            return None
        rule.is_active = not rule.is_active
        rule.updated_at = _NOW()
        self.session.flush()
        return rule

    def _get_vendor_client(self, device: SmartDeviceORM):
        """Build a live vendor API client from the device's config_json, e.g.
        config_json = {"vendor": "tuya", "external_device_id": "...",
                        "client_id": "...", "client_secret": "...", "data_center": "eu"}
        Returns None if no vendor is configured (device is virtual/simulated)."""
        try:
            cfg = json.loads(device.config_json or "{}")
        except Exception:
            cfg = {}
        vendor = cfg.get("vendor")
        if vendor == "tuya":
            from infrastructure.smart_property.vendors.tuya import TuyaClient
            client_id = cfg.get("client_id") or _settings_get("TUYA_CLIENT_ID")
            client_secret = cfg.get("client_secret") or _settings_get("TUYA_CLIENT_SECRET")
            data_center = cfg.get("data_center") or _settings_get("TUYA_DATA_CENTER", "eu")
            if not (client_id and client_secret and cfg.get("external_device_id")):
                return None, None
            return TuyaClient(client_id, client_secret, data_center), cfg["external_device_id"]
        # Other vendors (Yale, August, etc.) can be added here following the
        # same (client, external_id) contract once their cloud APIs are wired.
        return None, None

    #  Vendor Integration Hub 

    def connect_vendor(self, owner_id: int, vendor_id: str, credentials: dict) -> VendorIntegrationORM:
        """Persist a smart-lock vendor connection (or reconnect an existing one)."""
        existing = (
            self.session.query(VendorIntegrationORM)
            .filter_by(owner_id=owner_id, vendor_id=vendor_id)
            .one_or_none()
        )
        if existing:
            existing.credentials_json = json.dumps(credentials or {})
            existing.status = "connected"
            existing.disconnected_at = None
            existing.updated_at = _NOW()
            self.session.flush()
            return existing

        integration = VendorIntegrationORM(
            owner_id=owner_id,
            vendor_id=vendor_id,
            credentials_json=json.dumps(credentials or {}),
            status="connected",
            connected_at=_NOW(),
            updated_at=_NOW(),
        )
        self.session.add(integration)
        self.session.flush()
        return integration

    def disconnect_vendor(self, owner_id: int, vendor_id: str) -> bool:
        """Mark a vendor integration as disconnected."""
        integration = (
            self.session.query(VendorIntegrationORM)
            .filter_by(owner_id=owner_id, vendor_id=vendor_id)
            .one_or_none()
        )
        if not integration:
            return False
        integration.status = "disconnected"
        integration.disconnected_at = _NOW()
        integration.updated_at = _NOW()
        self.session.flush()
        return True

    def list_vendor_integrations(self, owner_id: int) -> list[VendorIntegrationORM]:
        return (
            self.session.query(VendorIntegrationORM)
            .filter_by(owner_id=owner_id)
            .all()
        )

    def remote_unlock(self, owner_id: int, device_id: int, actor_name: str,
                       reason: str = "remote_access") -> SmartAccessEventORM:
        """Send a real unlock command to the device's vendor cloud API
        (currently Tuya-backed locks) when configured; otherwise records a
        simulated event so the access log and UI stay functional in
        environments without live hardware."""
        device = self.session.query(SmartDeviceORM).filter_by(
            id=device_id, owner_id=owner_id
        ).first()

        command_result = "simulated"
        error_detail = None
        if device is not None:
            client, external_id = self._get_vendor_client(device)
            if client is not None:
                try:
                    client.unlock(external_id)
                    command_result = "vendor_dispatched"
                except Exception as exc:  # noqa: BLE001
                    command_result = "vendor_failed"
                    error_detail = str(exc)
                    logger.warning("Remote unlock vendor dispatch failed for device %s: %s", device_id, exc)

        event = SmartAccessEventORM(
            owner_id=owner_id,
            device_id=device_id,
            event_type="remote_unlock",
            access_granted=command_result != "vendor_failed",
            actor_type="admin",
            actor_name=actor_name,
            method_used="remote_command",
            raw_device_data=json.dumps({
                "reason": reason, "method": "remote_unlock",
                "command_result": command_result, "error": error_detail,
            }),
        )
        self.session.add(event)
        self.update_heartbeat(owner_id, device_id)
        self.session.flush()
        return event

    #  IoT Event Ingestion 

    def ingest_iot_event(
        self,
        owner_id: int,
        device_id: int | None,
        property_id: int | None,
        event_category: str,
        event_type: str,
        severity: str = "info",
        payload: dict | None = None,
    ) -> IoTEventStreamORM:
        """
        Central IoT event ingestion pipeline.

        This is the extension point: add new event_category handlers
        in _process_event() as new device types are integrated.
        """
        event = IoTEventStreamORM(
            owner_id=owner_id,
            device_id=device_id,
            property_id=property_id,
            event_category=event_category,
            event_type=event_type,
            severity=severity,
            payload_json=json.dumps(payload or {}),
        )
        self.session.add(event)
        self.session.flush()

        # Process event side effects
        self._process_event(event, payload or {})
        return event

    def _process_event(self, event: IoTEventStreamORM, payload: dict) -> None:
        """Event processor — dispatches to category handlers."""
        handlers = {
            "access": self._handle_access_event,
            "device_health": self._handle_health_event,
            "security": self._handle_security_event,
            "environmental": self._handle_environmental_event,
            "utility": self._handle_utility_event,
        }
        handler = handlers.get(event.event_category)
        if handler:
            handler(event, payload)
        event.processed = True
        event.processed_at = _NOW()

    def _handle_access_event(self, event: IoTEventStreamORM, payload: dict) -> None:
        access_ev = SmartAccessEventORM(
            owner_id=event.owner_id,
            device_id=event.device_id,
            property_id=event.property_id,
            event_type=event.event_type,
            access_granted=payload.get("access_granted", False),
            denial_reason=payload.get("denial_reason"),
            actor_type=payload.get("actor_type"),
            actor_id=payload.get("actor_id"),
            actor_name=payload.get("actor_name"),
            method_used=payload.get("method"),
            raw_device_data=event.payload_json,
        )
        # Anomaly detection: access outside business hours or repeated failures
        if not payload.get("access_granted") and payload.get("attempt_count", 0) >= 3:
            access_ev.is_anomaly = True
            access_ev.anomaly_reason = "Multiple failed access attempts"
            self._create_alert(
                event.owner_id, event.device_id, event.property_id,
                "security", "high",
                "Multiple Failed Access Attempts",
                f"Device ID {event.device_id} has had 3+ consecutive failed access attempts.",
            )
        self.session.add(access_ev)

    def _handle_health_event(self, event: IoTEventStreamORM, payload: dict) -> None:
        if event.device_id:
            device = self.session.query(SmartDeviceORM).filter_by(id=event.device_id).first()
            if device:
                if event.event_type == "offline":
                    device.status = "offline"
                    device.last_offline_at = _NOW()
                    device.offline_count_30d += 1
                    self._create_alert(
                        event.owner_id, event.device_id, event.property_id,
                        "device_offline", "medium",
                        f"Device Offline: {device.device_name}",
                        f"{device.device_name} has gone offline.",
                    )
                elif event.event_type == "low_battery":
                    device.battery_level = payload.get("battery_level", 0)
                    self._create_alert(
                        event.owner_id, event.device_id, event.property_id,
                        "low_battery", "low",
                        f"Low Battery: {device.device_name}",
                        f"{device.device_name} battery is at {device.battery_level}%.",
                    )
                device.updated_at = _NOW()

    def _handle_security_event(self, event: IoTEventStreamORM, payload: dict) -> None:
        severity = event.severity
        if severity in ("critical", "high"):
            self._create_alert(
                event.owner_id, event.device_id, event.property_id,
                "security", severity,
                f"Security Alert: {event.event_type.replace('_', ' ').title()}",
                payload.get("description", "Security event detected."),
            )

    def _handle_environmental_event(self, event: IoTEventStreamORM, payload: dict) -> None:
        if event.severity in ("critical", "high"):
            self._create_alert(
                event.owner_id, event.device_id, event.property_id,
                "environmental", event.severity,
                f"Environmental Alert: {event.event_type.replace('_', ' ').title()}",
                payload.get("description", "Environmental threshold exceeded."),
            )

    def _handle_utility_event(self, event: IoTEventStreamORM, payload: dict) -> None:
        if payload.get("anomaly_detected"):
            self._create_alert(
                event.owner_id, event.device_id, event.property_id,
                "utility_anomaly", "medium",
                "Utility Usage Anomaly Detected",
                payload.get("description", "Unusual utility consumption detected."),
            )

    def _create_alert(
        self, owner_id: int, device_id: int | None, property_id: int | None,
        alert_type: str, severity: str, title: str, description: str,
    ) -> SmartAlertORM:
        # Deduplicate: don't create same unresolved alert twice
        existing = (
            self.session.query(SmartAlertORM)
            .filter_by(
                owner_id=owner_id,
                device_id=device_id,
                alert_type=alert_type,
                is_resolved=False,
            )
            .first()
        )
        if existing:
            return existing
        alert = SmartAlertORM(
            owner_id=owner_id,
            device_id=device_id,
            property_id=property_id,
            alert_type=alert_type,
            severity=severity,
            title=title,
            description=description,
        )
        self.session.add(alert)
        return alert

    #  Access Events & Analytics 

    def get_access_events(
        self, owner_id: int, device_id: int | None = None,
        anomalies_only: bool = False, limit: int = 50,
    ) -> list[SmartAccessEventORM]:
        q = self.session.query(SmartAccessEventORM).filter_by(owner_id=owner_id)
        if device_id:
            q = q.filter_by(device_id=device_id)
        if anomalies_only:
            q = q.filter_by(is_anomaly=True)
        return q.order_by(SmartAccessEventORM.occurred_at.desc()).limit(limit).all()

    def get_alerts(
        self, owner_id: int, resolved: bool = False, page: int = 1, page_size: int = 20
    ) -> tuple[list[SmartAlertORM], int]:
        q = self.session.query(SmartAlertORM).filter_by(owner_id=owner_id, is_resolved=resolved)
        total = q.count()
        items = q.order_by(SmartAlertORM.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def acknowledge_alert(self, owner_id: int, alert_id: int, acknowledged_by: int) -> bool:
        alert = self.session.query(SmartAlertORM).filter_by(id=alert_id, owner_id=owner_id).first()
        if not alert:
            return False
        alert.is_acknowledged = True
        alert.acknowledged_by_id = acknowledged_by
        alert.acknowledged_at = _NOW()
        self.session.flush()
        return True

    def resolve_alert(self, owner_id: int, alert_id: int) -> bool:
        alert = self.session.query(SmartAlertORM).filter_by(id=alert_id, owner_id=owner_id).first()
        if not alert:
            return False
        alert.is_resolved = True
        alert.resolved_at = _NOW()
        self.session.flush()
        return True

    def get_iot_events(
        self, owner_id: int, device_id: int | None = None,
        category: str | None = None, limit: int = 100,
    ) -> list[IoTEventStreamORM]:
        q = self.session.query(IoTEventStreamORM).filter_by(owner_id=owner_id)
        if device_id:
            q = q.filter_by(device_id=device_id)
        if category:
            q = q.filter_by(event_category=category)
        return q.order_by(IoTEventStreamORM.occurred_at.desc()).limit(limit).all()
