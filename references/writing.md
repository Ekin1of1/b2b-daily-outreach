# 开发信写作规范（英文 B2B）

## 标准签名

签名必须逐行独立成行（Markdown 中行尾加两个空格，或每行独立段落），禁止挤成一行。

```
Best regards,

**<你的名字>**  
<职位> · <公司名>  
<一句话业务定位> — <产地> · <目标市场>  
<官网> · <联系邮箱>  
WhatsApp: <号码>
```

- 签名内容集中维护在 `references/writing.md` 或你的 config 附属文件里，**写信时一字不改地复制**，不要临场拼。
- 只写一个 WhatsApp 号码；若某个号码已被封控，从所有模板中删除，避免客户加不上。

## .eml 格式

```
From: <你的发件邮箱>
To: <客户真实邮箱>
Subject: <标题，≤8 英文词>

正文纯英文……
```

- 文件名：`<序号>_<公司名>.eml`，序号接续已有文件，避免与已导入草稿重复。
- 位置：`config.draft_dir`；跟进信放 `config.draft_dir/跟进/`，命名 `F<序号>_<公司名>_R<轮次>.eml`。

## 产品卖点（按客户痛点挑 1–2 个切入，不要全堆）

写作前先把你自己的产品线整理成一份「痛点 → 卖点」对照表，每个卖点都要有可核实的具体信息：

- 规格：尺寸区间、材质、厚度、可定制项
- 定制：私标 logo / 颜色 / 尺寸 / 封口，按 artwork 生产，**先出 printed proof 确认再生产**
- 品控：每批检测项、发货前照片确认、第三方或公开零售评分
- 交付：打样周期、起订量、交期、贸易条款

原则：**具体数字优于形容词**。`ten standard sizes`、`printed proof before production`、`4.9/5 public retail rating` 这类可验证表述，远胜过 `high quality`、`excellent service`。

## 语气与结构

- 像同行朋友分享一个有用的信息，不要广告腔、不硬推销。
- 一封一个话题：从官网真实内容找切入（成立故事、在售具体产品线、官网原话、获奖、环保主张），一封只讲一个点。
- 结尾自然带一个低门槛动作（寄样、给规格表、发某款尺寸对照）。
- 参考已有样板的语气/长度/结构，但内容必须按新客户重写，禁止套用相同句子。

## 去 AI 味检查清单（英文开发信 / 跟进信必过）

> 说明：市面上常见的「去 AI 味」方法论多为中文场景设计（对齐中文检测器），其「冷门词注入 / 认知摩擦 / 自我否定修正 / 中文口头禅」等手法**不适用于英文商务邮件**，禁止套用。英文 B2B 开发信要的是专业、自然、不像机器群发。只采用下列语言无关的通用原则。

**一、保真优先（红线）**
- 不新增官网/背调里没有的事实、数字、认证、客户名；不把「可能」写成「一定」。
- 客户专属事实必须来自官网或背调，不得编造；引用官网原话逐字准确。

**二、反模板套话（英文高危词，出现即重写）**
- 开场套话：`I hope this email finds you well`、`I am writing to`、`I wanted to reach out`、`Hope you're doing well`
- AI 高频词：`delve`、`leverage`、`seamless`、`robust`、`game-changer`、`cutting-edge`、`elevate`、`unlock`、`testament`、`landscape`（比喻义）、`realm`、`embark`、`navigate`
- 空泛归因：`studies show`、`experts say`、`industry reports`
- 协作/谄媚口吻：`As an AI`、`Great question`、`I hope this helps`
- 通用积极结尾：`Looking forward to hearing from you` → 换成具体下一步，如 `Want me to send a sample to <城市>?`

**三、结构去同质化**
- 一封一个话题，不堆多个卖点；禁止每封都用同一套「介绍 → 产品 → 寄样」三段骨架，按客户切入角度调整顺序。
- 标题 ≤8 词且具体，禁用 `Quick question`、`Partnership opportunity` 这类空洞标题。
- 少用三段式排比（A, B, and C）堆叠形容词；能写两项就不写三项。
- 少用 `not just X, but Y` / `It's not about X, it's about Y` 这类 AI 高频对照壳。

**四、节奏与具体性**
- 句子长短交错：避免连续 3 句长度相近；适当用一句短句收住。
- 破折号（—）克制使用，不靠它做「揭晓式」转折。
- 用具体数字/规格代替空泛形容词。

**五、终检（写完逐条自查）**
- 通读一遍：如果这封信把公司名换掉就能发给任何客户 → 个性化不足，重写切入段。
- 搜索上述高危词，命中即替换或删除。
- 确认事实可追溯、签名逐行独立、附件必带、To 为真实邮箱。
