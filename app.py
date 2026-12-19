
import os
import json
import base64
import requests
import firebase_admin

from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import quote
from flask import Flask, request, jsonify, send_from_directory
from firebase_admin import credentials, auth, firestore

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
IMAGE_LIMIT = 10
TIMEZONE = ZoneInfo("America/Sao_Paulo")

SYSTEM_PROMPT = (
    "Você é o J.A.R.V.I.S, um assistente de inteligência artificial avançado, "
    "direto, preciso e útil. Responda em português do Brasil com clareza e objetividade. "
    "Use títulos, listas e blocos de código quando ajudarem. "
    "Quando o usuário pedir uma imagem, explique que existe uma ferramenta própria "
    "de geração de imagens disponível no JARVIS."
)

# FIREBASE ADMIN
try:
    if not firebase_admin._apps:
        service_account_json = os.getenv(
            "FIREBASE_SERVICE_ACCOUNT_JSON", ""
        ).strip()
print("TESTE FIREBASE:", bool(service_account_json))
print("PROJECT ID:", os.getenv("FIREBASE_PROJECT_ID"))
        if not service_account_json:
            raise RuntimeError("Credencial Firebase não configurada.")

        service_account = json.loads(service_account_json)
        cred = credentials.Certificate(service_account)

        firebase_admin.initialize_app(
            cred,
            {"projectId": os.getenv("FIREBASE_PROJECT_ID")}
        )

    db = firestore.client()
    FIREBASE_READY = True
    print("FIREBASE CONECTADO")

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


def today_key():
    return datetime.now(TIMEZONE).strftime("%Y-%m-%d")


def get_usage_ref(uid):
    return db.collection("image_usage").document(
        f"{uid}_{today_key()}"
    )


def reserve_image(uid):
    ref = get_usage_ref(uid)
    transaction = db.transaction()

    @firestore.transactional
    def reserve(transaction):
        snapshot = ref.get(transaction=transaction)
        count = snapshot.to_dict().get("count", 0) if snapshot.exists else 0

        if count >= IMAGE_LIMIT:
            return False, count

        new_count = count + 1

        transaction.set(ref, {
            "uid": uid,
            "date": today_key(),
            "count": new_count
        }, merge=True)

        return True, new_count

    return reserve(transaction)


def rollback_image(uid):
    ref = get_usage_ref(uid)
    transaction = db.transaction()

    @firestore.transactional
    def rollback(transaction):
        snapshot = ref.get(transaction=transaction)
        count = snapshot.to_dict().get("count", 0) if snapshot.exists else 0

        transaction.set(ref, {
            "uid": uid,
            "date": today_key(),
            "count": max(0, count - 1)
        }, merge=True)

    rollback(transaction)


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

    try:
        doc = get_usage_ref(user["uid"]).get()
        used = doc.to_dict().get("count", 0) if doc.exists else 0

        return jsonify({
            "used": used,
            "limit": IMAGE_LIMIT,
            "remaining": max(0, IMAGE_LIMIT - used),
            "date": today_key()
        })

    except Exception as error:
        print("ERRO IMAGE USAGE:", str(error))
        return jsonify({"error": "Não foi possível consultar o limite."}), 500


@app.post("/api/generate-image")
def generate_image():
    user, error = get_authenticated_user()

    if error:
        return jsonify({"error": error}), 401

    body = request.get_json(silent=True) or {}
    prompt = body.get("prompt", "")

    if not isinstance(prompt, str) or not prompt.strip():
        return jsonify({"error": "Descreva a imagem que deseja criar."}), 400

    prompt = prompt.strip()[:1000]

    try:
        reserved, count = reserve_image(user["uid"])

        if not reserved:
            return jsonify({
                "error": "Você atingiu o limite de 10 imagens hoje.",
                "remaining": 0
            }), 429

    except Exception as error:
        print("ERRO AO RESERVAR IMAGEM:", str(error))
        return jsonify({"error": "Não foi possível verificar seu limite."}), 500

    try:
        image_url = (
            "https://image.pollinations.ai/prompt/" + quote(prompt)
        )

        response = requests.get(
            image_url,
            params={
                "width": 768,
                "height": 768,
                "nologo": "true"
            },
            timeout=120
        )

        content_type = response.headers.get("Content-Type", "")

        if response.status_code != 200 or not content_type.startswith("image/"):
            raise RuntimeError(
                f"Provedor de imagens retornou HTTP {response.status_code}"
            )

        if len(response.content) > 8 * 1024 * 1024:
            raise RuntimeError("Imagem maior que o limite permitido.")

        encoded = base64.b64encode(response.content).decode("ascii")

        return jsonify({
            "success": True,
            "image": encoded,
            "mime_type": content_type,
            "prompt": prompt,
            "used": count,
            "limit": IMAGE_LIMIT,
            "remaining": max(0, IMAGE_LIMIT - count)
        })

    except Exception as error:
        print("ERRO GERAÇÃO:", str(error))

        try:
            rollback_image(user["uid"])
        except Exception as rollback_error:
            print("ERRO AO DEVOLVER CRÉDITO:", str(rollback_error))

        return jsonify({
            "error": "Não foi possível gerar a imagem. Tente novamente."
        }), 502


@app.post("/api/chat")
def chat():
    user, error = get_authenticated_user()

    if error:
        return jsonify({"error": error}), 401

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
