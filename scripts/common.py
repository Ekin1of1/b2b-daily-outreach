#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
公共模块：配置加载、CLI 定位、.eml 解析、JSON 读写、错误归类、归一化与台账工具。

所有脚本都从这里取配置，不再各自硬编码路径与账号。
配置文件默认读取同目录下的 config.json；不存在时提示从 config.example.json 复制。
"""
import os
import re
import json
import time
import email
import subprocess
from email.header import decode_header

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
EXAMPLE_PATH = os.path.join(BASE, "config.example.json")

DEFAULTS = {
    "sender_email": "",
    "mail_cli": "maton",
    "mail_cli_bin_dir": "",
    "wecom_cli": "wecom-cli",
    "wecom_cli_bin_dir": "",
    "draft_dir": "./邮件草稿",
    "followup_subdir": "跟进",
    "ledger_path": "./outreach_ledger.xlsx",
    "attachment_path": "",
    "attachment_fallback": "",
    "state_dir": "./state",
    "daily_limit": 60,
    "draft_order": "newest",
    "archive_sent": True,
    "archive_dir": "",
    "max_retries": 2,
    "retry_interval_seconds": 20,
    "followup_interval_days": 3,
    "followup_max_rounds": 4,
    "followup_daily_limit": 60,
    "followup_angles": [
        "补充价值点：从客户官网确认的主营业务切入，给一个首封未提及、但对口的具体产品或规格角度",
        "社会证明：用可核实的第三方事实（公开评分、逐批测试、发货前照片）建立信任",
        "低门槛动作：主动提出寄一小包样品，不要求下单，只求对方摸到实物",
        "礼貌收尾：尊重对方节奏，说明若暂时不需要就不再打扰，留一个未来可随时联系的口子",
    ],
    "sheets": {
        "detail": "客户开发台账",
        "dedup": "已开发去重清单",
        "replies": "客户回信登记",
        "followup": "跟进排期",
    },
    "notify": {
        "enabled": True,
        "chat_id": "",
        "translate_to": "中文",
        "max_bytes": 20000,
        "body_bytes_limit": 12000,
        "translation_bytes_limit": 6000,
    },
}

EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")

COMPANY_SUFFIX = {
    "inc", "llc", "ltd", "corp", "co", "gmbh", "ag", "bv", "pty", "plc",
    "limited", "company", "the", "and", "of", "kg", "sarl", "sdn", "bhd", "llp",
}


# ---------- 配置 ----------

def _expand(path, base):
    """相对路径按配置文件所在目录解析；支持 ~ 与环境变量。"""
    if not path:
        return ""
    path = os.path.expandvars(os.path.expanduser(str(path)))
    if not os.path.isabs(path):
        path = os.path.join(base, path)
    return os.path.normpath(path)


def load_config(path=None):
    path = path or CONFIG_PATH
    if not os.path.exists(path):
        raise SystemExit(
            f"[配置缺失] 找不到 {path}\n"
            f"请先执行：cp {EXAMPLE_PATH} {path}，然后填入你自己的 sender_email、"
            f"ledger_path、draft_dir、attachment_path 等字段。"
        )
    with open(path, "r", encoding="utf-8") as f:
        user = json.load(f)

    cfg = dict(DEFAULTS)
    cfg["sheets"] = dict(DEFAULTS["sheets"], **(user.get("sheets") or {}))
    cfg["notify"] = dict(DEFAULTS["notify"], **(user.get("notify") or {}))
    cfg.update({k: v for k, v in user.items() if k not in ("sheets", "notify")})

    base = os.path.dirname(os.path.abspath(path))
    for key in ("draft_dir", "ledger_path", "attachment_path",
                "attachment_fallback", "state_dir", "archive_dir"):
        cfg[key] = _expand(cfg.get(key), base)

    if not cfg.get("sender_email"):
        raise SystemExit("[配置错误] config.json 缺少 sender_email（发件账号）。")

    os.makedirs(cfg["state_dir"], exist_ok=True)
    cfg["followup_dir"] = os.path.join(cfg["draft_dir"], cfg.get("followup_subdir") or "跟进")
    return cfg


def state_path(cfg, name):
    """状态文件统一放 state_dir：sent.json / replies_detected.json 等。"""
    return os.path.join(cfg["state_dir"], name)


def sheet(cfg, key):
    return cfg["sheets"][key]


# ---------- CLI 调用 ----------

def cli_env(cfg, extra_dirs=()):
    env = dict(os.environ)
    dirs = [d for d in [cfg.get("mail_cli_bin_dir"), cfg.get("wecom_cli_bin_dir"),
                        *extra_dirs] if d]
    dirs = [os.path.expanduser(d) for d in dirs]
    if dirs:
        env["PATH"] = ":".join(dirs) + ":" + env.get("PATH", "")
    return env


def run_cli(cfg, argv, timeout=90):
    """调用外部 CLI（maton / wecom-cli）。argv 首元素是命令名或绝对路径。"""
    return subprocess.run(list(argv), text=True, capture_output=True,
                          env=cli_env(cfg), timeout=timeout)


def mail_cli(cfg):
    return cfg.get("mail_cli") or "maton"


def wecom_cli(cfg):
    return cfg.get("wecom_cli") or "wecom-cli"


# ---------- JSON ----------

def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ---------- .eml ----------

def parse_eml(path):
    """返回 (to, subject, body)。兼容 multipart 与编码头部。"""
    with open(path, "r", encoding="utf-8") as f:
        msg = email.message_from_string(f.read())

    def dec(v):
        if not v:
            return ""
        parts = decode_header(v)
        return "".join(p.decode(enc or "utf-8", "replace") if isinstance(p, bytes) else p
                       for p, enc in parts)

    to = dec(msg.get("To", "")).strip()
    subject = dec(msg.get("Subject", "")).strip()
    if msg.is_multipart():
        body = ""
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                body = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else str(payload)
                break
    else:
        payload = msg.get_payload(decode=True)
        body = payload.decode("utf-8", "replace") if payload else (msg.get_payload() or "")
    return to, subject, body or ""


# ---------- 错误归类 ----------

def classify_error(output):
    """把 CLI / 网关返回归类成可行动的原因，便于定位与补发。"""
    s = (output or "").lower()
    rules = [
        ("401", "授权失效或过期（401），需重新 OAuth"),
        ("403", "权限不足或收件被拒（403），检查 scopes 与内容"),
        ("invalid_recipient", "收件地址不合法或不存在"),
        ("550", "收件方拒收（550），多为信誉/内容过滤"),
        ("rate limit", "触发发送频率限制，稍后重试"),
        ("quota", "超出每日发送配额"),
        ("timeout", "网络超时"),
        ("500", "服务端临时错误"),
        ("attachment", "附件过大或格式被拒"),
    ]
    for key, desc in rules:
        if key in s:
            return desc
    snippet = re.sub(r"\s+", " ", (output or ""))[:160]
    return f"其他错误：{snippet or '无返回信息'}"


# ---------- 归一化（去重用） ----------

def norm_name(s):
    if not s:
        return ""
    s = str(s).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    toks = [t for t in s.split() if t and t not in COMPANY_SUFFIX]
    return " ".join(toks)


def norm_domain(s):
    if not s:
        return ""
    s = str(s).lower().strip()
    m = re.search(r"(?:https?://)?(?:www\.)?([a-z0-9-]+\.[a-z]{2,})", s)
    return m.group(1) if m else ""


def norm_email(s):
    return str(s).lower().strip() if s else ""


# ---------- Gmail 连接 ----------

def get_mail_connections(cfg):
    """返回 [{connection_id, email, scopes}]，仅含 ACTIVE 的 google-mail 连接。"""
    p = run_cli(cfg, [mail_cli(cfg), "connection", "list", "--json",
                      "connection_id,app,status,metadata"])
    if p.returncode != 0:
        raise RuntimeError(f"读取连接失败: {p.stderr.strip() or p.stdout.strip()}")
    out = []
    for c in json.loads(p.stdout):
        if c.get("app") != "google-mail" or c.get("status") != "ACTIVE":
            continue
        md = c.get("metadata") or {}
        out.append({
            "connection_id": c.get("connection_id"),
            "email": md.get("email", ""),
            "scopes": md.get("granted_scopes") or [],
        })
    return out


def resolve_sender_connection(cfg):
    """账号防呆：必须存在账号 == sender_email 的 ACTIVE 连接，否则拒发。"""
    expected = cfg["sender_email"].strip().lower()
    conns = get_mail_connections(cfg)
    for c in conns:
        if c["email"].strip().lower() == expected:
            return c
    available = ", ".join(c["email"] for c in conns) or "无"
    raise RuntimeError(
        f"未找到已授权的 {expected} google-mail 连接。\n"
        f"当前 ACTIVE 账号：{available}。\n"
        f"请先完成 {expected} 的 OAuth 授权；本脚本拒绝用其他账号发送。"
    )


def resolve_attachment(cfg, required=True):
    for key in ("attachment_path", "attachment_fallback"):
        path = cfg.get(key)
        if path and os.path.isfile(path):
            return path
    if required:
        raise RuntimeError(
            f"找不到附件：{cfg.get('attachment_path') or '(未配置)'}。"
            f"请在 config.json 设置 attachment_path，指向你的公司介绍文件。"
        )
    return None


def archive_draft(cfg, src_dir, name):
    """发送成功后把 .eml 归档到 已发送/<日期>/，避免草稿堆积与状态文件丢失时整目录重发。

    仅当 config 的 archive_sent 为 true 时生效（默认 true）。
    归档失败只告警，不影响已发送结果；同名文件已存在时自动加序号，不覆盖历史归档。
    返回归档后的完整路径，未归档时返回 None。
    """
    if not cfg.get("archive_sent", False):
        return None
    try:
        base = cfg.get("archive_dir") or os.path.join(src_dir, "已发送")
        dest_dir = os.path.join(base, time.strftime("%Y-%m-%d"))
        os.makedirs(dest_dir, exist_ok=True)
        src = os.path.join(src_dir, name)
        dest = os.path.join(dest_dir, name)
        stem, ext = os.path.splitext(name)
        n = 1
        while os.path.exists(dest):
            dest = os.path.join(dest_dir, f"{stem}_{n}{ext}")
            n += 1
        os.replace(src, dest)
        return dest
    except Exception as exc:
        print(f"[告警] 草稿归档失败（邮件已发出，不影响结果）：{name} -> {exc}")
        return None


def send_mail(cfg, conn_id, to, subject, body, attachment=None):
    """只发【全新邮件】。不调用任何 reply / thread 接口。"""
    args = [mail_cli(cfg), "google-mail", "message", "send",
            "--to", to, "--subject", subject, "--body", body,
            "--connection", conn_id, "--json"]
    if attachment:
        args += ["--attach", attachment]
    p = run_cli(cfg, args)
    if p.returncode != 0:
        raise RuntimeError(classify_error((p.stderr or "") + "\n" + (p.stdout or "")))
    return p.stdout.strip()
