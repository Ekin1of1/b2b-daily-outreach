#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成台账模板（4 个 sheet + 表头），供首次使用时初始化。

脚本按固定列号读写台账，列顺序不可随意调整；如需改名，改 config.json 的 sheets 映射。
列定义详见 references/ledger_schema.md。

【用法】
    python3 init_ledger.py                      # 写到 config.ledger_path
    python3 init_ledger.py --out ./my.xlsx      # 指定输出路径
    python3 init_ledger.py --force              # 覆盖已存在的文件
"""
import os
import sys

from common import load_config, sheet

HEADERS = {
    "detail": ["序号", "客户名称", "网址", "电话", "客户邮箱", "决策人", "决策人职位",
               "决策人邮箱", "主营业务", "契合点", "所在州", "契合度(1-5)",
               "首次开发日", "首封主题", "开发轮次", "跟进状态"],
    "dedup": ["序号", "客户名称", "客户网址", "决策人邮箱", "决策人", "电话",
              "主营业务", "首次开发日"],
    "replies": ["序号", "客户名称", "客户邮箱", "邮件主题", "来信时间", "处理人",
                "登记日期", "处理状态", "备注"],
    "followup": ["序号", "客户名称", "客户邮箱", "决策人", "首次发送日", "上次联系日",
                 "当前跟进轮次", "下次跟进日", "跟进状态", "客户已回复",
                 "下次写作角度", "备注"],
}


def main():
    argv = sys.argv[1:]
    cfg = load_config()
    out = cfg["ledger_path"]
    if "--out" in argv:
        out = os.path.abspath(os.path.expanduser(argv[argv.index("--out") + 1]))
    if os.path.exists(out) and "--force" not in argv:
        print(f"[停止] {out} 已存在。确认要重建请加 --force（会丢失现有数据）。")
        return 1

    import openpyxl
    from openpyxl.styles import Font, Alignment
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for key, headers in HEADERS.items():
        ws = wb.create_sheet(sheet(cfg, key))
        ws.append(headers)
        for col in range(1, len(headers) + 1):
            cell = ws.cell(1, col)
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.column_dimensions[get_column_letter(col)].width = max(12, len(headers[col - 1]) * 2 + 4)
        ws.freeze_panes = "A2"

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    wb.save(out)
    print(f"台账模板已生成：{out}")
    print("包含 sheet：" + "、".join(sheet(cfg, k) for k in HEADERS))
    print("下一步：把 config.json 的 ledger_path 指向该文件，然后开始跑每日流程。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
