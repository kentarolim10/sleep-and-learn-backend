import time
from fastapi import FastAPI
from pydantic import BaseModel
from google.cloud import firestore
import uuid
from datetime import datetime, timezone
from dotenv import load_dotenv
import os
from google.cloud import pubsub_v1
import json

load_dotenv()
app = FastAPI()
db = firestore.Client(project=os.getenv("GOOGLE_CLOUD_PROJECT"))
publisher = pubsub_v1.PublisherClient()
topic_path = publisher.topic_path(os.getenv("GOOGLE_CLOUD_PROJECT"),os.getenv("PUBSUB_TOPIC"))

class LessonRequest(BaseModel):
    prompt: str
    desired_length: int
    voice: str = "en-US-Chirp3-HD-Algenib"
    gender: str = "female"

@app.post("/lessons")
def create_lesson(request: LessonRequest):
    try:
        lesson_id = "lesson_"+ str(int(time.time())) + "_" + str(uuid.uuid4().hex)
        lesson_doc = {
            "user_id": "testUser",
            "prompt": request.prompt,
            "voice": request.voice,
            "gender": request.gender,
            "desired_length": request.desired_length,
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "public": True
        }
        db.collection("lessons").document(lesson_id).set(lesson_doc)
        
        payload = {
            "lesson_id": lesson_id,
            "user_id": "testUser",
            "prompt": request.prompt,
            "voice_gender": request.gender,
            "desired_length": request.desired_length,
            "voice": request.voice
        }
        data = json.dumps(payload).encode("utf-8")
        future = publisher.publish(topic_path,data=data)
        message_id = future.result()
        
        return {
            "lesson_id":lesson_id, 
            "status": "pending",
            "pubsub_message_id": message_id
        }
    except Exception as e:
        return {
            "status": "failure",
            "error": str(e)
        }

@app.get("/lessons/{lesson_id}")
def get_lesson(lesson_id: str):
    doc = db.collection("lessons").document(lesson_id).get()
    if not doc.exists:
        return {
            "status": "failure",
            "error": "Lesson not found"
        }
    return {
        "status": "success",
        "lesson": doc.to_dict()
    }