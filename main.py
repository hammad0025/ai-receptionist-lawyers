import os
import asyncio
import json
import logging
from typing import Optional, Dict, Any
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse
from twilio.rest import Client
import openai
# Anthropic (Claude) is optional; guard import so app runs without it
try:
    from anthropic import Anthropic
    _ANTHROPIC_AVAILABLE = True
except Exception:
    Anthropic = None  # type: ignore
    _ANTHROPIC_AVAILABLE = False
import httpx
import base64
from pydantic import BaseModel
from dotenv import load_dotenv
import websockets
from elevenlabs import Voice, VoiceSettings, generate, stream
from filevine_integration import FileVineIntegration

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(title="AI Receptionist for Lawyers", version="1.0.0")

# Configuration
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")

# FileVine Configuration
FILEVINE_API_TOKEN = os.getenv("FILEVINE_API_TOKEN")
FILEVINE_BASE_URL = os.getenv("FILEVINE_BASE_URL", "https://api.filevine.io/v2")
FILEVINE_USER_ID = os.getenv("FILEVINE_USER_ID")
FILEVINE_ORG_ID = os.getenv("FILEVINE_ORG_ID")

# Initialize clients
twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
openai_client = openai.OpenAI(api_key=OPENAI_API_KEY)

# Initialize Anthropic client only if available and key provided
anthropic_client = None
if _ANTHROPIC_AVAILABLE and ANTHROPIC_API_KEY:
    try:
        anthropic_client = Anthropic(api_key=ANTHROPIC_API_KEY)
    except Exception:
        anthropic_client = None

# Initialize FileVine integration (disabled for now due to API issues)
filevine_integration = None
logger.info("FileVine integration disabled - API authentication issues")

# Active call sessions
active_sessions: Dict[str, Dict[str, Any]] = {}

class CallSession:
    def __init__(self, call_sid: str):
        self.call_sid = call_sid
        self.conversation_history = []
        self.websocket = None
        self.is_active = True
        
        # Client intake information
        self.caller_name = None
        self.caller_phone = None
        self.caller_email = None
        self.case_type = None
        self.case_description = None
        self.urgency = "medium"
        self.filevine_project_id = None
        
    def add_to_history(self, role: str, content: str):
        self.conversation_history.append({"role": role, "content": content})
        
    def get_context(self) -> str:
        return "\n".join([f"{msg['role']}: {msg['content']}" for msg in self.conversation_history[-10:]])
    
    def has_sufficient_intake_info(self) -> bool:
        """Check if we have enough information for client intake"""
        return all([
            self.caller_name,
            self.caller_phone,
            self.case_type
        ])
    
    def extract_client_info(self, user_input: str):
        """Extract client information from user input"""
        user_lower = user_input.lower()
        
        # Extract name
        if not self.caller_name:
            if "my name is" in user_lower:
                self.caller_name = user_input.split("my name is")[1].strip().split()[0]
            elif "i'm" in user_lower:
                self.caller_name = user_input.split("i'm")[1].strip().split()[0]
        
        # Extract phone
        if not self.caller_phone:
            import re
            phone_match = re.search(r'(\d{3}[-.]?\d{3}[-.]?\d{4})', user_input)
            if phone_match:
                self.caller_phone = phone_match.group(1)
        
        # Extract case type
        if not self.case_type:
            case_types = {
                "personal injury": "personal_injury",
                "car accident": "personal_injury", 
                "divorce": "family_law",
                "custody": "family_law",
                "criminal": "criminal_defense",
                "business": "business_law",
                "real estate": "real_estate",
                "employment": "employment"
            }
            for keyword, case_type in case_types.items():
                if keyword in user_lower:
                    self.case_type = case_type
                    break
        
        # Extract urgency
        if "urgent" in user_lower or "emergency" in user_lower:
            self.urgency = "high"
        elif "not urgent" in user_lower or "routine" in user_lower:
            self.urgency = "low"

@app.post("/webhook/twilio/voice")
async def handle_incoming_call(request: Request):
    """Handle incoming Twilio voice calls"""
    form_data = await request.form()
    call_sid = form_data.get("CallSid")
    from_number = form_data.get("From")
    
    logger.info(f"Incoming call from {from_number}, CallSid: {call_sid}")
    
    # Create call session
    session = CallSession(call_sid)
    active_sessions[call_sid] = session
    
    # Create TwiML response
    response = VoiceResponse()
    
    # Start with a greeting
    response.say("Hello! Thank you for calling Felice Trial Attorneys, Florida's top-rated personal injury law firm. I'm your AI receptionist. We specialize in car accidents, slip and fall, and workers' compensation cases. How can I help you today?")
    
    # Start the streaming session
    response.start().stream(url=f"wss://thermoclinal-censerless-herschel.ngrok-free.dev/stream/{call_sid}")
    
    return Response(content=str(response), media_type="application/xml")

