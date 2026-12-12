# ADR 015: The metrics API on the Pi: TCP loopback and a tunnel-only login

- **Status:** Accepted (2026-12-12)

## Context

The metrics API ([ADR 005](005-metrics-api.md)) supports TCP on `127.0.0.1` and a
group-only Unix socket. The Mac reaches the Pi only through SSH, and every key on the
Pi is locked down per key in `authorized_keys`, as pipeline-monitor's are.

OpenSSH can lock a key's forwarding to one TCP destination (`permitopen`), but it has no
per-key limit for Unix-socket forwarding: a key allowed to forward could reach any socket
its login can open (the system D-Bus, for example). Restricting that would mean changing
`sshd_config` for every user.

## Decision

- On the Pi the API listens on **TCP `127.0.0.1:8765`**. The unit allows only loopback
  traffic (`IPAddressAllow=localhost`, `IPAddressDeny=any`).
- A dedicated login, **`metrics-tunnel`**, has no password and no shell. Its only key is
  `restrict,port-forwarding,permitopen="127.0.0.1:8765",command="/bin/false"`, so it can
  forward to the API and nothing else. No `sshd_config` change.
- The service runs as **`insights`**, with `platform-export` as a supplementary group
  given only by its unit, and the standard sandbox. The catalogue is rebuilt in a
  separate process before each start, and the start waits for missing exports.
- The API reports to pipeline-monitor with an hourly self-check: export freshness
  (missing or older than 30 hours fails) and a small query through the whole stack.
- The Unix-socket mode stays for setups where the socket's folder permissions are the
  gate and no SSH forwarding is involved.

## Accepted risk

Any process on the Pi can connect to `127.0.0.1:8765`. The Pi runs only the owner's
account and sandboxed service users, and the API serves aggregates from the
allowlist only (no rows, no restricted columns). If another person or an untrusted
service ever gets an account on the Pi, add a bearer token from a root-only file under
`/etc/insights/`.

## Alternatives

- **Unix socket plus streamlocal forwarding:** better local isolation, but the tunnel key
  couldn't be limited to that socket.
- **A bearer token now:** a secret to rotate and store on the Mac, for a threat the Pi
  doesn't have today.
- **Opening a port on the home network:** against the Pi's rules.

## Consequences

The Mac dashboard and chatbot use the same tunnel and key. The API shows up in
pipeline-monitor like any pipeline, including when a domain's export goes stale.
