# Snapgram MTProto server

Snapgram keeps the Telegram client UI and protocol, but talks to our own
backend instead of Telegram's. This directory is that backend.

Status: **M0, M1 and the auth flow are done.** A real MTProto 2.0 client completes the
Diffie-Hellman handshake, then reads `help.getConfig`, `updates.getState`,
`users.getUsers`, `updates.getDifference` and `messages.getDialogs` from us and
decodes the replies (verified with Telethon, an independent implementation).
Login is ours: `auth.sendCode` takes an email where Telegram takes a phone
number, the code is generated and delivered by `accounts.py`, and `auth.signIn`
mints an account with a Snapgram Number as its user id. Logged-out requests and
bad codes answer real `rpc_error`s (`PHONE_CODE_INVALID`, `PHONE_CODE_EXPIRED`).

Every other RPC answers a named `rpc_error` until its milestone lands — see
`docs/snapgram-backend.md`.

Layers: replies are serialized per client layer, read from `invokeWithLayer`.
Specs for layer 233 (Telethon) and layer 237 (this Android client) differ where
Telegram changed constructors, e.g. `messages.dialogs`.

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
python3 tests/test_m0_handshake.py   # handshake + encrypted ping/pong
python3 tests/test_m1_rpcs.py        # config, state, users, dialogs
python3 tests/test_auth_flow.py      # email -> code -> Snapgram Number
python3 tests/test_tl_encoding.py    # our TL bytes == Telethon's TL bytes
```

Each test starts the server on a random port and drives it with Telethon.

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
| `tltypes.py` | TL objects as data: constructors, flags words, vectors |
| `rpc.py` | request unwrapping, RPC handlers, seeded store |
| `accounts.py` | email sign-up, login codes, Snapgram Number allocation |
| `transport.py` | abridged, intermediate and full TCP transports |

Not implemented: obfuscated2 (only used for MTProxy), messaging, media and
updates fan-out.
