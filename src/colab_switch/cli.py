"""Typer + Rich CLI entrypoint for Colab Switch."""

from __future__ import annotations

import json
import threading
import time
import webbrowser
from importlib import resources
from typing import Optional

import typer
import uvicorn
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from colab_switch import __version__
from colab_switch.colab_api import (
    PendingOAuthManager,
    fetch_google_profile,
    import_official_account,
    query_all_accounts,
    unassign_remote_vm,
)
from colab_switch.store import AccountStore

app = typer.Typer(
    name="colab-switch",
    help="Multi-account switcher & real-time compute-unit dashboard for official google-colab-cli.",
    no_args_is_help=True,
)
console = Console()
store = AccountStore()


@app.command("ui")
def cmd_ui(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host (default localhost only)"),
    port: int = typer.Option(8787, "--port", "-p", help="Local port for the web dashboard"),
    no_open: bool = typer.Option(False, "--no-open", help="Do not automatically open browser"),
) -> None:
    """Launch the local Colab Switch web dashboard."""
    url = f"http://{host}:{port}"
    console.print(
        Panel.fit(
            f"[bold yellow]Colab Switch[/bold yellow] v{__version__}\n"
            f"Dashboard: [cyan]{url}[/cyan]\n"
            f"[dim]Press Ctrl+C to stop[/dim]",
            border_style="yellow",
        )
    )
    if not no_open:
        def _open_later() -> None:
            time.sleep(0.9)
            webbrowser.open(url)

        threading.Thread(target=_open_later, daemon=True).start()

    uvicorn.run("colab_switch.server:app", host=host, port=port, log_level="warning")


@app.command("import")
def cmd_import(
    alias: str = typer.Option("", "--alias", "-a", help="Optional label for this account"),
) -> None:
    """Import the account currently signed into official google-colab-cli."""
    meta = import_official_account(store, alias=alias)
    if not meta:
        console.print("[red]No signed-in account found in official google-colab-cli keychain.[/red]")
        console.print("Run [cyan]colab-switch add[/cyan] or sign in with [cyan]colab usage[/cyan] first.")
        raise typer.Exit(code=1)
    label = f" ({meta.alias})" if meta.alias else ""
    console.print(f"[green]✓ Imported active account:[/green] [bold]{meta.email}[/bold]{label}")


@app.command("add")
def cmd_add(
    alias: str = typer.Option("", "--alias", "-a", help="Friendly label (e.g. main-pro, school)"),
    activate: bool = typer.Option(True, "--activate/--no-activate", help="Switch official CLI to this account immediately"),
) -> None:
    """Add a new Google account via official OAuth2 copy-paste flow."""
    mgr = PendingOAuthManager()
    flow_id, auth_url = mgr.start()
    console.print("\n[bold]1. Open this URL in your browser and sign in to the Google account you want to add:[/bold]\n")
    console.print(f"[cyan]{auth_url}[/cyan]\n")
    console.print("[bold]2. Copy the authorization code displayed by Google and paste it below.[/bold]")
    code = typer.prompt("Authorization code").strip()
    creds = mgr.finish(flow_id, code)
    profile = fetch_google_profile(creds)
    email = profile.get("email")
    if not email:
        console.print("[red]Failed to read Google account email.[/red]")
        raise typer.Exit(code=1)
    meta = store.upsert_account(
        email=email,
        token_json=creds.to_json(),
        alias=alias,
        name=profile.get("name", ""),
        picture=profile.get("picture", ""),
        activate=activate,
    )
    status = "and activated in official `colab` CLI" if activate else "to vault"
    console.print(f"[green]✓ Saved [bold]{meta.email}[/bold] {status}.[/green]")


@app.command("list")
def cmd_list() -> None:
    """List saved accounts without making network calls."""
    reg = store.load_registry()
    if not reg.accounts:
        console.print("[yellow]No accounts registered yet.[/yellow] Run [cyan]colab-switch import[/cyan] or [cyan]colab-switch add[/cyan].")
        return
    table = Table(title="Saved Colab Accounts")
    table.add_column("Active", justify="center", width=6)
    table.add_column("Email", style="bold")
    table.add_column("Alias", style="cyan")
    table.add_column("Name")
    for email, meta in reg.accounts.items():
        mark = "[green]●[/green]" if email == reg.active_email else ""
        table.add_row(mark, email, meta.alias or "-", meta.name or "-")
    console.print(table)


