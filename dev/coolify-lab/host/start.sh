#!/bin/sh
install -d -m 700 /root/.ssh && install -m 600 /state/key.pub /root/.ssh/authorized_keys
/usr/sbin/sshd
exec dockerd-entrypoint.sh dockerd --insecure-registry lab-registry:5000
