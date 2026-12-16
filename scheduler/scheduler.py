"""Runs every few minutes via GitHub Actions. Sends due messages from Firestore."""
import os, json, base64, datetime as dt, requests
import firebase_admin
from firebase_admin import credentials, firestore

UID = os.environ["OWNER_UID"]
TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
MY_TG_CHAT = os.environ["MY_TELEGRAM_CHAT_ID"]   # where Viber reminders are sent
APP_URL = os.environ["APP_URL"].rstrip("/")      # your hosted app URL

firebase_admin.initialize_app(credentials.Certificate(json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT"])))
db = firestore.client()

def telegram(chat, text):
    r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", json={"chat_id": chat, "text": text}, timeout=20)
    r.raise_for_status()

def gmail(to, subject, body):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from email.mime.text import MIMEText
    creds = Credentials(None, refresh_token=os.environ["GMAIL_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GMAIL_CLIENT_ID"], client_secret=os.environ["GMAIL_CLIENT_SECRET"])
    msg = MIMEText(body); msg["to"] = to; msg["subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    build("gmail", "v1", credentials=creds).users().messages().send(userId="me", body={"raw": raw}).execute()

now = dt.datetime.now(dt.timezone.utc)
col = db.collection("users").document(UID).collection("messages")
for d in col.where("sendAt", "<=", now).stream():
    m = d.to_dict()
    if m.get("status") != "pending":
        continue
    try:
        if m["platform"] == "telegram":
            telegram(m["to"], m["body"]); status = "sent"
        elif m["platform"] == "gmail":
            gmail(m["to"], m.get("subject", ""), m["body"]); status = "sent"
        elif m["platform"] == "viber":
            telegram(MY_TG_CHAT, f"Viber message due for {m['to']}.\nTap to send: {APP_URL}/#m={d.id}"); status = "reminded"
        d.reference.update({"status": status})
        print("done", d.id, status)
    except Exception as e:
        print("failed", d.id, e); d.reference.update({"status": "failed"})
