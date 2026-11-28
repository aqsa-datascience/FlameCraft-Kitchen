import asyncio
import hashlib
import os
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

try:
    import edge_tts
except ImportError:
    edge_tts = None

try:
    from gtts import gTTS
except ImportError:
    gTTS = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, "tts_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

MALE_VOICES = {
    "ur": "ur-IN-SalmanNeural",
    "en": "en-US-AndrewNeural",
}


async def synthesize_edge(text: str, voice: str, out_path: str) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_path)


class FlameCraftHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/tts":
            self.handle_tts(parsed.query)
            return
        super().do_GET()

    def handle_tts(self, query_str: str):
        params = urllib.parse.parse_qs(query_str)
        text = (params.get("text", [""])[0] or "").strip()
        lang = (params.get("lang", ["en"])[0] or "en").strip()
        if not text:
            self.send_error(400, "Missing text parameter")
            return

        tts_lang = "ur" if lang == "ur" else "en"
        voice = MALE_VOICES[tts_lang]
        key = hashlib.sha256(f"male:{voice}:{text}".encode("utf-8")).hexdigest()[:24]
        cache_path = os.path.join(CACHE_DIR, f"{key}.mp3")

        try:
            if not os.path.exists(cache_path):
                if edge_tts is not None:
                    try:
                        asyncio.run(synthesize_edge(text, voice, cache_path))
                    except Exception:
                        if gTTS is not None:
                            gTTS(text=text, lang=tts_lang, slow=False).save(cache_path)
                        else:
                            raise
                elif gTTS is not None:
                    gTTS(text=text, lang=tts_lang, slow=False).save(cache_path)
                else:
                    self.send_error(503, "No TTS backend installed")
                    return

            with open(cache_path, "rb") as f:
                audio_bytes = f.read()

            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(audio_bytes)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(audio_bytes)
        except Exception as exc:
            self.send_error(500, f"TTS synthesis failed: {exc}")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 4173), FlameCraftHandler)
    print("FlameCraft Kitchen server running at http://localhost:4173")
    server.serve_forever()
