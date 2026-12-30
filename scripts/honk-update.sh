#!/bin/sh
# honk 没有远程规则集功能，靠这个脚本拉新版 + 重启生效。
# 前提：主配置 /etc/honk/config.dae 最前面已加 include { config.d/*.dae }
# 注意：include 只认 .dae 后缀、且被引文件必须是完整的段（dns{}/routing{}），
# 所以脚本下载裸规则行后要套上段外壳再落盘，权限 600。
# cron 示例（/etc/crontabs/root）：17 4 * * * /bin/sh /etc/honk/update-rules.sh
set -e
BASE="https://raw.githubusercontent.com/cywh888/cn-direct-rules/main/dist/honk"
DIR="/etc/honk/config.d"
mkdir -p "$DIR"
changed=0

fetch() {
  curl -fsSL "$1" || wget -qO - "$1"
}

wrap() {
  # $1=远程文件名 $2=本地 .dae $3=段头 $4=段尾
  tmp="$2.tmp"
  {
    printf '%s\n' "$3"
    fetch "$BASE/$1"
    printf '%s\n' "$4"
  } > "$tmp"
  chmod 600 "$tmp"
  if ! cmp -s "$tmp" "$2" 2>/dev/null; then
    mv "$tmp" "$2"
    changed=1
  else
    rm -f "$tmp"
  fi
}

wrap honk-qname-local.dae.txt "$DIR/cn-dns.dae" 'dns {
routing {
request {' '} } }'

wrap honk-domain-direct.dae.txt "$DIR/cn-route.dae" 'routing {' '}'

# 只在 honk 正在运行时才重启生效；honk 手动停用、别家核心在跑时，
# 无条件 restart 会把 honk 在凌晨拉起来与现行核心抢透明代理。
if [ "$changed" = 1 ] && pidof honk honk-core >/dev/null 2>&1; then
  /etc/init.d/honk restart
fi
exit 0
