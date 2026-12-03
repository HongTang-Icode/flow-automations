# 人流量上报 · 定时任务仓库

所有定时任务的**代码与配置**都在这里，**不含任何 Secret**。
Secret（邮箱授权码）只写在各条定时任务的提示词里，运行时注入环境变量 `MAIL_PASSWORD`。

## 目录结构

```
.
├── README.md                     # 本文件：任务索引 + 维护说明
├── common/
│   ├── mailer.py                 # 跨域通用：发邮件 + codeblock 正文封装（唯一一份）
│   ├── duty_core.py              # 工单域共享：人流量/排班/工资解析 + 从 mailer 重导出 codeblock
│   ├── course.py                 # 课程域共享：超星拉取 + 标准化 + 按距离分级渲染
│   ├── weather.py                # 天气域共享：Open-Meteo 拉取 + 洗晒/洗衣/穿衣建议
│   └── course_sources.json       # 课表 uuid + 显示名（每学期只改这里）
├── secrets.example.json          # Secret 占位符模板（真实值永不入库）
└── tasks/
    ├── daily-flow-check/         # 每日缺班检查（联动排班表点名到人）
    │   ├── config.json           # 机器读：数据源/规则/入口脚本
    │   ├── check.py              # 入口脚本
    │   └── README.md             # 人读：这个任务做什么
    ├── daily-duty/               # 次日值班提醒
    ├── weekly-flow-stats/        # 周人流量与工资统计
    ├── monthly-salary/           # 月人流量与工资统计
    ├── course-70k/               # 70k 单人课表（早发：今日详细/明日课程名/后日节数）
    ├── course-shared/            # 两人课表对比（不建定时任务，并入日报）
    └── daily-news/               # 个人日报：21:30 明日预告 + 06:50 今日速报
```

> `common/` 约定：只放跨任务复用的代码。全局通用能力（发邮件等）直接平铺；`duty_core.py` 只服务工单域 4 个任务，`course.py` 只服务课程域任务。新增其他领域模块平级放进来、在注释里标清领域，不要塞进别人的文件。
>
> **课表任务**（`course-*`）：`common/course.py` 走超星公开接口 `getOtherLessons`（无需鉴权），uuid 在 `common/course_sources.json`，每学期换 uuid 只改这一处。接口 `realCurrentWeek` 不可信，模块按 `firstWeekDate` 自算教学周。详细度由 `config.json` 的 `render.plan` 按「距基准日天数」决定（0=时间+地点、1=课程名、2=节数），`base_offset` 决定基准是今天还是明天，不绑定具体日期。`same_class()` 按「两人同日 + 节次重叠 + 地点相同 + 周次有交集」判同地点共课，函数保留并调用，但**本学期两人课表 0 命中**（函数内有备注），命中才会输出「一起上课」；空结果不输出噪音。共同空闲按节次时段算。`codeblock` 只在 `common/mailer.py` 定义一份，工单脚本经 `duty_core.codeblock` 重导出调用。课表数据源拉取失败时标注「取数失败，无法判断有无课」，绝不显示「无课」。
>
> 课表任务**不需要 MCP 拉数据**（脚本自己请求公开接口），定时任务提示词更短：clone 仓库 → `export MAIL_PASSWORD` → `python3 tasks/<task_id>/remind.py` → 汇报输出。无课的日子写「今日/明日/后日无课」。

**日报如何复用课表段**：`course.build_lines(sources, base_offset, days, plan, show_time, show_shared)` 是唯一入口，返回 `(行列表, info)`，不碰邮件也不读 config。日报脚本只需：

```python
from common import course
sources = [{"uuid": "...", "name": "红糖"}, {"uuid": "...", "name": "70k"}]
lines, info = course.build_lines(sources, base_offset=1, days=3)  # 晚上发，基准=明日
# 把 lines 插进日报正文的课表段，和日报其他板块一起发
```

`tasks/course-shared/remind.py` 就是这条调用的独立示例（自带 config + 发邮件）；但**它不建云端定时任务**，两人对比并入 `daily-news`。`course-70k` 仍独立每天 07:30 发给 70k。

