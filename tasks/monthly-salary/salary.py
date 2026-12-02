#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骨架：每月工资统计。待填数据源与规则后实现。"""
import sys, os, json

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))


def main():
    if CFG.get("status") == "skeleton":
        print("【待配置】monthly-salary：请在 config.json 填入数据源与工资计算规则，并实现 salary.py。")
        return
    # TODO: 按月汇总 → 计算工资 → 发邮件
    print("monthly-salary 尚未实现业务逻辑。")


if __name__ == "__main__":
    main()
