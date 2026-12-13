"""Двойник ElevenLabs Scribe realtime для e2e: принимает input_audio_chunk, после 12 кусков звука — partial_transcript,
после 20 — committed_transcript и committed_transcript_with_timestamps. Параметры запроса пишет в stdout (одна строка JSON на сессию)."""
import asyncio
import json
import sys

import websockets


async def handle(ws):
    print(json.dumps({"path": ws.request.path}), flush=True)
    n = 0
    async for raw in ws:
        m = json.loads(raw)
        if m.get("message_type") != "input_audio_chunk" or not m.get("audio_base_64"):
            continue
        n += 1
        if n == 12:
            await ws.send(json.dumps({"message_type": "partial_transcript", "text": "ha"}))
        if n == 20:
            await ws.send(json.dumps({"message_type": "committed_transcript", "text": "ha, mayli"}))
            await ws.send(json.dumps({"message_type": "committed_transcript_with_timestamps", "text": "ha, mayli", "language_code": "uz",
                                      "words": [{"text": "ha,", "type": "word", "logprob": -0.05}, {"text": " ", "type": "spacing", "logprob": -2},
                                                {"text": "mayli", "type": "word", "logprob": -0.1}]}))


async def main(port: int):
    async with websockets.serve(handle, "127.0.0.1", port):
        await asyncio.Future()

asyncio.run(main(int(sys.argv[1])))
