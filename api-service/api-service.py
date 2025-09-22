import time
from fastapi import FastAPI
from pydantic import BaseModel
from google.cloud import firestore
import uuid
from datetime import datetime, timezone
from dotenv import load_dotenv
import os

import google.auth
creds, project = google.auth.default()
print("Using project:", project)
print("Credentials type:", type(creds))
print("Service account email:", getattr(creds, "service_account_email", "user credentials"))


load_dotenv()
app = FastAPI()
db = firestore.Client(project=os.getenv("GOOGLE_CLOUD_PROJECT"))

class LessonRequest(BaseModel):
    prompt: str
    desired_length: int
    voice: str = "en-US-Chirp3-HD-Algenib"
    gender: str = "female"

@app.post("/lessons")
def create_lesson(request: LessonRequest):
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
    return {
        "lesson_id":lesson_id, 
        "status": "pending"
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