---
name: colab-switch
description: Use Google Colab cloud GPU/TPU compute efficiently via official `google-colab-cli` and `colab-switch` multi-account routing. Trigger whenever the user asks to run Python code, ML/DL experiments, paper reproductions, simulations, or heavy compute on Google Colab, check Colab Compute Units (CU), switch Google Pro accounts, or set up Colab CLI / Colab Switch. Replaces slow, token-heavy browser clicks on the Colab web UI with direct CLI execution.
---

# Colab Switch & Cloud Compute Skill

This skill equips any AI Agent (Antigravity, Claude Code, Codex, etc.) to bootstrap, route, monitor, and run cloud GPU/TPU workloads on Google Colab through Google's official `google-colab-cli` (`colab`) paired with `colab-switch`.

## Core Rules (Always Follow)

1. **Never use browser automation to operate the Colab web notebook UI.** Clicking around `colab.research.google.com` in a browser wastes tokens, breaks on idle disconnects, and isolates files from the local workspace. Always use the CLI workflow below.
2. **Self-bootstrap missing tools before running jobs.** If the user does not yet have `uv`, `google-colab-cli`, or `colab-switch` installed, install them cleanly first instead of asking the user to figure out Python environments.
3. **Never burn Compute Units (CU) unnecessarily.** Prefer one-shot `colab run` (auto-provisions and auto-terminates the VM). If using a persistent session (`colab new`), always call `colab stop` immediately after downloading results.
4. **Keep the web dashboard silent by default, surface the command at the end.** Do **NOT** auto-launch `colab-switch ui` in the background during normal compute runs. Instead, after finishing initial setup or after completing a Colab compute task, include a brief closing tip showing the command `colab-switch ui` so the user can open the local dashboard whenever they want to visually inspect balances, add another Google Pro account, or stop running VMs.

---

## Step 1: Bootstrap & Environment Check

Run a quick non-destructive check first:

```bash
which uv colab colab-switch || true
```

Install any missing pieces in order:

1. **If `uv` is missing** (macOS / Linux):
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```
   *(If `uv` is unavailable on the user's platform, fall back to `pip install google-colab-cli git+https://github.com/CoderZHH/colab-switch`.)*
2. **If `colab` (official `google-colab-cli`) is missing**:
   ```bash
   uv tool install google-colab-cli
   ```
3. **If `colab-switch` is missing**:
   ```bash
   uv tool install git+https://github.com/CoderZHH/colab-switch
   ```
4. **Check account authorization**:
   ```bash
   colab-switch status --json
   ```
   - If `total_accounts == 0`, check if official `colab` already has a token (`colab-switch import`).
   - If still no account is signed in, **do NOT hang waiting for interactive TTY input** inside a non-interactive shell. Instruct the user to run `colab-switch ui` (click "添加账号") or run `colab-switch add` in their own terminal to complete the official Google OAuth copy-paste authorization, then reply once done.

---

## Step 2: Autonomous Multi-Account Compute Routing

Before every compute job:

1. **Inspect all accounts & verify no forgotten VMs are burning CU**:
   ```bash
   colab-switch status --json
   ```
   If any account has `usage_rate > 0` on an orphaned/forgotten VM that the user no longer needs, flag it to the user (or stop it with `colab-switch stop <email-or-alias> <endpoint>` if requested).
2. **Route official `colab` CLI to the best available account**:
   - Auto-pick highest remaining Compute Units:
     ```bash
     colab-switch best
     ```
   - Or select a specific account the user named:
     ```bash
     colab-switch use <email-or-alias>
     ```

---

## Step 3: Execute Workloads on Colab Cloud GPU / TPU

### Recommended: Ephemeral One-Shot Run (`colab run`, Auto-Cleanup)

`colab run` provisions a fresh VM, runs a local Python script, streams stdout, and **automatically releases the VM on exit** (zero risk of forgotten idle burn):

```bash
colab run --gpu T4 experiment.py
colab run --gpu L4 --high-mem simulation.py
colab run --gpu A100 train.py
```

*(Supported accelerators depend on the account's Colab Pro tier: `--gpu T4|L4|G4|A100|H100`, `--tpu V5E1|V6E1`, `--high-mem`.)*

### Multi-Step / Artifact Retrieval Workflow (`colab new` → `exec` → `download` → `stop`)

When a job needs custom packages (`colab install`) or produces figures/CSVs/models to pull back locally:

```bash
# 1. Provision session
colab new -s job-1 --gpu T4

# 2. Install extra Python packages & upload local data/scripts
colab install -s job-1 pymoo scikit-learn matplotlib
colab upload -s job-1 ./experiment.py /content/experiment.py

# 3. Execute on remote GPU (use --timeout 0 for long runs)
colab exec -s job-1 -f experiment.py --timeout 0

# 4. Download generated charts, tables, or checkpoints back to local workspace
colab download -s job-1 /content/pareto_front.png ./outputs/pareto_front.png
colab download -s job-1 /content/results.csv ./outputs/results.csv

# 5. ALWAYS release the VM immediately after retrieving outputs
colab stop -s job-1
```

---

## Step 4: Closing Report & Optional Dashboard Hint

At the end of **initial setup** or **any completed Colab compute run**:

1. Report the concrete outcome (hardware used, retrieved local output paths, and updated remaining CU from `colab-switch status --json` when helpful).
2. Remind the user in one concise line that they can open the local visual console anytime:
   > 如需可视化查看多账号剩余算力、添加新谷歌账号或检查运行中机器，在终端运行 `colab-switch ui` 即可打开本地看板（默认监听 `http://127.0.0.1:8787`）。

---

## Security & Guardrails

- Never print, log, or transmit raw OS keyring tokens or `~/.config/colab-switch/vault.json`.
- Never run interactive TTY commands (`colab repl`, `colab auth`, `colab drivemount`, bare `colab ssh`, or `colab-switch add`) inside a non-interactive agent shell.
- Only manage Google accounts legitimately owned by the user.
