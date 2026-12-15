#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
首封开发信发送脚本。

【做什么】
1. 从 draft_dir 读取当日新 .eml，逐封通过 Gmail messages/send 发出；
2. 每封附带 config.attachment_path 指定的公司介绍文件；
3. 账号防呆：只有已授权的 ACTIVE google-mail 连接账号 == config.sender_email 才允许发送；
4. 逐封容错：记录成功/失败与失败原因，按失败数补发（最多 max_retries 轮）；
5. 每日上限 daily_limit 封；已发送去重真相源是 state/sent.json，不会重复发送；
6. 发出后自动把客户登记进台账「跟进排期」，按 followup_interval_days 安排首轮跟进；
7. 发送成功后把草稿归档到 已发送/<日期>/（config.archive_sent，默认开启），
   避免草稿目录堆积、以及 sent.json 丢失时整目录被重发。

【绝不自动回复】
本脚本只发【全新邮件】，不调用任何 reply / thread 回复接口。
即使发现客户回信，也只登记不回复——回复一律由人工处理。

【用法】
    python3 send_via_maton.py --dry-run              # 只预览，不发送
    python3 send_via_maton.py --min-seq 251          # 只发序号 >= 251 的新草稿
    python3 send_via_maton.py --limit 5              # 覆盖当日上限（测试用）
