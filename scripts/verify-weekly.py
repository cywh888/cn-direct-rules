#!/usr/bin/env python3
"""Weekly verification for cn-direct-rules (report only, never deletes).

- Coverage: expand v2fly domain-list-community geosite cn (recursive
  includes) and match each source/domains.json entry (suffix/full) against
  full / domain-suffix / keyword / regexp.
- Liveness: DoH A lookup via Cloudflare + Google; a domain counts as dead
  (NXDOMAIN) only when BOTH providers answer NXDOMAIN.
- Writes reports/verify-YYYY-MM-DD.json. If new dead domains appear or
  coverage moved vs the previous report, writes issue-body.md so the
  workflow opens (or comments on) one issue. source/domains.json is never
  touched.
"""
import datetime
import glob
import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://raw.githubusercontent.com/SagerNet/sing-geosite/rule-set/geosite-cn.srs"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fetch_text(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "cn-direct-rules-verify/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def load_geosite():
    """Load the decompiled sing-box geosite-cn.json produced by the workflow
    step (sing-box rule-set decompile). This is the exact list sing-box
    itself consumes -- not a re-expansion of the v2fly text files, whose
    include attributes and tld-cn entries do not map 1:1 to it."""
    with open(os.path.join(ROOT, "geosite-cn.json"), encoding="utf-8") as f:
        data = json.load(f)
    rule = data["rules"][0]
    full = {x.lower() for x in rule.get("domain", [])}
    # decompiled suffixes may carry a leading dot for TLD entries (.baidu);
    # strip it so parent-walking matches normally.
    suffix = {(x[1:] if x.startswith(".") else x).lower()
              for x in rule.get("domain_suffix", [])}
    regexps = rule.get("domain_regex", [])
    return full, suffix, [], regexps


def is_covered(domain, full, suffix, keywords, regexps):
    d = domain.lower()
    if d in full:
        return True
    parts = d.split(".")
    for i in range(len(parts)):
        if ".".join(parts[i:]) in suffix:
            return True
    for kw in keywords:
        if kw and kw in d:
            return True
    for rx in regexps:
        try:
            if re.search(rx, d):
                return True
        except re.error:
            pass
    return False


def doh(domain, provider):
    if provider == "cf":
        url = f"https://cloudflare-dns.com/dns-query?name={domain}&type=A"
        headers = {"Accept": "application/dns-json"}
    else:
        url = f"https://dns.google/resolve?name={domain}&type=A"
        headers = {}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
    except Exception as e:
        return ("error", str(e))
    status = data.get("Status")
    answers = data.get("Answer", []) or []
    if any(a.get("type") == 1 for a in answers):
        return ("has_a", None)
    if status == 3:
        return ("nxdomain", None)
    if status == 0:
        return ("noerror_no_a", None)
    return ("error", f"status={status}")


def check_domain(domain):
    return domain, doh(domain, "cf"), doh(domain, "google")


def main():
    today = datetime.date.today().isoformat()
    with open(os.path.join(ROOT, "source", "domains.json"), encoding="utf-8") as f:
        entries = json.load(f)["entries"]
    domains = sorted({e["value"].lower() for e in entries if e["type"] in ("suffix", "full")})

    full, suffix, keywords, regexps = load_geosite()
    covered, not_covered = [], []
    for d in domains:
        (covered if is_covered(d, full, suffix, keywords, regexps) else not_covered).append(d)

    with ThreadPoolExecutor(max_workers=20) as ex:
        results = dict((d, (cf, gg)) for d, cf, gg in ex.map(check_domain, domains))

    nxdomain, noerror_no_a, errors = [], [], []
    for d in domains:
        cf, gg = results[d]
        if cf[0] == "nxdomain" and gg[0] == "nxdomain":
            nxdomain.append(d)
        elif cf[0] == "has_a" or gg[0] == "has_a":
            pass
        elif cf[0] == "noerror_no_a" and gg[0] == "noerror_no_a":
            noerror_no_a.append(d)
        else:
            errors.append({"domain": d, "cloudflare": cf, "google": gg,
                           "note": "providers disagree or errored; not counted as dead"})

    prev = None
    old = sorted(glob.glob(os.path.join(ROOT, "reports", "verify-*.json")))
    if old:
        with open(old[-1], encoding="utf-8") as f:
            prev = json.load(f)

    report = {
        "date": today,
        "method": "geosite=sing-box 反编译的 geosite-cn.srs（SagerNet/sing-geosite "
                  "rule-set 分支，即 sing-box 实际吃的那份）；dns=DoH Cloudflare+Google，"
                  "dead only if both NXDOMAIN",
        "counts": {"total_dns_checkable": len(domains),
                   "geosite_cn_covered": len(covered),
                   "geosite_cn_not_covered": len(not_covered),
                   "nxdomain": len(nxdomain),
                   "noerror_no_a": len(noerror_no_a),
                   "check_errors_inconclusive": len(errors)},
        "geosite_cn_covered": covered,
        "geosite_cn_not_covered": not_covered,
        "nxdomain": nxdomain,
        "noerror_no_a": noerror_no_a,
        "check_errors": errors,
    }
    if prev:
        report["delta_vs_previous"] = {
            "previous_date": prev.get("date"),
            "covered_then": prev["counts"]["geosite_cn_covered"],
            "covered_now": len(covered),
            "nxdomain_then": prev.get("nxdomain", []),
            "nxdomain_now": nxdomain,
            "new_dead": sorted(set(nxdomain) - set(prev.get("nxdomain", []))),
            "revived": sorted(set(prev.get("nxdomain", [])) - set(nxdomain)),
        }

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    with open(os.path.join(ROOT, "reports", f"verify-{today}.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps(report["counts"], ensure_ascii=False))

    findings = []
    if prev:
        delta = report["delta_vs_previous"]
        if delta["new_dead"]:
            findings.append(f"新增死域名（双 DoH 均 NXDOMAIN）：{', '.join(delta['new_dead'])}")
        if delta["revived"]:
            findings.append(f"复活的域名（上次死、这次能解析）：{', '.join(delta['revived'])}")
        if delta["covered_now"] != delta["covered_then"]:
            findings.append(
                f"geosite-cn 覆盖数变化：{delta['covered_then']} → {delta['covered_now']} "
                f"（{len(covered)} 已覆盖 / {len(not_covered)} 未覆盖）")
    if findings:
        body = [f"## 每周核实 {today}（只报不删，名单未改动）", ""] + [f"- {x}" for x in findings]
        body += ["", f"完整报告：reports/verify-{today}.json"]
        with open(os.path.join(ROOT, "issue-body.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(body) + "\n")
        print("findings -> issue-body.md")
    else:
        print("no new findings")


if __name__ == "__main__":
    main()
