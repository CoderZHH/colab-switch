<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="Colab Switch — 官方 google-colab-cli 多账号一键切换与实时算力监控看板">
</p>

<p align="center">
  <strong>Google Colab 版 CC Switch</strong> · 零魔改兼容官方 <code>google-colab-cli</code>，一屏看清多账号剩余 Compute Units、防忘关机空烧，并内置 Agent <code>SKILL.md</code>。
</p>

<p align="center">
  <a href="#看板预览">看板预览</a> ·
  <a href="#快速上手">快速上手</a> ·
  <a href="#工作原理">工作原理</a> ·
  <a href="#常用命令">常用命令</a> ·
  <a href="#接入-ai-agent">接入 AI Agent</a>
</p>

---

<h2 id="看板预览">看板预览</h2>

<p align="center">
  <img src="./assets/readme/dashboard-preview.png" width="100%" alt="Colab Switch 全中文黑白磨砂本地算力看板实机预览，展示算力总览、变化曲线、各账号占比、账号一键切换卡片及运行中云端机器停止释放按钮">
</p>

只留真正管用的功能，一屏搞定所有操作：

- **算力总览与趋势**：聚合所有账号的剩余 Compute Units、运行中机器数、实时消耗速率与预计续航，每次刷新自动记录算力变化曲线。
- **多账号一键切换**：直观查看各账号算力占比，支持手动秒切或「一键切至余额最高账号」，官方 `colab` 命令与 AI Agent 即时生效。
- **防忘关机空烧**：集中列出所有账号下正在运行的 GPU/TPU 机器，不用切账号即可直接点「停止释放」远程关机止损。
- **演示预览开关**：点顶栏「演示预览」可在不动真实账号的前提下体验 3 账号看板与远程停机交互。

---

<h2 id="快速上手">快速上手</h2>

需要 **Python 3.12+**，推荐安装 [`uv`](https://docs.astral.sh/uv/) 后一行启动：

### 方式一：免安装秒开（`uvx`）

```bash
uvx --from git+https://github.com/CoderZHH/colab-switch colab-switch ui
```

### 方式二：安装到全局命令行（`uv tool`）

```bash
uv tool install git+https://github.com/CoderZHH/colab-switch
colab-switch ui
```

> 如果本机尚未安装谷歌官方 `colab` 命令，建议顺手装好，方便终端和 Agent 直接运行 `colab run`：
> ```bash
> uv tool install google-colab-cli
> ```

首次打开会自动检测并导入你本地官方 `google-colab-cli` 已登录的账号，实时拉取算力余额并打开 `http://127.0.0.1:8787`。

---

<h2 id="工作原理">工作原理</h2>

<p align="center">
  <img src="./assets/readme/architecture.svg" width="100%" alt="Colab Switch 零魔改架构图：AI Agent 与官方 colab CLI 读取系统钥匙串活跃槽位，Colab Switch 负责多账号槽位热切换、sessions.json 隔离及并发算力监控与远程停机">
</p>

官方 [`google-colab-cli`](https://github.com/googlecolab/google-colab-cli) 默认只在系统钥匙串里保留单一登录槽位（`google-colab-cli / oauth_token`）和一份会话记录（`~/.config/colab-cli/sessions.json`）。

`colab-switch` 不修改任何一行官方代码：

1. **多账号隔离存储**：每个谷歌账号的 OAuth 凭证单独保存在系统钥匙串（无桌面 Linux 环境自动降级为 `0600` 权限本地文件），并为每个账号独立备份 `sessions.json`。
2. **毫秒级槽位热切**：切换账号时，先把旧账号的会话备份，再将目标账号凭证写入官方钥匙串槽位并恢复其会话快照，官方 `colab` CLI 立刻无感切换。
3. **不切号并发监控**：各账号独立并发请求 `/tun/m/ccu-info` 与 `/tun/m/assignments` 查询余额和活跃机器，并支持跨账号直接 `unassign` 关机。

---

<h2 id="常用命令">常用命令</h2>

| 命令 | 说明 |
| --- | --- |
| `colab-switch ui [--port 8787]` | 启动本地算力看板（默认仅监听 `127.0.0.1`） |
| `colab-switch status [--json]` | 查询所有账号的实时余额、消耗速率与运行中机器 |
| `colab-switch best` | 自动切换至剩余 Compute Units 最多的账号 |
| `colab-switch use <邮箱或备注>` | 手动切换官方 `google-colab-cli` 到指定账号 |
| `colab-switch add [--alias 备注]` | 通过官方 OAuth 流程添加新谷歌账号 |
| `colab-switch import [--alias 备注]` | 导入当前官方 `colab` CLI 已登录的账号 |
| `colab-switch stop <账号> <endpoint>` | 远程停止任意账号下运行中的机器 |
| `colab-switch alias <账号> <新备注>` | 修改账号备注名 |
| `colab-switch remove <账号>` | 从本地切换器移除账号（不影响谷歌账号本身） |
| `colab-switch skill` | 输出内置给 AI Agent 用的 `SKILL.md` |

---

<h2 id="接入-ai-agent">接入 AI Agent（Antigravity / Claude Code / Codex）</h2>

点击看板顶栏的 **Agent Skill** 按钮一键复制，或在终端执行：

```bash
colab-switch skill
```

Agent 接管后的典型工作流：

```bash
colab-switch status --json       # 1. 查看各账号余量并检查空烧
colab-switch best                # 2. 自动切到余额最高的账号
colab run --gpu T4 experiment.py # 3. 开 GPU 跑完脚本后自动关机释放
```

---

## 安全与使用边界

- **仅限本机访问**：Web 服务默认严格绑定 `127.0.0.1`，所有接口均不向前端返回任何 OAuth Access Token 或 Refresh Token。
- **使用范围**：面向管理你本人合法持有的多个谷歌账号（如个人 Pro 号、实验室/学校号、家庭组号），防止算力吃灰或忘关机空烧。

## License

[MIT](./LICENSE) © [CoderZHH](https://github.com/CoderZHH)
