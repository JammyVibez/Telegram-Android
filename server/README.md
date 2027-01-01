# Snapgram MTProto server

Snapgram keeps the Telegram client UI and protocol, but talks to our own
backend instead of Telegram's. This directory is that backend.

Status: **M0 done.** A real MTProto 2.0 client completes the full
Diffie-Hellman handshake against this server, and encrypted messages
round-trip (verified with Telethon, an independent implementation). RPCs other
than ping/pong answer `rpc_error` until their milestone lands — see
`docs/snapgram-backend.md`.

## Run

```bash
pip install pycryptodome telethon   # pycryptodome is the only runtime need
python3 -m snapgram_mtproto.server --port 8443
```

The first start generates `server/keys/server_rsa.pem` (2048-bit). That key is
the server's identity: clients pin its fingerprint, so keep it and ship its
public half. `server/keys/` is git-ignored on purpose.

## Verify

```bash
python3 tests/test_m0_handshake.py
```

The test starts the server on a random port, has Telethon register our public
key, runs `do_authentication()`, then sends an encrypted ping and expects a
pong. It prints `M0 PASSED`.

## Point the Android app at it

```bash
python3 server/point_client_at_snapgram.py --host chat.snapgram.app --port 443          # dry run
python3 server/point_client_at_snapgram.py --host chat.snapgram.app --port 443 --apply  # write
python3 server/point_client_at_snapgram.py --revert                                     # undo
```

It rewrites two places, both of which are the only hard links between the
client and Telegram's infrastructure:

| File | What changes |
| --- | --- |
| `jni/tgnet/ConnectionsManager.cpp` | datacenter addresses in `initDatacenters()` |
| `jni/tgnet/Handshake.cpp` | the pinned production RSA key and its fingerprint |

The test backend key and test DCs are left untouched. Run it after the server
is reachable from the phone, otherwise the app cannot log in at all.

## Layout

| Module | Responsibility |
| --- | --- |
| `tl.py` | TL primitives: ints, byte strings, `vector<long>` |
| `crypto.py` | AES-IGE, no-padding RSA, MTProto 2.0 message keys |
| `dh.py` | Telegram's 2048-bit good prime, `g_b`, auth key, new_nonce hash |
| `keys.py` | RSA identity: generation, PEM, client-compatible fingerprint |
| `handshake.py` | `req_pq_multi` → `req_DH_params` → `set_client_DH_params` |
| `session.py` | encrypted framing, containers, ping/pong, `rpc_error` |
| `transport.py` | abridged, intermediate and full TCP transports |

Not implemented: obfuscated2 (only used for MTProxy) and every high-level RPC.
