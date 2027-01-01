#!/bin/bash
# Prepare a fresh Ubuntu machine, as root, once; running it again changes nothing that is there.
#
#   ssh root@<ip> 'bash -s' -- <production|staging> '<public key of the deployments>' <infra/deploy/setup-server.sh
#
# Afterwards root does not log in: `ops` does, with the key that root had, and the key of the deployments runs ctl.sh.
set -euo pipefail
environment=$1 deploy_key=$2
case $environment in
  production) branch=main suffix="" bucket=prod profiles=backup,collect ;;
  staging) branch=development suffix=staging. bucket=staging profiles=postgres,collect ;;
  *) echo "production or staging" >&2; exit 1 ;;
esac
[[ $deploy_key =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$ ]] || { echo "not an ed25519 public key" >&2; exit 1; }
[ "$(id -u)" = 0 ] || { echo "run it as root" >&2; exit 1; }
[ -s /root/.ssh/authorized_keys ] || { echo "root has no key: ops would be locked out" >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -qq -y ca-certificates curl git unattended-upgrades >/dev/null
if ! command -v docker >/dev/null; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  # shellcheck source=/dev/null
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" \
    >/etc/apt/sources.list.d/docker.list
  apt-get update -qq
  apt-get install -qq -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
fi
cat >/etc/apt/apt.conf.d/52empireo <<'CONF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "08:30";
CONF

if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  echo "/swapfile none swap sw 0 0" >>/etc/fstab
  echo "vm.swappiness=10" >/etc/sysctl.d/60-empireo.conf && sysctl -q --system
fi

id ops >/dev/null 2>&1 || useradd --create-home --shell /bin/bash ops
id deploy >/dev/null 2>&1 || useradd --create-home --shell /bin/bash deploy
install -d -m 700 -o ops -g ops /home/ops/.ssh
install -m 600 -o ops -g ops /root/.ssh/authorized_keys /home/ops/.ssh/authorized_keys
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
# shellcheck disable=SC2016 # sshd expands it, when somebody connects
printf 'restrict,command="sudo /usr/local/sbin/empireo \\"$SSH_ORIGINAL_COMMAND\\"" %s\n' "$deploy_key" >/home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys && chmod 600 /home/deploy/.ssh/authorized_keys
printf 'ops ALL=(ALL) NOPASSWD: ALL\ndeploy ALL=(root) NOPASSWD: /usr/local/sbin/empireo\n' >/etc/sudoers.d/empireo
chmod 440 /etc/sudoers.d/empireo && visudo -cqf /etc/sudoers.d/empireo
printf '#!/bin/sh\nexec /opt/empireo/infra/deploy/ctl.sh "$@"\n' >/usr/local/sbin/empireo && chmod 755 /usr/local/sbin/empireo

install -d -m 755 /var/lib/empireo
install -d -m 700 /etc/empireo
[ -d /opt/empireo/.git ] || git clone --quiet https://github.com/getsfumato/empireo.git /opt/empireo

# what is there stays: a second run must not change a key that encrypts something
cd /etc/empireo
umask 077
if [ ! -f secrets.env ]; then
  hook=$(openssl rand -hex 32)
  {
    echo "EMPIREO_REGISTRY_HOOK_SECRET=$hook"
    echo "EMPIREO_CREDENTIAL_KEY=$(openssl rand -base64 32 | tr '+/' '-_')"
    echo "EMPIREO_BILLING_ENABLED=false"
  } >secrets.env
  {
    echo "EMPIREO_REGISTRY_HOOK_SECRET=$hook"
    echo "REGISTRY_STORAGE_S3_BUCKET=empireo-registry-$bucket"
  } >registry.env
fi
if [ "$environment" = staging ] && [ ! -f postgres.env ]; then
  password=$(openssl rand -hex 24)
  printf 'POSTGRES_USER=empireo\nPOSTGRES_DB=empireo\nPOSTGRES_PASSWORD=%s\n' "$password" >postgres.env
  echo "EMPIREO_DATABASE_URL=postgresql+asyncpg://empireo:$password@postgres:5432/empireo" >>secrets.env
fi
[ -f postgres.env ] || touch postgres.env
if [ ! -f backup.env ]; then
  {
    echo "EMPIREO_REGISTRY_BUCKET=empireo-registry-$bucket"
    echo "EMPIREO_MEDIA_BUCKET=empireo-media-$bucket"
    echo "EMPIREO_BACKUP_BUCKET=empireo-backup-$bucket"
    for remote in LIVE BACKUP; do
      printf 'RCLONE_CONFIG_%s_TYPE=s3\nRCLONE_CONFIG_%s_PROVIDER=Cloudflare\n' $remote $remote
    done
  } >backup.env
fi
[ -f deploy.env ] || cat >deploy.env <<CONF
EMPIREO_ENVIRONMENT=$environment
EMPIREO_BRANCH=$branch
EMPIREO_API_HOST=api.${suffix}empireo.studio
EMPIREO_REGISTRY_HOST=registry.${suffix}empireo.studio
COMPOSE_PROFILES=$profiles
EMPIREO_COLLECT=
CONF

# last: whoever runs this is in through the door it closes
cat >/etc/ssh/sshd_config.d/00-empireo.conf <<'CONF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
AllowUsers ops deploy
CONF
sshd -t && systemctl reload ssh
echo "ready: $environment. From now on: ssh ops@..."
