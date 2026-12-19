
import os
import json
import base64
import requests

from datetime import datetime, timezone, timedelta
from urllib.parse import quote

from flask import Flask, request, jsonify, send_from_directory
import firebase_admin
from firebase_admin import credentials, auth, firestore

# ==========================================
# CONFIGURAÇÕES
# ==========================================

app = Flask(__name__, static_folder=None)

PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL", "gemini-2.5-flash"
).strip()

IMAGE_LIMIT = 10
BRASIL_TZ = timezone(timedelta(hours=-3))

db = None
FIREBASE_READY = False
FIREBASE_ERROR = None

# ==========================================
# FIREBASE
# ==========================================

try:
    service_json = os.getenv(
        "FIREBASE_SERVICE_ACCOUNT_JSON", ""
    ).strip()

    service_base64 = os.getenv(
        "FIREBASE_SERVICE_ACCOUNT_BASE64", ""
    ).strip()

    if service_base64:
        service_json = base64.b64decode(
            service_base64
        ).decode("utf-8")

    if not service_json:
        raise ValueError("Credencial Firebase não encontrada.")

    service_account = json.loads(service_json)

    if not PROJECT_ID:
        PROJECT_ID = service_account.get("project_id", "")

    if service_account.get("project_id") != PROJECT_ID:
        raise ValueError("Projeto Firebase não corresponde à credencial.")

    if not firebase_admin._apps:
        cred = credentials.Certificate(service_account)
        firebase_admin.initialize_app(
            cred,
            {"projectId": PROJECT_ID}
        )

    db = firestore.client()
    FIREBASE_READY = True
    print("FIREBASE CONECTADO")

except Exception as e:
    FIREBASE_ERROR = str(e)
    print("ERRO FIREBASE:", FIREBASE_ERROR)


# ==========================================
# ARQUIVOS DO SITE
# ==========================================

@app.route("/")
def home():
    return send_from_directory(
        app.root_path,
        "index.html"
    )


@app.route("/static/<path:filename>")
def static_files(filename):
    allowed = {
        "app.js",
        "style.css",
        "manifest.json"
    }

    if filename not in allowed:
        return "Arquivo não encontrado", 404

    return send_from_directory(
        app.root_path,
        filename
    )


# Compatibilidade com referências sem /static/
@app.route("/app.js")
def app_js():
    return send_from_directory(app.root_path, "app.js")


@app.route("/style.css")
def style_css():
    return send_from_directory(app.root_path, "style.css")


@app.route("/manifest.json")
def manifest():
    return send_from_directory(app.root_path, "manifest.json")


# ==========================================
# AUTENTICAÇÃO
# ==========================================

def get_authenticated_user():
    header = request.headers.get("Authorization", "")

    if not header.startswith("Bearer "):
        return None

    token = header.split(" ", 1)[1].strip()

    if not token or not FIREBASE_READY:
        return None

    try:
        decoded = auth.verify_id_token(token)
        return decoded.get("uid")

    except Exception as e:
        print("ERRO AUTENTICAÇÃO:", str(e))
        return None


# ==========================================
# LIMITE DE IMAGENS
# ==========================================

def today_key():
    return datetime.now(BRASIL_TZ).strftime("%Y-%m-%d")


def usage_reference(uid):
    return db.collection("image_usage").document(
        f"{uid}_{today_key()}"
    )


def get_image_usage(uid):
    snapshot = usage_reference(uid).get()

    if not snapshot.exists:
        return 0

    return int(
        (snapshot.to_dict() or {}).get("count", 0)
    )


def reserve_image(uid):
    """Reserva uma imagem de forma atômica para evitar ultrapassar o limite."""
    reference = usage_reference(uid)
    transaction = db.transaction()

    @firestore.transactional
    def apply_reservation(transaction):
        snapshot = reference.get(transaction=transaction)
        data = snapshot.to_dict() if snapshot.exists else {}
        count = int(data.get("count", 0))

        if count >= IMAGE_LIMIT:
            return False, count

        new_count = count + 1
        transaction.set(reference, {
            "uid": uid,
            "date": today_key(),
            "count": new_count,
            "updated_at": firestore.SERVER_TIMESTAMP
        }, merge=True)
        return True, new_count

    return apply_reservation(transaction)

def rollback_image(uid):
    try:
        reference = usage_reference(uid)
        snapshot = reference.get()

        if not snapshot.exists:
            return

        data = snapshot.to_dict() or {}
        count = int(data.get("count", 0))

        reference.set({
            "uid": uid,
            "date": today_key(),
            "count": max(0, count - 1),
            "updated_at": firestore.SERVER_TIMESTAMP
        }, merge=True)

    except Exception as e:
        print("ERRO DEVOLVER LIMITE:", str(e))


# ==========================================
# STATUS
# ==========================================

@app.route("/api/status")
def status():
    return jsonify({
        "online": True,
        "firebase": FIREBASE_READY,
        "chat": bool(GEMINI_API_KEY),
        "image_generation": True,
        "image_limit": IMAGE_LIMIT,
        "firebase_error": FIREBASE_ERROR
    })


