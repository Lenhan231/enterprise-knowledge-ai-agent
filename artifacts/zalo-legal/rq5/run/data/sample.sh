#!/usr/bin/env bash
# Hardware use every ~3 s until the file `stop` appears.
cd "$(dirname "$0")"; rm -f stop
while [ ! -e stop ]; do
  t=$(date +%s.%N | cut -c1-14)
  docker.exe stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' rq5-backend rq5-docproc rq5-embeddings rq5-pg | tr -d '\r' | sed "s/^/$t,/" >> stats.csv
  echo "$t,$(nvidia-smi --query-gpu=utilization.gpu,memory.used,power.draw --format=csv,noheader,nounits),$(awk '/MemAvailable/{print $2/1048576}' /proc/meminfo)" >> gpu.csv
  sleep 1
done
