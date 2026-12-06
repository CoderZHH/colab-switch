"""OAuth2 helpers, environment diagnostics, and concurrent Colab API querying."""

from __future__ import annotations

import json
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib import metadata, resources
from typing import Dict, List, Optional, Tuple

import requests
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from pydantic import BaseModel, Field

from colab_cli.auth import PUBLIC_SCOPES, REMOTE_REDIRECT_URI
from colab_cli.client import Client, Prod, shape_display_label

from colab_switch.store import AccountMeta, AccountStore, TelemetryPoint

GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
_OAUTH_FLOW_TTL_SECONDS = 600


class AssignmentInfo(BaseModel):
    endpoint: str
    accelerator: str
    variant: str
    machine_shape: str
    local_name: Optional[str] = None


class AccountStatus(BaseModel):
    email: str
    alias: str = ""
    name: str = ""
    picture: str = ""
    is_active: bool = False
    balance: Optional[float] = None
    usage_rate: Optional[float] = None
    assignments_count: int = 0
    assignments: List[AssignmentInfo] = Field(default_factory=list)
    error: Optional[str] = None
    checked_at: float = Field(default_factory=time.time)


class EnvironmentInfo(BaseModel):
    colab_cli_in_path: bool = False
    colab_cli_path: Optional[str] = None
    colab_cli_version: str = "unknown"
    keyring_mode: str = "os-keyring"
    official_token_present: bool = False


class DashboardSummary(BaseModel):
    active_email: Optional[str] = None
    total_accounts: int = 0
    total_balance: float = 0.0
    total_usage_rate: float = 0.0
    total_active_vms: int = 0
    accounts: List[AccountStatus] = Field(default_factory=list)
    telemetry: List[TelemetryPoint] = Field(default_factory=list)
    environment: EnvironmentInfo = Field(default_factory=EnvironmentInfo)
    checked_at: float = Field(default_factory=time.time)


class PendingOAuthManager:
    """Keeps active InstalledAppFlow instances in memory so PKCE verifiers match."""

    def __init__(self) -> None:
        self._flows: Dict[str, Tuple[InstalledAppFlow, float]] = {}

    def _prune(self) -> None:
        now = time.time()
        expired = [k for k, (_, ts) in self._flows.items() if now - ts > _OAUTH_FLOW_TTL_SECONDS]
        for k in expired:
            del self._flows[k]

    def start(self) -> Tuple[str, str]:
        self._prune()
        client_config = load_official_oauth_config()
        flow = InstalledAppFlow.from_client_config(client_config, PUBLIC_SCOPES)
        flow.redirect_uri = REMOTE_REDIRECT_URI
        auth_url, _ = flow.authorization_url(prompt="consent", token_usage="remote")
        flow_id = uuid.uuid4().hex
        self._flows[flow_id] = (flow, time.time())
        return flow_id, auth_url

    def finish(self, flow_id: str, code: str) -> Credentials:
        self._prune()
        entry = self._flows.pop(flow_id, None)
        if not entry:
            raise ValueError("Authorization session expired or not found. Please start again.")
        flow, _ = entry
        flow.fetch_token(code=code.strip())
        return flow.credentials


def load_official_oauth_config() -> dict:
    """Reuse the official public OAuth2 client config bundled in google-colab-cli."""
    config_resource = resources.files("colab_cli").joinpath("oauth_config.json")
    return json.loads(config_resource.read_text(encoding="utf-8"))


def inspect_environment(store: AccountStore) -> EnvironmentInfo:
    colab_path = shutil.which("colab")
    try:
        colab_ver = metadata.version("google-colab-cli")
    except Exception:
        colab_ver = "unknown"
    return EnvironmentInfo(
        colab_cli_in_path=bool(colab_path),
        colab_cli_path=colab_path,
        colab_cli_version=colab_ver,
        keyring_mode=store.keyring_mode,
        official_token_present=bool(store.get_official_token()),
    )


def credentials_from_token_json(token_json: str) -> Tuple[Credentials, bool]:
    """Load credentials and refresh if expired. Returns (creds, was_refreshed)."""
    creds = Credentials.from_authorized_user_info(json.loads(token_json), PUBLIC_SCOPES)
    refreshed = False
    if not creds.valid and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        refreshed = True
    return creds, refreshed


