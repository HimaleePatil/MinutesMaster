import pyaudio
import queue
import time
import math
import numpy as np

# Audio capture parameters
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000
CHUNK = 480  # 30ms at 16000Hz (16000 * 0.03 = 480 frames)

class AudioCapture:
    def __init__(self, sample_rate=RATE, chunk_size=CHUNK):
        self.sample_rate = sample_rate
        self.chunk_size = chunk_size
        self.audio = pyaudio.PyAudio()
        self.stream = None
        self.queue = queue.Queue(maxsize=1000)
        self.is_recording = False
        self.start_time = None

    def start(self):
        """Starts capturing audio from the default microphone."""
        if self.is_recording:
            return

        print("Starting audio capture...")
        self.queue.queue.clear()
        
        def callback(in_data, frame_count, time_info, status):
            if self.is_recording:
                # Add to processing queue
                self.queue.put(in_data)
            return (None, pyaudio.paContinue)

        self.stream = self.audio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=self.sample_rate,
            input=True,
            frames_per_buffer=self.chunk_size,
            stream_callback=callback
        )
        
        self.is_recording = True
        self.start_time = time.time()
        self.stream.start_stream()
        print("Audio capture started.")

    def stop(self):
        """Stops capturing audio."""
        if not self.is_recording:
            return

        print("Stopping audio capture...")
        self.is_recording = False
        
        if self.stream:
            self.stream.stop_stream()
            self.stream.close()
            self.stream = None
            
        print("Audio capture stopped.")

    def get_chunk(self, timeout=0.1):
        """Gets the next chunk of audio from the queue."""
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def calculate_level(self, audio_data: bytes) -> float:
        """Calculates volume level normalized between 0 and 1 for frontend visualizer."""
        if not audio_data:
            return 0.0
        
        # Convert bytes to numpy array of int16
        data_np = np.frombuffer(audio_data, dtype=np.int16)
        
        # Calculate RMS
        rms = np.sqrt(np.mean(np.square(data_np.astype(np.float32))))
        
        # Normalize (rough estimation, max int16 is 32767)
        # Using a log scale for better visualization
        if rms > 0:
            db = 20 * math.log10(rms / 32767.0)
            # Map -60dB (silence) to 0, 0dB (max) to 1
            level = max(0.0, (db + 60) / 60.0)
            return min(1.0, level)
        return 0.0
        
    def get_timestamp(self) -> str:
        """Returns HH:MM:SS since recording started."""
        if not self.start_time:
            return "00:00:00"
            
        elapsed = int(time.time() - self.start_time)
        hours = elapsed // 3600
        minutes = (elapsed % 3600) // 60
        seconds = elapsed % 60
        
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def __del__(self):
        """Cleanup PyAudio resources."""
        self.stop()
        if self.audio:
            self.audio.terminate()
