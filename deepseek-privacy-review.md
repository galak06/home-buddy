# DeepSeek chat privacy review, 2026-12-16

Chat: https://chat.deepseek.com/a/chat/s/c0f5f3fa-8542-4e13-ad78-f29f9902d133

**Verdict: OK with changes.**

| Finding | Checked in code | Action |
|---|---|---|
| Blur uses the latest person boxes, not the boxes of each of the 3 frames, so a moving head can be missed | True | Fixed: every frame is blurred with all boxes seen while grabbing; head area raised to 35% of the box |
| "Served by Google Vertex" is not pinned, any zero-retention provider may serve it | True, but the rule that matters (zero retention, no training) is enforced | No change |
| The voice call's own provider setting replaces the zero-retention rule | True, intended (no zero-retention voice exists) | No change |
| Phone camera has no password | True | Owner's choice, kept |
| Fridge area is a fixed box; a moved camera leaks the photos | True | Re-pick after moving the camera |
| Memory cleanup ran only when something new was said | True | Fixed: also cleaned at start |
| .env readable by other users on the Mac | Was 644 | Fixed: chmod 600 |
| Strip names before the voice | No names are used yet | Revisit with family names |
