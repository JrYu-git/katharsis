#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
AI 体检 · 只读版

只做三件事：扫描候选、问 AI、出报告。**不移动、不删除、不执行任何操作。**

    python advisor.py --scan D:\Downloads
    python advisor.py --scan D:\Downloads --offline        # 不联网，只出规则报告
    python advisor.py --scan D:\Downloads --apply-report   # 只问 AI 大文件，省额度

设计红线：AI 只做判断，工具只做报告。真要动手是另一个命令，而且只移动到隔离区。
"""

import argparse
import datetime
import json
import os
import sys
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# 已知的"不用问 AI"的路径特征
SAFE_PATTERNS = ("temp", "tmp", "cache", "caches", "logs", "log\\", "crashdumps",
                 "thumbcache", "softwareDistribution", "minidump")
# 明显的残留文件
JUNK_NAMES = ("~$", ".tmp", ".bak", ".old", ".crdownload", ".part", ".download")
BIG = 200 * 1024 * 1024        # 大文件阈值（默认，可被 --min-mb 覆盖）
OLD_DAYS = 180                 # 久未访问
MAX_ITEMS = 60                 # 送给 AI 的条数上限


def human(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return "{:.1f} {}".format(n, u) if u != "B" else "{:.0f} B".format(n)
        n /= 1024.0
    return "{:.1f} TB".format(n)


def scan_candidates(root, min_age_days=OLD_DAYS, min_bytes=BIG):
    """只读扫描：返回候选清单。不 stat 文件内容，只取元数据。"""
    now = datetime.datetime.now().timestamp()
    items = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in ("node_modules", ".git", "$RECYCLE.BIN")]
        for fn in fns:
            p = os.path.join(dp, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            low = p.lower()
            reason = None
            if any(fn.startswith(j) or fn.lower().endswith(j) for j in JUNK_NAMES):
                reason = "疑似残留/临时文件"
            elif st.st_size >= min_bytes:
                reason = "大文件"
            elif (now - st.st_mtime) / 86400 >= min_age_days:
                reason = "{} 天没动过".format(int((now - st.st_mtime) / 86400))
            if reason:
                items.append({"path": p, "size": st.st_size, "reason": reason,
                              "mtime": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d")})
    items.sort(key=lambda x: -x["size"])
    return items


def build_prompt(root, items):
    lines = [
        "你是 Windows 文件管理助手。用户在清理 {}，下面是候选清单。".format(root),
        "对每一条判断：这是什么、风险等级、理由。",
        "",
        "风险等级只能是三选一：安全 / 谨慎 / 别动",
        "- 安全：明确可删（临时文件、已完成任务的镜像、崩溃转储）",
        "- 谨慎：可能要留（安装镜像、可重建但费时的产物）",
        "- 别动：像用户数据、项目源码、有 git 历史、看不出来就选这个",
        "",
        "清单（编号 | 大小 | 最后修改 | 路径）：",
    ]
    for i, it in enumerate(items, 1):
        lines.append("{} | {} | {} | {}".format(i, human(it["size"]), it["mtime"], it["path"]))
    lines += [
        "",
        "只输出 JSON，不要解释文字：",
        '{"items":[{"index":1,"what":"这是xx","risk":"安全","why":"一句话"}]}',
        "条数必须与输入一致。",
    ]
    return "\n".join(lines)


def load_key():
    """从 AGH home 读 Agnes 凭据"""
    homes = [os.environ.get("AGH_HOME"), os.path.join(os.path.expanduser("~"), ".agh")]
    for home in [h for h in homes if h]:
        d = os.path.join(home, "secrets", "agnes-ai")
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            try:
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    v = json.load(f)
                if v.get("value"):
                    return v["value"]
            except (OSError, json.JSONDecodeError):
                continue
    return os.environ.get("AGNES_KEY") or os.environ.get("OPENAI_API_KEY")


def call_ai(prompt, key, model="agnes-3.0-flash", base="https://api.agnes-ai.cn/v1"):
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 4000,
    }).encode("utf-8")
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body,
                                 headers={"content-type": "application/json",
                                          "authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def parse_items(text, expected):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    items = data.get("items")
    if not isinstance(items, list):
        return None
    return items


def render(root, items, advice, offline, out):
    """生成 Markdown 报告"""
    by_index = {}
    for a in (advice or []):
        try:
            by_index[int(a.get("index"))] = a
        except (TypeError, ValueError):
            continue

    lines = ["# AI 体检报告", "",
             "- 扫描目录：`{}`".format(root),
             "- 生成时间：{}".format(datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
             "- 候选条数：{}".format(len(items)),
             "- 模式：{}".format("仅规则（未联网）" if offline else "规则 + AI"),
             "",
             "> 这是**只读报告**。工具没有移动或删除任何文件。", ""]

    if not offline and by_index:
        groups = {"安全": [], "谨慎": [], "别动": [], "未判断": []}
        for i, it in enumerate(items, 1):
            a = by_index.get(i)
            risk = a.get("risk") if a else "未判断"
            if risk not in groups:
                risk = "未判断"
            groups[risk].append((it, a))

        for risk in ("安全", "谨慎", "别动", "未判断"):
            bucket = groups[risk]
            if not bucket:
                continue
            total = sum(it["size"] for it, _ in bucket)
            lines += ["## {} · {} 项 · {}".format(risk, len(bucket), human(total)), "",
                      "| 大小 | 路径 | 这是什么 | 理由 |", "|---|---|---|---|"]
            for it, a in bucket:
                what = (a or {}).get("what", "—")
                why = (a or {}).get("why", "—")
                lines.append("| {} | `{}` | {} | {} |".format(
                    human(it["size"]), it["path"], what, why))
            lines.append("")
        if groups["安全"]:
            lines += ["> 「安全」那组就是 AI 认为可以动的；**「别动」默认保护，任何情况下都不建议批量处理。**", ""]
    else:
        lines += ["| 大小 | 最后修改 | 路径 | 命中规则 |", "|---|---|---|---|"]
        for it in items:
            lines.append("| {} | {} | `{}` | {} |".format(
                human(it["size"]), it["mtime"], it["path"], it["reason"]))
        lines.append("")

    text = "\n".join(lines)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print("报告已写出：{}".format(os.path.abspath(out)))
    else:
        print(text)
    return text


def main():
    ap = argparse.ArgumentParser(description="AI 体检（只读，不动任何文件）")
    ap.add_argument("--scan", required=True, help="要扫描的目录")
    ap.add_argument("--offline", action="store_true", help="不联网，只出规则报告")
    ap.add_argument("--out", help="报告输出到文件")
    ap.add_argument("--max", type=int, default=MAX_ITEMS, help="最多几条（默认 %d）" % MAX_ITEMS)
    ap.add_argument("--min-age-days", type=int, default=OLD_DAYS, help="多久没算久未访问")
    ap.add_argument("--min-mb", type=float, default=200, help="大文件阈值（MB），默认 200")
    ap.add_argument("--model", default="agnes-3.0-flash")
    ap.add_argument("--base", default="https://api.agnes-ai.cn/v1", help="OpenAI 兼容接口地址")
    args = ap.parse_args()

    root = os.path.abspath(args.scan)
    if not os.path.isdir(root):
        print("目录不存在：{}".format(root))
        return 2

    print("扫描：{}".format(root))
    items = scan_candidates(root, args.min_age_days, int(args.min_mb * 1048576))
    if not items:
        print("没有找到候选（大文件 / 久未访问 / 疑似残留）。")
        return 0
    print("候选 {} 条，合计 {}；取前 {} 条".format(
        len(items), human(sum(i["size"] for i in items)), args.max))
    items = items[:args.max]

    advice = None
    if not args.offline:
        key = load_key()
        if not key:
            print("没找到 API 凭据，降级为只出规则报告（加 --offline 可跳过这条提示）")
        else:
            prompt = build_prompt(root, items)
            print("问 AI（{} 条，请求体 {} 字符）…".format(len(items), len(prompt)))
            try:
                reply = call_ai(prompt, key, args.model, args.base)
                advice = parse_items(reply, len(items))
                if advice is None:
                    print("AI 返回不是预期 JSON，降级为规则报告")
                else:
                    print("AI 已给出 {} 条判断".format(len(advice)))
            except Exception as exc:  # noqa: BLE001
                print("调用失败：{}；降级为规则报告".format(exc))

    render(root, items, advice, advice is None, args.out)
    print("\n提醒：本命令不移动、不删除任何文件。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
