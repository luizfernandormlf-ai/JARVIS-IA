
import os
import json
import requests
import firebase_admin

from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Flask, request, jsonify, send_from_directory
from firebase_admin import credentials, auth, firestore

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

SYSTEM_PROMPT = (
    "Você é o J.A.R.V.I.S, um assistente de inteligência artificial avançado, "
    "direto, preciso e útil. Responda em português do Brasil com clareza e objetividade. "
    "Use títulos, listas e blocos de código quando ajudarem."
)

# Firebase Admin SDK
try:
    if not firebase_admin._apps:
        service_account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
        print("FIREBASE VAR PRESENTE:", bool(service_account_json))

        if service_account_json:
            service_account = json.loads(service_account_json)
            cred = credentials.Certificate(service_account)
            firebase_admin.initialize_app(
                cred,
                {"projectId": os.getenv("FIREBASE_PROJECT_ID")}
            )
        else:
            raise RuntimeError("Credencial Firebase não configurada.")

    db = firestore.client()
    FIREBASE_READY = True

except Exception as error:
    print("ERRO FIREBASE:", str(error))
    FIREBASE_READY = False
    db = None


def get_authenticated_user():
    if not FIREBASE_READY:
        return None, "Firebase não está configurado no servidor."

    header = request.headers.get("Authorization", "")

    if not header.startswith("Bearer "):
        return None, "Faça login com Google para continuar."

    token = header.split(" ", 1)[1].strip()

    try:
        decoded = auth.verify_id_token(token)
        return decoded, None
    except Exception:
        return None, "Login inválido ou expirado."


@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/static/<path:filename>")
def static_files(filename):
    allowed = {"style.css", "app.js", "manifest.json"}

    if filename not in allowed:
        return jsonify({"error": "Arquivo não encontrado."}), 404

    return send_from_directory(BASE_DIR, filename)


@app.get("/api/auth-check")
def auth_check():
    user, error = get_authenticated_user()

    if error:
        return jsonify({"error": error}), 401

    return jsonify({
        "authenticated": True,
        "uid": user["uid"],
        "email": user.get("email", ""),
        "name": user.get("name", "")
    })


@app.get("/api/image-usage")
def image_usage():
    user, error = get_authenticated_user()

    if error:
        return jsonify({"error": error}), 401

    today = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%d")
    uid = user["uid"]

    try:
        doc = db.collection("image_usage").document(f"{uid}_{today}").get()
        used = doc.to_dict().get("count", 0) if doc.exists else 0

        return jsonify({
            "used": used,
            "limit": 10,
            "remaining": max(0, 10 - used),
            "date": today
        })

    except Exception:
        return jsonify({"error": "Não foi possível consultar o limite."}), 500


@app.post("/api/chat")
def chat():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        return jsonify({
            "error": "O administrador ainda não configurou a chave Gemini."
        }), 503

    body = request.get_json(silent=True) or {}
    messages = body.get("messages", [])

    if not isinstance(messages, list) or not messages:
        return jsonify({"error": "Envie uma mensagem para começar."}), 400

    contents = []

    for item in messages[-12:]:
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        content = item.get("content")

        if role not in ("user", "assistant") or not isinstance(content, str):
            continue

        content = content.strip()[:12000]

        if content:
            contents.append({
                "role": "model" if role == "assistant" else "user",
                "parts": [{"text": content}]
            })

    if not contents or contents[-1]["role"] != "user":
        return jsonify({
            "error": "A última mensagem precisa ser do usuário."
        }), 400

    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.45,
            "maxOutputTokens": 2048
        }
    }

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{MODEL}:generateContent"
    )

    try:
        response = requests.post(
            url,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key
            },
            json=payload,
            timeout=75
        )

        if response.status_code != 200:
            try:
                detail = response.json().get("error", {}).get(
                    "message", response.text[:400]
                )
            except Exception:
                detail = response.text[:400]

            return jsonify({
                "error": f"Gemini HTTP {response.status_code}: {detail}"
            }), 502

        data = response.json()
        parts = data.get("candidates", [{}])[0].get(
            "content", {}
        ).get("parts", [])

        answer = "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict)
        )

        if not answer:
            return jsonify({
                "error": "O Gemini não retornou texto. Tente novamente."
            }), 502

        return jsonify({"reply": answer})

    except requests.Timeout:
        return jsonify({
            "error": "O Gemini demorou demais para responder."
        }), 504

    except requests.RequestException:
        return jsonify({
            "error": "Falha de conexão com o Gemini."
        }), 502


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=False
    )
