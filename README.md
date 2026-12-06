# cn-direct-rules

一份国内域名显式名单（390 项），一处维护、三处应用：honk / sing-box / mihomo。

- 名单唯一源头：`source/domains.json`（type: suffix/full/regex；`direct: false` 的 4 项只进 DNS 层、不进流量直连层）
- 改完名单 push，GitHub Actions 跑 `scripts/build.py` 重新生成 `dist/` 全部格式，并把 sing-box 的规则集编译成 `.srs`
- 校验内置在构建里：重复条目、被 suffix 覆盖的冗余条目会直接让构建失败

## dist 一览

| 平台 | 文件 | 用途 |
|---|---|---|
| honk | `dist/honk/honk-qname-local.dae.txt` | DNS 层 `qname(...) -> local` |
| honk | `dist/honk/honk-domain-direct.dae.txt` | 流量层 `domain(...) -> direct` |
| sing-box | `dist/sing-box/cn-dns.json` / `.srs` | 规则集源格式 / 编译版（DNS 层，390 项） |
| sing-box | `dist/sing-box/cn-direct.json` / `.srs` | 规则集（流量层，386 项） |
| sing-box | `dist/sing-box/singbox-dns-rules-local*.json` | 不用规则集、直接贴配置的版本 |
| sing-box | `dist/sing-box/singbox-route-direct-rule.json` | 直接贴 route.rules 的单条规则 |
| mihomo | `dist/mihomo/cn-dns.yaml` | rule-provider（behavior: domain），DNS 层 |
| mihomo | `dist/mihomo/cn-direct-domain.yaml` / `cn-direct-classical.yaml` | rule-provider（流量层；classical 版含 3 条 regex） |
| mihomo | `dist/mihomo/fake-ip-filter.yaml` | 贴进 dns.fake-ip-filter 的列表 |
| mihomo | `dist/mihomo/nameserver-policy.yaml` | 不用 rule-provider、直接贴的 nameserver-policy |
| mihomo | `dist/mihomo/rules-direct.yaml` | 直接贴 rules 的版本 |

## 自动更新怎么接

### sing-box（原生自动更新，最省事）

```json
"rule_set": [
  {"type": "remote", "tag": "cn-dns", "format": "binary",
   "url": "https://raw.githubusercontent.com/YOURNAME/cn-direct-rules/main/dist/sing-box/cn-dns.srs",
   "update_interval": "1d"},
  {"type": "remote", "tag": "cn-direct", "format": "binary",
   "url": "https://raw.githubusercontent.com/YOURNAME/cn-direct-rules/main/dist/sing-box/cn-direct.srs",
   "update_interval": "1d"}
],
"dns": {"rules": [
  {"rule_set": "cn-dns", "server": "ali"}   // 放在 geosite-cn 那条之前、AAAA 拦截之前
]},
"route": {"rules": [
  {"rule_set": "cn-direct", "outbound": "🎯 直连"}   // 放在 geolocation-!cn 及各分组规则之前
]}
```

路由器上拉 GitHub 不稳时，把 url 换成 jsDelivr：`https://cdn.jsdelivr.net/gh/YOURNAME/cn-direct-rules@main/dist/...`（有缓存延迟）。

### mihomo（原生自动更新）

```yaml
rule-providers:
  cn-dns:
    {type: http, behavior: domain, format: yaml, interval: 86400,
     url: "https://raw.githubusercontent.com/YOURNAME/cn-direct-rules/main/dist/mihomo/cn-dns.yaml"}
  cn-direct:
    {type: http, behavior: classical, format: yaml, interval: 86400,
     url: "https://raw.githubusercontent.com/YOURNAME/cn-direct-rules/main/dist/mihomo/cn-direct-classical.yaml"}
dns:
  nameserver-policy:
    'rule-set:cn-dns': [https://dns.alidns.com/dns-query, https://doh.pub/dns-query]
rules:
  - RULE-SET,cn-direct,DIRECT   # 靠前放，分组规则之前
```

fake-ip-filter 想用同一份名单：新版 mihomo 可在 fake-ip-filter 里加 `'rule-set:cn-dns'`；老写法就贴 `dist/mihomo/fake-ip-filter.yaml` 的静态列表（这份不自动更新）。

### honk（没有原生远程规则，靠脚本）

honk/dae 本体没有 rule-provider：`subscription{}` 只订节点，`include{}` 只能引本地文件。
所以用 `scripts/honk-update.sh`：cron 每天从仓库 raw 拉两个 .dae 文件到本地 include 目录，再 restart honk。改脚本里的 REPO 和目录即可。

## 已知取舍

- xbox 的 3 条 regex：sing-box / honk / mihomo classical 都能表达；mihomo 的 nameserver-policy 和 fake-ip-filter 没有正则键，这两处不含 regex（流量层已兜底）。
- 流量层删的 4 项（只删流量层、DNS 层保留）：nflxvideo.net、media.dssott.com、proxy.golang.org、lens.l.google.com，与 Netflix / Google 分组冲突。
