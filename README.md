# b2b-daily-outreach

外贸 B2B **每日客户开发**全流程 Skill：双渠道找客 → 三方交叉去重 → 逐封个性化写开发信（英文去 AI 味自检）→ 自动发送与失败补发 → 固定间隔自动跟进（最多 4 轮、回信即停）→ 客户回信**只登记绝不自动回复**并把原文 + 译文推送给操作者本人 → 登记台账后汇报。

适配 Claude Code / WorkBuddy 等支持 Skill 的 Agent 环境，也可纯手工按脚本逐步执行。

---

## 换成自己的信息（安装后先做这 4 步）

仓库与 Release 包**不含任何作者个人信息**（`config.json`、草稿、台账、状态文件均已被 `.gitignore` 排除）。别人用起来只需替换下面 4 处，**不用改代码**：

| #   | 要换的东西                                  | 改哪里                                                                                                                                                                             | 是否必须    |
| --- | -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- |
| 1   | 发件账号、台账 / 草稿 / 附件路径、推送 `chat_id`、每日上限等 | 复制 `scripts/config.example.json` 为 `scripts/config.json` 后填写；其中 `sender_email` 必须与已授权的 Gmail 连接账号完全一致                                                                           | 必须      |
| 2   | 邮件签名                                   | `references/writing.md` 的「标准签名」代码块，把 `<你的名字>` `<职位>` `<公司名>` `<一句话业务定位>` 等占位符换成自己的姓名、职位、公司、产地、市场、官网、邮箱、WhatsApp                                                                 | 必须      |
| 3   | 公司介绍附件                                 | 放入自己的 PDF / DOCX，路径填 `config.attachment_path`（缺失即拒发）                                                                                                                            | 必须      |
| 4   | 产品卖点与账号授权                              | `references/writing.md` 的「产品卖点」按自己产品线重写；`maton` 用自己的 Gmail 完成 OAuth（scopes 含 `gmail.compose` `gmail.modify` `gmail.send`）；`wecom-cli` 授权自己的企业微信（不需要推送可设 `notify.enabled=false`） | 建议 / 必须 |

```bash
# 1. 克隆到自己的 skills 目录
git clone https://github.com/Ekin1of1/b2b-daily-outreach.git ~/.workbuddy/skills/b2b-daily-outreach
pip install -r ~/.workbuddy/skills/b2b-daily-outreach/requirements.txt

# 2. 生成自己的配置（不会被提交）
cd ~/.workbuddy/skills/b2b-daily-outreach
cp scripts/config.example.json scripts/config.json   # 填 sender_email / ledger_path / draft_dir / attachment_path

# 3. 改 references/writing.md：换成自己的签名与产品卖点

# 4. 生成台账模板
python3 scripts/init_ledger.py
```

可选的署名改动：`LICENSE` 的版权行、`README.md` 里的 `git clone` 地址（指向你自己的仓库）。

---

## 它解决什么问题

| 痛点                  | 本 Skill 的做法                            |
| ------------------- | -------------------------------------- |
| 两条找客渠道撞车、同一家被开发两次   | 网页 / 地图 / 台账**三方交叉去重**，只放行 `qualified` |
| 群发信一眼 AI 味、石沉大海     | 每封 ≥2 个公司专属事实 + ≥1 处官网原话，配英文去 AI 味清单   |
| 发信失败要人工一个个查         | 逐封容错 + 失败原因归类 + 自动补发，已发不重复             |
| 跟进靠记性、容易骚扰已回复客户     | 固定间隔、最多 4 轮、**回信即停**（脚本双重校验）           |
| 漏看客户回信、或 Agent 擅自回复 | 回信只登记不回复，原文 + 译文推送到你本人                 |
| 断电/中断后状态混乱          | 所有状态落盘，可安全重跑，幂等                        |

## 快速开始

### 安装为 Skill

把整个目录放进你的 Agent skills 目录即可（目录名即 skill 名）：

```bash
# WorkBuddy
git clone https://github.com/Ekin1of1/b2b-daily-outreach.git \
  ~/.workbuddy/skills/b2b-daily-outreach

# Claude Code
git clone https://github.com/Ekin1of1/b2b-daily-outreach.git \
  ~/.claude/skills/b2b-daily-outreach
```

或直接使用 Release 里的 `b2b-daily-outreach.skill` 包（zip 格式，解压到上述目录）。

装好后对 Agent 说「跑每日客户开发」即可触发；也可以完全不用 Agent，按下面的命令手工逐步执行。

### 初始化

```bash
cd ~/.workbuddy/skills/b2b-daily-outreach   # 或你的存放路径

pip install -r requirements.txt

cp scripts/config.example.json scripts/config.json
# 编辑 scripts/config.json：至少填 sender_email / ledger_path / draft_dir / attachment_path

python3 scripts/init_ledger.py      # 生成 4 sheet 台账模板
```

