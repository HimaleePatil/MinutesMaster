import os
from google import genai
from google.genai import types

class MeetingSummarizer:
    def __init__(self):
        # We look for GEMINI_API_KEY
        self.api_key = os.environ.get("GEMINI_API_KEY")
        self.client = None
        
        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
        else:
            print("Warning: GEMINI_API_KEY not set. AI Summaries will be disabled.")
            
    async def generate_summary(self, transcript_lines: list) -> str:
        """
        Takes a list of finalized transcript dictionaries and generates a structured summary.
        Format expectation: [{"speaker": "SPK_00", "text": "Hello", "timestamp": "00:00:10"}, ...]
        """
        if not self.client:
            return "AI Summarization unavailable: Gemini API key not configured."
            
        if not transcript_lines:
            return "No transcript recorded to summarize."
            
        # Format the transcript payload
        formatted_transcript = ""
        for line in transcript_lines:
            speaker = line.get("speaker", "Unknown")
            ts = line.get("timestamp", "00:00:00")
            text = line.get("text", "")
            formatted_transcript += f"[{ts}] {speaker}: {text}\n"

        prompt = f"""You are an expert meeting assistant for "MinutesMaster". 
Given the following full meeting transcript, generate structured meeting notes.

TRANSCRIPT:
```
{formatted_transcript}
```

Please structure your response with exact markdown headings as follows:
## Executive Summary
(3-5 concise sentences describing the main goals and outcomes of the meeting)

## Key Discussion Points
(Bullet list of major topics discussed, synthesizing the conversation)

## Decisions Made
(list of explicit decisions or agreements)

## Action Items
(checklist format `- [ ] Action - Owner (if detectable)`)

Provide only the summary structure requested, no conversational opening or closing."""

        try:
            print("Sending transcript to Gemini for summarization...")
            # Using the fast, free-tier eligible model (gemini-2.5-flash)
            response = await self.client.aio.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    system_instruction="You are an expert meeting assistant. You synthesize complex transcripts into clear, actionable notes."
                )
            )
            print("Summary generation complete.")
            return response.text
        except Exception as e:
            print(f"Summarizer API error: {e}")
            return f"Error generating summary: {str(e)}"
