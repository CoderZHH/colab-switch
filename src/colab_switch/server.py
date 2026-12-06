"""FastAPI local web server for Colab Switch dashboard (localhost only)."""

from __future__ import annotations

from importlib import resources
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from colab_switch import __version__
from colab_switch.colab_api import (
    DashboardSummary,
    PendingOAuthManager,
    fetch_google_profile,
    import_official_account,
    query_all_accounts,
    unassign_remote_vm,
)
from colab_switch.store import AccountStore

app = FastAPI(title="Colab Switch", version=__version__)
store = AccountStore()
oauth_manager = PendingOAuthManager()


class OAuthFinishRequest(BaseModel):
    flow_id: str
    code: str
    alias: str = ""
    activate: bool = True


class AliasUpdateRequest(BaseModel):
    alias: str


class UnassignRequest(BaseModel):
    endpoint: str


class ImportRequest(BaseModel):
    alias: str = ""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html = resources.files("colab_switch").joinpath("static/index.html").read_text(encoding="utf-8")
    return HTMLResponse(content=html)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "version": __version__}


@app.get("/api/skill")
def get_skill() -> dict:
    skill_text = resources.files("colab_switch").joinpath("SKILL.md").read_text(encoding="utf-8")
    return {"skill": skill_text}


@app.get("/api/summary", response_model=DashboardSummary)
def get_summary() -> DashboardSummary:
    return query_all_accounts(store)


@app.post("/api/accounts/import")
def api_import_official(req: Optional[ImportRequest] = None) -> dict:
    try:
        meta = import_official_account(store, alias=req.alias if req else "")
        if not meta:
            raise HTTPException(
                status_code=404,
                detail="No active account found in official google-colab-cli keychain.",
            )
        return {"ok": True, "account": meta.model_dump(mode="json")}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/oauth/start")
def api_oauth_start() -> dict:
    try:
        flow_id, auth_url = oauth_manager.start()
        return {"flow_id": flow_id, "auth_url": auth_url}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/oauth/finish")
def api_oauth_finish(req: OAuthFinishRequest) -> dict:
    try:
        creds = oauth_manager.finish(req.flow_id, req.code)
        profile = fetch_google_profile(creds)
        email = profile.get("email")
        if not email:
            raise ValueError("Unable to read Google account email from authorized token.")
        meta = store.upsert_account(
            email=email,
            token_json=creds.to_json(),
            alias=req.alias,
            name=profile.get("name", ""),
            picture=profile.get("picture", ""),
            activate=req.activate,
        )
        return {"ok": True, "account": meta.model_dump(mode="json")}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/accounts/{email:path}/switch")
def api_switch_account(email: str) -> dict:
    try:
        meta = store.switch_active(email)
        return {"ok": True, "active_email": meta.email}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/accounts/{email:path}/alias")
def api_update_alias(email: str, req: AliasUpdateRequest) -> dict:
    try:
        meta = store.update_alias(email, req.alias)
        return {"ok": True, "account": meta.model_dump(mode="json")}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/accounts/{email:path}/unassign")
def api_unassign_vm(email: str, req: UnassignRequest) -> dict:
    try:
        unassign_remote_vm(store, email, req.endpoint)
        return {"ok": True, "email": email, "endpoint": req.endpoint}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/accounts/{email:path}")
def api_delete_account(email: str) -> dict:
    try:
        removed = store.remove_account(email)
        return {"ok": True, "removed": removed, "active_email": store.get_active_email()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/switch-best")
def api_switch_best() -> dict:
    summary = query_all_accounts(store)
    candidates = [a for a in summary.accounts if a.balance is not None and not a.error]
    if not candidates:
        raise HTTPException(status_code=400, detail="No healthy accounts with balance data found.")
    best = max(candidates, key=lambda a: a.balance or -1.0)
    meta = store.switch_active(best.email)
    return {
        "ok": True,
        "active_email": meta.email,
        "balance": best.balance,
    }