def fetch_google_profile(creds: Credentials) -> dict:
    """Fetch email, display name, and avatar URL using the OAuth2 access token."""
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
    resp = requests.get(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {creds.token}"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def import_official_account(store: AccountStore, alias: str = "") -> Optional[AccountMeta]:
    """Import whatever account is currently logged into official google-colab-cli."""
    token_json = store.get_official_token()
    if not token_json:
        return None
    creds, refreshed = credentials_from_token_json(token_json)
    if refreshed:
        token_json = creds.to_json()
        store.set_official_token(token_json)
    profile = fetch_google_profile(creds)
    email = profile.get("email")
    if not email:
        raise RuntimeError("Could not determine email address from official Colab CLI token.")
    meta = store.upsert_account(
        email=email,
        token_json=token_json,
        alias=alias,
        name=profile.get("name", ""),
        picture=profile.get("picture", ""),
        activate=True,
    )
    store.snapshot_official_sessions(meta.email)
    return meta


def sync_active_from_official(store: AccountStore) -> Optional[str]:
    """Ensure registry knows if user already logged in via official `colab` CLI."""
    reg = store.load_registry()
    if reg.accounts:
        return reg.active_email
    try:
        meta = import_official_account(store)
        return meta.email if meta else None
    except Exception:
        return None


def _query_single_account(store: AccountStore, meta: AccountMeta, active_email: Optional[str]) -> AccountStatus:
    is_active = bool(active_email and meta.email.lower() == active_email.lower())
    token_json = store.get_token(meta.email)
    if not token_json:
        return AccountStatus(
            email=meta.email,
            alias=meta.alias,
            name=meta.name,
            picture=meta.picture,
            is_active=is_active,
            error="Vault token missing. Re-add this account.",
        )

    try:
        creds, refreshed = credentials_from_token_json(token_json)
        if refreshed:
            updated = creds.to_json()
            store.save_token(meta.email, updated)
            if is_active:
                store.set_official_token(updated)

        authed_session = AuthorizedSession(creds)
        client = Client(Prod(), authed_session)
        usage = client.get_consumption_user_info()
        raw_assignments = client.list_assignments()

        local_sessions = store.get_account_sessions_snapshot(meta.email)
        endpoint_to_name = {
            v.get("endpoint"): name
            for name, v in local_sessions.items()
            if isinstance(v, dict) and v.get("endpoint")
        }

        assignments: List[AssignmentInfo] = []
        for a in raw_assignments:
            variant_name = a.variant.name if hasattr(a.variant, "name") else str(a.variant)
            acc_name = a.accelerator.value if hasattr(a.accelerator, "value") else str(a.accelerator)
            assignments.append(
                AssignmentInfo(
                    endpoint=a.endpoint,
                    accelerator=acc_name,
                    variant=variant_name,
                    machine_shape=shape_display_label(a.machine_shape),
                    local_name=endpoint_to_name.get(a.endpoint),
                )
            )

        return AccountStatus(
            email=meta.email,
            alias=meta.alias,
            name=meta.name,
            picture=meta.picture,
            is_active=is_active,
            balance=round(float(usage.paid_compute_units_balance), 2),
            usage_rate=round(float(usage.consumption_rate_hourly), 2),
            assignments_count=len(assignments) or int(usage.assignments_count),
            assignments=assignments,
        )
    except Exception as exc:
        return AccountStatus(
            email=meta.email,
            alias=meta.alias,
            name=meta.name,
            picture=meta.picture,
            is_active=is_active,
            error=str(exc),
        )


def query_all_accounts(store: AccountStore) -> DashboardSummary:
    """Concurrently fetch real-time CU balance and running runtimes across all accounts."""
    sync_active_from_official(store)
    reg = store.load_registry()
    accounts_meta = list(reg.accounts.values())
    env_info = inspect_environment(store)

    if not accounts_meta:
        return DashboardSummary(
            active_email=reg.active_email,
            telemetry=store.load_telemetry(),
            environment=env_info,
        )

    results_by_email: Dict[str, AccountStatus] = {}
    max_workers = min(6, len(accounts_meta))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_query_single_account, store, meta, reg.active_email): meta.email
            for meta in accounts_meta
        }
        for future in as_completed(futures):
            status = future.result()
            results_by_email[status.email] = status

    ordered = [results_by_email[m.email] for m in accounts_meta if m.email in results_by_email]
    ordered.sort(key=lambda a: (not a.is_active, -(a.balance if a.balance is not None else -1.0)))

    total_balance = round(sum(a.balance for a in ordered if a.balance is not None), 2)
    total_rate = round(sum(a.usage_rate for a in ordered if a.usage_rate is not None), 2)
    total_vms = sum(a.assignments_count for a in ordered)
    telemetry = store.record_telemetry(total_balance, total_rate, total_vms)

    return DashboardSummary(
        active_email=reg.active_email,
        total_accounts=len(ordered),
        total_balance=total_balance,
        total_usage_rate=total_rate,
        total_active_vms=total_vms,
        accounts=ordered,
        telemetry=telemetry,
        environment=inspect_environment(store),
    )


def unassign_remote_vm(store: AccountStore, email: str, endpoint: str) -> None:
    """Stop/unassign a running Colab runtime on any managed account."""
    meta = store.resolve_account(email)
    if not meta:
        raise KeyError(f"Account not found: {email}")
    token_json = store.get_token(meta.email)
    if not token_json:
        raise RuntimeError(f"No token found for {meta.email}")
    creds, refreshed = credentials_from_token_json(token_json)
    if refreshed:
        updated = creds.to_json()
        store.save_token(meta.email, updated)
        if (store.get_active_email() or "").lower() == meta.email.lower():
            store.set_official_token(updated)
    client = Client(Prod(), AuthorizedSession(creds))
    client.unassign(endpoint)
    store.remove_endpoint_from_sessions(meta.email, endpoint)
