#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
跟进信脚本 —— 客户未回复时按固定间隔发跟进信，回复即停。

【做什么】
1. --list：列出今天该写跟进信的客户（序号/公司/邮箱/下一轮次/写作角度）；
2. --send：把 followup_dir 下写好的跟进信发出，并回写台账「跟进排期」；
3. 客户一旦回信（state/replies_detected.json 或台账「客户回信登记」有记录），
   立即停止该客户后续跟进；
4. 账号防呆、强制附件、逐封容错、失败诊断、按失败数补发，口径与首封脚本一致；
5. 发送成功后把跟进草稿归档到 跟进/已发送/<日期>/（config.archive_sent，默认开启），
   避免草稿堆积、以及 followup_sent.json 丢失时整目录被重发。

【红线】
- 跟进信是【全新邮件】（新主题），绝不使用 Re: 或回复线程；
- 收到客户回信，Agent 与脚本都不回复，一律交人工处理。

【用法】
    python3 followup_via_maton.py --list
    python3 followup_via_maton.py --send --dry-run
    python3 followup_via_maton.py --send
"""
import os
import re
import sys
import time
from datetime import datetime, timedelta

import openpyxl

from common import (load_config, state_path, sheet, load_json, save_json,
                    parse_eml, resolve_sender_connection, resolve_attachment,
                    send_mail, archive_draft, EMAIL_RE)

# 台账「跟进排期」列号（1-based），与 references/ledger_schema.md 一致
C_SEQ, C_NAME, C_EMAIL, C_DECISION, C_FIRST, C_LAST, C_ROUND, C_NEXT, \
    C_STATUS, C_REPLIED, C_ANGLE, C_NOTE = range(1, 13)

FNAME_RE = re.compile(r"^F(\d+)_.*_R(\d+)\.eml$", re.I)


def parse_date(v):
    if not v:
        return None
    if isinstance(v, datetime):
        return v.date()
    s = str(v).strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def replied_emails(cfg):
    """汇总所有已回信客户邮箱（小写），来自回信日志 + 台账登记。"""
    out = set()
    for f in load_json(state_path(cfg, "replies_detected.json"), []):
        if not isinstance(f, dict):
            continue
        addr = str(f.get("matched_email") or f.get("from") or "").strip().lower()
        if addr:
            out.add(addr)
    try:
        wb = openpyxl.load_workbook(cfg["ledger_path"], data_only=True)
        name = sheet(cfg, "replies")
        if name in wb.sheetnames:
            ws = wb[name]
            for r in range(2, ws.max_row + 1):
                addr = str(ws.cell(r, 3).value or "").strip().lower()
                if addr:
                    out.add(addr)
    except Exception as exc:
        print(f"[警告] 读取客户回信登记失败: {exc}")
    return out


def read_schedule(cfg):
    wb = openpyxl.load_workbook(cfg["ledger_path"], data_only=True)
    ws = wb[sheet(cfg, "followup")]
    rows = {}
    for r in range(2, ws.max_row + 1):
        seq = ws.cell(r, C_SEQ).value
        if seq is None:
            continue
        try:
            seq = int(seq)
        except (TypeError, ValueError):
            continue
        rows[seq] = {
            "row": r,
            "name": ws.cell(r, C_NAME).value or "",
            "email": str(ws.cell(r, C_EMAIL).value or "").strip(),
            "decision": ws.cell(r, C_DECISION).value or "",
            "first": parse_date(ws.cell(r, C_FIRST).value),
            "last": parse_date(ws.cell(r, C_LAST).value),
            "round": int(ws.cell(r, C_ROUND).value or 0),
            "next": parse_date(ws.cell(r, C_NEXT).value),
            "status": str(ws.cell(r, C_STATUS).value or ""),
            "replied": str(ws.cell(r, C_REPLIED).value or ""),
            "angle": ws.cell(r, C_ANGLE).value or "",
        }
    return wb, ws, rows


def write_schedule_row(ws, row, **fields):
    colmap = {"name": C_NAME, "email": C_EMAIL, "first": C_FIRST, "last": C_LAST,
              "round": C_ROUND, "next": C_NEXT, "status": C_STATUS,
              "replied": C_REPLIED, "angle": C_ANGLE, "note": C_NOTE}
    for k, v in fields.items():
        if k in colmap:
            ws.cell(row, colmap[k], v)


def is_replied(info, replied):
    return (info["email"].lower() in replied
            or info["replied"] == "是"
            or "回复" in info["status"])


def cmd_list(cfg):
    today = datetime.now().date()
    max_rounds = int(cfg["followup_max_rounds"])
    replied = replied_emails(cfg)
    _, _, rows = read_schedule(cfg)
    follow_sent = load_json(state_path(cfg, "followup_sent.json"), {})

    due, stopped = [], []
    for seq, info in sorted(rows.items()):
        if is_replied(info, replied):
            stopped.append((seq, info["name"], "客户已回信 — 停止跟进，交人工处理"))
            continue
        if info["status"] in ("跟进完成", "已停止", "无效地址"):
            continue
        nxt = info["next"] or info["last"] or info["first"]
        if nxt is None or today < nxt:
            continue
        next_round = info["round"] + 1
        if next_round > max_rounds:
            stopped.append((seq, info["name"], "已达最大跟进轮次，停止跟进"))
            continue
        if f"F{seq}_R{next_round}" in follow_sent:
            continue
        angle = cfg["followup_angles"][(next_round - 1) % len(cfg["followup_angles"])]
        due.append((seq, info["name"], info["email"].lower(), next_round,
                    info["decision"], angle))

    print(f"=== 今日（{today}）待写跟进信：{len(due)} 封 ===")
    print(f"说明：逐封个性化撰写，存到 {cfg['followup_dir']}，")
    print("      文件名 F<序号>_<公司名>_R<轮次>.eml，主题必须是全新主题（不得 Re:）。")
    print("      写完后运行 python3 followup_via_maton.py --send\n")
    for seq, name, addr, rnd, decision, angle in due:
        print(f"[{seq}] {name} <{addr}> | 第 {rnd} 轮 | 决策人：{decision}")
        print(f"     写作角度：{angle}")
    if stopped:
        print(f"\n=== 已停止跟进：{len(stopped)} 家 ===")
        for seq, name, reason in stopped:
            print(f"[{seq}] {name} — {reason}")
    return 0


def cmd_send(cfg, args):
    dry_run = "--dry-run" in args
    today = datetime.now().date()
    interval = int(cfg["followup_interval_days"])
    max_rounds = int(cfg["followup_max_rounds"])
    limit = int(cfg["followup_daily_limit"])

    # 附件：实发时缺失即拒发；dry-run 只告警，保证预览不被阻断
    try:
        attachment = resolve_attachment(cfg)
    except RuntimeError as exc:
        print("[附件] " + str(exc))
        if not dry_run:
            print("已停止：不发送任何邮件。")
            return 3
        attachment = None
    try:
        conn_id = resolve_sender_connection(cfg)["connection_id"]
    except RuntimeError as exc:
        print("[账号防呆] " + str(exc))
        if not dry_run:
            print("已停止：不发送任何邮件。")
            return 3
        conn_id = None

    follow_dir = cfg["followup_dir"]
    if not os.path.isdir(follow_dir):
        print(f"[提示] 跟进草稿目录不存在：{follow_dir}（无需跟进时属正常）")
        return 0

    drafts = []
    for f in sorted(os.listdir(follow_dir)):
        m = FNAME_RE.match(f)
        if m:
            drafts.append((f, int(m.group(1)), int(m.group(2))))
    if not drafts:
        print("[提示] 跟进草稿目录暂无符合命名规则的 .eml。")
        return 0

    wb = openpyxl.load_workbook(cfg["ledger_path"])
    ws = wb[sheet(cfg, "followup")]
    _, _, rows = read_schedule(cfg)
    replied = replied_emails(cfg)
    sent_log = state_path(cfg, "followup_sent.json")
    fail_log = state_path(cfg, "followup_failures.json")
    follow_sent = load_json(sent_log, {})
    failures = load_json(fail_log, {})

    todo = []
    for f, seq, rnd in drafts:
        info = rows.get(seq)
        if not info:
            print(f"[跳过] {f}：跟进排期无序号 {seq}")
            continue
        if is_replied(info, replied):
            print(f"[停止] {f}：{info['name']} 已回信，不发跟进，交人工处理")
            write_schedule_row(ws, info["row"], status="已回复-停止跟进", replied="是",
                               note="检测到客户回信，停止跟进（红线：不自动回复）")
            continue
        key = f"F{seq}_R{rnd}"
        if key in follow_sent:
            print(f"[跳过] {f}：第 {rnd} 轮跟进已发过")
            continue
        if rnd != info["round"] + 1:
            print(f"[跳过] {f}：轮次不匹配（台账当前 {info['round']} 轮，草稿为第 {rnd} 轮）")
            continue
        nxt = info["next"] or info["last"] or info["first"]
        if nxt and today < nxt:
            print(f"[跳过] {f}：未到下次跟进日 {nxt}")
            continue
        todo.append((f, seq, rnd, info, key))

    print(f"待发送跟进信 {len(todo)} 封，当日上限 {limit}，"
          f"附件 {attachment or '缺失（实发会直接拒发，本次仅为预览）'}")
    if dry_run:
        for f, seq, rnd, info, key in todo[:limit]:
            to, subj, body = parse_eml(os.path.join(follow_dir, f))
            print(f"[{f}] To={to} | Subject={subj} | 正文 {len(body)} 字符")
        print("=== DRY RUN 结束，未发送任何邮件 ===")
        return 0
    if not conn_id:
        return 3

    def record_sent(f, seq, rnd, info, key, to, subj):
        """邮件已发出后的记账。

        followup_sent.json 写不进去时必须中断整批：继续跑会让这一轮在下次重跑时被再发一次。
        归档与台账回写失败只告警，不影响已发送结果，也绝不触发补发。
        """
        try:
            follow_sent[key] = {"seq": seq, "name": str(info["name"]), "to": to,
                                "round": rnd, "subject": subj,
                                "sent_at": time.strftime("%Y-%m-%d %H:%M:%S")}
            save_json(sent_log, follow_sent)
            failures.pop(key, None)
            save_json(fail_log, failures)
        except Exception as exc:
            print(f"[严重] {f} 已发出，但 followup_sent.json 写入失败：{exc}")
            print("已中断后续发送：继续跑会导致下次重跑时重复发送。"
                  "请人工核对该封、修复状态文件后重跑。")
            raise SystemExit(4)
        archive_draft(cfg, follow_dir, f)
        try:
            status = "跟进完成" if rnd >= max_rounds else "跟进中"
            # 台账该列是「下次写作角度」，故写入下一轮（rnd+1）的角度，与 --list 的口径衔接
            angle = cfg["followup_angles"][rnd % len(cfg["followup_angles"])]
            write_schedule_row(ws, info["row"], round=rnd, last=today.isoformat(),
                               next=(today + timedelta(days=interval)).isoformat(),
                               status=status, angle=angle, note=f"第 {rnd} 轮跟进已发送")
            wb.save(cfg["ledger_path"])
        except Exception as exc:
            print(f"[告警] 跟进排期回写失败（邮件已发出，请人工核对台账）：{f} -> {exc}")

    sent_today, failed_today = [], []
    for f, seq, rnd, info, key in todo[:limit]:
        to, subj, body = parse_eml(os.path.join(follow_dir, f))
        if not EMAIL_RE.match(to):
            reason = "收件地址不合法/占位，拒绝发送"
            failures[key] = {"to": to, "reason": reason, "attempts": 0}
            save_json(fail_log, failures)
            print(f"[跳过] {f} -> {reason}（已记入失败日志 {key}，不进入补发）")
            continue
        try:
            send_mail(cfg, conn_id, to, subj, body, attachment)
        except Exception as exc:
            failures[key] = {"to": to, "reason": str(exc), "attempts": 1}
            save_json(fail_log, failures)
            failed_today.append((f, seq, rnd, info, key, to, subj, body))
            print(f"[失败] {f} -> {exc}")
            continue
        # 邮件已发出：以下记账步骤失败绝不能触发补发，否则会重复发送
        record_sent(f, seq, rnd, info, key, to, subj)
        sent_today.append(f)
        print(f"[已发送] {f} -> {to}（第 {rnd} 轮）")

    retry = list(failed_today)
    for rnd_i in range(1, int(cfg["max_retries"]) + 1):
        if not retry:
            break
        time.sleep(int(cfg["retry_interval_seconds"]))
        print(f"\n=== 第 {rnd_i} 轮补发，共 {len(retry)} 封 ===")
        nxt_retry = []
        for item in retry:
            f, seq, rnd, info, key, to, subj, body = item
            try:
                send_mail(cfg, conn_id, to, subj, body, attachment)
            except Exception as exc:
                failures[key] = {"to": to, "reason": str(exc), "attempts": rnd_i + 1}
                save_json(fail_log, failures)
                nxt_retry.append(item)
                print(f"[补发失败] {f} -> {exc}")
                continue
            # 邮件已发出：以下记账步骤失败绝不能触发再次补发
            record_sent(f, seq, rnd, info, key, to, subj)
            sent_today.append(f)
            print(f"[补发成功] {f} -> {to}")
        retry = nxt_retry

    print("\n========== 跟进发送汇总 ==========")
    print(f"成功 {len(sent_today)} 封；仍失败 {len(retry)} 封")
    if failures:
        print("失败明细：")
        for k, v in failures.items():
            print(f"  - {k}: {v.get('to')} -> {v.get('reason')}")
    print("【红线】跟进信均为全新邮件；已回信客户一律停止跟进，回复由人工处理。")
    return 0


def main():
    cfg = load_config()
    args = sys.argv[1:]
    if "--list" in args:
        return cmd_list(cfg)
    if "--send" in args:
        return cmd_send(cfg, args)
    print("用法：followup_via_maton.py --list | --send [--dry-run]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
