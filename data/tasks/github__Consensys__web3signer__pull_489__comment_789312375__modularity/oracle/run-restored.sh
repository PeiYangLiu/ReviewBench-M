#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache /workspace/.reviewbench
env -u LD_PRELOAD -u NSS_WRAPPER_PASSWD -u NSS_WRAPPER_GROUP chown -R 1000:1000 /workspace /opt/reviewbench-cache
exec env -u LD_PRELOAD -u NSS_WRAPPER_PASSWD -u NSS_WRAPPER_GROUP setpriv --reuid=1000 --regid=1000 --clear-groups bash /opt/oracle/run-as-task-user.sh
