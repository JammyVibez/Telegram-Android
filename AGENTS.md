# Working in this repo

This is Telegram-Android forked as **Snapgram**: Telegram's UI and build system,
with Snapgram's account model, brand and backend on top.

## Snapgram invariants

- **Accounts are ours.** Email sign-up mints a Snapgram Number; there is no phone
  number and no Telegram login in the user path. `LaunchActivity` hands off to
  `SnapgramSignupActivity` (no session) or `SnapgramHomeActivity` (session) and
  finishes, so Telegram's `LoginActivity`/`PhoneView` are never shown.
- **Backend is Supabase**, not MTProto. Client code lives in
  `TMessagesProj/src/main/java/org/telegram/snapgram/` and is pure Java (no
  Android imports) so it can be tested against a mock server. Schema:
  `supabase/migrations/0001_snapgram.sql`.
- **Brand is pure black and white.** No hue anywhere in the product surfaces.
  Tokens live in `landing/styles.css`, `landing/app.css` and `SnapgramUi.java`.
  Keep new UI on those tokens rather than new literals.

## Screens

| Screen | File |
| --- | --- |
| Entry router | `ui/LaunchActivity.java` (`handOffToSnapgram`) |
| Email sign-up + number | `ui/SnapgramSignupActivity.java` |
| Chat list / start chat | `ui/SnapgramHomeActivity.java` |
| Conversation | `ui/SnapgramChatActivity.java` |
| Shared B&W widgets | `ui/SnapgramUi.java` |

## Landing + web app

`landing/` is a static site (no build step) plus a single-file web app at
`downloads/snapgram.html`. After editing `app.html`, `app.css` or `app-app.js`,
regenerate the bundle:

```bash
node landing/build.js
```

`landing/build.js` inlines CSS, JS, fonts-free markup and assets into one file.
The download button on the landing page probes `/apk/app.apk` and only appears
when a build is actually published next to the page.

Serving: deploy `landing/` as the site root (or a static resource with base
directory `landing`). The APK is served from `/apk/app.apk`.

## Backend direction

The full Telegram UI, unmodified, can only run against an MTProto server — see
`docs/snapgram-backend.md` for the protocol surface, the client seams (native DC
list, RSA key, auth) and the M0–M5 milestones. A REST backend cannot drive this
client's screens.

`server/` holds our MTProto server. M0 is done and tested: Telethon completes
the handshake and an encrypted ping/pong round-trips
(`python3 server/tests/test_m0_handshake.py`). Auth keys live in
`server/keys/` and are git-ignored — never commit the private key; clients pin
its public half. `server/point_client_at_snapgram.py` retargets the native DC
list and pinned RSA key at our host (dry run by default, `--revert` undoes it).
Protocol rules learned the hard way, keep them in mind:

- TL constructor ids are unsigned: serialise with `<I`, not `<i`.
- MTProto 2.0 message keys are direction specific: client→server hashes
  `auth_key[88:120]` and uses `x=0`, server→client hashes `auth_key[96:128]`
  and uses `x=8`. A self-consistent-but-wrong pair passes our own tests and
  fails every real client.
- Server message ids must be odd; clients drop even ones.
- `invokeWithLayer` is `layer:int query:!X` (layer first) and is wrapped around
  `initConnection`, which is wrapped around the real request.
- Recent layers carry two flag words (`flags`, `flags2`) at the start of `user`
  and `message`.
- `auth.sendCode#a677244f` has **no** `flags` field (phone, api_id, api_hash,
  settings) in both layers 233 and 237; `auth.signIn#8d52a951` does start with
  flags. Check the wire bytes before trusting a signature.
- `true`-typed flags occupy no bytes: set the bit in the flags word and write
  nothing (our first `message` encoding emitted a stray `boolTrue`).
- `updates` carries `Vector<Update>`, so encode each update first and write a
  vector of `raw` items; `updateNewMessage` has no flags field.
- `contacts.contact` is `0x145ade0b`; `messages.messages` is `0x1d73e7ea` with a
  `topics` vector before `chats`; `messages.peerDialogs` is `0x3371c354`.
- Request layouts that matter: `sendMessage` = flags, peer, message, random_id;
  `getHistory` = peer then six ints and a long hash; `readHistory` = peer,
  max_id. `auth.sendCode` has no flags field.
- Replies must echo the *inner* message id when a request arrives in a
  `msg_container`; answering with 0 makes every client drop the reply as
  "response without parent request". This went unnoticed until a batched call.
- Auth keys must survive TCP reconnects: cache them by key id, or a reconnecting
  client's first encrypted packet looks like garbage.
- Signed fields (RSA signature, DH answer, client DH) cover only the serialised
  object, not the block padding that AES-IGE adds.
- `server_DH_inner_data` field order is `g`, `dh_prime`, `g_a`.
- Fingerprints hash the TL-serialised modulus and exponent, not the DER.

## Build constraints in this sandbox

There is **no JDK and no Android SDK**, so Android code cannot be compiled or
packaged here. Verify Java changes by inspection: match existing APIs, avoid
`JSONObject.put` outside a `try` that catches `Exception` (Android's `org.json`
throws checked `JSONException`), and prefer `opt*` accessors.