# ==========================================
# VERIFICAR LOGIN
# ==========================================

@app.route("/api/auth-check")
def auth_check():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({
            "authenticated": False
        }), 401

    return jsonify({
        "authenticated": True,
        "uid": uid
    })


# ==========================================
# USO DE IMAGENS
# ==========================================

@app.route("/api/image-usage")
def image_usage():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({
            "error": "Usuário não autenticado."
        }), 401

    if not FIREBASE_READY:
        return jsonify({
            "error": "Firebase indisponível."
        }), 503

    try:
        used = get_image_usage(uid)

        return jsonify({
            "used": used,
            "limit": IMAGE_LIMIT,
            "remaining": max(0, IMAGE_LIMIT - used)
        })

    except Exception as e:
        print("ERRO IMAGE USAGE:", str(e))

        return jsonify({
            "error": "Não foi possível verificar seu limite."
        }), 500


# ==========================================
# GERAR IMAGEM
# ==========================================

@app.route("/api/generate-image", methods=["POST"])
def generate_image():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({
            "error": "Faça login para gerar imagens."
        }), 401

    if not FIREBASE_READY:
        return jsonify({
            "error": "Firebase indisponível."
        }), 503

    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()

    if not prompt:
        return jsonify({
            "error": "Digite uma descrição."
        }), 400

    if len(prompt) > 1000:
        return jsonify({
            "error": "Descrição muito longa."
        }), 400

    reserved = False

    try:
        allowed, used = reserve_image(uid)

        if not allowed:
            return jsonify({
                "error": "Limite diário de imagens atingido.",
                "used": used,
                "limit": IMAGE_LIMIT,
                "remaining": 0
            }), 429

        reserved = True

        image_url = (
            "https://image.pollinations.ai/prompt/"
            + quote(prompt, safe="")
            + "?width=768&height=768&nologo=true"
        )

        response = requests.get(
            image_url,
            timeout=120,
            headers={"User-Agent": "JARVIS-IA/1.0"}
        )

        response.raise_for_status()

        mime_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if not mime_type.startswith("image/"):
            raise ValueError("Resposta não contém uma imagem.")

        encoded = base64.b64encode(
            response.content
        ).decode("utf-8")

        return jsonify({
            "success": True,
            "image": encoded,
            "mime_type": mime_type,
            "used": used,
            "limit": IMAGE_LIMIT,
            "remaining": max(0, IMAGE_LIMIT - used)
        })

    except Exception as e:
        print("ERRO GERAR IMAGEM:", str(e))

        if reserved:
            rollback_image(uid)

        return jsonify({
            "error": "O serviço de imagens falhou. Tente novamente em instantes.",
            "detail": str(e)[:300]
        }), 502


# ==========================================
# CHAT GEMINI
# ==========================================

@app.route("/api/chat", methods=["POST"])
def chat():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({
            "error": "Faça login para conversar."
        }), 401

    if not GEMINI_API_KEY:
        return jsonify({
            "error": "Chave Gemini não configurada."
        }), 503

    data = request.get_json(silent=True) or {}

    message = str(data.get("message", "")).strip()

    if not message:
        return jsonify({
            "error": "Digite uma mensagem."
        }), 400

    history = data.get("history", [])
    if not isinstance(history, list):
        history = []

    contents = []

    for item in history[-12:]:
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        text_value = item.get("text", item.get("content", ""))
        if role == "assistant":
            role = "model"

        if role not in ("user", "model"):
            continue

        if not isinstance(text_value, str):
            continue

        if text_value.strip():
            contents.append({
                "role": role,
                "parts": [{
                    "text": text_value[:5000]
                }]
            })

    contents.append({
        "role": "user",
        "parts": [{
            "text": message[:5000]
        }]
    })

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + GEMINI_MODEL
        + ":generateContent?key="
        + GEMINI_API_KEY
    )

    payload = {
        "system_instruction": {
            "parts": [{
                "text": (
                    "Você é JARVIS, um assistente de inteligência "
                    "artificial em português brasileiro. Seja "
                    "inteligente, educado, objetivo e útil. "
                    "Responda claramente e não invente informações."
                )
            }]
        },
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 2048
        }
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=90
        )

        if not response.ok:
            print(
                "ERRO GEMINI:",
                response.status_code,
                response.text[:1500]
            )

            return jsonify({
                "error": "A IA não conseguiu responder."
            }), 502

        result = response.json()

        answer = (
            result.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )

        if not answer:
            raise ValueError("Resposta vazia do Gemini.")

        return jsonify({
            "success": True,
            "response": answer
        })

    except Exception as e:
        print("ERRO CHAT:", str(e))

        return jsonify({
            "error": "Erro ao conversar com o JARVIS."
        }), 500


# ==========================================
# EXECUÇÃO
# ==========================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=False
    )
