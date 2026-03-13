import os
import torch
from pyannote.audio import Pipeline
import numpy as np

class SpeakerDiarizer:
    def __init__(self, sample_rate=16000):
        self.sample_rate = sample_rate
        
        hf_token = os.environ.get("HUGGINGFACE_TOKEN")
        
        self.pipeline = None
        if not hf_token:
            print("Warning: HUGGINGFACE_TOKEN not set. Diarization will be disabled.")
            return
            
        print("Initializing Pyannote Speaker Diarization Pipeline...")
        try:
            # Requires accepting conditions on HF models first
            self.pipeline = Pipeline.from_pretrained(
                "pyannote/speaker-diarization-3.1",
                use_auth_token=hf_token
            )
            # Use GPU if available
            if torch.cuda.is_available():
                self.pipeline.to(torch.device("cuda"))
            print("Speaker Diarization initialized.")
        except Exception as e:
            print(f"Error loading Pyannote: {e}")
            self.pipeline = None

    def process_window(self, audio_buffer: bytes) -> str:
        """
        Takes a multi-second buffer of audio (e.g. 2-3 seconds) and returns the dominant speaker label.
        Returns: String "SPEAKER_00", "SPEAKER_01", etc. or "You" if pipeline fails or disabled.
        """
        if not self.pipeline:
            return "You"
            
        try:
            # Convert bytes to numpy 1D array of floats
            audio_data = np.frombuffer(audio_buffer, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Pyannote expects a torch tensor of shape (channels, samples)
            tensor = torch.from_numpy(audio_data).unsqueeze(0)
            
            # The pipeline expects a dict with waveform and sample rate
            diarization = self.pipeline({"waveform": tensor, "sample_rate": self.sample_rate})
            
            # Find the speaker who spoke the most in this window
            speaker_times = {}
            for turn, _, speaker in diarization.itertracks(yield_label=True):
                duration = turn.end - turn.start
                speaker_times[speaker] = speaker_times.get(speaker, 0) + duration
                
            if not speaker_times:
                return "Unknown"
                
            # Return the speaker ID with max duration in the window
            dominant_speaker = max(speaker_times, key=speaker_times.get)
            return dominant_speaker
            
        except Exception as e:
            # If buffer is too short or other tensor errors happen natively in pyannote
            print(f"Diarization inference error: {e}")
            return "Unknown"
