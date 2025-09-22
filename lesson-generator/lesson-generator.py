from dotenv import load_dotenv
import os
from google import genai
from google.genai import types
from google.cloud import texttospeech_v1
from google.cloud import firestore
from datetime import datetime,timezone
from fastapi import FastAPI, Request
import re
import json
import uuid
import time
import base64

load_dotenv()
genai_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
texttospeech_client = texttospeech_v1.TextToSpeechLongAudioSynthesizeClient()
db = firestore.Client(project=os.getenv("GOOGLE_CLOUD_PROJECT"))
app = FastAPI()

lesson_schema = {
    "type": "object",
    "properties": {
        "title": {"type":"string"},
        "text": {"type":"string"},
        "language": {"type":"string"}
    },
    "required": ["title","text","language"]
}

@app.post("/pubsub")
async def pubsub_push(request: Request):
    envelope = await request.json()
    
    if not envelope or "message" not in envelope:
        return {
            "status": "failure",
            "error": "No envelope or message not in envelope"
        }
    
    message = envelope["message"]
    data = base64.b64decode(message["data"]).decode("utf-8")
    payload = json.loads(data)
    
    lesson_id = payload.get("lesson_id")
    user_id = payload.get("user_id")
    prompt = payload.get("prompt")
    voice_gender = payload.get("gender") or "female"
    desired_length = payload.get("desired_length")
    
    if not prompt or not user_id or not lesson_id:
        return {
            "status": "failure",
            "error": "Missing request values"
        } 
    
    lessonObj = create_lesson(prompt)
    if lessonObj and lessonObj["status"]:
        lessonObj["gender"] = voice_gender
        audio_uri = synthesize_text(lessonObj)
        
        if not audio_uri:
            return {
            "status": "failure",
            "error": "Failed to create audio uri"
            }
        
        properly_saved = update_lesson_with_audio(lesson_id,audio_uri,lessonObj["text"])
        
        return {
            "status": "complete" if properly_saved else "failure"
        }
            
    else:
        return {
            "status": "failure",
            "error": "Failed to create lesson object"
        }



def clean_text(text: str) -> str:
    return re.sub(r'[*_`#]', '', text)

def create_lesson(prompt: str):
    initial_prompt = """You are an assistant that generates calm, soothing lessons or stories designed for people to listen to while they fall asleep. 
    Always interpret the user’s request as the topic you must create content about. 
    Write in a gentle, slow-paced, and reassuring tone that is easy to follow without requiring full attention. 
    Your goal is to create relaxing but informative content that helps the listener absorb knowledge in a restful state.
    Always return JSON with three fields:
    - "title": title summarizing the lesson content
    - "text": the generated lesson
    - "language": the language code of the lesson text (e.g. "en-US", "ja-JP", "es-ES").
    """
    response = genai_client.models.generate_content(
        model=os.getenv("GEMINI_MODEL"), 
        contents=initial_prompt + prompt,
        config= types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=lesson_schema,
            max_output_tokens = 4000,
        )
    )
    lesson = json.loads(response.text)
    lesson["status"] = "success"
    lesson["text"] = clean_text(lesson["text"])
    return lesson

def synthesize_text(lesson):
    
    synthesis_input = texttospeech_v1.SynthesisInput(text=lesson["text"])
    voice = texttospeech_v1.VoiceSelectionParams(
        language_code=lesson["language"], 
        ssml_gender=texttospeech_v1.SsmlVoiceGender.MALE if lesson["gender"] == "male" else texttospeech_v1.SsmlVoiceGender.FEMALE,
        name = lesson["language"] + "-Chirp3-HD-Algenib"
    )
    audio_config = texttospeech_v1.AudioConfig(
        audio_encoding=texttospeech_v1.AudioEncoding.LINEAR16
    )
    
    filename = "audio_"+ str(int(time.time())) + "_" + str(uuid.uuid4().hex) + ".wav"
    output_gcs_uri = "gs://sleep-and-learn-lesson-audios/" + filename
    
    request = texttospeech_v1.SynthesizeLongAudioRequest(
        parent="projects/sleep-and-learn/locations/global",
        input=synthesis_input,
        voice=voice,
        audio_config=audio_config,
        output_gcs_uri=output_gcs_uri
    )
    
    operation = texttospeech_client.synthesize_long_audio(request=request)
    try:
        response = operation.result(timeout=3600)
        return output_gcs_uri
    except Exception as e:
        print(str(e))
        return ""

def update_lesson_with_audio(lesson_id: str, audio_uri: str, text:str):
    lesson_ref = db.collection("lessons").document(lesson_id)
    lesson_doc = lesson_ref.get()
    if not lesson_doc.exists:
        return False
    lesson_ref.update({
        "status": "complete",
        "audio_uri": audio_uri,
        "text": text,
        "updated_at": datetime.now(timezone.utc).isoformat()
    })
    return True