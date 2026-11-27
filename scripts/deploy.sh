#!/bin/sh
# Copy the integration to a Home Assistant host's config and restart its container (development only).
#   HA_SSH=user@host [HA_SSH_PORT=22] [HA_CONFIG=~/homeassistant/config] [HA_CONTAINER=homeassistant] scripts/deploy.sh
set -eu
: "${HA_SSH:?set HA_SSH to the ssh destination of the Home Assistant host}"
HA_CONFIG=${HA_CONFIG:-'~/homeassistant/config'}
HA_CONTAINER=${HA_CONTAINER:-homeassistant}
PORT_OPT=${HA_SSH_PORT:+-p $HA_SSH_PORT}
cd "$(dirname "$0")/.."
COPYFILE_DISABLE=1 tar --no-xattrs --exclude __pycache__ -czf - -C custom_components nowmean |
  ssh $PORT_OPT "$HA_SSH" "set -e; t=\$(mktemp -d); tar -xzf - -C \$t; D=$HA_CONFIG/custom_components;
    sudo rm -rf \$D/nowmean; sudo cp -r \$t/nowmean \$D/; rm -rf \$t; docker restart $HA_CONTAINER >/dev/null; echo restarted"
