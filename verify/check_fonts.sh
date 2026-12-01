#!/usr/bin/env bash
# Fails if required Arabic/Latin fonts are not visible to fontconfig on this machine.
set -e
missing=0
for f in "Cairo" "Noto Naskh Arabic" "Inter"; do
  if fc-list | grep -qi "$f"; then echo "OK   font: $f"; else echo "FAIL font: $f"; missing=1; fi
done
exit $missing
