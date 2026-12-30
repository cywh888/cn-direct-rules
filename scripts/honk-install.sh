#!/bin/sh
# honk 规则统一安装：每台跑 honk 的软路由贴一次即可，重复跑安全（幂等）。
# 做完：config.dae 置顶 include、/etc/honk/honk-update.sh 落地并跑一次、
# cron 每天 04:17 自动更新，最后自检输出。
HONK_DIR=/etc/honk
RAW=https://raw.githubusercontent.com/cywh888/cn-direct-rules/main

# 1. 备份主配置
cp $HONK_DIR/config.dae $HONK_DIR/config.dae.bak-$(date +%Y%m%d%H%M%S)

# 2. 拉更新脚本（curl 没有就用 wget）
curl -fsSL $RAW/scripts/honk-update.sh -o $HONK_DIR/honk-update.sh || wget -qO $HONK_DIR/honk-update.sh $RAW/scripts/honk-update.sh
chmod +x $HONK_DIR/honk-update.sh

# 3. include 置顶（已有则跳过）
ADDED=0
grep -Eq '^[[:space:]]*config\.d/\*\.dae' $HONK_DIR/config.dae || { printf 'include {\n    config.d/*.dae\n}\n' > /tmp/inc.dae; cat $HONK_DIR/config.dae >> /tmp/inc.dae; cp /tmp/inc.dae $HONK_DIR/config.dae; ADDED=1; }

# 4. 跑一次更新脚本（首次/名单有变化时它自己重启 honk）
sh $HONK_DIR/honk-update.sh

# 5. 刚加 include 时补一次重启，确保规则被加载（首次可能共重启两次，正常）
[ "$ADDED" = 1 ] && pidof honk honk-core >/dev/null 2>&1 && /etc/init.d/honk restart

# 6. cron 每天 04:17（已有则跳过）
grep -q 'honk-update' /etc/crontabs/root 2>/dev/null || echo '17 4 * * * /bin/sh /etc/honk/honk-update.sh' >> /etc/crontabs/root
/etc/init.d/cron restart

# 7. 自检
head -3 $HONK_DIR/config.dae
ls -l $HONK_DIR/config.d/
grep honk-update /etc/crontabs/root
logread | grep -i honk | tail -3
