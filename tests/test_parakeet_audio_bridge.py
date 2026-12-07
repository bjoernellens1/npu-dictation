import http.client
import json
import shutil
import sys
import unittest

from scripts.coreml_audio_bridge import RequestError, make_audio_server
from scripts.parakeet_audio_bridge import MODEL, Worker
from test_coreml_audio_bridge import multipart, running, wav_data


STUB_WORKER = """
import base64, json, os, sys
print('{"ready":true}', flush=True)
for line in sys.stdin:
    audio = base64.b64decode(json.loads(line)['audio'], validate=True)
    if not audio:
        print('{"error":"Missing audio"}', flush=True)
    else:
        print(json.dumps({'text': str(len(audio)) + ':' + str(os.getpid())}), flush=True)
"""


class ParakeetAudioBridgeTest(unittest.TestCase):
    def setUp(self):
        self.worker = Worker([sys.executable, "-c", STUB_WORKER])
        self.addCleanup(self.worker.close)

    def test_worker_stays_warm_after_a_request_error(self):
        self.worker.start()
        self.assertTrue(self.worker.ready())
        pid = self.worker.process.pid
        self.assertEqual(self.worker.recognize(b"\x05\x00" * 40000), f"80000:{pid}")
        with self.assertRaises(RequestError) as failure:
            self.worker.recognize(b"")
        self.assertEqual(failure.exception.status, 422)
        self.assertEqual(self.worker.recognize(b"\x05\x00"), f"2:{pid}")

    def test_terminated_worker_is_reloaded(self):
        self.worker.start()
        old_process = self.worker.process
        old_process.terminate()
        old_process.wait(timeout=2)
        self.assertFalse(self.worker.ready())
        self.assertTrue(self.worker.recognize(b"\x05\x00").startswith("2:"))
        self.assertIsNot(self.worker.process, old_process)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required for conversion")
    def test_model_catalog_and_transcription(self):
        self.worker.start()
        server = make_audio_server(0, MODEL, self.worker.recognize, ready=self.worker.ready)
        with running(server) as port:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            self.addCleanup(connection.close)
            connection.request("GET", "/v1/models")
            reply = connection.getresponse()
            self.assertEqual(reply.status, 200)
            self.assertEqual(json.load(reply)["data"][0]["id"], MODEL)
            body, headers = multipart(wav_data(), model=MODEL)
            connection.request("POST", "/v1/audio/transcriptions", body, headers)
            reply = connection.getresponse()
            self.assertEqual(reply.status, 200)
            self.assertEqual(json.load(reply)["text"], f"3200:{self.worker.process.pid}")


if __name__ == "__main__":
    unittest.main()
