# Google Maps 找客指引（第二渠道）

## 定位

每日流程中，除网页渠道外，另用 Google Maps 额外找一批 B 端客户。地图渠道补齐 WebSearch 拿不到的**本地实体商户**：包装用品店、本地分销商、3PL、快递履约点。这些正好对应「分销/批发/3PL」和「本地包装店」两类目标。

## 工具：只用 agent-browser，禁止 Selenium

第三方线索脚本常用 Selenium 实现，本机往往缺依赖且违反反爬红线——**只吸收思路，不运行其脚本**。统一用 agent-browser。

## 采集步骤

1. `node -e "console.log('ok')"` 过一遍；`agent-browser open "https://www.google.com/maps/search/<关键词>?hl=en"`。
2. **open 报 "Resource temporarily unavailable" 时页面其实已加载**——不要重试，直接 `get title` / `snapshot` 验证。
3. `wait 4000`（注意：新版 wait 单位是**毫秒**）。
4. 未登录是 "limited view"：初始约 5 条，点 "See more"（snapshot 里找 `@eNN`）扩到 10 条/页。
5. 批量提取：`agent-browser eval "...document.querySelectorAll('div[role=\"article\"]')..."` 拿公司名/类型/地址/电话/评分/地图链接。
6. 点单家详情（`a[href*="maps/place"]`）拿官网；官网从 `a[aria-label^="Website:"]` 提取。**place 链接必须保留完整 `!19sChIJ...` 段**，截断的 `data=!4m7...` 链接会跳到空白地图。
7. **结束必须 `agent-browser close`**（放 finally）。

## 关键词模板（按地区轮换，每日与网页渠道错开具体国家/州）

- `<地区> <产品词> distributor`
- `<地区> packaging supplies padded envelope`
- `<地区> courier bags wholesale`
- 非英语区用本地词命中率更高，例如德语区：`Verpackung Großhandel Luftpolster Umschlag <城市>`

## 采集后处理（必做）

1. 每地区控制 10–20 条，避免触发限流；多地区轮换凑够目标家数。
2. 逐家 WebFetch 官网 + 背调：决策人姓名/职位/邮箱、产品范围、制造商 vs 经销商属性、规模、认证、风险信号。地图页拿不到邮箱，必须官网/搜索补，**查不到标注待确认，严禁编造**。
3. 剔除自产同类产品的同行制造商（只做贸易/分销的才保留）。
4. 落 JSON（字段：客户名称/客户网址/客户电话/决策人邮箱/客户主营业务/所在地区/地址/评分/地图链接）。
5. **跑三方去重**：`python3 scripts/dedup_map_leads.py --web <网页候选.json> --map <地图候选.json>`，读 `state/dedup_result.json` 的 `qualified` 进入写信；`removed` 是撞车项，不再开发。
