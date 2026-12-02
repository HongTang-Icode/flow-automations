# 每日推送次日值班人员（骨架）

- **触发**：每天 9:00
- **状态**：占位骨架，尚未实现。
- **待办**：
  1. 在 `config.json` 填入值班表的 `file_id` / `sheet_id` / `field_titles` 和规则。
  2. 在 `duty.py` 实现：读记录 → 找次日值班人员 → 发邮件。
- **Secret**：沿用 `MAIL_PASSWORD` 环境变量。