**个人日报**（`tasks/daily-news`）：晚间 21:30 发「明日预告」（明日/后日/大后日天气 + 洗晒建议 + 明日两人课表 + 今晚可做 + 预警），早间 06:50 发「今日速报」（分短行卡片：天气、我的课表一节课一行、70k 课表、明日预告、另外两地、预警（有才输出），扫读优先）。天气走 `common/weather.py`（Open-Meteo 免费接口），`weather.advice_index` 指定唯一主地点（0=学校/1=硚口古田二路/2=汉川马口，当前 0），只有它给建议和预警（预警标题写明地点），另外两地只报天气。两封都发给红糖本人。新闻模块首版留空，待信源清单确定后接入；待办/截止日暂无数据源，不编造。定时任务每次都是全新环境 clone，不做跨次运行结果对比，也不写状态快照文件。

## 任务索引（7 个入口实装；云端建 7 条定时任务，course-shared 不建）

| 任务目录 | 用途 | 触发时间 | cron | 输出 |
|---|---|---|---|---|
| `daily-flow-check` | 检查当天+前一天，缺班联动排班表点名到人（含"无人 缺少人数"提醒） | 每天 21:30 | `0 30 21 * * *` | 纯文本块（复制发群）+ 邮件 |
| `daily-duty` | 次日值班人员，无人班次略过 | 每天 22:00 | `0 0 22 * * *` | 纯文本块（复制发群）+ 邮件 |
| `weekly-flow-stats` | 上周工资 + 人流量，日均<130 警告 | 每周一 07:00 | `0 0 7 * * 1` | Excel 友好表格 + 邮件 |
| `monthly-salary` | 上月工资 + 人流量，日均<130 警告 | 每月 1 号 07:00 | `0 0 7 1 * *` | Excel 友好表格 + 邮件 |
| `course-70k` | 70k 单人课表 | 每天 07:30 | `0 30 7 * * *` | 今日带时间 / 明日课程名 / 后日节数 + 邮件 |
| `course-shared` | 两人课表对比（共同空闲；同地点共课本学期 0 命中）——**不建独立定时任务，作为日报的一段复用** | 无（并入日报） | — | 由 `daily-news` 决定 |
| `daily-news` | 个人日报晚间版：明日天气+洗晒建议、明日课表、今晚可做、预警 | 每天 21:30 | `0 30 21 * * *` | 邮件给红糖 |
| `daily-news` | 个人日报早间版：今日天气/课表、明日预告、另外两地天气、预警（有才输出） | 每天 06:50 | `0 50 6 * * *` | 邮件给红糖 |

## 数据源（两套，各自独立，不可混用）

| 数据 | 类型 | file_id | 读取方式 | 取数范围 |
|---|---|---|---|---|
| 人流量上报 | 智能表格 smartsheet | `YGfIoaXGPChd` / `ss_97k34m` | `smartsheet_list_records` | 周报/月报**必须全量翻页**；缺班取最近 100 条 |
| 排班表（考勤） | 在线表格 sheet | `YNqggWSsDnly` | `sheet_get_cell_data`（return_csv=true） | 只读 `000001`（当前排班）+ `t92mwl`（26 历史）两个工作表 |

> 人流量表最早记录为 2026-11-03，10 月无数据；月报若遇无数据月份会如实标注。
> 取全量：`smartsheet_list_records` 按 `has_more`/`next` 翻页直到 `has_more=false`，把每页 records 合并。

## 定时任务提示词模板

每条定时任务只写这一小段，替换 `<task_id>`、`<仓库URL>`、授权码。
**它只 clone 仓库、只进自己那个任务目录、只读该目录的 `config.json` 和根目录的 `common/`，不遍历其他任务目录。**

