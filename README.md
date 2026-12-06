# Colab Switch

**CC Switch for Google Colab** — 多账号一键切换 + 实时算力聚合监控看板，零魔改无缝兼容谷歌官方 [`google-colab-cli`](https://github.com/googlecolab/google-colab-cli) 与 Antigravity / Claude Code / Codex 等 AI Agent 工作流。

> 适用于管理你**本人合法持有的多个 Google 账号**（如个人 Pro 号、学校/工作号、家庭组账号），实时查看各账号剩余 Compute Units、发现忘关机空烧的 GPU/TPU 会话并一键远程停止。

---

## 核心功能

- **多账号 Keychain 凭证隔离 & 毫秒级一键切换**：复用官方 `google-colab-cli` 同款 OAuth2 授权流，各账号 Token 安全保存在系统 Keychain，切换时同步切回官方 Keychain 槽位并隔离各自的 `sessions.json`，官方 `colab` 命令和 AI Agent 即时无感生效。
- **多账号算力实时聚合看板 (`colab-switch ui`)**：并发查询所有账号的剩余 Compute Units、每小时消耗速率与正在运行的 GPU/TPU 机器，空烧自动标红预警。
- **跨账号一键远程停机**：在看板或终端里直接 `unassign` 任意账号下挂着忘关的机器，不用切账号就能立刻止损。
- **智能选最高余额 (`colab-switch best`)**：自动查询所有账号余量并切换至剩余 Compute Units 最多的账号。
- **原生 Agent Skill (`colab-switch skill`)**：内置 `SKILL.md` 和 `--json` 结构化输出，方便 Antigravity / Claude Code / Codex 自动查余额、切账号、跑实验。

---

## 快速安装

需要 Python 3.12+（推荐用 [`uv`](https://docs.astral.sh/uv/) 一行安装）：

```bash
uv tool install git+https://github.com/CoderZHH/colab-switch
```

或者本地源码可编辑安装：

```bash
git clone https://github.com/CoderZHH/colab-switch.git
cd colab-switch
uv tool install -e .
```

---

## 常用命令

```bash
# 1. 启动本地多账号监控与切换看板（默认仅监听 127.0.0.1:8787）
colab-switch ui

# 2. 导入你本地官方 google-colab-cli 已经登录的账号
colab-switch import --alias 主力Pro

# 3. 命令行添加第二个 Google 账号（也可直接在 Web 看板里点「+ 添加 Google 账号」）
colab-switch add --alias 学校号

# 4. 查看所有账号的实时算力余额、消耗速率和运行中机器
colab-switch status
colab-switch status --json

# 5. 手动切换 / 自动切至余额最高的账号
colab-switch use 学校号
colab-switch best

# 6. 远程停止任意账号上忘关的机器
colab-switch stop <email-or-alias> <endpoint-id>

# 7. 输出给 Antigravity / Claude Code 用的 Agent Skill 说明
colab-switch skill
```

---

## 工作原理与安全说明

1. 官方 `google-colab-cli` 将 OAuth Token 存在系统 Keychain 单一槽位 `("google-colab-cli", "oauth_token")`，会话存在 `~/.config/colab-cli/sessions.json`。
2. `colab-switch` 将每个账号的凭证分别存在系统 Keychain 的 `("colab-switch", "account:<email>")` 槽位，并在 `~/.config/colab-switch/sessions/`（`0600` 权限）独立保存各账号会话快照。
3. 看板后台仅监听 `127.0.0.1`，所有接口均不向前端返回任何 OAuth Access Token 或 Refresh Token。

---

## License

MIT © [CoderZHH](https://github.com/CoderZHH)
