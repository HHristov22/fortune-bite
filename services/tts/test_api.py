"""Contract tests with a synthetic signal. No model or network required."""
import io
import os
import unittest
import wave
from unittest.mock import patch
import numpy as np
from fastapi.testclient import TestClient
from api import create_app

class FakeEngine:
    def synth(self, text, voice, speed, melody):
        self.last = (text, voice, speed, melody)
        return np.linspace(-1, 1, 2400, dtype=np.float32)


class APIContract(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"TTS_API_KEY":"a" * 36})
        env.start()
        self.addCleanup(env.stop)
        self.headers = {"X-API-Key": "a" * 36}
        self.engine = FakeEngine()
        self.client = TestClient(create_app(lambda: self.engine))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_auth(self):
        self.assertEqual(self.client.get("/health").json(), {"ready": True})
        self.assertIn("Чуй своя късмет", self.client.get("/").text)
        self.assertEqual(self.client.get("/v1/voices").status_code, 401)
        self.assertEqual(self.client.post("/v1/tts", json={"text":"Тест"}).status_code, 401)

    def test_all_voices(self):
        voices = self.client.get("/v1/voices",headers=self.headers).json()["voices"]
        self.assertEqual(len(voices), 6)
        for voice in voices:
            payload = {"text":"Честито!", "voice":voice["id"], "speed":0.95, "melody":1.1}
            result = self.client.post("/v1/tts",json=payload,headers=self.headers)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.engine.last, ("Честито!",voice["id"],0.95,1.1))
            self.assertEqual(result.headers["content-type"],"audio/wav")
            with wave.open(io.BytesIO(result.content), "rb") as wav:
                self.assertEqual((wav.getnchannels(),wav.getframerate(),wav.getnframes(),wav.getsampwidth()),(1,24000,2400,2))

    def test_input(self):
        for bad in [{"voice":"unknown"},{"text":"[мъж] Честито"},{"text":" "},{"text":"а"*401},{"extra":"no"},{"melody":5},{"speed":0}]:
            r = self.client.post("/v1/tts",json={"text":"Привет",**bad},headers=self.headers)
            self.assertEqual(r.status_code,422)

    def test_recovery(self):
        with patch.object(self.engine,"synth", side_effect=ValueError("private text")):
            r = self.client.post("/v1/tts",json={"text":"Здравей"},headers=self.headers)
            self.assertEqual(r.status_code,500)
            self.assertNotIn("private text",r.text)
        self.assertEqual(self.client.post("/v1/tts",json={"text":"Добре"},headers=self.headers).status_code,200)


if __name__ == "__main__":
    unittest.main()
