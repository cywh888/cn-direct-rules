#!/bin/sh
# honk 没有远程规则集功能，靠这个脚本拉新版 + 重启生效。
# 用法：把 REPO 改成你的仓库，放到路由器上，cron 每天跑一次，例如：
#   17 4 * * * /bin/sh /etc/honk/update-rules.sh
# 前提：主配置里已 include 这两个文件所在目录（include 只能引入口配置目录下的本地文件）。
set -e
REPO="YOURNAME/cn-direct-rules"
DIR="/etc/honk/config.d"   # 改成你 include 的目录
mkdir -p "$DIR"
for f in honk-qname-local.dae.txt honk-domain-direct.dae.txt; do
  curl -fsSL "https://raw.githubusercontent.com/$REPO/main/dist/honk/$f" -o "$DIR/$f.tmp"
  mv "$DIR/$f.tmp" "$DIR/$f"
done
/etc/init.d/honk restart