@app.command("status")
def cmd_status(
    as_json: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
) -> None:
    """Query live Compute Units balance, burn rate, and active VMs across all accounts."""
    summary = query_all_accounts(store)
    if as_json:
        typer.echo(json.dumps(summary.model_dump(mode="json"), indent=2, ensure_ascii=False))
        return

    if not summary.accounts:
        console.print("[yellow]No accounts registered yet.[/yellow] Run [cyan]colab-switch import[/cyan] or [cyan]colab-switch add[/cyan].")
        return

    table = Table(
        title=(
            f"Colab Switch Pool · Total: [bold yellow]{summary.total_balance:.2f} CU[/bold yellow] · "
            f"Burn: [{'bold red' if summary.total_usage_rate > 0 else 'green'}]{summary.total_usage_rate:.2f}/hr[/] · "
            f"VMs: {summary.total_active_vms}"
        )
    )
    table.add_column("Active", justify="center", width=6)
    table.add_column("Account", style="bold")
    table.add_column("Balance (CU)", justify="right")
    table.add_column("Burn (/hr)", justify="right")
    table.add_column("Running VMs")

    for acc in summary.accounts:
        mark = "[green]●[/green]" if acc.is_active else ""
        label = f"{acc.email}" + (f"\n[cyan]{acc.alias}[/cyan]" if acc.alias else "")
        if acc.error:
            table.add_row(mark, label, "[red]ERR[/red]", "-", f"[red]{acc.error[:60]}[/red]")
            continue
        bal = f"[bold]{acc.balance:.2f}[/bold]" if acc.balance is not None else "-"
        rate_val = acc.usage_rate or 0.0
        rate = f"[bold red]{rate_val:.2f}[/bold red]" if rate_val > 0 else f"[dim]{rate_val:.2f}[/dim]"
        if acc.assignments:
            vms = "\n".join(
                f"{a.accelerator} ({a.machine_shape}) · {a.local_name or a.endpoint[:12]}"
                for a in acc.assignments
            )
        else:
            vms = "[dim]Idle[/dim]"
        table.add_row(mark, label, bal, rate, vms)

    console.print(table)


@app.command("use")
def cmd_use(
    account: str = typer.Argument(..., help="Email, alias, or unique prefix"),
) -> None:
    """Switch official google-colab-cli to the specified account."""
    try:
        meta = store.switch_active(account)
        label = f" ({meta.alias})" if meta.alias else ""
        console.print(f"[green]✓ Switched active Colab CLI account to [bold]{meta.email}[/bold]{label}[/green]")
    except Exception as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("best")
def cmd_best() -> None:
    """Automatically switch to the account with the highest remaining Compute Units."""
    summary = query_all_accounts(store)
    candidates = [a for a in summary.accounts if a.balance is not None and not a.error]
    if not candidates:
        console.print("[red]No healthy accounts available.[/red]")
        raise typer.Exit(code=1)
    best = max(candidates, key=lambda a: a.balance or -1.0)
    store.switch_active(best.email)
    console.print(
        f"[green]✓ Switched to highest-balance account:[/green] "
        f"[bold]{best.email}[/bold] ([bold yellow]{best.balance:.2f} CU[/bold yellow])"
    )


@app.command("stop")
def cmd_stop(
    account: str = typer.Argument(..., help="Account email or alias"),
    endpoint: str = typer.Argument(..., help="Remote runtime endpoint ID"),
) -> None:
    """Stop/unassign a running Colab runtime on any managed account."""
    try:
        unassign_remote_vm(store, account, endpoint)
        console.print(f"[green]✓ Stopped runtime [bold]{endpoint}[/bold] on {account}[/green]")
    except Exception as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("alias")
def cmd_alias(
    account: str = typer.Argument(..., help="Account email or current alias"),
    new_alias: str = typer.Argument(..., help="New friendly label"),
) -> None:
    """Set or update a friendly alias for an account."""
    meta = store.resolve_account(account)
    if not meta:
        console.print(f"[red]Account not found:[/red] {account}")
        raise typer.Exit(code=1)
    updated = store.update_alias(meta.email, new_alias)
    console.print(f"[green]✓ Updated alias for {updated.email} → [cyan]{updated.alias}[/cyan][/green]")


@app.command("remove")
def cmd_remove(
    account: str = typer.Argument(..., help="Account email or alias to remove"),
) -> None:
    """Remove an account from Colab Switch vault."""
    try:
        removed = store.remove_account(account)
        console.print(f"[green]✓ Removed {removed} from Colab Switch.[/green]")
    except Exception as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("skill")
def cmd_skill() -> None:
    """Print the bundled Agent SKILL.md for Antigravity / Claude Code / Codex."""
    skill_text = resources.files("colab_switch").joinpath("SKILL.md").read_text(encoding="utf-8")
    typer.echo(skill_text)


@app.command("version")
def cmd_version() -> None:
    """Print version."""
    typer.echo(f"colab-switch {__version__}")
