# Offer 字段提取模板

岗位 PDF、截图或文字先按本模板逐项抄写成 `scripts/budget.py` 的输入，再运行脚本，原样输出结果。只抄 Offer 上写明的事实；没写或读不到的字段直接省略，不猜测、不补零、不反复翻找。从 PDF、截图读取时始终带上 `details`（哪怕为空 `{}`），脚本据此检查关键字段，缺失时先请用户看一遍 Offer 补充；用户确认 Offer 上没写后，在输入顶层加 `"missing_confirmed": true` 再运行。

同一批材料提取完成后，在对话内部按 [岗位 12 字段事实清单](job-facts-handoff.md) 写入同构的 `jobFacts`（不向学生展示）。计算输入服务本 Skill 的分析；`jobFacts` 供同对话清洗复用。

## 基础字段

| 字段 | Offer 常见标签 | 写法 |
|---|---|---|
| `label` | Job title / DBA | 雇主＋职位，如 `Dunkin Donuts 柜台员` |
| `city` / `state` | City / State | 原文城市名；州用两位缩写 |
| `wage_usd_per_hour` | Hourly wage (before taxes) | 数字，如 `14.5` |
| `hours_per_week` | Estimated hours per week / weekly average | 平均工时数字 |
| `min_hours` / `max_hours` | 工时区间 | 只有写明区间时填 |
| `hours_guaranteed` | guaranteed hours | 只有写明“保证”时填 `true` |
| `offer_start_date` / `offer_end_date` | Start / End date | `YYYY-MM-DD`；只写季节或“尽快”时省略 |
| `rent_usd_per_week` | Cost Amount + Cost Type | 换算成每周金额 |
| `food_usd_per_week` / `transport_usd_per_week` | 餐费、交通费 | 只有写明金额时填 |

## details 字段

| 字段 | Offer 常见标签 | 写法 |
|---|---|---|
| `sponsor` | 二工说明中的机构名 | 如 `CHI` |
| `tips` | Tips | `true` / `false` |
| `meals` | Meals / Meals details | 上班免费吃 `free_at_work`；员工折扣 `discount`；不提供 `none` |
| `meal_discount_percent` | 员工餐折扣 | 30% off 填 `30` |
| `housing_utilities_included` | Utilities included | `true` / `false` |
| `housing_deducted_from_pay` | Is housing cost deducted from paycheck | `true` / `false` |
| `housing_furnished_kitchen` | Additional housing features | 写明家具和厨房时填 `true` |
| `housing_deposit_usd` | Deposit amount | 数字；写明不收押金填 `0` |
| `housing_deposit_refundable` | Is housing deposit refundable | `true` / `false` |
| `housing_people_per_room` | Number of people to a room | 如 `2–4` |
| `housing_contract` | separate housing contract | `true` / `false` |
| `commute_walk_minutes` / `commute_bike_minutes` / `commute_drive_minutes` | Transportation details | 分钟数 |
| `employer_transport` | Method of transportation | 雇主接送 `provided`；协助安排 `assist`；自理 `none` |
| `second_job_allowed` | Possibility to find a second job | `true` / `false` |
| `ssn_required_before_work` | require SSN before arriving / starting | 要求先有 SSN 才能上班填 `true` |
| `ssn_employer_assist` | Social Security application assistance | `true` / `false` |
| `ssn_office` / `ssn_office_miles` | closest Social Security office / distance | 如 `Concord, NH` 与 `30` |
| `state_id_office` | 宿主查询（州 ID 落地便利） | 按 [州 ID 办证点](state-id-offices.md) 填一行文字，依次写办证点及地址、已核实的路线或车程（估）、办公时间及官网预约入口。 |
| `start` | When will work begin | 中文短语，如 `尽快` |
| `training_reduced_hours` | Conditions of training | 写明培训期工时偏少时填 `true` |
| `open_availability` | nights, weekends and holidays | 要求全时段可排班时填 `true` |
| `multiple_locations` | 门店数量 / work location may change | 门店数，如 `3` |
| `dress_code` | clothing / footwear | 一句中文：需自备的衣物 |
| `arrival` | Travel Instructions | 一句中文：机场到岗路线、接站、过夜 |
| `area` | Location details / Why choose us | 一句中文：地域特色 |
| `nearest_city` / `nearest_city_hours` | Location details（距某大城市几小时） | 如 `Boston` 与 `2` |
| `days_per_week` | Days per week / schedule | 每周上班天数，如 `5` |
| `amenities` | Nearby amenities / within walking distance | 步行可达的配套列表，如 `["超市", "洗衣房"]` |
| `customer_facing` | Job description（柜台、前台、服务员等面向顾客） | 面向顾客填 `true`；后厨、客房、仓库等后台填 `false` |
| `english_level` | English level required | 原文等级，如 `Intermediate` |
| `cultural_activities` | Cultural exchange activities | 一句中文：雇主组织的活动 |
| `roommates_international` | 住宿与其他国家学生合住 | 写明时填 `true` |

