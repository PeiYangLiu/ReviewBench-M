printf '%s  %s\n' 'c9f135dc3e868f103d335aec83a46565701d4ef4aaa568bc7ace7df32fb6d0e8' 'tests/oracle-session/Cargo.lock' | sha256sum -c - >/dev/null && cp tests/oracle-session/Cargo.lock Cargo.lock
