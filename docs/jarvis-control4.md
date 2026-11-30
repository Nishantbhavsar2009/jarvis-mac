# Jarvis: Control4 smart home by voice (design)

Approved by Nishant in chat on 2026-11-30.

## Why
Nishant controls his home's lights (and more) with the Control4 app on his iPhone and Mac. He wants to do it by talking to
Jarvis instead: "turn off the bedroom lights", "dim the kitchen to 30%", "movie scene".

## Facts found
- Controller: Director **3.3.3** at **10.0.0.11** (from the app's About screen); port 443 answers from this Mac.
- Control4 is **not** in Apple Home, and his app has no Apple Home option (that needs Control4 X4, OS 4.0+).
- Director 3.x supports the REST API used by the open-source pyControl4 library (the Home Assistant integration).
  pyControl4's known OS 4.2 login bug does not apply to 3.3.3.

## Approaches considered
1. **Apple Home via Control4 X4 + Shortcuts.** Official and no password, but not available on his system (needs a dealer upgrade).
2. **Clicking the Control4 Mac app.** It's an iPhone app running on the Mac: slow, fragile, shows on screen. Rejected.
3. **Direct REST API (picked).** Fast (~0.3 s), local, no AI, no new apps. Needs his Control4 login once.

## Design
- New module `jarvis/home.py`, standard library only (urllib + ssl; no aiohttp, no pip installs). One hook line in
  `personal()` (a Jarvis file, so upstream is untouched).
- **Login (once):** `python3 atticus.py --jarvis-home-login`, run by Nishant himself in Terminal. Email by `input()`,
  password by `getpass` (hidden). Both go straight to the Keychain (service "Jarvis Control4"); never in files, logs,
  history or AI. Claude never sees the password.
- **Tokens:** cloud login (apis.control4.com) → account token → controller list (common name) → director token
  (~24 h). The director token is kept in the Keychain with its expiry; it is renewed from the stored login when
  it runs out. If the cloud is down, the last token is still tried.
- **Home map:** `jarvis-home.json` (0600): controller IP + common name, rooms, lights (dimmable or not), scenes,
  thermostats, other items (type only) and **nicknames** (Nishant's own words → item ids). "Refresh my home devices"
  re-reads it. Room and device names are added to the speech vocabulary.
- **Voice commands (instant, no AI):** turn on/off X; turn on/off the lights in ROOM; all lights off/on;
  dim/set X to N%; brighter/dimmer X; turn on/activate SCENE; is X on?; what's on in ROOM; set the temperature
  to N. Names are matched with fixed rules + close-match (difflib); unclear → Jarvis asks which one.
- **Undo:** each change records the previous level (`undo.record`), so "undo" puts it back.
- **Safety (enforced in code):** locks, garage doors, gates and security/alarm items always need a spoken yes,
  every time (same pending-confirmation flow as other Jarvis actions), even with Safe mode off. "Stop everything"
  cancels a pending one. Privacy mode does not block home control (it only uses the home network, plus the
  daily token renewal).
- **Errors are honest:** not logged in → says how to log in; controller unreachable → "I can't reach your
  Control4 controller at 10.0.0.11"; nothing invented.

## Non-goals
Music/TV/AV control, cameras, colour changes, creating Control4 scenes or schedules (those stay in Composer/dealer).

## Left to the builder
Exact Control4 item types and variable names for thermostats/locks get confirmed against Nishant's real home map.

## As built (2026-11-30)
- Home map on Nishant's system: 12 rooms, 68 lights, 12 fans, 8 curtains, 7 ACs (no locks, garage or alarm).
  Only proxies (type 7) are used; drivers/modules (type 6), keypads, buttons and "Spare Channel" circuits are skipped.
- Commands: lights/fans `ON`/`OFF`, dimmable lights `SET_LEVEL {LEVEL}`, fans `SET_SPEED {SPEED}` (1-5),
  curtains `SET_LEVEL_TARGET:LEVEL_TARGET_OPEN` / `…_CLOSED` / `STOP`, ACs `SET_MODE_HVAC {MODE: Cool|Off}` +
  `SET_SETPOINT_COOL {CELSIUS}` (16-30). State for all items in one request: `/items/variables?varnames=…`.
- Default room (`default_room` in jarvis-home.json): Nishant's Bedroom. Used for "my room" and when no room is said.
- Anything that touches more than one room asks for a spoken "yes" first (other people live there).
- Measured: a question answers in ~0.17 s; a room of lights is switched in parallel (8 at a time).

## Test steps
1. Hold the Jarvis key and say: "turn on the desk light". The desk light in your room turns on.
2. "Dim the bed light to 40" (the bed light is dimmable). Then "undo": it goes back.
3. "Turn off the lights in my room": all 13 lights in your room go off (not the fans).
4. "What's on in the kitchen?": a spoken list, nothing changes.
5. "Set my room's AC to 24", then "turn off the AC".
6. "Turn off all the lights in the house": Jarvis asks first. Say "no" (or nothing) and nothing happens.
7. "Turn off wifi" / "open Safari" still do what they did before.
8. If your dealer changes devices: "refresh my home devices".
