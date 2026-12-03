# 周人流量与工资统计

- **触发**：每周一 07:00（`0 0 7 * * 1`，见 config.json 的 cron）
- **状态**：已实装。入口 `stats.py`，从 `/tmp/input.json` 读记录 + 排班 CSV。
- **做什么**：统计上周（周一~周日）工资（按人、金额降序）+ 人流量（时段为行、日期为列的长表）；日均低于阈值（默认 130）带警告；岳-只统计次数不计工资。输出 Excel 友好表格（框选复制保格式）+ 邮件。
- **数据源**：人流量智能表格 `YGfIoaXGPChd` / `ss_97k34m`（必须翻页取全量）；排班表在线表格 `YNqggWSsDnly`，只读 `000001` 和 `t92mwl`。
- **配置**：`rules.daily_avg_threshold`（阈值）、`rules.avg_basis`（`calendar`=按 7 自然日 / `data`=按有数据天）。
- **Secret**：邮箱授权码由定时任务提示词注入 `MAIL_PASSWORD`，仓库不含 Secret。