@app.websocket("/stream/{call_sid}")
async def websocket_endpoint(websocket: WebSocket, call_sid: str):
    """WebSocket endpoint for real-time audio streaming"""
    await websocket.accept()
    
    if call_sid not in active_sessions:
        await websocket.close(code=1000, reason="Invalid call session")
        return
    
    session = active_sessions[call_sid]
    session.websocket = websocket
    
    try:
        while session.is_active:
            # Receive audio data from Twilio
            data = await websocket.receive_bytes()
            
            # Process the audio through our pipeline
            await process_audio_pipeline(data, session)
            
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for call {call_sid}")
        session.is_active = False
        if call_sid in active_sessions:
            del active_sessions[call_sid]

async def process_audio_pipeline(audio_data: bytes, session: CallSession):
    """Process audio through the complete pipeline"""
    try:
        # Step 1: Speech-to-Text using Whisper
        transcript = await speech_to_text(audio_data)
        if not transcript:
            return
            
        logger.info(f"Transcribed: {transcript}")
        session.add_to_history("user", transcript)
        
        # Step 2: LLM Brain processing
        response_text = await llm_brain_process(transcript, session)
        if not response_text:
            return
            
        logger.info(f"LLM Response: {response_text}")
        session.add_to_history("assistant", response_text)
        
        # Step 3: Text-to-Speech using ElevenLabs
        audio_response = await text_to_speech(response_text)
        if audio_response:
            # Send audio back through WebSocket
            await session.websocket.send_bytes(audio_response)
            
    except Exception as e:
        logger.error(f"Error in audio pipeline: {e}")

async def speech_to_text(audio_data: bytes) -> Optional[str]:
    """Convert speech to text using OpenAI Whisper"""
    try:
        # Convert audio data to base64 for API
        audio_base64 = base64.b64encode(audio_data).decode('utf-8')
        
        response = await openai_client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_base64,
            response_format="text"
        )
        
        return response.strip() if response else None
        
    except Exception as e:
        logger.error(f"Speech-to-text error: {e}")
        return None

async def llm_brain_process(user_input: str, session: CallSession) -> Optional[str]:
    """Process user input through LLM brain with FileVine integration.

    Uses Claude if ANTHROPIC_API_KEY is present; otherwise falls back to OpenAI GPT-4o.
    Calls are executed in a worker thread to avoid blocking the event loop.
    """
    system_prompt = (
        "You are an AI receptionist for Felice Trial Attorneys, Florida's top-rated personal injury and workers' compensation law firm. "
        "Key information: We specialize in car accidents, truck accidents, slip and fall, wrongful death, traumatic brain injury, spinal cord injury, "
        "workers' compensation, medical malpractice, and more. We serve all of Florida with offices in West Palm Beach. "
        "Our motto: 'We Win or It's Free!' - No fee unless we recover compensation. "
        "Your role: 1) Greet warmly and professionally; 2) Understand their injury/accident; 3) Collect name, phone, email, case details, urgency; "
        "4) Offer FREE consultation; 5) Handle common questions about our services, hours, location; 6) Escalate complex legal questions; "
        "7) Maintain confidentiality. Be concise (<50 words) and ask clarifying questions. "
        "For new clients: collect injury details, accident date, insurance info, urgency. "
        "For existing clients: ask for case number or name to look up status. "
        "Always mention our FREE consultation and 'We Win or It's Free' guarantee. "
        "Office: 3 Harvard Cir, West Palm Beach, FL 33409. Phone: (561) 444-8822."
    )

    conversation_context = session.get_context()
    
    # Check if this is a new client or existing client inquiry
    is_new_client = "new" in user_input.lower() or "first time" in user_input.lower() or "never" in user_input.lower()
    is_case_inquiry = "case" in user_input.lower() or "status" in user_input.lower() or "update" in user_input.lower()
    
    # If we have enough information for a new client intake, process it
    if is_new_client and session.has_sufficient_intake_info():
        await process_new_client_intake(session)
    
    # If this is a case inquiry, try to look up case status
    if is_case_inquiry and session.caller_name:
        await handle_case_inquiry(session)

    try:
        if ANTHROPIC_API_KEY:
            # Prefer Claude if key provided
            def _call_claude():
                resp = anthropic_client.messages.create(
                    model="claude-3-sonnet-20240229",
                    max_tokens=150,
                    system=system_prompt,
                    messages=[
                        {
                            "role": "user",
                            "content": f"Context:\n{conversation_context}\n\nUser: {user_input}",
                        }
                    ],
                )
                if resp and getattr(resp, "content", None):
                    # anthropic returns a list of content blocks
                    block = resp.content[0]
                    text = getattr(block, "text", None) or (block.get("text") if isinstance(block, dict) else None)
                    return text.strip() if text else None
                return None

            return await asyncio.to_thread(_call_claude)

        # Fallback to OpenAI GPT-4o
        def _call_openai():
            resp = openai_client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Context:\n{conversation_context}\n\nUser: {user_input}",
                    },
                ],
                max_tokens=150,
                temperature=0.4,
            )
            if resp and getattr(resp, "choices", None):
                return resp.choices[0].message.content.strip()
            return None

        return await asyncio.to_thread(_call_openai)

    except Exception as e:
        logger.error(f"LLM processing error: {e}")
        return "I’m having trouble right now. Could you please repeat that?"

