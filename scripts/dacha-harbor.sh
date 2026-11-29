# Additional relay for the dacha v4 installation above.
(
[ "$?" -eq 0 ] || exit 1
set -eu
umask 077
fail() { logger -t quiet-lantern-harbor "$1"; exit 1; }
[ ! -e /etc/quiet-lantern/disabled ] || exit 0
[ "$(cat /etc/quiet-lantern/installed 2>/dev/null)" = dacha ] &&
  [ "$(cat /etc/quiet-lantern/version 2>/dev/null)" = 4 ] &&
  [ -s /etc/quiet-lantern/tunnel.key ] || fail 'Dacha v4 installation required'

harbor=/etc/quiet-lantern/harbor
service=/etc/init.d/quiet-lantern-harbor
[ ! -f "$harbor/installed" ] || exit 0
lock=/tmp/quiet-lantern-harbor.lock
mkdir "$lock" 2>/dev/null || exit 0
trap 'rmdir "$lock"' EXIT
[ ! -f "$harbor/installed" ] || exit 0

mkdir -p "$harbor/.ssh"
pin='45.150.33.128 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIH/M8tQBeUAC5H0Apjl3mXQT3QPHobNCWcQdwtkoqfpQ'
hosts="$harbor/.ssh/known_hosts"
if [ -e "$hosts" ]; then
  [ "$(cat "$hosts")" = "$pin" ] || fail 'Harbor host key conflict'
else
  printf '%s\n' "$pin" > "$harbor/.ssh/known_hosts.new"
  mv "$harbor/.ssh/known_hosts.new" "$hosts"
fi

cat > "$harbor/service.new" <<'QL_HARBOR_SERVICE'
#!/bin/sh /etc/rc.common
START=99
USE_PROCD=1
start_service() {
  [ ! -e /etc/quiet-lantern/disabled ] || return 0
  [ "$(cat /etc/quiet-lantern/installed 2>/dev/null)" = dacha ] || return 0
  local fingerprint
  fingerprint=$(dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key 2>/dev/null |
    awk '$1 == "ssh-ed25519" { ed = 1 } ed && $1 == "Fingerprint:" && $2 ~ /^SHA256:[A-Za-z0-9+\/]+$/ { print $2; exit }')
  if [ -n "$fingerprint" ]; then
    logger -t quiet-lantern-harbor "Router SSH host ED25519 $fingerprint"
  else
    logger -t quiet-lantern-harbor 'Router SSH host ED25519 fingerprint unavailable'
  fi
  procd_open_instance
  procd_set_param env HOME=/etc/quiet-lantern/harbor
  procd_set_param command /usr/bin/dbclient -N -T -o BatchMode=yes -o StrictHostKeyChecking=yes \
    -o ExitOnForwardFailure=yes -K 30 -p 22 -i /etc/quiet-lantern/tunnel.key \
    -R 127.0.0.1:18582:127.0.0.1:22 -l ql-dacha 45.150.33.128
  procd_set_param respawn 3600 15 0
  procd_set_param stderr 1
  procd_close_instance
}
QL_HARBOR_SERVICE
sh -n "$harbor/service.new" || fail 'Invalid Harbor service'
if [ -e "$service" ]; then
  [ "$(cat "$service")" = "$(cat "$harbor/service.new")" ] || fail 'Harbor service conflict'
fi
chmod 700 "$harbor/service.new"
mv "$harbor/service.new" "$service"
"$service" enable
"$service" start
touch "$harbor/installed"
) </dev/null
