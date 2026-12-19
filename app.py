
import os
import json
import base64
import requests
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

from flask import Flask, request, jsonify
import firebase_admin
from firebase_admin import credentials, auth, firestore

# ==================================================
# CONFIGURAÇÕES
# ==================================================

app = Flask(__name__)

PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

IMAGE_LIMIT = 10
BRASIL_TZ = timezone(timedelta(hours=-3))

db = None
FIREBASE_READY = False
FIREBASE_ERROR = None

# ==================================================
# CONEXÃO FIREBASE
# ==================================================

try:
    service_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    service_base64 = os.getenv("FIREBASE_SERVICE_ACCOUNT_BASE64", "").strip()

    if service_base64:
        service_json = base64.b64decode(service_base64).decode("utf-8")

    if not service_json:
        raise ValueError("Credencial Firebase não encontrada.")

    service_account = json.loads(service_json)

    if not PROJECT_ID:
        PROJECT_ID = service_account.get("project_id", "")

    if service_account.get("project_id") != PROJECT_ID:
        raise ValueError("FIREBASE_PROJECT_ID não corresponde à credencial.")

    if not firebase_admin._apps:
        cred = credentials.Certificate(service_account)
        firebase_admin.initialize_app(
            cred,
            {"projectId": PROJECT_ID}
        )

    db = firestore.client()
    FIREBASE_READY = True
    print("FIREBASE CONECTADO COM SUCESSO")

except Exception as e:
    FIREBASE_ERROR = str(e)
    print("ERRO FIREBASE:", FIREBASE_ERROR)


# ==================================================
# AUTENTICAÇÃO
# ==================================================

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
        print("ERRO DE AUTENTICAÇÃO:", str(e))
        return None


# ==================================================
# CONTROLE DE USO DE IMAGENS
# ==================================================

def today_key():
    return datetime.now(BRASIL_TZ).strftime("%Y-%m-%d")


def usage_reference(uid):
    return db.collection("image_usage").document(
        f"{uid}_{today_key()}"
    )


def get_image_usage(uid):
    reference = usage_reference(uid)
    snapshot = reference.get()

    if not snapshot.exists:
        return 0

    data = snapshot.to_dict() or {}
    return int(data.get("count", 0))


def reserve_image(uid):
    """
    Reserva uma imagem antes de iniciar a geração.
    Usa leitura e gravação simples para evitar o erro
    de transação que estava ocorrendo.
    """

    reference = usage_reference(uid)

    try:
        snapshot = reference.get()
        data = snapshot.to_dict() if snapshot.exists else {}
        count = int(data.get("count", 0))

        if count >= IMAGE_LIMIT:
            return False, count

        new_count = count + 1

        reference.set({
            "uid": uid,
            "date": today_key(),
            "count": new_count,
            "updated_at": firestore.SERVER_TIMESTAMP
        }, merge=True)

        return True, new_count

    except Exception as e:
        print("ERRO AO RESERVAR IMAGEM:", str(e))
        raise


def rollback_image(uid):
    """
    Devolve uma tentativa ao usuário caso a geração falhe.
    """

    reference = usage_reference(uid)

    try:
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
        print("ERRO AO DEVOLVER LIMITE:", str(e))


# ==================================================
# STATUS DO SISTEMA
# ==================================================

@app.route("/api/status", methods=["GET"])
def status():
    return jsonify({
        "online": True,
        "firebase": FIREBASE_READY,
        "chat": bool(GEMINI_API_KEY),
        "image_generation": True,
        "image_limit": IMAGE_LIMIT,
        "firebase_error": FIREBASE_ERROR
    })


# ==================================================
# VERIFICAR AUTENTICAÇÃO
# ==================================================

@app.route("/api/auth-check", methods=["GET"])
def auth_check():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({"authenticated": False}), 401

    return jsonify({
        "authenticated": True,
        "uid": uid
    })


# ==================================================
# CONSULTAR LIMITE DE IMAGENS
# ==================================================