```
【定时任务：<task_id>】全新会话执行，严格按步骤，不做多余动作。
1. rm -rf /tmp/repo && git clone --depth 1 <仓库URL> /tmp/repo
2. 只读取 /tmp/repo/tasks/<task_id>/config.json 和 /tmp/repo/common/ 下的脚本；
   不遍历其他任务目录。
3. 按 config.json 的 data_sources 用腾讯文档 MCP 拉取数据：
   - flow（smartsheet）：调 smartsheet_list_records，参数原样用 config 里的值。
     若 fetch_all=true，按 has_more/next 翻页取全量并合并 records；
     若 fetch_all=false，只取这一页。file_id 失效则按 fallback_search_key 搜索重定位。
   - duty（sheet）：对 config 里 sheets 列的每个 sheet_id，
     调 sheet_get_cell_data（return_csv=true，行范围取足够大）拿到 CSV 文本。
   把结果存成 /tmp/input.json：
   {"flow_records":[合并后的records], "duty_csvs":{"000001":"<csv>", "t92mwl":"<csv>"}}
   没有的数据源给空数组/空对象即可。
4. export MAIL_PASSWORD="<邮箱授权码>"
5. python3 /tmp/repo/tasks/<task_id>/<config.json 里的 script> /tmp/input.json
6. 把脚本输出用中文简要汇报到当前会话；任一步失败就如实报错，不要编造数据。
```

### 课表任务提示词模板（`course-*`）

课表脚本自己请求公开接口，不需要腾讯文档 MCP、不需要 `/tmp/input.json`：

```
【定时任务：<task_id>】全新会话执行，严格按步骤，不做多余动作。
1. rm -rf /tmp/repo && git clone --depth 1 <仓库URL> /tmp/repo
2. export MAIL_PASSWORD="<邮箱授权码>"
3. python3 /tmp/repo/tasks/<task_id>/remind.py
4. 把脚本输出用中文简要汇报；数据源异常要如实说明，不要编造课表。
```

### 个人日报提示词模板（`daily-news`）

同一脚本两个模式，靠 `--mode` 区分；天气和课表都自己请求公开接口，不需要 MCP：

```
【定时任务：daily-news-<evening|morning>】全新会话执行，严格按步骤，不做多余动作。
1. rm -rf /tmp/repo && git clone --depth 1 <仓库URL> /tmp/repo
2. export MAIL_PASSWORD="<邮箱授权码>"
3. python3 /tmp/repo/tasks/daily-news/build.py --mode <evening|morning>
4. 把脚本输出用中文简要汇报；天气/课表取数异常要如实说明，不要编造数据。
```

要点：
- 提示词里**只有授权码是 Secret**，其余都是固定编排或可从 config 读。
- 所有任务结果**都发邮件**，不依赖 WorkBuddy APP 推送（推送难用）。
- 改逻辑 → 只改仓库脚本/config，提示词不用动；改时间 → 只改 cron。

## 新会话：如何基于本仓库创建定时任务

本仓库刻意自描述——**把仓库链接交给一个全新会话，让它先读本 README，就能独立创建任意一条定时任务**。新会话不需要本地文件、历史会话或任何 skill。

### 给新会话的指令模板（可直接复制）

````
我要基于这个仓库创建定时任务。请先 clone 并阅读 README.md：
<仓库URL>

读完后按 README 的「任务索引」和「定时任务提示词模板」，帮我创建一条定时任务：
- 任务：<任务目录名，如 daily-flow-check / daily-duty / weekly-flow-stats / monthly-salary>
- 触发时间：用 README 索引里的默认 cron；若要改时间我会另说
- 提示词参数：仓库URL = <仓库URL>；邮箱授权码 = <授权码>

要求：这是全新会话，不要依赖本地 /workspace 的任何文件；生成的定时任务提示词必须自包含到「新会话 clone 仓库后能独立跑完」的程度。建完请逐条核对 cron、状态、prompt 内容。
````

### 新会话必须补齐的三项（本 README 刻意不含）

1. **仓库 URL**——公开仓库，clone 无需认证。
2. **邮箱授权码**——唯一 Secret，不入库；由你在指令里提供，写进定时任务提示词的 `export MAIL_PASSWORD="..."`。没有它定时任务发不出邮件。
3. **任务名 + 时间**——任务名决定读哪个 `tasks/<任务>/config.json`；时间默认用索引里的 cron。

### 7 个定时任务的默认 cron（来自上方索引；course-shared 不建）

