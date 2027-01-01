# Snapgram on our own backend

Goal: the full Telegram Android app, rebranded as Snapgram, with its own features
and screens intact, running against our backend instead of Telegram's servers.

This document records what that actually takes, and what is already in place.

## What the client speaks

Telegram Android is not a REST client. `org.telegram.tgnet` plus the native layer
in `TMessagesProj/jni/tgnet/` implement **MTProto 2.0** over raw TCP:

| Concern | Where |
| --- | --- |
| Transport, framing, DH handshake, encrypted containers | `jni/tgnet/Handshake.cpp`, `Connection.cpp`, `ConnectionsManager.cpp` |
| Datacenter endpoints | `jni/tgnet/ConnectionsManager.cpp:1912` (`addAddressAndPort("149.154.167.51", 443, ...)`) |
| Server RSA public keys | `jni/tgnet/Datacenter.cpp:1512`, `Handshake.cpp:367` |
| TL schema (constructors + methods) | `jni/tgnet/ApiScheme.cpp`, `org/telegram/tgnet/TLRPC.java` (73k lines) |
| Session / `auth_key` | `org/telegram/messenger/UserConfig.java`, `MessagesStorage` |
| Phone login UI | `ui/PhoneView.java`, `ui/LoginActivity.java` |

Every screen is a projection of TL objects: dialogs, messages, updates, files,
participants, stories, calls. There is no data-access layer to swap — the client
*is* the protocol.

## Consequence

A REST backend (what `supabase/` provides today) cannot serve this UI. Serving it
means implementing an **MTProto server** that accepts the client's handshake and
answers the subset of the TL schema the UI calls, with Telegram's semantics:
`updates` with `pts`/`qts`/`seq` ordering, message containers, acks, file part
upload/download, and MTProto session resumption.

Two workable shapes:

1. **MTProto server over our own storage.** Postgres/anything holds profiles,
   chats, messages, media; the server exposes them as TL objects. Our existing
   schema (`supabase/migrations/0001_snapgram.sql`) is already the right shape
   for profiles, chats and messages.
2. **MTProto bridge.** The same server, but translating to the Supabase row model
   instead of a new store. Less new storage code, same protocol work.

Both require the same protocol implementation; the difference is only where rows
live. Option 2 reuses what we have.

## What has to change in the client

1. **Datacenter + key** — point DC 1..5 at our host and install our RSA public
   key (`ConnectionsManager.cpp:1912`, `Datacenter.cpp:1512`). Until our server
   signs the DH exchange with that key, the client will not connect.
2. **Auth** — Telegram's flow is `auth.sendCode` with a phone number. We want
   email → Snapgram Number:
   - add a custom TL method (e.g. `snapgram.authSignUp`) to `ApiScheme`/`TLRPC`
     and call it from `SnapgramSignupActivity`, or
   - keep `auth.*` and have the *server* treat the "phone" field as our account
     identifier. No schema change, but the phone keyboard stays.
3. **Session bootstrap** — after our signup the client must already hold a valid
   `auth_key` for the DC, otherwise the app drops into `PhoneView`. The server
   issues authorization for the account; the client stores id + key.
4. **Login UI** — `SnapgramSignupActivity` replaces `PhoneView`; everything after
   it is stock Telegram UI.

Only 1 and 3 are blocking. 2 and 4 are already partly done in this fork.

## Phases, each independently verifiable

| Milestone | Deliverable | Proves |
| --- | --- | --- |
| M0 | Server completes `req_pq_multi` → DH → `auth.*`, client reaches "authorized" | transport + crypto + session |
| M1 | `help.getConfig`, `updates.getState`, `messages.getDialogs` return valid data | UI boots without errors |
| M2 | `messages.sendMessage`, `messages.getHistory`, `updates` fan-out | text chat end to end |
| M3 | `upload.saveFilePart` / `upload.getFile`, `messages.sendMedia` | photos, files, voice |
| M4 | `updates.getDifference`, presence, typing, read receipts | no drift after reconnect |
| M5 | groups/channels, then calls | feature parity |

**M0 is done** (`server/`, verified against Telethon): the handshake, AES-IGE,
MTProto 2.0 key derivation, auth key creation and encrypted message framing all
work against an independent client.

**M1 is partly done**: `help.getConfig`, `updates.getState`, `users.getUsers`,
`updates.getDifference` and `messages.getDialogs` return valid data, and replies
are serialised per client layer (233 Telethon, 237 this Android client). Still
missing for the stock UI to boot: `help.getNearestDc`,
`contacts.getContacts`, `messages.getPinnedDialogs`, `users.getFullUser` and
`account.updateNotifySettings`. Login is ours: `auth.sendCode`/`auth.signIn` accept an email, deliver a code
(`server/snapgram_mtproto/accounts.py`) and mint a Snapgram Number as the account
id, so the stock login screens work without Telegram's servers.

What is left after that is the messaging surface.

M0–M2 is the honest "it works" point for a chat product. M3+ is where the long
tail lives: each Telegram feature is more TL surface plus semantics.

## Effort

The protocol layer is the cost, not the storage. M0–M2 is weeks of focused work
for someone who knows MTProto; full parity with the stock client is a multi-month
project, and calls add a separate stack (WebRTC signalling + TURN).

## Interim state (what ships today)

- Telegram's UI is still compiled in, but `LaunchActivity` hands the entry flow to
  Snapgram's own screens so no Telegram account is needed. Reverting is one line
  in `LaunchActivity.handOffToSnapgram`.
- `SnapgramHomeActivity` + `SnapgramChatActivity` are a working chat on our
  Supabase backend, with a deliberately small feature set.
- Choosing between "Telegram UI on Telegram servers" and "Snapgram screens on our
  backend" is the open product decision until M2 lands.
- The stock client can already be retargeted at our server with
  `server/point_client_at_snapgram.py`; it will complete the handshake and then
  stall on the first RPC that is still unimplemented.
