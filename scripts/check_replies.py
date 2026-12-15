#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
回信检测 —— 只登记，绝不回复。

【红线】本脚本只读取收件箱、识别客户回信并登记到台账/日志，
不调用任何 reply / send 接口。客户回信一律由人工处理。

【前置】google-mail 连接需具备读取权限（gmail.readonly 或 gmail.modify）。
若返回 403，脚本会明确提示重新授权，不中断其他流程。

【用法】
    python3 check_replies.py            # 检测并登记
    python3 check_replies.py --dry-run  # 只预览
"""
import os
import sys
import json
import time

from common import (load_config, state_path, sheet, load_json, save_json,
                    run_cli, mail_cli, resolve_sender_connection)

MAX_RESULTS = 100


def list_incoming(cfg, conn_id, max_results=MAX_RESULTS):
    """一次取回 id + From/Subject/Date（--hydrate），无需逐条 GET。"""
    p = run_cli(cfg, [mail_cli(cfg), "google-mail", "message", "list",
                      "-L", str(max_results), "--query", "in:inbox",
                      "--hydrate", "--json", "--connection", conn_id])
    if p.returncode != 0:
        out = (p.stderr or "") + (p.stdout or "")
        if "403" in out or "insufficient" in out.lower():
            raise RuntimeError("读取权限不足（403）：当前连接缺少 gmail.readonly/"
                               "gmail.modify scope，需重新 OAuth 授权并勾选读取权限。")
        raise RuntimeError(f"列信失败: {out[:200]}")
    try:
        return json.loads(p.stdout).get("messages", [])
    except Exception:
        return []


def load_known_emails(cfg):
    """从台账读取已开发客户的邮箱，用于比对回信。"""
    import openpyxl
    wb = openpyxl.load_workbook(cfg["ledger_path"], data_only=True)
    ws = wb[sheet(cfg, "detail")]
    known = {}
    for r in range(2, ws.max_row + 1):
        name = ws.cell(r, 2).value
        for col in (5, 8):                     # 客户邮箱、决策人邮箱
            mail = ws.cell(r, col).value
            if mail and "@" in str(mail):
                known[str(mail).strip().lower()] = str(name or "")
    return known


def main():
    cfg = load_config()
    dry_run = "--dry-run" in sys.argv
    reply_log = state_path(cfg, "replies_detected.json")

    try:
        conn_id = resolve_sender_connection(cfg)["connection_id"]
    except RuntimeError as exc:
        print("[停止] " + str(exc))
        print("【红线】本脚本不回复任何邮件，即使能读取。")
        return 3

    try:
        known = load_known_emails(cfg)
    except Exception as exc:
        print(f"[警告] 读取台账失败，将只记录不比对: {exc}")
        known = {}

    try:
        msgs = list_incoming(cfg, conn_id)
    except RuntimeError as exc:
        print("[回信检测受阻] " + str(exc))
        print("【红线】本脚本不回复任何邮件。")
        return 4

    found = []
    for m in msgs:
        sender = str(m.get("from", "")).lower()
        hit = next((addr for addr in known if addr and addr in sender), None)
        if hit:
            found.append({
                "message_id": m["id"],
                "from": m.get("from", ""),
                "matched_customer": known[hit],
                "matched_email": hit,
                "subject": m.get("subject", ""),
                "date": m.get("date", ""),
                "detected_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "status": "待人工回复",
            })

    if dry_run:
        print(f"=== DRY RUN：识别到 {len(found)} 封客户回信（未写入）===")
        for f in found:
            print(f"  - {f['matched_customer']} <{f['from']}> | {f['subject']}")
        return 0

    existing = load_json(reply_log, [])
    if isinstance(existing, dict):             # 兼容旧 {id: record} 或 {} 空日志
        existing = [v for v in existing.values() if isinstance(v, dict)]
    if not isinstance(existing, list):
        existing = []
    seen = {x.get("message_id") for x in existing if isinstance(x, dict)}
    added = 0
    for f in found:
        if f["message_id"] not in seen:
            existing.append(f)
            added += 1
    save_json(reply_log, existing)

    print(f"回信检测完成：新登记 {added} 封，累计 {len(existing)} 封。")
    print(f"登记文件：{reply_log}")

    if added:
        try:
            import openpyxl
            wb = openpyxl.load_workbook(cfg["ledger_path"])
            today = time.strftime("%Y-%m-%d")
            replies_sheet = sheet(cfg, "replies")
            if replies_sheet in wb.sheetnames:
                ws = wb[replies_sheet]
                exist_emails = {str(ws.cell(r, 3).value or "").strip().lower()
                                for r in range(2, ws.max_row + 1)}
                for f in found:
                    addr = f["matched_email"].lower()
                    if addr in exist_emails:
                        continue
                    ws.append([ws.max_row, f["matched_customer"], f["matched_email"],
                               f["subject"], f["date"], "", today, "待人工回复", ""])
                    exist_emails.add(addr)
            follow_sheet = sheet(cfg, "followup")
            if follow_sheet in wb.sheetnames:
                fs = wb[follow_sheet]
                replied_set = {f["matched_email"].lower() for f in found}
                for r in range(2, fs.max_row + 1):
                    mail = str(fs.cell(r, 3).value or "").strip().lower()
                    if mail in replied_set:
                        fs.cell(r, 10, "是")
                        fs.cell(r, 9, "已回复-停止跟进")
                        fs.cell(r, 12, "客户已回信，停止跟进（红线：不自动回复）")
            wb.save(cfg["ledger_path"])
            print("[台账回写] 已登记回信并停止相关客户的后续跟进。")
        except Exception as exc:
            print(f"[警告] 台账回写失败（回信日志已保存，可手动补登）: {exc}")

    print("【红线】只登记，不回复。客户回信请人工处理。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
