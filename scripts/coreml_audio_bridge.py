"""Pass OpenWhispr WebM or WAV to the local Core ML server as PCM WAV."""

import argparse
from email import policy
from email.parser import BytesParser
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import subprocess
import urllib.request
import wave

from .qualify_speech import NoRedirect, endpoint, transcribe


PILOT_MODEL = "whisper-large-v3-turbo"
MAX_UPLOAD_BYTES = 16 * 1024 * 1024
MAX_AUDIO_SECONDS = 60
SAMPLE_RATE = 16000
FRAME_BYTES = 2
TRANSCRIPTION_PATH = "/v1/audio/transcriptions"


class RequestError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def parse_upload(content_type, body, model=PILOT_MODEL):
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body
    )
    if message.get_content_type() != "multipart/form-data" or not message.is_multipart() or message.defects:
        raise RequestError(400, "Expected a complete multipart/form-data upload")

    fields = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if (part.get_content_disposition() != "form-data" or part.is_multipart() or part.defects
                or "Content-Transfer-Encoding" in part
                or name not in ("file", "model", "language", "response_format") or name in fields):
            raise RequestError(400, "Unexpected or repeated multipart field")
        fields[name] = part.get_payload(decode=True)
    if not fields.get("file"):
        raise RequestError(400, "Supply one audio file")
    if fields.get("model") != model.encode():
        raise RequestError(400, f"Use the {model} model")
    if fields.get("language", b"auto") not in (b"", b"auto"):
        raise RequestError(400, "This bridge uses automatic language detection")
    if fields.get("response_format", b"json") != b"json":
        raise RequestError(400, "This bridge returns JSON")
    return fields["file"]


def to_pcm(audio):
    if audio.startswith(b"RIFF") and audio[8:12] == b"WAVE":
        input_format = "wav"
    elif audio.startswith(b"\x1a\x45\xdf\xa3"):
        input_format = "matroska"
    else:
        raise RequestError(415, "Supply WebM/Opus or WAV audio")

    # Emit enough samples to detect an overlong input without retaining its tail.
    # Raw PCM has no streaming-size placeholder. The WAV header is made afterward.
    output_limit = (MAX_AUDIO_SECONDS + 1) * SAMPLE_RATE * FRAME_BYTES
    try:
        pcm = subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
             "-protocol_whitelist", "pipe", "-f", input_format, "-i", "pipe:0",
             "-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le",
             "-t", str(MAX_AUDIO_SECONDS + 1), "-fs", str(output_limit), "-f", "s16le", "pipe:1"],
            input=audio, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=15,
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise RequestError(422, "Unable to decode the audio upload") from error
    except OSError as error:
        raise RequestError(503, "Unable to launch ffmpeg") from error
    if len(pcm) > MAX_AUDIO_SECONDS * SAMPLE_RATE * FRAME_BYTES:
        raise RequestError(413, f"Audio exceeds {MAX_AUDIO_SECONDS} seconds")
    if not pcm or len(pcm) % FRAME_BYTES:
        raise RequestError(422, "The upload contains no valid PCM frames")

    return pcm


def pcm_wave(pcm):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(FRAME_BYTES)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return output.getvalue()


def make_audio_server(port, model, recognize, ready=None):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(15)
            super().setup()

        def log_message(self, *_):
            pass

        def reply(self, status, payload):
            body = json.dumps(payload).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass  # The client may leave while its transcription is running.

        def do_GET(self):
            if ready is not None and self.path == "/healthz":
                available = ready()
                self.reply(200 if available else 503, {"ok": available})
                return
            if ready is not None and self.path == "/v1/models":
                models = [{"id": model, "object": "model"}] if ready() else []
                self.reply(200, {"object": "list", "data": models})
                return
            # OpenWhispr checks a speech-only URL by POSTing with no file after GET 404.
            self.reply(404, {"error": {"message": "No such route"}})

        def do_POST(self):
            if self.path != TRANSCRIPTION_PATH:
                self.reply(404, {"error": {"message": "No such route"}})
                return
            try:
                lengths = self.headers.get_all("Content-Length", [])
                if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit()
                        or "Transfer-Encoding" in self.headers):
                    raise RequestError(400, "Expected one fixed Content-Length")
                if len(lengths[0]) > len(str(MAX_UPLOAD_BYTES)) or int(lengths[0]) > MAX_UPLOAD_BYTES:
                    raise RequestError(413, "Audio upload is too large")
                length = int(lengths[0])
                body = self.rfile.read(length)
                content_type = self.headers.get("Content-Type", "")
                if len(body) != length or not content_type.isascii():
                    raise RequestError(400, "Incomplete or malformed upload")
                text = recognize(to_pcm(parse_upload(content_type, body, model)))
            except TimeoutError:
                self.reply(408, {"error": {"message": "Timed out reading the audio upload"}})
            except ConnectionError:
                pass
            except RequestError as error:
                self.reply(error.status, {"error": {"message": str(error)}})
            else:
                self.reply(200, {"text": text})

    return HTTPServer(("127.0.0.1", port), Handler)


def make_server(port, backend_base):
    url = endpoint(backend_base)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def recognize(pcm):
        try:
            result = transcribe(opener, url, PILOT_MODEL, pcm_wave(pcm))
        except HTTPException as error:
            raise RequestError(502, "Invalid response from the local speech server") from error
        if result["status"] != "ok":
            raise RequestError(502, f"Local speech server failed ({result['error']})")
        return result["text"]

    return make_audio_server(port, PILOT_MODEL, recognize)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--backend-base", default="http://127.0.0.1:18769/v1")
    args = parser.parse_args()
    try:
        with make_server(args.port, args.backend_base) as server:
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
