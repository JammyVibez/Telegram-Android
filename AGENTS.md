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

## Build constraints in this sandbox

There is **no JDK and no Android SDK**, so Android code cannot be compiled or
packaged here. Verify Java changes by inspection: match existing APIs, avoid
`JSONObject.put` outside a `try` that catches `Exception` (Android's `org.json`
throws checked `JSONException`), and prefer `opt*` accessors.
