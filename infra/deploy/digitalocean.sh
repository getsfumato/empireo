#!/bin/bash
# One environment at DigitalOcean: its private network, its machine, its firewall and its alerts, and in production the
# database. Needs `doctl auth init`, and two SSH keys: yours, already in the account, and the one of the deployments.
#
#   infra/deploy/digitalocean.sh <production|staging> <fingerprint of your key> <email for alerts> [--apply]
#
# It costs money from the moment it is applied: docs/deploy.md says how much.
# shellcheck source=infra/deploy/lib.sh
. "$(dirname "$0")/lib.sh"
environment=$1 key=$2 email=$3
host_of "$environment" >/dev/null
need doctl "brew install doctl"
region=nyc3 name=empireo-$environment
case $environment in production) range=10.30.0.0/24 ;; staging) range=10.31.0.0/24 ;; esac
find_id() { doctl "$@" --no-header 2>/dev/null | awk -v name="$name" '$2 == name {print $1}' | head -n 1; }

vpc=$(find_id vpcs list --format ID,Name || true)
if [ -z "$vpc" ]; then
  # a machine cannot change its network later, and the runtime will live in this one
  run doctl vpcs create --name "$name" --region "$region" --ip-range "$range"
  vpc=$(find_id vpcs list --format ID,Name || true)
fi
droplet=$(find_id compute droplet list --format ID,Name || true)
if [ -z "$droplet" ]; then
  extra=()
  [ "$environment" = staging ] || extra+=(--enable-backups)
  run doctl compute droplet create "$name" --region "$region" --size s-2vcpu-4gb --image ubuntu-24-04-x64 \
    --vpc-uuid "${vpc:-<the network above>}" --ssh-keys "$key" --enable-monitoring --tag-names "$name" --wait ${extra[@]+"${extra[@]}"}
  droplet=$(find_id compute droplet list --format ID,Name || true)
fi
firewall=$(find_id compute firewall list --format ID,Name || true)
if [ -z "$firewall" ]; then
  any=address:0.0.0.0/0,address:::/0
  run doctl compute firewall create --name "$name" --tag-names "$name" \
    --inbound-rules "protocol:tcp,ports:22,$any protocol:tcp,ports:80,$any protocol:tcp,ports:443,$any" \
    --outbound-rules "protocol:icmp,$any protocol:tcp,ports:all,$any protocol:udp,ports:all,$any"
fi
if [ "$environment" = production ] && [ -z "$(find_id databases list --format ID,Name || true)" ]; then
  run doctl databases create "$name" --engine pg --version 16 --region "$region" --size db-s-1vcpu-1gb --num-nodes 1 \
    --private-network-uuid "${vpc:-<the network above>}" --wait
  say "then let only the machine in: doctl databases firewalls append <database id> --rule tag:$name"
fi
for alert in "disk v1/insights/droplet/disk_utilization_percent 80" "memory v1/insights/droplet/memory_utilization_percent 90" \
  "cpu v1/insights/droplet/cpu 90"; do
  read -r what type value <<<"$alert"
  grep -qx "$name $what" <<<"$(doctl monitoring alert list --format Description --no-header 2>/dev/null)" ||
    run doctl monitoring alert create --type "$type" --compare GreaterThan --value "$value" --window 10m \
      --entities "${droplet:-<the machine above>}" --emails "$email" --description "$name $what"
done
[ -z "$droplet" ] || doctl compute droplet get "$droplet" --format Name,PublicIPv4,Status
