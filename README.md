<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="Colab Switch — 官方 google-colab-cli 多账号一键切换与实时算力监控看板">
</p>

<p align="center">
  <strong>给 AI Agent 用的全局 Colab 算力 Skill + 给“人”看的本地多账号算力看板</strong><br/>
  零魔改兼容官方 <code>google-colab-cli</code> · 告别低效烧 Token 的网页点击 · 一屏看清剩余 Compute Units 并防空烧
</p>

<p align="center">
  <a href="#快速上手">一句话安装 Skill</a> ·
  <a href="#看板预览">看板预览</a> ·
  <a href="#工作原理">工作原理</a> ·
  <a href="#常用命令">常用命令</a> ·
  <a href="#安全与使用边界">安全说明</a>
</p>

---

<h2 id="快速上手">快速上手（推荐直接装成全局 Agent Skill）</h2>

### 方式一：一句话让 AI Agent 帮你全局装齐（最省事，零门槛）

直接把本仓库链接发给 **Antigravity / Claude Code / Codex**，对它说：

> **「帮我把 `https://github.com/CoderZHH/colab-switch` 里的 Skill 安装到全局，并帮我配好 Colab 算力环境。」**

或者在终端用 `skills` CLI 一行装到全局：

```bash
npx skills add CoderZHH/colab-switch
```

装好全局 Skill 后，你在**任意新项目对话**里让 Agent 用 Colab 跑实验、复现论文或做仿真时，它会：
1. **不再傻点网页版 Colab**（省 Token、不断连），自动改走官方 `google-colab-cli`；
2. **自动体检补齐环境**（缺 `uv` / `google-colab-cli` / `colab-switch` 自动帮装）；
3. **自动选算力最多的号借云端 GPU**（`colab-switch best` + `colab run` 跑完自动关机释放）；
4. **默认不弹窗打扰**，仅在装完或跑完任务结尾附一句 `colab-switch ui` 提示，你想看账本或绑多账号时随时打开。

---

### 方式二：自己手动安装 / 秒开看板

需要 **Python 3.12+**。推荐使用 [`uv`](https://docs.astral.sh/uv/)（新一代超快 Python 工具管理器，自动搞定 Python 版本与环境隔离）：

```bash
# 没装过 uv 可先一行安装（macOS / Linux）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 免安装临时试看看板（uvx 类似 npx）
uvx --from git+https://github.com/CoderZHH/colab-switch colab-switch ui

# 或永久安装到全局命令行（推荐）
uv tool install google-colab-cli
uv tool install git+https://github.com/CoderZHH/colab-switch
colab-switch ui
```

<details>
<summary>不想装 <code>uv</code>？用传统 <code>pip</code> 直接安装</summary>

```bash
pip install google-colab-cli git+https://github.com/CoderZHH/colab-switch
colab-switch ui
```

</details>

首次启动会自动导入你本机官方 `google-colab-cli` 已登录的账号，实时拉取算力余额并打开 `http://127.0.0.1:8787`。

---

<h2 id="看板预览">本地算力看板预览（按需运行 <code>colab-switch ui</code>）</h2>

<p align="center">
  <img src="./assets/readme/dashboard-preview.png" width="100%" alt="Colab Switch 全中文黑白磨砂本地算力看板实机预览，展示算力总览、变化曲线、各账号占比、账号一键切换卡片及运行中云端机器停止释放按钮">
</p>

Skill 负责后台静默干活，看板负责让人随时一眼查清账本——只留真正管用的功能：

- **算力总览与趋势**：聚合所有账号的剩余 Compute Units、运行中机器数、实时消耗速率与预计续航，每次刷新自动记录算力变化曲线。
- **多账号一键切换**：直观查看各账号算力占比，支持手动秒切或「一键切至余额最高账号」，官方 `colab` 命令与 AI Agent 即时生效。
- **防忘关机空烧**：集中列出所有账号下正在运行的 GPU/TPU 机器，不用切账号即可直接点「停止释放」远程关机止损。
- **演示预览开关**：点顶栏「演示预览」可在不动真实账号的前提下体验 3 账号看板与远程停机交互。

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
| `colab-switch ui [--port 8787]` | 按需启动本地算力看板（默认仅监听 `127.0.0.1`） |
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

<h2 id="安全与使用边界">安全与使用边界</h2>

- **仅限本机访问**：Web 服务默认严格绑定 `127.0.0.1`，所有接口均不向前端返回任何 OAuth Access Token 或 Refresh Token。
- **使用范围**：面向管理你本人合法持有的多个谷歌账号（如个人 Pro 号、实验室/学校号、家庭组号），防止算力吃灰或忘关机空烧。

## License

[MIT](./LICENSE) © [CoderZHH](https://github.com/CoderZHH)
