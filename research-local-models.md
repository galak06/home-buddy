# Free local models for kitchen-counter (M2, 16 GB)

Researched 2026-12-16. Goal: see what someone is doing at a zone, then talk to them in Hebrew, all on the Mac.

## Pipeline

1. RF-DETR (already running): who is at which zone. Fast, ~0.17 s per frame on MPS.
2. Vision model, only when someone is in a zone: "what is the person doing, and are they using the coffee machine?"
3. Hebrew line: written by the vision model or a Hebrew text model.
4. Speak: macOS `say -v Carmit` (already in use).
5. Later, listening: Hebrew speech-to-text from the Mac microphone.

## Vision model (step 2)

| Model | Ollama size | Notes |
|---|---|---|
| gemma4:e4b | 6.6 to 9.5 GB | Images, 35+ languages out of the box. Measured on a Mac Mini M2: 12 to 16 tokens/s. Needs a Hebrew system prompt, or it tends to answer in English. |
| qwen3-vl:4b | 3.3 GB | Lightest and strong at image understanding. Hebrew is likely weaker. Needs Ollama 0.12.7+. |
| qwen3-vl:8b | ~6 GB | Smarter, slower on an M2. |
| SmolVLM (MLX) | small | Has a real-time webcam demo on an M1. English only, describes frames rather than actions. |

Expected latency per check on an M2: 1.5 to 4 s to encode the image, plus a few seconds to write a short answer, so about 3 to 8 s. Not measured yet.

## Hebrew text (step 3), optional

- DictaLM 3.0 1.7B (Ollama `dicta-il/DictaLM-3.0-1.7B-Thinking`, ~1.1 GB): an Israeli model trained for Hebrew. It can rewrite the vision model's short English answer into a natural Hebrew line. It's a "thinking" model, which adds delay.

## Listening (step 5)

- ivrit.ai Whisper models (Hebrew fine-tunes of Whisper), running locally with mlx-whisper. 16 GB is reported as comfortable for the large model, and an MLX "turbo" build exists.
- macOS on-device dictation also supports Hebrew (not compared).

## Recommendation

Start with gemma4:e4b alone, using a Hebrew system prompt, and ask for a JSON answer: `{"using_machine": true/false, "line": "..."}`. Measure speed and Hebrew quality on real kitchen frames. If the Hebrew is weak, keep gemma or qwen3-vl:4b for "what's happening" and add DictaLM 1.7B for the spoken line. Add ivrit.ai Whisper only once the talking side feels right.

## Sources

- https://ollama.com/library/gemma4
- https://ollama.com/library/gemma4:e4b
- https://ollama.com/library/qwen3-vl:4b
- https://dev.to/desve/gemma-4-e4b-on-mac-mini-m2-real-benchmarks-for-a-companion-robot-39pm
- https://hub.docker.com/r/ai/gemma4
- https://arxiv.org/html/2601.19139
- https://github.com/davepoon/mlx-vlm-smolvlm-realtime-webcam
- https://ollama.com/dicta-il/DictaLM-3.0-1.7B-Thinking
- https://arxiv.org/abs/2602.02104
- https://rzailabs.com/blog/transcribe-meetings-locally-mlx-whisper
- https://github.com/develeap/memoleap-models
- https://suprflow.app/guides/dictate-in-hebrew-on-mac
