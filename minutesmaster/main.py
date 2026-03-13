import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
import uvicorn

# Import modules
from storage.db import init_db, create_session, save_transcript_line, end_session, save_summary, get_full_transcript
from audio.capture import AudioCapture
from audio.denoise import AudioDenoise
from audio.transcriber import Transcriber
from diarization.speaker import SpeakerDiarizer
from notes.summarizer import MeetingSummarizer
from export.exporter import Exporter

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("MinutesMaster")

# Global dependencies
active_connections: Set[WebSocket] = set()
audio_capture = None
audio_denoise = None
transcriber = None
diarizer = None
summarizer = None
exporter = None
audio_task = None
current_session_id = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Initializing MinutesMaster...")
    await init_db()
    
    global audio_capture, audio_denoise, transcriber, diarizer, summarizer, exporter
    audio_capture = AudioCapture()
    audio_denoise = AudioDenoise(noise_reduce=True)
    
    # Run heavy initializations in executors so they don't block the event loop heavily
    loop = asyncio.get_running_loop()
    transcriber = await loop.run_in_executor(None, Transcriber)
    diarizer = await loop.run_in_executor(None, SpeakerDiarizer)
    
    summarizer = MeetingSummarizer()
    exporter = Exporter()
    
    logger.info("MinutesMaster ready.")
    yield
    # Shutdown
    if audio_capture:
        audio_capture.stop()
    if audio_task:
        audio_task.cancel()

app = FastAPI(lifespan=lifespan)

# Ensure frontend directory exists
os.makedirs("frontend", exist_ok=True)
app.mount("/static", StaticFiles(directory="frontend"), name="static")

@app.get("/")
async def root():
    return FileResponse("frontend/index.html")

# WebSocket Connection Manager
async def broadcast(message: dict):
    for connection in active_connections:
        try:
            await connection.send_json(message)
        except Exception:
            pass

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.add(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message.get("action") == "start":
                await start_meeting()
            elif message.get("action") == "stop":
                await stop_meeting()
            elif message.get("action") == "toggle_noise_filter":
                if audio_denoise:
                    audio_denoise.use_noise_reduce = message.get("value", True)
                    
    except WebSocketDisconnect:
        active_connections.remove(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")

# Audio Processing Background Task
async def audio_processing_loop():
    global current_session_id
    
    loop = asyncio.get_running_loop()
    audio_buffer = bytearray()
    last_speaker = "You"
    
    try:
        while audio_capture.is_recording:
            # 1. Get 30ms chunk
            chunk = await loop.run_in_executor(None, audio_capture.get_chunk)
            if not chunk:
                await asyncio.sleep(0.01)
                continue

            # Send volume level for frontend UI
            level = audio_capture.calculate_level(chunk)
            await broadcast({"type": "audio_level", "level": level})

            # 2. Denoise and VAD
            processed_chunk, is_speech = audio_denoise.process(chunk)
            
            if is_speech:
                # 3. Transcribe
                transcript_result = transcriber.process_chunk(processed_chunk)
                
                # 4. Diarization (accumulate for 3 seconds of buffer)
                audio_buffer.extend(processed_chunk)
                if len(audio_buffer) >= 16000 * 2 * 3: # ~3 seconds
                    # Run diarizer on the window
                    speaker_id = await loop.run_in_executor(None, diarizer.process_window, bytes(audio_buffer))
                    if speaker_id != "Unknown":
                        last_speaker = speaker_id
                    # Keep overlap for sliding window
                    audio_buffer = audio_buffer[len(audio_buffer)//2:]
                
                # 5. Broadcast transcript updates
                if transcript_result:
                    text = transcript_result["text"]
                    is_final = transcript_result["is_final"]
                    timestamp = audio_capture.get_timestamp()
                    
                    msg = {
                        "type": "transcript",
                        "speaker": last_speaker,
                        "text": text,
                        "is_partial": not is_final,
                        "timestamp": timestamp
                    }
                    await broadcast(msg)
                    
                    # 6. Save final lines to DB
                    if is_final and current_session_id and len(text.strip()) > 1:
                        await save_transcript_line(current_session_id, last_speaker, text, timestamp)
                        
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.error(f"Audio processing error: {e}")

# Control Endpoints
async def start_meeting():
    global audio_task, current_session_id
    if audio_capture.is_recording:
        return
        
    current_session_id = await create_session()
    if transcriber:
        transcriber.reset()
        
    audio_capture.start()
    
    await broadcast({"type": "status", "state": "listening"})
    
    audio_task = asyncio.create_task(audio_processing_loop())

async def stop_meeting():
    global audio_task, current_session_id
    if not audio_capture.is_recording:
        return
        
    audio_capture.stop()
    if audio_task:
        audio_task.cancel()
        
    await broadcast({"type": "status", "state": "processing"})
    
    if current_session_id:
        await end_session(current_session_id)
        
        # Trigger summary generation
        full_transcript = await get_full_transcript(current_session_id)
        if full_transcript:
            summary_text = await summarizer.generate_summary(full_transcript)
            await save_summary(current_session_id, summary_text)
            
            await broadcast({
                "type": "summary_complete", 
                "text": summary_text,
                "session_id": current_session_id
            })
        else:
            await broadcast({
                "type": "summary_complete", 
                "text": "No audio transcribed.",
                "session_id": current_session_id
            })
            
    await broadcast({"type": "status", "state": "idle"})

@app.get("/api/export/{session_id}/{format}")
async def export_session(session_id: int, format: str):
    """Downloads an exported file of the session."""
    transcript = await get_full_transcript(session_id)
    # Placeholder title since we don't query the session table directly here for brevity
    title = f"Meeting_{session_id}" 
    
    import sqlite3
    try:
        # A quick sync query to get title and summary for the endpoint
        conn = sqlite3.connect("minutesmaster.db")
        cursor = conn.cursor()
        cursor.execute("SELECT title FROM sessions WHERE id = ?", (session_id,))
        row = cursor.fetchone()
        if row: title = row[0]
        
        cursor.execute("SELECT content FROM summaries WHERE session_id = ?", (session_id,))
        row = cursor.fetchone()
        summary = row[0] if row else ""
        conn.close()
    except Exception:
        summary = ""

    if format == "pdf":
        filepath = exporter.export_pdf(title, summary, transcript)
    elif format == "docx":
        filepath = exporter.export_docx(title, summary, transcript)
    else:
        filepath = exporter.export_markdown(title, summary, transcript)
        
    return FileResponse(filepath, filename=os.path.basename(filepath))

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
