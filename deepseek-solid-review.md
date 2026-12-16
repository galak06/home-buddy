## SOLID Review (small home project, ~600 lines)

### SRP – Single Responsibility
**Violation** – `main.py` (functions `main`, `check_and_speak`) mixes too many concerns: video‑stream reading, object‑detection loop, zone‑state machine, UI drawing, and the “what to do when triggered” logic.  
**Where**: `main()` handles detection + state + drawing; `check_and_speak()` does frame capture, vision call, state update, and conversation/speak.  
**Smallest fix**: extract the zone‑state tracking (`new_state`, `update_zone`) into a simple `ZoneState` class. It keeps all the dwell/spoken/cooldown logic in one place, while `main` only calls `state.update()` and `state.should_trigger()`.

### OCP – Open/Closed
**No serious violation** – The project is already config‑driven (new zones = config only). However, `main.py` still hard‑codes which zone action to take by checking `"sound" in zone`.  
**Where**: the zone‑processing loop in `main()`, the `if "sound" in zone` / `else` branches.  
**Smallest fix**: let each zone carry an `action` key (e.g. `"play"`, `"talk"`, `"speak"`) and use a tiny dispatch dict `handlers = {"play": play, "talk": check_and_speak, "speak": lambda z: speak(z["phrase"])}`. Adding a new zone behaviour then requires only a config change and a new handler, never touching the main loop.

### LSP – Liskov Substitution
**Not applicable** – No inheritance or subtyping; the code uses plain functions and dicts.

### ISP – Interface Segregation
**Not applicable** – No abstract interfaces; clients always use the whole module interface.

### DIP – Dependency Inversion
**Violation** – High‑level modules (`conversation`, `voice`) depend on a low‑level module (`vision`) for infrastructure details.  
**Where**: `conversation.py` line 8 `from vision import KEY, URL`; `voice.py` line 8 same import.  
**Smallest fix**: move the API key loading and the OpenRouter URL into `config.py` (or a tiny `auth.py`). Then `vision`, `conversation`, and `voice` all import them from config. This removes the unhealthy dependency where a dialogue module imports a vision module just to get a key.

---

### Top 3 changes (in order of payoff)

1. **Move API key & URL to config** – eliminates the cross‑import between `conversation`/`voice` and `vision`, making every module independent and easier to test or swap (DIP fix, one‑liner per module).
2. **Extract a `ZoneState` class** – replaces the dictionary‑based state machine with a handful of clear methods (`enter`, `is_occupied`, `can_trigger`). It reduces `main`’s responsibilities and the risk of misspelled state keys (SRP fix, ~20 new lines).
3. **Add an `action` dispatch mapping** – instead of hard‑coded `if "sound" in zone` branches, use a small handler table. New zone behaviour (e.g. “blink lights”) becomes a config entry + one new function, never touching the main loop (OCP fix, ~5 lines changed).