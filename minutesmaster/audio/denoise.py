import webrtcvad
import noisereduce as nr
import numpy as np

class AudioDenoise:
    def __init__(self, sample_rate=16000, vad_mode=3, noise_reduce=True):
        self.sample_rate = sample_rate
        # mode 3 is the most aggressive VAD mode (filters out most non-speech sounds)
        self.vad = webrtcvad.Vad(vad_mode)
        self.use_noise_reduce = noise_reduce
        
    def is_speech(self, audio_chunk: bytes) -> bool:
        """
        Uses WebRTC VAD to determine if the 30ms chunk contains speech.
        Requires EXACTLY 10ms, 20ms, or 30ms chunk at 16kHz.
        """
        # 16000Hz * 0.03s * 2 bytes/sample = 960 bytes for 30ms
        if len(audio_chunk) != 960:
            # If size mismatches slightly, we might pad or skip. 
            # In a strict pipeline, PyAudio frames_per_buffer=480 guarantees 960 bytes.
            return False
            
        try:
            return self.vad.is_speech(audio_chunk, self.sample_rate)
        except Exception as e:
            print(f"VAD error: {e}")
            return False

    def reduce_noise(self, audio_chunk: bytes) -> bytes:
        """
        Applies noisereduce to the chunk.
        Note: noisereduce is better applied to slightly larger buffers (e.g. 500ms) 
        rather than tiny 30ms chunks individually to build a noise profile, 
        but we apply it here for real-time requirement.
        """
        if not self.use_noise_reduce:
            return audio_chunk
            
        # Convert to numpy array
        audio_data = np.frombuffer(audio_chunk, dtype=np.int16)
        
        # Apply noise reduction (spectral gating)
        # prop_decrease=0.8 means 80% of noise profile is removed
        reduced_noise = nr.reduce_noise(
            y=audio_data,
            sr=self.sample_rate,
            prop_decrease=0.8,
            use_tqdm=False, # Disable progress bars for streaming
            n_jobs=1        # Keep light for real-time
        )
        
        # Convert back to bytes
        return reduced_noise.astype(np.int16).tobytes()

    def process(self, audio_chunk: bytes) -> tuple[bytes, bool]:
        """
        Main pipeline: check if speech -> apply noise reduction -> return processed chunk.
        Returns: (processed_chunk, is_speech_flag)
        """
        is_active_speech = self.is_speech(audio_chunk)
        
        if is_active_speech:
            processed_chunk = self.reduce_noise(audio_chunk)
            return processed_chunk, True
            
        # If no speech, return original chunk but flag as false
        return audio_chunk, False
