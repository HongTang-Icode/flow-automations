#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骨架：每周人流量统计。待填数据源与规则后实现。"""
import sys, os, json

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))


def main():
    if CFG.get("status") == "skeleton":
        print("【待配置】weekly-flow-stats：请在 config.json 填入数据源与统计规则，并实现 stats.py。")
        return
    # TODO: 按周聚合人数 → 生成统计表 → 发邮件
    print("weekly-flow-stats 尚未实现业务逻辑。")


if __name__ == "__main__":
    main()
