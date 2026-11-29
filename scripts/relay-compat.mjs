import fs from 'node:fs';

// The only permitted change to the protected father baseline for release 7.
export function withoutLegacyIdleTimeout(source) {
  return source.replace(' -K 30 -I 120 -i /etc/quiet-lantern/tunnel.key', ' -K 30 -i /etc/quiet-lantern/tunnel.key');
}

export function appendDachaHarbor(base) {
  const addon = fs.readFileSync(new URL('./dacha-harbor.sh', import.meta.url), 'utf8');
  return base + '\n' + addon.replace(/\r\n/g, '\n');
}
