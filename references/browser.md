# 浏览器深挖官网规范（agent-browser）

## 前置

```bash
node -e "console.log('ok')"   # 必须打印 ok；--version 不算数
agent-browser --version
```

CLI 不在 PATH 时，把其 bin 目录加入 PATH，或写进 `config.mail_cli_bin_dir`。

## 标准动作序列

```
open → wait（可降级）→ snapshot -i → 交互 →（换 URL 重复 open/snapshot，中间不 close）→ close
```

1. `agent-browser open <url>` — 启动或连接守护进程并导航。同一任务内多个 URL 复用同一 daemon，中间不 close。
2. `agent-browser wait <毫秒>` — 新版 wait 单位是**毫秒**（如 `wait 4000`）；旧版 `--load networkidle` 已失效。SPA 卡住就降级为直接 snapshot，不阻塞任务；禁止硬编码 `sleep N`。
3. `agent-browser snapshot -i` — 要点击/输入时先用它拿交互元素 ID，不从普通 snapshot 猜编号、不盲写 CSS selector。
4. 交互：`click <id>` / `type <id> <text>` / `get url` / `get title` / `screenshot <path>`。
5. `agent-browser close` — **必须收尾**：成功或中途失败都要关（放 finally 逻辑）。不 close 会导致守护进程残留，是 `Resource temporarily unavailable` 的高概率根因。

## 故障处理

- open 报 `Resource temporarily unavailable` / load 超时：不要重试 open，直接用 `get url` / `snapshot` 读页面（页面通常已加载）。
- 环境类错误（daemon 启动失败 / SIGILL / Chromium 不匹配）：fail-fast，先跑 node 校验，再看是否需要 `agent-browser install`。
- Cloudflare "Just a moment / Verify you are human"：不点验证按钮，跳过该站换其他来源，并记入黑名单。
- 静态 HTML（官网 About/Contact/产品页）优先用 WebFetch；仅当需 JS 渲染、交互点击、截图复核时才起浏览器。

## 深挖要拿的第一手素材

- 决策人姓名 + 职位（官网 About / 新闻稿 / LinkedIn）
- 在售产品线原话（用于判断是否对口、引用进邮件）
- 公司故事：成立年份、家族背景、迁址、获奖、环保主张
- 官网原句（可直接引用进邮件的那种）