"""
import os
import re
import sys
import time
from datetime import datetime, timedelta

from common import (load_config, state_path, sheet, load_json, save_json,
                    parse_eml, resolve_sender_connection, resolve_attachment,
                    send_mail, archive_draft, EMAIL_RE)


def seq_of(name):
    m = re.match(r"^(\d+)_", name)
    return int(m.group(1)) if m else 0


def register_followup(cfg, name, to):
    """首封发出后登记「跟进排期」。失败不影响发送主流程。"""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(cfg["ledger_path"])
        ws = wb[sheet(cfg, "followup")]
        seq = seq_of(name)
        for r in range(2, ws.max_row + 1):          # 幂等：已登记则跳过
            if ws.cell(r, 1).value == seq:
                return
        decision = ""
        detail = wb[sheet(cfg, "detail")]
        for r in range(2, detail.max_row + 1):
            if detail.cell(r, 1).value == seq:
                decision = detail.cell(r, 6).value or ""
                break
        today = datetime.now().date()
        interval = int(cfg["followup_interval_days"])
        ws.append([seq, name[:-4].replace("_", " "), to, decision,
                   today.isoformat(), today.isoformat(), 0,
                   (today + timedelta(days=interval)).isoformat(),
                   "跟进中", "否", cfg["followup_angles"][0],
                   f"首封已发，{interval} 天后第一轮跟进"])
        wb.save(cfg["ledger_path"])
        print(f"[跟进登记] {name} 已进入跟进排期，"
              f"首次跟进日 {(today + timedelta(days=interval)).isoformat()}")
    except Exception as exc:
        print(f"[警告] 跟进排期登记失败（不影响发送）: {exc}")


def main():
    cfg = load_config()
    argv = sys.argv[1:]
    dry_run = "--dry-run" in argv

    def flag_value(flag, cast=int):
        if flag in argv:
            try:
                return cast(argv[argv.index(flag) + 1])
            except (IndexError, ValueError):
                raise SystemExit(f"{flag} 需要一个整数参数")
        return None

    limit = flag_value("--limit") or int(cfg["daily_limit"])
    min_seq = flag_value("--min-seq")

    attachment = None
    conn_id = None
    sender_ok = False
    try:
        conn_id = resolve_sender_connection(cfg)["connection_id"]
        sender_ok = True
    except RuntimeError as exc:
        print("[账号防呆] " + str(exc))
        if not dry_run:
            print("已停止：不发送任何邮件。")
            return 3
    try:
        attachment = resolve_attachment(cfg)
    except RuntimeError as exc:
        print("[附件] " + str(exc))
        if not dry_run:
            print("已停止：不发送任何邮件。")
            return 3

    draft_dir = cfg["draft_dir"]
    sent_log = state_path(cfg, "sent.json")
    fail_log = state_path(cfg, "send_failures.json")
    sent = load_json(sent_log, {})
    failures = load_json(fail_log, {})

    files = sorted(f for f in os.listdir(draft_dir) if f.lower().endswith(".eml"))
    if cfg.get("draft_order", "newest") == "newest":
        files = sorted(files, key=seq_of, reverse=True)
    if min_seq is not None:                       # 只发当日新草稿，杜绝误发历史样板
        files = [f for f in files if seq_of(f) >= min_seq]
    pending = [f for f in files if f not in sent]

    print(f"待发送 {len(pending)} 封，当日上限 {limit}，发件账号 {cfg['sender_email']}")
    if attachment:
        print(f"附件：{attachment}")
    else:
        print("附件：缺失（实发会直接拒发，本次仅为预览）")

    if dry_run:
        for name in pending[:limit]:
            to, subject, body = parse_eml(os.path.join(draft_dir, name))
            print(f"[{name}] To={to} | Subject={subject} | 正文 {len(body)} 字符")
        print("=== DRY RUN 结束，未发送任何邮件 ===")
        return 0

    if not sender_ok:
        return 3

    def record_sent(name, to, subject):
        """邮件已发出后的记账。

        sent.json 写不进去时必须中断整批：继续跑会让这一封在下次重跑时被再发一次。
        归档与跟进排期登记失败只告警，不影响已发送结果，也绝不触发补发。
        """
        try:
            sent[name] = {"to": to, "subject": subject,
                          "sent_at": time.strftime("%Y-%m-%d %H:%M:%S")}
            save_json(sent_log, sent)
            failures.pop(name, None)
            save_json(fail_log, failures)
        except Exception as exc:
            print(f"[严重] {name} 已发出，但 sent.json 写入失败：{exc}")
            print("已中断后续发送：继续跑会导致下次重跑时重复发送。"
                  "请人工核对该封、修复状态文件后重跑。")
            raise SystemExit(4)
        archive_draft(cfg, draft_dir, name)
        try:
            register_followup(cfg, name, to)
        except Exception as exc:
            print(f"[告警] 跟进排期登记失败（邮件已发出，请人工核对台账）：{name} -> {exc}")

    sent_today, failed_today = [], []
    for name in pending[:limit]:
        to, subject, body = parse_eml(os.path.join(draft_dir, name))
        if not EMAIL_RE.match(to):
            reason = "收件地址不合法/占位，拒绝发送"
            failures[name] = {"to": to, "reason": reason, "attempts": 0}
            save_json(fail_log, failures)
            print(f"[跳过] {name} -> {reason}（已记入失败日志，不进入补发）")
            continue
        try:
            send_mail(cfg, conn_id, to, subject, body, attachment)
        except Exception as exc:
            reason = str(exc)
            failures[name] = {"to": to, "reason": reason, "attempts": 1}
            save_json(fail_log, failures)
            failed_today.append(name)
            print(f"[失败] {name} -> {reason}")
            continue
        # 邮件已发出：以下记账步骤失败绝不能触发补发，否则会重复发送
        record_sent(name, to, subject)
        sent_today.append(name)
        print(f"[已发送] {name}")

    retry_list = [n for n in failed_today if n in failures]
    for rnd in range(1, int(cfg["max_retries"]) + 1):
        if not retry_list:
            break
        time.sleep(int(cfg["retry_interval_seconds"]))
        print(f"\n=== 第 {rnd} 轮补发，共 {len(retry_list)} 封 ===")
        nxt = []
        for name in retry_list:
            to, subject, body = parse_eml(os.path.join(draft_dir, name))
            try:
                send_mail(cfg, conn_id, to, subject, body, attachment)
            except Exception as exc:
                failures[name] = {"to": to, "reason": str(exc), "attempts": rnd + 1}
                save_json(fail_log, failures)
                nxt.append(name)
                print(f"[补发失败] {name} -> {exc}")
                continue
            # 邮件已发出：以下记账步骤失败绝不能触发再次补发
            record_sent(name, to, subject)
            sent_today.append(name)
            print(f"[补发成功] {name}")
        retry_list = nxt

    print("\n========== 发送汇总 ==========")
    print(f"成功 {len(sent_today)} 封；仍失败 {len(retry_list)} 封；累计已发送 {len(sent)} 封")
    if failures:
        print("失败明细（已发送不会重复，修复后可直接重跑）：")
        for name, info in failures.items():
            print(f"  - {name}: {info.get('to')} -> {info.get('reason')}"
                  f"（尝试 {info.get('attempts')} 次）")
    print("【红线】本脚本只发新邮件，不读取回信、不自动回复；客户回信一律由人工处理。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