@app.route("/api/image-usage", methods=["GET"])
def image_usage():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({
            "error": "Usuário não autenticado."
        }), 401

    if not FIREBASE_READY:
        return jsonify({
            "error": "Firebase não está conectado."
        }), 503

    try:
        used = get_image_usage(uid)

        return jsonify({
            "used": used,
            "limit": IMAGE_LIMIT,
            "remaining": max(0, IMAGE_LIMIT - used)
        })

    except Exception as e:
        print("ERRO AO CONSULTAR LIMITE:", str(e))
        return jsonify({
            "error": "Não foi possível verificar seu limite."
        }), 500


# ==================================================
# GERAR IMAGEM
# ==================================================

@app.route("/api/generate-image", methods=["POST"])
def generate_image():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({
            "error": "Faça login para gerar imagens."
        }), 401

    if not FIREBASE_READY:
        return jsonify({
            "error": "Firebase não está conectado."
        }), 503

    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()

    if not prompt:
        return jsonify({
            "error": "Digite uma descrição para a imagem."
        }), 400

    if len(prompt) > 1000:
        return jsonify({
            "error": "A descrição deve ter no máximo 1000 caracteres."
        }), 400

    reserved = False

    try:
        allowed, used = reserve_image(uid)

        if not allowed:
            return jsonify({
                "error": "Você atingiu o limite diário de imagens.",
                "used": used,
                "limit": IMAGE_LIMIT,
                "remaining": 0
            }), 429

        reserved = True

        encoded_prompt = quote(prompt, safe="")
        image_url = (
            "https://image.pollinations.ai/prompt/"
            + encoded_prompt
            + "?width=768&height=768&nologo=true"
        )

        response = requests.get(
            image_url,
            timeout=120,
            headers={"User-Agent": "JARVIS-IA/1.0"}
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if not content_type.startswith("image/"):
            raise ValueError("O serviço não retornou uma imagem válida.")

        image_base64 = base64.b64encode(
            response.content
        ).decode("utf-8")

        return jsonify({
            "success": True,
            "image": image_base64,
            "mime_type": content_type,
            "used": used,
            "limit": IMAGE_LIMIT,
            "remaining": max(0, IMAGE_LIMIT - used)
        })

    except Exception as e:
        print("ERRO AO GERAR IMAGEM:", str(e))

        if reserved:
            rollback_image(uid)

        return jsonify({
            "error": "Não foi possível gerar a imagem. Tente novamente."
        }), 502


# ==================================================
# CHAT COM GEMINI
# ==================================================

@app.route("/api/chat", methods=["POST"])
def chat():
    uid = get_authenticated_user()

    if not uid:
        return jsonify({
            "error": "Faça login para conversar com o JARVIS."
        }), 401

    if not GEMINI_API_KEY:
        return jsonify({
            "error": "A chave da IA não está configurada."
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
        text = item.get("text", "")

        if role not in ("user", "model"):
            continue

        if not isinstance(text, str) or not text.strip():
            continue

        contents.append({
            "role": role,
            "parts": [{"text": text[:5000]}]
        })

    contents.append({
        "role": "user",
        "parts": [{"text": message[:5000]}]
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
                    "Você é JARVIS, um assistente de inteligência artificial "
                    "em português brasileiro. Seja inteligente, educado, "
                    "objetivo e útil. Responda de maneira clara e natural. "
                    "Não invente informações."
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
                "error": "A IA não conseguiu responder agora."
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


# ==================================================
# PÁGINA INICIAL
# ==================================================

@app.route("/", methods=["GET"])
def home():
    return """
    <html>
        <head>
            <meta charset="UTF-8">
            <title>JARVIS IA</title>
        </head>
        <body>
            <h1>JARVIS IA está online.</h1>
            <p>Servidor funcionando.</p>
        </body>
    </html>
    """


# ==================================================
# INICIALIZAÇÃO
# ==================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=False
    )