async def text_to_speech(text: str) -> Optional[bytes]:
    """Convert text to speech using ElevenLabs Realtime API"""
    try:
        # Use ElevenLabs for natural voice synthesis
        audio = generate(
            text=text,
            voice=Voice(
                voice_id="21m00Tcm4TlvDq8ikWAM",  # Default professional voice
                settings=VoiceSettings(
                    stability=0.5,
                    similarity_boost=0.75,
                    style=0.0,
                    use_speaker_boost=True
                )
            ),
            model="eleven_monolingual_v1"
        )
        
        return audio
        
    except Exception as e:
        logger.error(f"Text-to-speech error: {e}")
        return None

@app.post("/webhook/twilio/status")
async def handle_call_status(request: Request):
    """Handle Twilio call status updates"""
    form_data = await request.form()
    call_sid = form_data.get("CallSid")
    call_status = form_data.get("CallStatus")
    
    logger.info(f"Call {call_sid} status: {call_status}")
    
    # Clean up session when call ends
    if call_status in ["completed", "failed", "busy", "no-answer"]:
        if call_sid in active_sessions:
            active_sessions[call_sid].is_active = False
            del active_sessions[call_sid]
    
    return {"status": "ok"}

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "active_sessions": len(active_sessions),
        "services": {
            "twilio": bool(TWILIO_ACCOUNT_SID),
            "openai": bool(OPENAI_API_KEY),
            "anthropic": bool(ANTHROPIC_API_KEY),
            "elevenlabs": bool(ELEVENLABS_API_KEY)
        }
    }

@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "message": "AI Receptionist for Lawyers",
        "version": "1.0.0",
        "endpoints": {
            "webhook": "/webhook/twilio/voice",
            "websocket": "/stream/{call_sid}",
            "status": "/webhook/twilio/status",
            "health": "/health"
        }
    }

# FileVine Integration Functions
async def process_new_client_intake(session: CallSession):
    """Process new client intake and create FileVine project"""
    if not filevine_integration:
        logger.warning("FileVine integration not available")
        return
    
    try:
        # Extract client information from conversation
        session.extract_client_info(session.get_context())
        
        if session.has_sufficient_intake_info():
            call_data = {
                "caller_name": session.caller_name,
                "caller_phone": session.caller_phone,
                "caller_email": session.caller_email,
                "case_type": session.case_type,
                "description": session.case_description or "AI Receptionist Intake",
                "urgency": session.urgency
            }
            
            # Create FileVine project
            result = await filevine_integration.process_new_lead(call_data)
            
            if result:
                session.filevine_project_id = result.get("project_id")
                logger.info(f"Created FileVine project {session.filevine_project_id} for {session.caller_name}")
                
                # Add confirmation to conversation
                session.add_to_history("system", f"FileVine project created: {result.get('project_name')}")
            else:
                logger.error("Failed to create FileVine project")
                session.add_to_history("system", "Failed to create case file. Please contact our office directly.")
                
    except Exception as e:
        logger.error(f"Error processing client intake: {e}")
        session.add_to_history("system", "I'm having trouble processing your information. Please contact our office directly.")

async def handle_case_inquiry(session: CallSession):
    """Handle case status inquiry for existing clients"""
    if not filevine_integration or not session.filevine_project_id:
        logger.warning("FileVine integration not available or no project ID")
        return
    
    try:
        # Get case status from FileVine
        response = await filevine_integration.handle_case_inquiry(session.filevine_project_id, session.get_context())
        
        if response:
            session.add_to_history("assistant", response)
            logger.info(f"Retrieved case status for project {session.filevine_project_id}")
        else:
            session.add_to_history("assistant", "I'm sorry, I couldn't retrieve your case information. Please contact our office directly.")
            
    except Exception as e:
        logger.error(f"Error handling case inquiry: {e}")
        session.add_to_history("assistant", "I'm having trouble accessing your case information. Please contact our office directly.")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
