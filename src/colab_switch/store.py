"""Account metadata, OS keyring token vault (with 0600 fallback), telemetry, and official colab-cli sync."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import keyring
from pydantic import BaseModel, Field

from colab_cli.auth import KEYRING_SERVICE_NAME as OFFICIAL_KEYRING_SERVICE
from colab_cli.auth import KEYRING_USERNAME as OFFICIAL_KEYRING_USERNAME

SWITCH_KEYRING_SERVICE = "colab-switch"
CONFIG_DIR = Path.home() / ".config" / "colab-switch"
ACCOUNTS_FILE = CONFIG_DIR / "accounts.json"
FALLBACK_VAULT_FILE = CONFIG_DIR / "vault.json"
TELEMETRY_FILE = CONFIG_DIR / "telemetry.json"
SESSIONS_ARCHIVE_DIR = CONFIG_DIR / "sessions"
OFFICIAL_SESSIONS_FILE = Path.home() / ".config" / "colab-cli" / "sessions.json"
OFFICIAL_LEGACY_TOKEN_FILE = Path.home() / ".config" / "colab-cli" / "token.json"

_OWNER_ONLY = 0o600
_MAX_TELEMETRY_POINTS = 96


class AccountMeta(BaseModel):
    email: str
    alias: str = ""
    name: str = ""
    picture: str = ""
    added_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_used_at: Optional[str] = None


class AccountsRegistry(BaseModel):
    active_email: Optional[str] = None
    accounts: Dict[str, AccountMeta] = Field(default_factory=dict)


class TelemetryPoint(BaseModel):
    ts: float = Field(default_factory=time.time)
    total_balance: float = 0.0
    total_usage_rate: float = 0.0
    total_active_vms: int = 0


def _safe_filename(email: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]", "_", email.lower())
    digest = hashlib.sha256(email.lower().encode("utf-8")).hexdigest()[:8]
    return f"{slug}_{digest}.json"


def _write_private_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, indent=2, ensure_ascii=False)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _OWNER_ONLY)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(path, _OWNER_ONLY)
    except OSError:
        pass


def _read_json_file(path: Path, default: object = None):
    if default is None:
        default = {}
    if not path.exists():
        return default
    try:
        raw = path.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else default
    except Exception:
        return default


class AccountStore:
    """Manages multiple Google Colab CLI accounts without patching google-colab-cli."""

    def __init__(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        SESSIONS_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
        self._keyring_mode = "os-keyring"

    @property
    def keyring_mode(self) -> str:
        return self._keyring_mode

    def load_registry(self) -> AccountsRegistry:
        data = _read_json_file(ACCOUNTS_FILE, {})
        if not data:
            return AccountsRegistry()
        try:
            return AccountsRegistry.model_validate(data)
        except Exception:
            return AccountsRegistry()

    def save_registry(self, registry: AccountsRegistry) -> None:
        _write_private_json(ACCOUNTS_FILE, registry.model_dump(mode="json"))

    def list_accounts(self) -> List[AccountMeta]:
        reg = self.load_registry()
        return list(reg.accounts.values())

    def get_active_email(self) -> Optional[str]:
        return self.load_registry().active_email

    def resolve_account(self, identifier: str) -> Optional[AccountMeta]:
        """Resolve an account by exact email, case-insensitive alias, or unique prefix."""
        reg = self.load_registry()
        key = identifier.strip().lower()
        if not key:
            return None
        for email, meta in reg.accounts.items():
            if email.lower() == key or (meta.alias and meta.alias.lower() == key):
                return meta
        matches = [
            meta
            for email, meta in reg.accounts.items()
            if email.lower().startswith(key)
            or (meta.alias and meta.alias.lower().startswith(key))
        ]
        if len(matches) == 1:
            return matches[0]
        return None

    # --- Keychain token vault with graceful 0600 fallback ---

    @staticmethod
    def _vault_username(email: str) -> str:
        return f"account:{email.lower()}"

    def _fallback_read(self, key: str) -> Optional[str]:
        vault = _read_json_file(FALLBACK_VAULT_FILE, {})
        return vault.get(key)

    def _fallback_write(self, key: str, value: str) -> None:
        vault = _read_json_file(FALLBACK_VAULT_FILE, {})
        vault[key] = value
        _write_private_json(FALLBACK_VAULT_FILE, vault)

    def _fallback_delete(self, key: str) -> None:
        vault = _read_json_file(FALLBACK_VAULT_FILE, {})
        if key in vault:
            del vault[key]
            _write_private_json(FALLBACK_VAULT_FILE, vault)

    def save_token(self, email: str, token_json: str) -> None:
        user = self._vault_username(email)
        try:
            keyring.set_password(SWITCH_KEYRING_SERVICE, user, token_json)
            self._keyring_mode = "os-keyring"
        except Exception:
            self._keyring_mode = "file-0600-fallback"
            self._fallback_write(user, token_json)

    def get_token(self, email: str) -> Optional[str]:
        user = self._vault_username(email)
        try:
            val = keyring.get_password(SWITCH_KEYRING_SERVICE, user)
            if val:
                self._keyring_mode = "os-keyring"
                return val
        except Exception:
            self._keyring_mode = "file-0600-fallback"
        return self._fallback_read(user)

    def delete_token(self, email: str) -> None:
        user = self._vault_username(email)
        try:
            keyring.delete_password(SWITCH_KEYRING_SERVICE, user)
        except Exception:
            pass
        self._fallback_delete(user)

    def get_official_token(self) -> Optional[str]:
        try:
            val = keyring.get_password(OFFICIAL_KEYRING_SERVICE, OFFICIAL_KEYRING_USERNAME)
            if val:
                return val
        except Exception:
            pass
        if OFFICIAL_LEGACY_TOKEN_FILE.exists():
            try:
                return OFFICIAL_LEGACY_TOKEN_FILE.read_text(encoding="utf-8")
            except Exception:
                return None
        return None

    def set_official_token(self, token_json: str) -> None:
        try:
            keyring.set_password(OFFICIAL_KEYRING_SERVICE, OFFICIAL_KEYRING_USERNAME, token_json)
            return
        except Exception:
            # Headless Linux without keyring: write legacy token path so official CLI can still read it
            _write_private_json(OFFICIAL_LEGACY_TOKEN_FILE, json.loads(token_json))

    # --- Telemetry ring buffer ---

    def record_telemetry(self, total_balance: float, total_usage_rate: float, total_active_vms: int) -> List[TelemetryPoint]:
        raw = _read_json_file(TELEMETRY_FILE, [])
        points: List[TelemetryPoint] = []
        if isinstance(raw, list):
            for item in raw[-_MAX_TELEMETRY_POINTS:]:
                try:
                    points.append(TelemetryPoint.model_validate(item))
                except Exception:
                    continue
        now = time.time()
        # Avoid spamming points if refreshed within 10 seconds and values unchanged
        should_append = True
        if points:
            last = points[-1]
            same_vals = (
                abs(last.total_balance - total_balance) < 0.005
                and abs(last.total_usage_rate - total_usage_rate) < 0.005
                and last.total_active_vms == total_active_vms
            )
            if same_vals and (now - last.ts) < 12:
                should_append = False
        if should_append:
            points.append(
                TelemetryPoint(
                    ts=now,
                    total_balance=round(total_balance, 2),
                    total_usage_rate=round(total_usage_rate, 2),
                    total_active_vms=total_active_vms,
                )
            )
            points = points[-_MAX_TELEMETRY_POINTS:]
            _write_private_json(TELEMETRY_FILE, [p.model_dump(mode="json") for p in points])
        return points

    def load_telemetry(self) -> List[TelemetryPoint]:
        raw = _read_json_file(TELEMETRY_FILE, [])
        out: List[TelemetryPoint] = []
        if isinstance(raw, list):
            for item in raw[-_MAX_TELEMETRY_POINTS:]:
                try:
                    out.append(TelemetryPoint.model_validate(item))
                except Exception:
                    continue
        return out

    # --- Per-account sessions.json snapshots ---

    def _snapshot_path(self, email: str) -> Path:
        return SESSIONS_ARCHIVE_DIR / _safe_filename(email)

    def snapshot_official_sessions(self, email: str) -> None:
        data = _read_json_file(OFFICIAL_SESSIONS_FILE, {})
        _write_private_json(self._snapshot_path(email), data)

    def restore_official_sessions(self, email: str) -> None:
        snap = _read_json_file(self._snapshot_path(email), {})
        _write_private_json(OFFICIAL_SESSIONS_FILE, snap)

    def get_account_sessions_snapshot(self, email: str) -> dict:
        if email.lower() == (self.get_active_email() or "").lower():
            return _read_json_file(OFFICIAL_SESSIONS_FILE, {})
        return _read_json_file(self._snapshot_path(email), {})

    def remove_endpoint_from_sessions(self, email: str, endpoint: str) -> None:
        """Prune a terminated endpoint from both snapshot and official sessions.json if active."""
        snap_path = self._snapshot_path(email)
        paths = (
            [snap_path, OFFICIAL_SESSIONS_FILE]
            if email.lower() == (self.get_active_email() or "").lower()
            else [snap_path]
        )
        for path in paths:
            data = _read_json_file(path, {})
            if not data:
                continue
            filtered = {k: v for k, v in data.items() if v.get("endpoint") != endpoint}
            if len(filtered) != len(data):
                _write_private_json(path, filtered)

    # --- Account CRUD & Switching ---

    def upsert_account(
        self,
        email: str,
        token_json: str,
        *,
        alias: str = "",
        name: str = "",
        picture: str = "",
        activate: bool = False,
    ) -> AccountMeta:
        email_norm = email.strip().lower()
        reg = self.load_registry()
        existing = reg.accounts.get(email_norm)
        meta = AccountMeta(
            email=email_norm,
            alias=alias.strip() if alias.strip() else (existing.alias if existing else ""),
            name=name or (existing.name if existing else ""),
            picture=picture or (existing.picture if existing else ""),
            added_at=existing.added_at if existing else datetime.now(timezone.utc).isoformat(),
            last_used_at=(
                datetime.now(timezone.utc).isoformat()
                if activate
                else (existing.last_used_at if existing else None)
            ),
        )
        self.save_token(email_norm, token_json)
        reg.accounts[email_norm] = meta
        if activate or not reg.active_email:
            if reg.active_email and reg.active_email != email_norm:
                self.snapshot_official_sessions(reg.active_email)
            self.set_official_token(token_json)
            if reg.active_email and reg.active_email != email_norm:
                self.restore_official_sessions(email_norm)
            reg.active_email = email_norm
            meta.last_used_at = datetime.now(timezone.utc).isoformat()
        self.save_registry(reg)
        return meta

    def update_alias(self, email: str, alias: str) -> AccountMeta:
        email_norm = email.strip().lower()
        reg = self.load_registry()
        if email_norm not in reg.accounts:
            raise KeyError(f"Account not found: {email}")
        reg.accounts[email_norm].alias = alias.strip()
        self.save_registry(reg)
        return reg.accounts[email_norm]

    def switch_active(self, identifier: str) -> AccountMeta:
        meta = self.resolve_account(identifier)
        if not meta:
            raise KeyError(f"Account not found: {identifier}")
        token_json = self.get_token(meta.email)
        if not token_json:
            raise RuntimeError(f"No saved OAuth token in vault for {meta.email}")

        reg = self.load_registry()
        prev_email = reg.active_email
        if prev_email and prev_email != meta.email:
            self.snapshot_official_sessions(prev_email)

        self.set_official_token(token_json)
        if prev_email != meta.email:
            self.restore_official_sessions(meta.email)

        reg.active_email = meta.email
        reg.accounts[meta.email].last_used_at = datetime.now(timezone.utc).isoformat()
        self.save_registry(reg)
        return reg.accounts[meta.email]

    def remove_account(self, identifier: str) -> str:
        meta = self.resolve_account(identifier)
        if not meta:
            raise KeyError(f"Account not found: {identifier}")
        reg = self.load_registry()
        self.delete_token(meta.email)
        snap = self._snapshot_path(meta.email)
        if snap.exists():
            snap.unlink()
        del reg.accounts[meta.email]
        if reg.active_email == meta.email:
            reg.active_email = next(iter(reg.accounts.keys()), None)
            if reg.active_email:
                next_token = self.get_token(reg.active_email)
                if next_token:
                    self.set_official_token(next_token)
                    self.restore_official_sessions(reg.active_email)
        self.save_registry(reg)
        return meta.email
