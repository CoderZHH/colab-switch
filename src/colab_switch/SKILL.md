---
name: colab-switch
description: Manage multiple Google Colab Pro accounts, monitor Compute Units across accounts, prevent idle GPU burn, and switch the active account for official `google-colab-cli`. Use before provisioning Colab GPUs when the user has multiple Google accounts or wants to check balances and active runtimes.
---

# Colab Switch Agent Skill

`colab-switch` is a thin multi-account manager and real-time compute-unit monitor for Google's official `google-colab-cli` (`colab`). Switching an account updates the official CLI's OS keychain slot and swaps its per-account `sessions.json` snapshot so all subsequent `colab` commands immediately use the selected account.

## Quick Workflow for AI Agents

1. **Inspect all accounts and live Compute Units (machine-readable)**:
   ```bash
   colab-switch status --json
   ```
   Check `total_balance`, `total_usage_rate`, and each account's `balance`, `usage_rate`, and `assignments`.

2. **Automatically pick the account with the highest remaining Compute Units**:
   ```bash
   colab-switch best
   ```
   Or switch to a specific account by email or alias:
   ```bash
   colab-switch use <email-or-alias>
   ```

3. **Run compute jobs using the official `google-colab-cli`**:
   - Prefer one-shot ephemeral jobs so the GPU is automatically released when finished:
     ```bash
     colab run --gpu T4 experiment.py
     ```
   - Or manage persistent sessions with `colab new -s <name> --gpu T4`, `colab exec`, `colab download`, and always clean up with `colab stop -s <name>`.

4. **Stop idle/forgotten VMs on any account without switching**:
   ```bash
   colab-switch stop <email-or-alias> <endpoint-id>
   ```

5. **Open the local monitoring dashboard for the human user**:
   ```bash
   colab-switch ui
   ```

## Guardrails

- Never print or read raw OS keyring tokens.
- Never run `colab-switch add` non-interactively; OAuth authorization requires the human to sign in via browser and paste the authorization code (or add accounts in the web UI via `colab-switch ui`).
- Always verify no orphaned VMs remain burning compute units after finishing an experiment (`colab-switch status --json`).