## 小镇与雇主核查

完整报告前，在已选 Offer 的已知地点和雇主地址上做核查。先用本地资料，再用宿主搜索当前缺项。完整报告必须处理小镇画像、生活便利、Google 评价、办 SSN 和办州 ID 五项。找不到结果时记录具体原因，完成记录后继续报告。把已核实摘要写入每份 Offer 的可选字段 `town_research`。每项为简短中文，可在末尾附来源链接和核查日期。用户提供的雇主地址可用于匹配，无需单独联网证明已知地址。

| 字段 | 核查内容 |
|---|---|
| `profile` | 小镇特色、旺季、旅游活动或学生生活中的实际取舍。优先查当地旅游机构、商会或市政府。 |
| `amenities` | 优先查买菜、医疗、SSA 和当地交通。写清设施地点、出发点和交通方式。用镇中心作参考时写明。现有 SSA 目录可直接使用。州 ID 及已列在六维落地便利里的 SSA 地址只写在六维表；需要时在此补充办事行程。 |
| `employer_reviews` | 按名称和工作地址匹配 Google Maps 门店。酒店页面不可读时，可搜 `site:google.com/travel/hotels "门店英文名" "Google review summary"`，再核对地址。餐饮和零售门店可用英文店名加完整地址搜索。若只找到第三方转载的 Google 评分，核对门店地址及评分来源后标明「第三方转载」，附链接，不写成 Maps 实时读数。写可验证的评分、评论数和顾客反馈，搜索摘要标明为快照。顾客反馈仅用于了解顾客体验。只有总分时只填总分。 |

SSA 和州 ID 网点以实际住宿或工作地为起点，分别查 [SSA Locator](https://www.ssa.gov/locator) 和 [各州发证网点](state-id-offices.md)。填 `details.ssn_office` 和 `details.state_id_office`，写地址、支持该业务的依据、查到的路线与官方入口。地点未知时写明适用的起点或查不到的原因。完整报告的 `--single`／`--report` 会返回缺失清单。已查无结果、可用宿主无联网工具或门店无法唯一匹配时，用每份 Offer 的 `research_unverified` 按 `profile`、`amenities`、`employer_reviews`、`ssn_office`、`state_id_office` 记录对应原因，例如 `{"employer_reviews": "工作地址无法匹配唯一门店，暂无法核对同门店 Google 评价"}`。如已有官方目录入口，就放在相应说明后。

发现会改变选岗的未确认条件时，在最相关的 `town_research` 单元格末尾附一个「下一步」，写清向谁确认什么。比如已知宿舍到岗要骑车 40 分钟，晚班返程安排未知，就写「下一步：问雇主晚班几点结束，有没有回宿舍的接送」。仅保留最重要的一个核查动作，每份 Offer 最多一个。待确认事项标明未知，已经确认的条件直接使用。

用户明确说了赴美诉求或底线时，可另外传入顶层 `decision_focus`，用一个短分句写明最影响选择的已知条件，或会改变判断的一个待确认条件。比如「你没有车，这份岗位是否合适取决于晚班后的返程安排」。多份 Offer 时指明对应岗位，只引用本轮选中岗位。开头写条件，表格写具体核查动作，测算数字由脚本生成。用户没表达偏好时省略此字段。

以上信息集中在第一部分的「小镇与雇主核查」表。第三部分的 `cautions` 写前文未交代的附加条款及其后果。

## 其他条款

以上字段都覆盖不到、但会影响选择的条款，写进 `cautions`，格式为 `{"短标题": "一句中文"}`。

## 示例

```json
{"mode":"position_overview","fx_cny_per_usd":6.8,"fx_source":"人民币中间价 6.7191","fx_quote_date":"2026-11-11","offers":[{"label":"Dunkin Donuts 柜台员","city":"Meredith","state":"NH","wage_usd_per_hour":14.5,"hours_per_week":32,"rent_usd_per_week":100,"details":{"sponsor":"CHI","tips":true,"meals":"free_at_work","housing_utilities_included":true,"housing_deducted_from_pay":true,"housing_furnished_kitchen":true,"housing_deposit_usd":0,"housing_people_per_room":"2–4","housing_contract":true,"commute_bike_minutes":40,"commute_drive_minutes":12,"employer_transport":"assist","second_job_allowed":true,"ssn_required_before_work":true,"ssn_employer_assist":true,"ssn_office":"Concord, NH","ssn_office_miles":30,"start":"尽快","training_reduced_hours":true,"open_availability":true,"multiple_locations":3,"dress_code":"自备防滑鞋、蓝色牛仔裤，以及纯黑或纯白的有领 Polo 衫。"}}]}
```
