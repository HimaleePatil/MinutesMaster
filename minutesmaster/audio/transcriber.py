import os
import json
from vosk import Model, KaldiRecognizer
from faster_whisper import WhisperModel
import asyncio

class Transcriber:
    def __init__(self, sample_rate=16000, use_whisper_fallback=False):
        self.sample_rate = sample_rate
        self.use_whisper = use_whisper_fallback
        
        print("Initializing Vosk Model...")
        model_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", "vosk")
        if not os.path.exists(model_path):
            print(f"Warning: Vosk model not found at {model_path}. Please download it.")
            self.model = None
            self.recognizer = None
        else:
            self.model = Model(model_path)
            self.recognizer = KaldiRecognizer(self.model, self.sample_rate)
            # Configure to emit partials quickly
            self.recognizer.SetWords(True)
            self.recognizer.SetPartialWords(True)
            print("Vosk Model initialized successfully.")
            
        # Whisper (slower, extremely accurate - used later if requested)
        self.whisper_model = None
        if self.use_whisper:
            print("Initializing Faster-Whisper Model...")
            # Use small or base for reasonable real-timeish fallback
            self.whisper_model = WhisperModel("base.en", device="cpu", compute_type="int8")
            print("Whisper initialized.")

    def process_chunk(self, audio_chunk: bytes) -> dict:
        """
        Processes a raw audio chunk through Vosk.
        Returns a dict: {"text": str, "is_final": bool} or None if no text.
        """
        if not self.recognizer:
            return None

        if self.recognizer.AcceptWaveform(audio_chunk):
            # Final result for the current spoken phrase
            res = json.loads(self.recognizer.Result())
            if res.get("text", ""):
                return {"text": res["text"], "is_final": True}
        else:
            # Partial result (as they are speaking)
            res = json.loads(self.recognizer.PartialResult())
            if res.get("partial", ""):
                return {"text": res["partial"], "is_final": False}
                
        return None

    def reset(self):
        """Resets the recognizer state (e.g., between meetings)."""
        if self.model:
            self.recognizer = KaldiRecognizer(self.model, self.sample_rate)
            self.recognizer.SetWords(True)
            self.recognizer.SetPartialWords(True)

    # Note: Faster-whisper isn't ideal for tiny 30ms streaming chunks. 
    # Usually we would pass 2-5 second windows to whisper.
    # We mainly rely on Vosk here for <300ms latency stream.
