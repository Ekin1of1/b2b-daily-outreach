#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
客户回信 → 即时通讯推送（默认企业微信），只推给操作者本人。

【红线】本脚本只把客户原封邮件推送给操作者本人，绝不回复/发送任何邮件给客户。
        客户回信一律由人亲自处理，Agent 不代写、不代发回复。

【链路】check_replies.py 登记回信 → 本脚本 --prepare 导出待翻译原文
        → Agent 逐封翻译写入 translations.json（只翻译，不代写回复）
        → 本脚本默认模式读取译文，【译文 + 原封邮件原文】一并推送。

【去重】replies_detected.json 每条回信加 wecom_pushed / wecom_pushed_at；
        已推送的跳过，避免重复打扰。

【容错】授权过期 / 网络失败记录到 wecom_push_failures.json，不中断主流程；
        --retry 可重推失败项。超长正文自动截断。

【用法】
    python3 notify_wecom.py --prepare   # 导出待推送回信原文到 translation_queue.json
    python3 notify_wecom.py             # 推送全部未推送的新回信（译文 + 原文）
    python3 notify_wecom.py --dry-run   # 只预览，不发送、不写标记
    python3 notify_wecom.py --retry     # 重推上次失败项
"""
import os
import re
import sys
import json
import time

from common import (load_config, state_path, load_json, save_json,
                    run_cli, mail_cli, wecom_cli, resolve_sender_connection)


def fetch_message(cfg, conn_id, msg_id):
    """读取原封邮件：From/To/Subject/Date + 正文纯文本。"""
    p = run_cli(cfg, [mail_cli(cfg), "google-mail", "message", "get", msg_id,
                      "--headers", "--connection", conn_id])
    if p.returncode != 0:
        raise RuntimeError(f"读取邮件正文失败: {(p.stderr or p.stdout)[:200]}")
    return p.stdout.strip()


def get_operator_chat_id(cfg):
    """优先用 config.notify.chat_id；否则从 whoami 解析授权真人 ID。"""
    configured = (cfg["notify"].get("chat_id") or "").strip()
    if configured:
        return configured
    p = run_cli(cfg, [wecom_cli(cfg), "identity", "whoami"])
    if p.returncode != 0:
        raise RuntimeError(f"读取推送身份失败: {p.stderr.strip() or p.stdout[:200]}")
    data = json.loads(p.stdout)
    ctx = data.get("extra_identity_context", "") or ""
    m = re.search(r"ID[：:]\s*([A-Za-z0-9_\-]+)", ctx)
    if not m:
        raise RuntimeError("未能从推送身份中解析授权人 ID；"
                           "请在 config.json 的 notify.chat_id 中显式填写。")
    return m.group(1)


def build_content(cfg, entry, raw, translated=None):
    n = cfg["notify"]
    max_bytes = int(n["max_bytes"])
    body_limit = int(n["body_bytes_limit"])
    zh_limit = int(n["translation_bytes_limit"])
    lang = n.get("translate_to") or "中文"

    customer = entry.get("matched_customer") or "客户"
    subject = entry.get("subject") or "(无主题)"
    sender = entry.get("from") or ""
    date = entry.get("date") or ""

    if len(raw.encode("utf-8")) > body_limit:
        raw = raw.encode("utf-8")[:body_limit].decode("utf-8", "ignore")
        raw += "\n\n[正文过长已截断 — 完整邮件请在邮箱查看]"

    if translated:
        translated = str(translated).strip()
        if len(translated.encode("utf-8")) > zh_limit:
            translated = translated.encode("utf-8")[:zh_limit].decode("utf-8", "ignore")
            translated += f"\n\n[{lang}译文过长已截断 — 完整邮件请在邮箱查看]"
        zh_block = (f"**【{lang}译文 · 供快速判断】**\n\n{translated}\n\n---\n\n")
    else:
        zh_block = (f"**【{lang}译文】** ⚠️ 本封未生成，"
                    f"请运行 `--prepare` 后补译重推。\n\n---\n\n")

    content = (
        "**客户回信提醒 · 请亲自处理**\n\n"
        f"> 匹配客户：**{customer}**\n"
        f"> 发件人：{sender}\n"
        f"> 主题：{subject}\n"
        f"> 时间：{date}\n\n"
        "---\n\n" + zh_block +
        "**【原封邮件原文】**\n\n"
        f"{raw}\n\n"
        "---\n"
        "红线提示：Agent 不会代你回复。请直接在你自己的邮箱处理该客户。"
    )
    if len(content.encode("utf-8")) > max_bytes:
        content = content.encode("utf-8")[:max_bytes].decode("utf-8", "ignore")
        content += "\n\n[内容过长已截断 — 完整邮件请在邮箱查看]"
    return content


def prepare_translation_queue(cfg, pending, conn_id, queue_path):
    queue = []
    for e in pending:
        item = {
            "message_id": e.get("message_id"),
            "customer": e.get("matched_customer"),
            "from": e.get("from"),
            "subject": e.get("subject"),
            "date": e.get("date"),
            "status": "待翻译",
        }
        try:
            item["raw_email"] = fetch_message(cfg, conn_id, e["message_id"])
        except Exception as exc:
            item["raw_email"] = ""
            item["error"] = str(exc)
        queue.append(item)
    save_json(queue_path, queue)
    print(f"已导出 {len(queue)} 封待翻译回信 -> {queue_path}")
    print(f'请把{cfg["notify"].get("translate_to") or "中文"}译文写入 translations.json，'
          f'格式：{{"<message_id>": "译文"}}')
    print("【红线】仅翻译原意，不新增事实、不代写回复、不发送任何邮件。")
    return 0


def push(cfg, chat_id, content):
    payload = {"chat_id": chat_id, "msg_type": "markdown",
               "markdown": {"content": content}}
    p = run_cli(cfg, [wecom_cli(cfg), "message", "aibot", "send",
                      "--json", json.dumps(payload, ensure_ascii=False)])
    out = (p.stdout or "").strip()
    try:
        resp = json.loads(out)
    except Exception:
        return False, f"返回非 JSON: {out[:200]} / {(p.stderr or '')[:200]}"
    # 新版 CLI 成功返回 {"success": true}（无 errcode）；旧版返回 {"errcode": 0}
    if p.returncode == 0 and (resp.get("success") is True or resp.get("errcode") == 0):
        return True, ""
    errmsg = resp.get("errmsg") or resp.get("error") or f"返回异常: {out[:200]}"
    hint = ""
    if resp.get("errcode") == 850003:
        hint = "（消息使用权限已过期，需在企业微信「工作台-智能机器人」重新授权消息权限）"
    return False, f"{errmsg}{hint}"


def main():
    cfg = load_config()
    if not cfg["notify"].get("enabled", True):
        print("[跳过] config.notify.enabled = false，未启用回信推送。")
        return 0

    dry_run = "--dry-run" in sys.argv
    retry = "--retry" in sys.argv
    prepare = "--prepare" in sys.argv

    reply_log = state_path(cfg, "replies_detected.json")
    fail_log = state_path(cfg, "wecom_push_failures.json")
    queue_path = state_path(cfg, "translation_queue.json")
    translations_path = state_path(cfg, "translations.json")

    entries = load_json(reply_log, [])
    if isinstance(entries, dict):
        entries = [v for v in entries.values() if isinstance(v, dict)]
    if not isinstance(entries, list):
        entries = []

    if retry:
        pending = [e for e in entries
                   if not e.get("wecom_pushed") and e.get("wecom_push_error")]
    else:
        pending = [e for e in entries
                   if not e.get("wecom_pushed") and not e.get("wecom_push_error")]

    if not pending:
        print(f"无需{'准备' if prepare else '推送'}："
              f"{'(无失败项)' if retry else '没有未推送的新回信'}。")
        return 0

    try:
        conn_id = resolve_sender_connection(cfg)["connection_id"]
    except RuntimeError as exc:
        print("[停止] " + str(exc))
        return 3

    if prepare:
        return prepare_translation_queue(cfg, pending, conn_id, queue_path)

    translations = load_json(translations_path, {})
    if not isinstance(translations, dict):
        translations = {}

    if dry_run:
        print(f"=== DRY RUN：{len(pending)} 封回信待推送（未发送、未写标记）===")
        for e in pending:
            has_zh = e.get("message_id") in translations
            print(f"  - {e.get('matched_customer')} <{e.get('from')}> | {e.get('subject')}")
            print(f"    译文：{'已生成' if has_zh else '未生成（推送将标注缺失）'}")
            try:
                raw = fetch_message(cfg, conn_id, e["message_id"])
                print(f"    正文预览：{raw[:120].replace(chr(10), ' ')}")
            except Exception as exc:
                print(f"    [读取正文失败] {exc}")
        return 0

    try:
        chat_id = get_operator_chat_id(cfg)
    except Exception as exc:
        print("[停止] " + str(exc))
        return 4

    failures = load_json(fail_log, [])
    if not isinstance(failures, list):
        failures = []
    ok_cnt = fail_cnt = 0
    for e in pending:
        try:
            raw = fetch_message(cfg, conn_id, e["message_id"])
            zh = translations.get(e.get("message_id"))
            if isinstance(zh, dict):
                zh = zh.get("translation") or zh.get("zh")
            ok, err = push(cfg, chat_id, build_content(cfg, e, raw, zh))
        except Exception as exc:
            ok, err = False, str(exc)
        if ok:
            e["wecom_pushed"] = True
            e["wecom_pushed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            e.pop("wecom_push_error", None)
            ok_cnt += 1
            print(f"[推送成功] {e.get('matched_customer')} | {e.get('subject')}")
        else:
            e["wecom_pushed"] = False
            e["wecom_push_error"] = err
            e["wecom_push_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            failures.append({"message_id": e.get("message_id"),
                             "customer": e.get("matched_customer"),
                             "error": err, "at": e["wecom_push_at"]})
            fail_cnt += 1
            print(f"[推送失败] {e.get('matched_customer')} | {err}")

    save_json(reply_log, entries)
    save_json(fail_log, failures)
    print(f"推送完成：成功 {ok_cnt} 封，失败 {fail_cnt} 封。")
    print("【红线】仅推送给操作者本人，未回复任何客户邮件。")
    return 0 if fail_cnt == 0 else 5


if __name__ == "__main__":
    sys.exit(main())
