#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骨架：每天推送次日值班人员。待填数据源与规则后实现。"""
import sys, os, json

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))


def main():
    if CFG.get("status") == "skeleton":
        print("【待配置】daily-duty：请在 config.json 填入数据源 file_id/sheet_id、字段与规则，并实现 duty.py 的业务逻辑。")
        return
    # TODO: 读取 records.json → 找出次日值班人员 → 发邮件
    print("daily-duty 尚未实现业务逻辑。")


if __name__ == "__main__":
    main()