| 任务目录 | 触发时间 | cron |
|---|---|---|
| `daily-flow-check` | 每天 21:30 | `0 30 21 * * *` |
| `daily-duty` | 每天 22:00 | `0 0 22 * * *` |
| `weekly-flow-stats` | 每周一 07:00 | `0 0 7 * * 1` |
| `monthly-salary` | 每月 1 号 07:00 | `0 0 7 1 * *` |
| `course-70k` | 每天 07:30 | `0 30 7 * * *` |
| `course-shared` | 无（并入日报，脚本保留但云端不建任务） | — |
| `daily-news` | 每天 21:30 | `0 30 21 * * *` |
| `daily-news` | 每天 06:50 | `0 50 6 * * *` |

### 创建前必查

- **先删旧任务**：若会话里已有旧版缺班检查（内联脚本），先删掉，否则每天 21:30 会重复发两封。
- **确认 clone 可用**：让新会话先试 `git clone`，失败就检查网络 / 换镜像，不要带着跑不通的提示词建任务。
- **建完逐条 view 核对**：cron、状态、prompt 是否含授权码和正确 task_id。

## 邮件规范（所有任务统一，由 `common/mailer.py` 实现）

- **发件人（Sender 显示名）** = 任务简述，写在各任务 `config.json` 的 `env.SENDER_NAME`（如 `次日值班提醒`）。
- **标题（Subject）** = 任务结果摘要，由脚本动态生成（如 `12-04(周五)②班程思怡未报`）。
- **两类输出**：
  - 通知类（缺班、次日值班）→ 正文只有一个纯文本代码块，全选即可整块复制发工作群。
  - 报表类（周报、月报）→ Excel 友好表格（内联样式 + border），框选复制到 Excel 保格式。

## 判定规则

- 标准班次 ②③④⑤⑥⑦；**周六不设 ④**，自动豁免。
- 计费：②③⑤⑥ = 12 元/班，④⑦ = 15 元/班。
- **岳是单独的人**：单元格含 `岳-` 前缀（如 `岳-开门`/`岳-关门`）只统计次数、不计工资，按周分解 + 月合计单独成段；早期空格写法 `岳宏 图` 视为人名 `岳宏图`，正常计工资。
- "无"/空白 = 无人排班。
- 工资按**自然日归属月份**：跨月的周按每天所属月份拆开算。
- 日均 = 区间总人数 ÷ 自然日天数；低于 130 发邮件带警告。周报/月报都带。
- **数据源为空时仍会发报表**：表格全 0 且必带「低于阈值」警告，这是数据没拉到而不是真实人数骤降。当前不做自动识别，**收到全 0 报表请肉眼确认数据源**（提示词允许 `flow_records` 为空数组，README 不假装能区分）。
- 同一天同一班次重复提交取**人数最高**的一条；人数字段为空视为未报（缺班检查会点名）。

## 维护约定

1. **Secret 永不入库**：授权码只放定时任务提示词；仓库只有占位符模板 `secrets.example.json`。
2. 邮箱地址、file_id、sheet_id 都不算 Secret，可写进 config。
3. **本地只做测试执行，不建定时任务**（定时由云端 Worker Body 设定）：仓库根目录 `secrets.local.json` 放本地测试用的授权码，已在 `.gitignore` 中忽略；跑脚本前用 `export MAIL_PASSWORD=$(python3 -c 'import json;print(json.load(open("secrets.local.json"))["MAIL_PASSWORD"])')` 导出。云端定时任务仍从提示词注入 Secret，不读这个文件。
4. **新增任务**：在 `tasks/` 下建文件夹放 `config.json` + 脚本，更新上方索引表，再在云端建一条定时任务。
5. **版本管理**：每次改动经确认后 git commit；平时不打包，需要时把整个仓库（含 `.git`）打包交付。`CHANGELOG` 不需要，git log 即历史。

## 关于 push 权限

- GitHub **公开仓库只能匿名 clone，不能匿名 push**——push 必须认证。
- 若要让我直接改仓库免审批：给一个 **Fine-grained PAT**，只授权这一个仓库、`Contents → Read and write`、90 天有效期；且不要开 Branch protection。
