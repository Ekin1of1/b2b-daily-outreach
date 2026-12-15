---
name: b2b-daily-outreach
description: 外贸 B2B 每日客户开发全流程工作流——网页渠道 + Google Maps 渠道双路找客、三方交叉去重、逐封个性化写开发信（英文去 AI 味自检）、自动发送与失败补发、按固定间隔自动跟进（最多 4 轮、回信即停）、客户回信只登记绝不自动回复并把原文+译文推送给操作者本人、登记台账后中文汇报。当用户要求"跑客户开发""每日客户开发""找新客户写开发信""outreach 自动化"或类似批量开发海外 B 端客户的自动化任务时使用。
---

# B2B 每日客户开发工作流

一套面向外贸 B2B 的每日客户开发流水线：**双渠道找客 → 三方去重 → 个性化写信 → 自动发送 → 自动跟进 → 回信只登记不回复**。

设计上把「找客 / 写信 / 发信 / 跟进 / 回信」拆成独立步骤，每步都有通过判据，可单独重跑；所有状态落盘，中断后可安全恢复。

## 最高红线（违反即停止）

1. **客户回信绝不自动回复**，一律由人亲自回复。所有脚本只调用 `messages/send` 发【全新邮件】，不调用任何 reply / thread 接口；跟进信用全新主题，绝不用 `Re:`。
2. **发件账号以 `config.json` 的 `sender_email` 为准**，且必须与已授权 ACTIVE 连接的账号完全一致。脚本已做账号防呆，不一致即拒发。
3. **绝不重复开发**已开发过的客户；网页渠道、地图渠道、台账已开发清单**三方交叉去重**。邮箱查不到就标注待确认，严禁编造。
4. **回信推送只发给操作者本人**，绝不推送给任何客户或第三方；推送内容为原封邮件原文 + 译文，不代写、不代发任何回复。译文只忠实翻译原意，不新增事实。
5. 每封（含跟进信）必附公司介绍附件；写信必过去 AI 味清单。
6. 每日新客户数与首封数不超过 `daily_limit`；跟进每轮不超过 `followup_daily_limit`、最多 `followup_max_rounds` 轮。
7. 地图渠道**只用 agent-browser，禁用 Selenium**（第三方线索脚本的 Selenium 实现不运行，只吸收找客思路）。

## 配置真相源

`scripts/config.json` 是运行时唯一权威配置（从 `config.example.json` 复制）。SKILL、脚本、文档若与 config 不一致，以 config 为准。

## 环境依赖

| 组件 | 用途 | 说明 |
|---|---|---|
| Python 3.9+ + `openpyxl` | 台账读写 | `pip install -r requirements.txt` |
| Gmail 网关 CLI（默认 `maton`） | 发信 / 读信 | 需 OAuth 授权，scopes 含 `gmail.compose` `gmail.modify` `gmail.send` |
| `agent-browser` | 地图找客、官网深挖 | 见 `references/browser.md` |
| 企业微信 CLI（默认 `wecom-cli`） | 回信推送 | 可选，`config.notify.enabled=false` 关闭 |

CLI 不在 PATH 时，把目录填进 `mail_cli_bin_dir` / `wecom_cli_bin_dir`。
Node 升级导致 CLI 丢失时，用离线缓存恢复（授权配置不会丢，无需重新授权）：
```bash
npm install -g @maton/cli agent-browser --offline
```

## 核心文件与数据契约

- **台账**（`config.ledger_path`，4 个 sheet，列定义见 `references/ledger_schema.md`）：
  明细主表 / 去重清单（去重真相源）/ 回信登记 / 跟进排期。首次使用跑 `python3 scripts/init_ledger.py` 生成模板。
- **草稿**：`draft_dir/*.eml` 首封，文件名 `<序号>_<公司名>.eml`；`draft_dir/跟进/F<序号>_<公司名>_R<轮次>.eml` 跟进信。发送成功后草稿会被归档到 `已发送/<日期>/`（跟进为 `跟进/已发送/<日期>/`），归档目录是子目录，不会被待发扫描误收。
- **状态**（`state_dir`，全部可重建或幂等）：`sent.json` `followup_sent.json`（已发去重）、`send_failures.json` `followup_failures.json`（失败原因）、`replies_detected.json`（回信）、`wecom_push_failures.json`（推送失败）、`translation_queue.json`（待译原文）、`translations.json`（译文）、`dedup_result.json`（当轮去重结果）。

