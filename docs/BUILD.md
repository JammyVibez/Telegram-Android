# Building Snapgram

The Android app is stock Telegram UI talking to the Snapgram MTProto server, so a
build needs both halves.

## App

```bash
# from the repo root
./gradlew :TMessagesProj:assembleDebug
```

`appid.txt` in the repo root holds `APP_ID:APP_HASH`. For Snapgram these are ours,
not Telegram's, and must match what the server was started with. A release build
also needs `keystore.properties` and `google-services.json`; a debug build does not.

## Server

```bash
cd server
python3 -m snapgram_mtproto --host 0.0.0.0 --port 443
```

The app's config points at that host in
`TMessagesProj/src/main/java/org/telegram/snapgram/SnapgramConfig.java`, together
with the public key the server signs with.

## What the server answers today

* `auth.*` — email, five digit code, Snapgram Number. No phone number anywhere.
* `contacts.getContacts`, `messages.getPinnedDialogs`, `help.getNearestDc`,
  `messages.getHistory`, `messages.sendMessage`, `messages.readHistory`,
  `users.getFullUser`, `contacts.getLocated`.
* `snapgram.sendSnap` — peer, TTL, text. The Snap dies for both sides.
* `snapgram.nearby` — lat, lon, people within 500 m, never yourself.

Not there yet: groups, channels, media up/download.

Run the suites before you build: `for t in server/tests/test_*.py; do python3 $t; done`
