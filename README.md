# 人流量上报 · 定时任务仓库

所有定时任务的**代码与配置**都在这里，**不含任何 Secret**。
Secret（邮箱授权码）只写在各条定时任务的提示词里，运行时注入环境变量 `MAIL_PASSWORD`。

## 目录结构

```
.
├── README.md                     # 本文件：任务索引 + 维护说明
├── common/
│   ├── mailer.py                 # 发邮件封装（从环境变量读 Secret，统一 Sender/Subject）
│   └── core.py                   # 核心解析：人流量/排班表/工资/时段汇总/岳-/正文渲染
├── secrets.example.json          # Secret 占位符模板（真实值永不入库）
├── tests/
│   └── sample_records.json       # 测试用记录样本
└── tasks/
    ├── daily-flow-check/         # 每日缺班检查（联动排班表点名到人）
    │   ├── config.json           # 机器读：数据源/规则/入口脚本
    │   ├── check.py              # 入口脚本
    │   └── README.md             # 人读：这个任务做什么
    ├── daily-duty/               # 次日值班提醒
    ├── weekly-flow-stats/        # 周人流量与工资统计
    └── monthly-salary/           # 月人流量与工资统计
```

## 任务索引（4 个，均已实装）

| 任务目录 | 用途 | 触发时间 | cron | 输出 |
|---|---|---|---|---|
| `daily-flow-check` | 检查当天+前一天，缺班联动排班表点名到人（含"无人 缺少人数"提醒） | 每天 21:30 | `0 30 21 * * *` | 纯文本块（复制发群）+ 邮件 |
| `daily-duty` | 次日值班人员，无人班次略过 | 每天 22:00 | `0 0 22 * * *` | 纯文本块（复制发群）+ 邮件 |
| `weekly-flow-stats` | 上周工资 + 人流量，日均<130 警告 | 每周一 07:00 | `0 0 7 * * 1` | Excel 友好表格 + 邮件 |
| `monthly-salary` | 上月工资 + 人流量，日均<130 警告 | 每月 1 号 07:00 | `0 0 7 1 * *` | Excel 友好表格 + 邮件 |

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

要点：
- 提示词里**只有授权码是 Secret**，其余都是固定编排或可从 config 读。
- 所有任务结果**都发邮件**，不依赖 WorkBuddy APP 推送（推送难用）。
- 改逻辑 → 只改仓库脚本/config，提示词不用动；改时间 → 只改 cron。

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

## 维护约定

1. **Secret 永不入库**：授权码只放定时任务提示词；仓库只有占位符模板 `secrets.example.json`。
2. 邮箱地址、file_id、sheet_id 都不算 Secret，可写进 config。
3. **新增任务**：在 `tasks/` 下建文件夹放 `config.json` + 脚本，更新上方索引表，再建一条定时任务。
4. **版本管理**：每次改动经确认后 git commit；平时不打包，需要时把整个仓库（含 `.git`）打包交付。`CHANGELOG` 不需要，git log 即历史。

## 关于 push 权限

- GitHub **公开仓库只能匿名 clone，不能匿名 push**——push 必须认证。
- 若要让我直接改仓库免审批：给一个 **Fine-grained PAT**，只授权这一个仓库、`Contents → Read and write`、90 天有效期；且不要开 Branch protection。
