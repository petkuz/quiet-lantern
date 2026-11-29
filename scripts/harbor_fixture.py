"""Dacha integration checks for the isolated BusyBox fixture in test-installer.py."""
import os
import signal
import subprocess
import time


def check_harbor(root, put, baseline, append, env, existing):
    go_service = root / 'etc/init.d/quiet-lantern'
    harbor_service = root / 'etc/init.d/quiet-lantern-harbor'
    config = root / 'etc/quiet-lantern'
    harbor = config / 'harbor'
    actions = root / 'service-actions'
    params = root / 'procd-params'
    fingerprint = 'SHA256:FixtureHostFingerprint'
    pin = '45.150.33.128 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIH/M8tQBeUAC5H0Apjl3mXQT3QPHobNCWcQdwtkoqfpQ'
    put('etc/dropbear/dropbear_ed25519_host_key', 'fixture host identity')
    put('bin/dropbearkey', f'''#!/bin/sh
[ "$3" = "{root}/etc/dropbear/dropbear_ed25519_host_key" ] || exit 0
echo 'ssh-ed25519 FixturePublicKey test@fixture'
echo 'Fingerprint: {fingerprint}'
''')
    put('bin/nft', '#!/bin/sh\nexit 1\n')
    put('bin/pidof', '#!/bin/sh\nexit 1\n')
    put('bin/dbclient', f'''#!/bin/sh
if [ "$2" = help ]; then echo BatchMode StrictHostKeyChecking ExitOnForwardFailure; exit 0; fi
case "$*" in
  *176.124.198.201) echo $$ > {root}/go-pid; exec /bin/sleep 300 ;;
  *45.150.33.128) test -f {root}/wan ;;
  *) exit 99 ;;
esac
''')
    put('etc/rc.common', f'''#!/bin/sh
echo "$*" >> {actions}
if [ "$1" = "{harbor_service}" ] && [ "$2" = start ]; then
    procd_open_instance() {{ :; }}
    procd_set_param() {{ echo "$*" >> {params}; }}
    procd_close_instance() {{ :; }}
    . "$1"
    start_service
fi
''')

    def apply(script):
        put('rc-test.sh', script)
        return subprocess.run(['busybox', 'ash', str(root / 'rc-test.sh')], env=env,
                              capture_output=True, timeout=10).returncode

    protected_paths = [config / name for name in ('version', 'installed', 'run.sh', 'bypass.sh', 'tunnel.key')]
    protected_paths += [go_service, root / 'root/.ssh/known_hosts', root / 'etc/dropbear/authorized_keys',
                        root / 'etc/config/dropbear']
    combined = baseline + '\n' + append
    # Model the actual Local Startup paste including previously saved blocks above it.
    startup = (baseline + '\n' if existing else '') + combined + '\necho retained\nexit 0\n'
    go_worker = None
    try:
        if existing:
            assert apply(baseline) == 0
            protected_paths.extend(config.glob('*.before'))
            before = {path: path.read_bytes() for path in protected_paths}
            go_worker = subprocess.Popen(['busybox', 'ash', str(config / 'run.sh')], env=env,
                                         start_new_session=True, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
            for _ in range(100):
                if (root / 'go-pid').exists():
                    break
                time.sleep(.02)
            go_pid = int((root / 'go-pid').read_text())

            # A conflicting pin is preserved and Harbor does not start.
            put('etc/quiet-lantern/harbor/.ssh/known_hosts', '45.150.33.128 ssh-ed25519 WrongFixturePin\n')
            assert apply(combined) != 0
            hosts = harbor / '.ssh/known_hosts'
            assert 'WrongFixturePin' in hosts.read_text() and not harbor_service.exists()
            hosts.unlink()
        assert apply(startup) == 0 and (harbor / 'installed').exists()
        assert (harbor / '.ssh/known_hosts').read_text() == pin + '\n'
        assert actions.read_text().splitlines() == [
            f'{go_service} enable', f'{go_service} start', f'{harbor_service} enable', f'{harbor_service} start']
        if existing:
            assert all(path.read_bytes() == value for path, value in before.items())
            assert go_worker.poll() is None and int((root / 'go-pid').read_text()) == go_pid
            os.kill(go_pid, 0)
        log = (root / 'log').read_text()
        assert f'-t quiet-lantern-harbor Router SSH host ED25519 {fingerprint}' in log
        assert 'FixturePublicKey' not in log and 'fixture host identity' not in log
        lines = params.read_text().splitlines()
        assert 'respawn 3600 15 0' in lines and f'env HOME={harbor}' in lines
        command, = [line.split()[1:] for line in lines if line.startswith('command ')]
        assert command == [str(root / 'bin/dbclient'), '-N', '-T', '-o', 'BatchMode=yes', '-o',
                           'StrictHostKeyChecking=yes', '-o', 'ExitOnForwardFailure=yes', '-K', '30',
                           '-p', '22', '-i', str(config / 'tunnel.key'), '-R',
                           '127.0.0.1:18582:127.0.0.1:22', '-l', 'ql-dacha', '45.150.33.128']
        # Execute the registered command with the WAN-down/up mock across two attempts.
        assert subprocess.run(command, env=env).returncode != 0
        (root / 'wan').touch()
        assert subprocess.run(command, env=env).returncode == 0
        snapshot = {path: path.read_bytes() for path in [*protected_paths, harbor_service, actions, params,
                                                          harbor / '.ssh/known_hosts', harbor / 'installed']}
        assert apply(startup) == 0 and apply(combined + '\n' + combined) == 0
        assert all(path.read_bytes() == value for path, value in snapshot.items())
        (config / 'disabled').touch()
        assert apply(combined) == 0
        subprocess.run([str(harbor_service), 'start'], env=env, check=True)
        assert params.read_bytes() == snapshot[params]
        (config / 'disabled').unlink()
        (config / 'installed').write_text('city\n')
        assert apply(combined) != 0 and params.read_bytes() == snapshot[params]
    finally:
        if go_worker is not None:
            os.killpg(go_worker.pid, signal.SIGTERM)
            go_worker.wait(timeout=5)
    print('Dacha Harbor mock passed (' + ('running Go on v4' if existing else 'fresh') +
          '): repeat Local Startup, pinned host, host fingerprint, procd arguments, simulated WAN down/up.')
