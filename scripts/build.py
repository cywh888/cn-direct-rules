#!/usr/bin/env python3
"""从 source/domains.json 生成 honk / sing-box / mihomo 三套规则。
改名单只改 source/domains.json，然后跑本脚本（GitHub Actions 会自动跑）。
条目字段: type=suffix|full|regex, value=域名/正则, direct=false 表示只进 DNS 层、不进流量直连层。
"""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
src = json.loads((ROOT / "source/domains.json").read_text())
entries = src["entries"]

suffix = [e["value"] for e in entries if e["type"] == "suffix"]
full = [e["value"] for e in entries if e["type"] == "full"]
regex = [e["value"] for e in entries if e["type"] == "regex"]
d_suffix = [e["value"] for e in entries if e["type"] == "suffix" and e["direct"]]
d_full = [e["value"] for e in entries if e["type"] == "full" and e["direct"]]
d_regex = [e["value"] for e in entries if e["type"] == "regex" and e["direct"]]
assert len(entries) == len(set((e["type"], e["value"]) for e in entries)), "名单有重复条目"
for name, lst in [("suffix", suffix), ("full", full)]:
    covered = [v for v in lst if any(v != s and v.endswith("." + s) for s in suffix)]
    assert not covered, f"{name} 里有被 suffix 覆盖的冗余: {covered}"
print(f"total={len(entries)} dns={len(suffix)}+{len(full)}+{len(regex)} direct={len(d_suffix)}+{len(d_full)}+{len(d_regex)}")

def out(rel, text):
    p = ROOT / "dist" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    print("wrote", p.relative_to(ROOT))

def chunk(items, fn, n=6):
    return ["qname(" + ", ".join(fn(x) for x in items[i:i+n]) + ") -> local" if False else None for i in range(0, len(items), n)]

# ---------- honk ----------
def dae(items, kind, target):
    lines, buf = [], []
    for v in items:
        buf.append(f"{kind}: {v}" if kind != "regex" else f"regex: '{v}'")
        if len(buf) == 6:
            lines.append("qname(" + ", ".join(buf) + f") -> {target}" if target == "local"
                           else "domain(" + ", ".join(buf) + f") -> {target}")
            buf = []
    if buf:
        lines.append(("qname(" if target == "local" else "domain(") + ", ".join(buf) + f") -> {target}")
    return lines

honk_dns = ["# honk DNS 层：dns.routing.request 里 geosite:cn 之前"]
for kind, items in [("suffix", suffix), ("full", full), ("regex", regex)]:
    honk_dns += dae(items, kind, "local")
out("honk/honk-qname-local.dae.txt", "\n".join(honk_dns) + "\n")

honk_direct = ["# honk 流量层：routing{} 里 geolocation-!cn 之前"]
for kind, items in [("suffix", d_suffix), ("full", d_full), ("regex", d_regex)]:
    honk_direct += dae(items, kind, "direct")
out("honk/honk-domain-direct.dae.txt", "\n".join(honk_direct) + "\n")

# ---------- sing-box ----------
def ruleset(s, f, r):
    return {"version": 1, "rules": [{"domain_suffix": s, "domain": f, "domain_regex": r}]}
out("sing-box/cn-dns.json", json.dumps(ruleset(suffix, full, regex), ensure_ascii=False, indent=2) + "\n")
out("sing-box/cn-direct.json", json.dumps(ruleset(d_suffix, d_full, d_regex), ensure_ascii=False, indent=2) + "\n")

def dns_rules(s, f, r):
    return {"dns": {"rules": [
        {"action": "route", "domain_suffix": s, "server": "ali"},
        {"action": "route", "domain": f, "server": "ali"},
        {"action": "route", "domain_regex": r, "server": "ali"}]}}
out("sing-box/singbox-dns-rules-local.json", json.dumps(dns_rules(suffix, full, regex), ensure_ascii=False, indent=2) + "\n")
out("sing-box/singbox-dns-rules-local-noconflict.json", json.dumps(dns_rules(d_suffix, d_full, d_regex), ensure_ascii=False, indent=2) + "\n")
out("sing-box/singbox-route-direct-rule.json",
    json.dumps({"domain_suffix": d_suffix, "domain": d_full, "domain_regex": d_regex, "outbound": "🎯 直连"}, ensure_ascii=False, indent=2) + "\n")

# ---------- mihomo ----------
def payload(s, f):
    lines = ["payload:"]
    lines += [f"  - '+.{x}'" for x in s]
    lines += [f"  - '{x}'" for x in f]
    return "\n".join(lines) + "\n"
out("mihomo/cn-dns.yaml", payload(suffix, full))          # behavior: domain, 给 nameserver-policy / fake-ip-filter 引
out("mihomo/cn-direct-domain.yaml", payload(d_suffix, d_full))  # behavior: domain
classical = ["payload:"]
classical += [f"  - DOMAIN-SUFFIX,{x},DIRECT" for x in d_suffix]
classical += [f"  - DOMAIN,{x},DIRECT" for x in d_full]
classical += [f"  - DOMAIN-REGEX,{x},DIRECT" for x in d_regex]
out("mihomo/cn-direct-classical.yaml", "\n".join(classical) + "\n")  # behavior: classical, 含 regex

fif = ["fake-ip-filter:"]
fif += [f'    - "+.{x}"' for x in suffix]
fif += [f'    - "{x}"' for x in full]
out("mihomo/fake-ip-filter.yaml", "\n".join(fif) + "\n")

nsp = ["  nameserver-policy:"]
for i, key in enumerate([f"+.{x}" for x in suffix] + full):
    if i == 0:
        nsp.append(f"    '{key}': &cn-dns")
        nsp.append("      - https://dns.alidns.com/dns-query")
        nsp.append("      - https://doh.pub/dns-query")
    else:
        nsp.append(f"    '{key}': *cn-dns")
out("mihomo/nameserver-policy.yaml", "\n".join(nsp) + "\n")

rules = ["rules:"]
rules += [f"  - DOMAIN-SUFFIX,{x},DIRECT" for x in d_suffix]
rules += [f"  - DOMAIN,{x},DIRECT" for x in d_full]
rules += [f"  - DOMAIN-REGEX,{x},DIRECT" for x in d_regex]
out("mihomo/rules-direct.yaml", "\n".join(rules) + "\n")
print("done")
