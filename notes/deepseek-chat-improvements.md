# DeepSeek chat (chat.deepseek.com), 2026-12-16: improvement ideas

Chat: https://chat.deepseek.com/a/chat/s/c0f5f3fa-8542-4e13-ad78-f29f9902d133 ("Kitchen counter improvements")

## Five improvements
1. Anti-repeat memory: memory.py appends {time, zone, opening, heard, reply} to memory.jsonl; the last ~5 lines go into vision and conversation prompts ("don't repeat, callbacks allowed").
2. Split the people zone into fridge / sink / stove / counter sub-zones with their own activities.
3. Per-profile audio sting before the AI voice (sitcom bass riff, sports whistle, butler ding).
4. Count people: pass the number of people to vision.ask; 2+ gets a group line.
5. Recognise family by voice, not face: a "speaker" field in the talk JSON against config.FAMILY.

## What to drop or change in the plan
- Drop face recognition (use #5).
- Drop the always-on wake word (TV will trigger it).
- Don't summarise memory with an LLM every day; append raw lines and cap.
- Time-of-day: one PROFILE_BY_HOUR dict, reuse the eight profiles.
- Quiet hours: check in trigger() before the model call.
- Add a closing line so talk() never ends silently.

## Quick win (<1 hour)
The anti-repeat memory (#1).