## 十步工作流（每步带通过判据）

- **G0 门禁**：CLI 可用；确认发件账号 ACTIVE 且与 config 匹配；台账 4 个 sheet 可读；记录运行前客户数；查「跟进排期」到期客户；推送 CLI 授权状态（仅影响推送，不阻断主流程）。判据：任一硬性项失败即停下排障，不带着故障往下走。
- **G1 防重复**：读去重清单全部域名 + 公司名，归一化后比对（域名去协议/www/路径、统一小写；公司名去 Inc/LLC/GmbH 等后缀与标点）。同一公司不同分部也跳过。判据：候选 0 命中。
- **G2 发现（双渠道）**：
  - 网页渠道：WebSearch/WebFetch + Google 语法，目标客户三类——分销商/批发商/3PL、邮寄量大的 DTC 品牌、在售同类产品的本地包装店。排除自产同行、纯平台页、无决策人通用信箱、Cloudflare 拦截无替代源、决策人多源矛盾者。
  - 地图渠道：按 `references/maps_leads.md` 用 agent-browser 操作 Google Maps，补齐 WebSearch 拿不到的本地实体商户。
  - **地区轮换**：每天换不同州/国家，避免连续多日扎堆同一市场。
  - 判据：每家均有公司名/官网/电话/邮箱/主营业务/至少一位决策人及邮箱。
- **G2b 三方去重（必做）**：两渠道各存 JSON → `python3 scripts/dedup_map_leads.py --web <网页.json> --map <地图.json>` → 读 `state/dedup_result.json`，只取 `qualified` 进入写信；`removed` 为撞台账/撞另一渠道/渠道内重复，一律不开发。判据：qualified 达到当日目标数，不足则补挖。
- **G3 核验**：契合度最高的前几家用 agent-browser 深挖官网；邮箱三级制 **P1** 决策人直邮（优先）/ **P2** 官网职能邮箱 / **P3** 目录来源（汇报列出）。背调字段：公司产品范围、成立与发展史、注册与经营地址、制造商/贸易商/经销商属性、联系方式、老板/CEO/采购负责人、工商状态、关联公司、规模、认证、进出口活动、风险信号。判据：决策人 + 官网原话 + 专属事实齐全。
- **G4 写作**：一封一话题，≥2 个公司专属事实 + ≥1 处官网原话，禁止跨公司复用句子；标题 ≤8 英文词且具体；正文纯英文（德英客户可加一句本地语问候）；To 必须真实合法邮箱，绝不用占位。**去 AI 味必过**：按 `references/writing.md` 清单自检。判据：To 合法、标题合规、签名逐行独立、附件必带、高危词清零。
- **G5 首封发送**：`python3 scripts/send_via_maton.py --min-seq <今日最小序号>`；**先 `--dry-run` 预览并确认附件显示为真实文件名**（显示「附件缺失」立即停止，不得实发）。失败读 `send_failures.json` 分类原因，按失败数补发（≤ `max_retries` 轮），已发不重复；发出后自动登记跟进排期，并把草稿归档到 `已发送/<日期>/`。判据：成功 + 仍失败 = 当日草稿数。
- **G6 回信检测 + 双语推送**：`python3 scripts/check_replies.py` 登记回信，并把对应客户跟进状态标记为「已回复-停止跟进」。**绝不回复。** 有新回信时：`python3 scripts/notify_wecom.py --prepare` 导出原文 → Agent 逐封忠实翻译写入 `state/translations.json`（不新增事实、不代写回复）→ `python3 scripts/notify_wecom.py` 推送【译文 + 原封邮件原文】给操作者本人；失败写 `wecom_push_failures.json` 不中断，恢复后 `--retry` 补推。判据：每条已推回信 `wecom_pushed=True` 且有对应译文。
- **G7 跟进（循环，去 AI 味必过）**：`python3 scripts/followup_via_maton.py --list` 列出今日待写客户（**`--list` 会列出全部到期客户，不代表全部都要写**）→ **只写当日上限内的草稿**（最多 `followup_daily_limit` 封，超出时按序号从小到大取，其余留待次日——多写的草稿不会发出，只会堆积并与次日草稿混淆）→ 逐封个性化写跟进信到 `draft_dir/跟进/F<序号>_<公司名>_R<轮次>.eml`（命名必须严格，脚本按文件名解析序号与轮次；**全新主题，不得 Re:**；同样执行 G4 自检）→ **实发前必须先 `--send --dry-run`**，确认附件显示为真实文件名，显示「附件缺失」立即停止并汇报，不得实发 → `python3 scripts/followup_via_maton.py --send`，发送成功后草稿归档到 `跟进/已发送/<日期>/`。四轮角度轮换：R1 补充价值点 / R2 社会证明 / R3 低门槛动作 / R4 礼貌收尾；固定间隔、最多 4 轮、回信即停。判据：已回信客户 0 跟进；当日草稿数 ≤ `followup_daily_limit`。
- **G8 台账登记**：当日 qualified 客户写入明细表 16 列与去重清单 8 列，按契合度降序，写完用 openpyxl 独立回读验证。
- **G9 汇报 + 记忆**：中文汇报新增客户（注明渠道与国家/地区）、累计数、市场分布、Top3 及理由、三方去重结果（合格/剔除数及原因）、首封发送结果（成功/失败/补发/原因）、跟进轮次分布、回信检测情况、推送结果、待确认邮箱；明确写明「客户回信由人工回复，Agent 未自动回复」。

