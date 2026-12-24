#!/usr/bin/env bash
# Stop the RQ5 containers (only those) before drive F, which holds Docker's disk, fills up.
cd "$(dirname "$0")"; rm -f guard.off
while [ ! -e guard.off ]; do
  mb=$(df -Pm /mnt/f | awk 'NR==2{print $4}'); echo "$(date +%T) $mb" >> disk.log
  if [ "$mb" -lt 1200 ]; then echo "LOW DISK $mb MB: stopping rq5"; docker.exe stop rq5-backend rq5-docproc rq5-embeddings rq5-storage rq5-pg; exit 1; fi
  sleep 10
done
