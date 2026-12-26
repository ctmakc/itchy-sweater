#!/bin/sh
# usage: ./deploy.sh <sprite>   (needs the fly CLI, logged in; connectors "groq" and "telegram" already granted)
set -e
S=$1; FLY=${FLY:-fly}
URL=$($FLY sprites url "$S" --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["url"])')
tar czf /tmp/itchy.$$.tgz --exclude=data --exclude=__pycache__ --exclude=.git -C "$(dirname "$0")" .
$FLY sprites file push /tmp/itchy.$$.tgz "$S:/home/sprite/itchy.tgz"
rm /tmp/itchy.$$.tgz
$FLY sprites exec -s "$S" -- sh -c "mkdir -p itchy && tar xzf itchy.tgz -C itchy && rm itchy.tgz && \
  sprite-env services create itchy --http-port 8080 --restart always --env ITCHY_URL=$URL -- /usr/bin/env python3 /home/sprite/itchy/itchy.py >/dev/null && \
  sprite-env services restart itchy >/dev/null && sleep 1 && sprite-env services logs itchy --lines 2"
echo "$URL"
