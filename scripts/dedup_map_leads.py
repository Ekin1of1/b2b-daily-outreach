#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
三方交叉去重：网页渠道候选 vs 地图渠道候选 vs 台账已开发客户。

用途：两条渠道各找一批候选后，先跑本脚本交叉去重，剔除重复者，再进入
写信/发送环节。避免同一家公司被两条渠道重复开发，也避免撞到台账已开发清单。

输入：两个 JSON 文件（各为对象数组）
  --web  网页渠道候选（字段：客户名称/公司名/company/name, 客户网址/website/url, 决策人邮箱/email ...）
  --map  地图渠道候选（字段同上，可多带 电话/地址/评分/地图链接）

输出：
  state/dedup_result.json —— qualified（合格合并名单）、removed（被剔除项及原因）、统计
  控制台打印去重摘要

去重键（归一化后比对）：
  1) 公司名：小写、去标点、去常见后缀（inc/llc/ltd/gmbh/co...）与空白
  2) 域名：去 www./协议/路径，取主域
  3) 邮箱：小写去空格
任一键命中即判重复；渠道内部、跨渠道、任一 vs 台账 全部比对。
"""
import os
import sys

from common import (load_config, state_path, sheet, save_json,
                    norm_name, norm_domain, norm_email)


def fields(rec):
    """从不同键名中容错取出 名称/网址/邮箱。"""
    name = rec.get("客户名称") or rec.get("公司名称") or rec.get("company") or rec.get("name") or ""
    site = rec.get("客户网址") or rec.get("网址") or rec.get("website") or rec.get("url") or ""
    mail = rec.get("决策人邮箱") or rec.get("客户邮箱") or rec.get("email") or ""
    return name, site, mail


def keys(rec):
    n, s, e = fields(rec)
    return norm_name(n), norm_domain(s), norm_email(e)


def load_ledger_keys(cfg):
    """从台账两张表收集已开发客户的所有去重键。"""
    import openpyxl
    wb = openpyxl.load_workbook(cfg["ledger_path"], data_only=True)
    names, doms, mails = set(), set(), set()
    for key in ("dedup", "detail"):
        sn = sheet(cfg, key)
        if sn not in wb.sheetnames:
            continue
        ws = wb[sn]
        hdr = [c.value for c in ws[1]]
        for r in ws.iter_rows(min_row=2, values_only=True):
            if not any(x is not None for x in r):
                continue
            rec = dict(zip(hdr, r))
            n, s, e = fields(rec)
            nn, dd, ee = norm_name(n), norm_domain(s), norm_email(e)
            if nn:
                names.add(nn)
            if dd:
                doms.add(dd)
            if ee:
                mails.add(ee)
    return names, doms, mails


def load_json_list(path):
    if not path or not os.path.exists(path):
        print(f"[警告] 文件不存在：{path}")
        return []
    import json
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d, dict):
        for k in ("customers", "leads", "data", "list", "qualified"):
            if k in d and isinstance(d[k], list):
                return d[k]
        return []
    return d if isinstance(d, list) else []


def main():
    args = sys.argv[1:]

    def val(flag):
        return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None

    web_path, map_path = val("--web"), val("--map")
    if not web_path and not map_path:
        print("用法: python3 dedup_map_leads.py --web <网页候选.json> --map <地图候选.json>")
        return 2

    cfg = load_config()
    web = load_json_list(web_path)
    mp = load_json_list(map_path)

    try:
        seen_names, seen_doms, seen_mails = load_ledger_keys(cfg)
    except Exception as exc:
        print(f"[警告] 读取台账失败，仅做渠道内/跨渠道去重：{exc}")
        seen_names, seen_doms, seen_mails = set(), set(), set()

    qualified, removed = [], []

    def process(rec, source):
        nn, dd, ee = keys(rec)
        name, _, _ = fields(rec)
        reason = []
        if nn and nn in seen_names:
            reason.append("名称命中台账/已收录")
        if dd and dd in seen_doms:
            reason.append("域名命中台账/已收录")
        if ee and ee in seen_mails:
            reason.append("邮箱命中台账/已收录")
        if reason:
            removed.append({"source": source, "name": name, "reason": "；".join(reason)})
            return
        for value, bucket in ((nn, seen_names), (dd, seen_doms), (ee, seen_mails)):
            if value:
                bucket.add(value)
        r = dict(rec)
        r["_渠道"] = source
        qualified.append(r)

    for r in web:                      # 网页渠道优先收录，地图渠道其次
        process(r, "网页")
    for r in mp:
        process(r, "地图")

    result = {
        "web_count": len(web),
        "map_count": len(mp),
        "qualified_count": len(qualified),
        "removed_count": len(removed),
        "qualified": qualified,
        "removed": removed,
    }
    out = state_path(cfg, "dedup_result.json")
    save_json(out, result)

    print(f"网页 {len(web)} + 地图 {len(mp)} = {len(web) + len(mp)} 家")
    print(f"合格 {len(qualified)} 家（网页 {sum(1 for q in qualified if q['_渠道'] == '网页')}"
          f" / 地图 {sum(1 for q in qualified if q['_渠道'] == '地图')}）")
    print(f"剔除 {len(removed)} 家")
    for x in removed[:30]:
        print(f"  [剔除·{x['source']}] {x['name']} — {x['reason']}")
    print(f"结果已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
