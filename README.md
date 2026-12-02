# 人流量上报 · 定时任务仓库

所有定时任务的**代码与配置**都在这里，**不含任何 Secret**。
Secret（如邮箱授权码）只写在各条定时任务的提示词里，运行时注入环境变量。

## 目录结构

```
.
├── README.md                     # 本文件：任务索引 + 维护说明
├── common/
│   └── mailer.py                 # 公共发邮件封装（从环境变量读 Secret）
├── secrets.example.json          # Secret 占位符模板（真实值永不入库）
├── tests/
│   └── sample_records.json       # 测试用记录样本
└── tasks/
    ├── daily-flow-check/         # 每日人流量缺班检查
    │   ├── config.json           # 机器读：数据源/规则/入口脚本
    │   ├── check.py              # 入口脚本
    │   └── README.md             # 人读：这个任务做什么
    ├── daily-duty/               # 每天推送次日值班人员（骨架，待填规则）
    ├── weekly-flow-stats/        # 每周人流量统计（骨架，待填规则）
    └── monthly-salary/           # 每月工资统计（骨架，待填规则）
```

## 任务索引

| 任务目录 | 用途 | 建议触发时间 | cron |
|---|---|---|---|
| `daily-flow-check` | 检查执行当天+前一天的班次上报，缺班才发邮件 | 每天 21:30 | `0 30 21 * * *` |
| `daily-duty` | 推送次日值班人员 | 每天 9:00 | `0 0 9 * * *` |
| `weekly-flow-stats` | 汇总一周人流量 | 每周一 9:00 | `0 0 9 * * 1` |
| `monthly-salary` | 统计工资 | 每月 1 号 9:00 | `0 0 9 1 * *` |

## 定时任务提示词模板

每条定时任务只写这一小段（约 10 行），把 `<task_id>` 换成对应目录名、`<仓库URL>` 换成仓库地址、授权码填进第 4 步。
**它只会 clone 仓库、进入自己那个任务目录、只读该目录的 `config.json`，不读其他文件、不遍历其他任务目录。**

```
【定时任务：<task_id>】全新会话执行，严格按步骤，不做多余动作。
1. rm -rf /tmp/repo && git clone --depth 1 <仓库URL> /tmp/repo
2. 只进入 /tmp/repo/tasks/<task_id>/ ，只读取该目录的 config.json；
   不读仓库根目录文件，不遍历其他任务目录。
3. 按 config.json 的 data_source，调用腾讯文档 MCP 工具 smartsheet_list_records
   读取记录（参数原样用 config 里的值），保存为 /tmp/records.json。
   若 file_id 失效，按 config 的 fallback_search_key 搜索重新定位。
4. export MAIL_PASSWORD="<邮箱授权码>"
5. python3 /tmp/repo/tasks/<task_id>/<config.json 里的 script> /tmp/records.json
6. 把脚本输出用中文简要汇报到当前会话；任一步失败就如实报错，不要编造数据。
```

要点：
- 提示词里**只有授权码是 Secret**，其余都是固定编排或可从 config 读。
- 想改逻辑 → 只改仓库里对应任务的 `config.json` / 脚本，提示词不用动。
- 想改触发时间 → 只改那条定时任务的 cron（跟我说一句即可）。

## 邮件规范（所有任务统一）

- **发件人（Sender）** = 任务简述/显示名（如 `人流量上报缺班检查`），写在各任务 `config.json` 的 `env.SENDER_NAME`。
- **标题（Subject）** = 任务结果摘要（如 `12-03(周四)缺4 午间`），由脚本根据结果动态生成。
- 由 `common/mailer.py` 统一实现，脚本本身不含授权码。

## 维护约定

1. **Secret 永不入库**：授权码、token 等只放定时任务提示词；仓库里只有占位符模板 `secrets.example.json`。
2. **邮箱地址不算 Secret**：发件/收件邮箱可写在各任务 `config.json` 的 `env` 里。
3. **file_id / sheet_id 不算 Secret**：只是编号，可写进 config；别人没有你的登录态打不开表。
4. **新增任务**：在 `tasks/` 下建文件夹，放 `config.json` + 入口脚本，在上方索引表加一行，再建一条定时任务。
5. **公开仓库安全**：本仓库公开无妨，因为里面没有任何凭证；clone 无需认证，但 push 需要写权限（见下）。

## 关于 push 权限

- GitHub **公开仓库只能匿名读取（clone），不能匿名写入（push）**——push 必须认证。
- 若要让我以后直接改仓库、免审批：给我一个 **Fine-grained PAT**，只授权这一个仓库、`Contents → Read and write`、设 90 天有效期。
- 若你开了 Branch protection 要求 PR 审核，则我 push 会被拦，需要你审批——不开就免审批。