## 关键防坑（复盘固化）

- **账号防呆**：账号取 `config.sender_email` 并与 ACTIVE 连接比对，不一致拒发。
- **附件必带**：首封与跟进都带 `config.attachment_path`，路径不存在即拒发（退出码 3，不发任何邮件）；dry-run 只如实告警「附件缺失」，不阻断预览。
- **只发当日草稿**：首封必须传 `--min-seq`，避免误发历史样板。
- **发送成功即归档**：草稿移到 `已发送/<日期>/`，同名自动加序号不覆盖；发送失败不归档，草稿留在原处等补发。`archive_sent=false` 可关闭。归档后即使 `sent.json` 丢失也不会整目录重发。
- **记账失败不补发**：邮件一旦发出，写 `sent.json` / `followup_sent.json` 失败会立即中断整批（退出码 4）而不是进入补发，避免重复发送；归档与台账回写失败只告警。
- **非法收件地址不补发**：To 非合法邮箱时直接跳过并记入失败日志（`attempts=0`），不占用补发轮次。
- **三方去重**：写信前必跑去重脚本，撞车项一律不开发，不足则补挖。
- **失败补发**：逐封容错 + 即时落盘；失败按数补发，已发不重复。
- **回信即停**：检测到回信后写台账并停跟进；跟进脚本 `--list` / `--send` 双重校验已回信客户。
- **地图 place 链接**：`agent-browser open` 单个地点时 URL 必须保留完整 `!19sChIJ...` 段；截断的 `data=!4m7...` 链接会跳到空白地图，取不到官网。
- **浏览器收尾**：daemon 必须 close（放 finally），否则残留导致下次 `Resource temporarily unavailable`。
- **列顺序固定**：脚本按列号读写台账，改列序会错位；需要改结构时同步改脚本常量。

## 资源

- `scripts/common.py`：配置、CLI 调用、.eml 解析、错误归类、归一化、账号防呆与发信封装。
- `scripts/send_via_maton.py`：首封发送。`scripts/followup_via_maton.py`：跟进。`scripts/check_replies.py`：回信登记。`scripts/dedup_map_leads.py`：三方去重。`scripts/notify_wecom.py`：回信推送。`scripts/init_ledger.py`：台账模板。
- `references/browser.md`：agent-browser 规范。`references/writing.md`：写作规范与去 AI 味清单。`references/maps_leads.md`：Google Maps 找客指引。`references/ledger_schema.md`：台账列定义。