### 每日流程

```bash
# 1) 双渠道找客后，各自存一份候选 JSON，跑三方去重
python3 scripts/dedup_map_leads.py --web web_leads.json --map map_leads.json
#    → 读 state/dedup_result.json 的 qualified

# 2) 逐封写 .eml 到 draft_dir（写作规范见 references/writing.md）

# 3) 首封发送（先预览，再实发；--min-seq 只发今天的新草稿）
python3 scripts/send_via_maton.py --dry-run --min-seq 1
python3 scripts/send_via_maton.py --min-seq 1

# 4) 回信检测（只登记，绝不回复）+ 双语推送
python3 scripts/check_replies.py
python3 scripts/notify_wecom.py --prepare     # 导出待译原文
#   → Agent 写 state/translations.json
python3 scripts/notify_wecom.py               # 推送译文 + 原文给你本人
python3 scripts/notify_wecom.py --retry       # 失败补推

# 5) 跟进（固定间隔循环）
python3 scripts/followup_via_maton.py --list
#   → --list 会列出全部到期客户；只写 followup_daily_limit 以内的草稿
#   → 写跟进信到 draft_dir/跟进/F<序号>_<公司名>_R<轮次>.eml
python3 scripts/followup_via_maton.py --send --dry-run   # 先预览，确认附件存在
python3 scripts/followup_via_maton.py --send
```

完整规则、红线与每步通过判据见 [`SKILL.md`](SKILL.md)。

## 配置

`scripts/config.json`（从 `config.example.json` 复制，已被 `.gitignore` 忽略）：

| 字段                                               | 说明                                                               |
| ------------------------------------------------ | ---------------------------------------------------------------- |
| `sender_email`                                   | 发件账号。**必须**与已授权的 ACTIVE Gmail 连接账号一致，否则脚本拒发                      |
| `mail_cli` / `mail_cli_bin_dir`                  | Gmail 网关 CLI（默认 `maton`）及其 bin 目录                                |
| `wecom_cli` / `wecom_cli_bin_dir`                | 推送 CLI（默认 `wecom-cli`）及其 bin 目录                                  |
| `draft_dir` / `followup_subdir`                  | 草稿目录与跟进信子目录名                                                     |
| `ledger_path`                                    | 台账 xlsx 路径                                                       |
| `attachment_path`                                | 每封必附的公司介绍文件；缺失即拒发                                                |
| `state_dir`                                      | 状态文件目录（已发去重、失败原因、回信、译文等）                                         |
| `archive_sent` / `archive_dir`                   | 发送成功后是否把草稿归档到 `已发送/<日期>/`（默认 `true`）；`archive_dir` 留空表示放在各自草稿目录下 |
| `daily_limit` / `followup_daily_limit`           | 每日首封 / 跟进上限                                                      |
| `followup_interval_days` / `followup_max_rounds` | 跟进间隔与最大轮次                                                        |
| `followup_angles`                                | 四轮跟进写作角度                                                         |
| `sheets`                                         | 台账 4 个 sheet 的名称映射（列顺序固定）                                        |
| `notify`                                         | 回信推送：`enabled` / `chat_id` / `translate_to` / 截断阈值               |

相对路径以 `config.json` 所在目录为基准，支持 `~` 与环境变量。

## 依赖

- Python 3.9+，`openpyxl`
- Gmail 网关 CLI（默认 `maton`）：需 OAuth 授权，scopes 含 `gmail.compose` `gmail.modify` `gmail.send`
- `agent-browser`：地图找客与官网深挖（禁用 Selenium）
- 企业微信 CLI（默认 `wecom-cli`）：回信推送，可通过 `notify.enabled=false` 关闭

Node 升级导致 CLI 丢失时，用离线缓存恢复（授权不会丢，无需重新授权）：

```bash
npm install -g @maton/cli agent-browser --offline
```

## 目录结构

```
SKILL.md                      # 工作流主体：红线、十步流程、防坑
scripts/
  common.py                   # 配置、CLI 调用、.eml 解析、错误归类、归一化、发信封装
  init_ledger.py              # 生成台账模板
  dedup_map_leads.py          # 三方交叉去重
  send_via_maton.py           # 首封发送 + 失败补发 + 自动登记跟进
  followup_via_maton.py       # 跟进（--list / --send）
  check_replies.py            # 回信检测（只登记不回复）
  notify_wecom.py             # 回信译文 + 原文推送
  config.example.json         # 配置模板
references/
  browser.md                  # agent-browser 规范
  writing.md                  # 写作规范 + 英文去 AI 味清单
  maps_leads.md               # Google Maps 找客指引
  ledger_schema.md            # 台账列定义与状态文件契约
```

