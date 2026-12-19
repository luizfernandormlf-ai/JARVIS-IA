import os
import json
import base64
import logging
import threading
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

import requests
from flask import Flask, request, jsonify, send_from_directory
import firebase_admin
from firebase_admin import credentials, auth, firestore

# ============================================================
# J.A.R.V.I.S AI STUDIO - backend
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()
IMAGE_LIMIT = 10
BRASIL_TZ = timezone(timedelta(hours=-3))

# O Render está configurado com --workers 1. O lock serializa as gerações
# entre as threads desse processo e elimina a transação Firestore problemática.
IMAGE_GENERATION_LOCK = threading.Lock()

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("jarvis")

db = None
FIREBASE_READY = False
FIREBASE_ERROR = None

# ============================================================
# FIREBASE ADMIN
# ============================================================

try:
    service_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    service_base64 = os.getenv("FIREBASE_SERVICE_ACCOUNT_BASE64", "").strip()

    if service_base64:
        service_json = base64.b64decode(service_base64, validate=True).decode("utf-8")

    if not service_json:
        raise ValueError("Credencial Firebase não encontrada no ambiente do Render.")

    service_account = json.loads(service_json)
    credential_project = str(service_account.get("project_id", "")).strip()
    if not PROJECT_ID:
        PROJECT_ID = credential_project
    if not credential_project or credential_project != PROJECT_ID:
        raise ValueError("FIREBASE_PROJECT_ID não corresponde ao projeto da credencial.")

    if not firebase_admin._apps:
        firebase_admin.initialize_app(
            credentials.Certificate(service_account),
            {"projectId": PROJECT_ID},
        )

    db = firestore.client()
    FIREBASE_READY = True
    logger.info("Firebase Admin inicializado para o projeto %s", PROJECT_ID)
except Exception as exc:
    FIREBASE_ERROR = str(exc)
    logger.exception("Falha ao inicializar Firebase Admin")

# ============================================================
# STATIC FILES
# ============================================================

@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/static/<path:filename>")
def static_files(filename):
    allowed = {"app.js", "style.css", "manifest.json"}
    if filename not in allowed:
        return jsonify({"error": "Arquivo não encontrado."}), 404
    return send_from_directory(BASE_DIR, filename)


@app.get("/app.js")
def app_js():
    return send_from_directory(BASE_DIR, "app.js")


@app.get("/style.css")
def style_css():
    return send_from_directory(BASE_DIR, "style.css")


@app.get("/manifest.json")
def manifest():
    return send_from_directory(BASE_DIR, "manifest.json")

# ============================================================
# AUTH
# ============================================================

def get_authenticated_user():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer ") or not FIREBASE_READY:
        return None
    token = header.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        decoded = auth.verify_id_token(token)
        return decoded.get("uid")
    except Exception:
        logger.exception("Falha ao validar token Firebase")
        return None


def auth_required_uid():
    uid = get_authenticated_user()
    if not uid:
        return None, (jsonify({"error": "Sessão inválida. Entre novamente com Google."}), 401)
    return uid, None

# ============================================================
# DAILY IMAGE USAGE - SEM TRANSAÇÃO FIRESTORE
# ============================================================

def today_key():
    return datetime.now(BRASIL_TZ).strftime("%Y-%m-%d")


def usage_reference(uid):
    if db is None:
        raise RuntimeError("Firestore não está inicializado.")
    return db.collection("image_usage").document(f"{uid}_{today_key()}")


def get_image_usage(uid):
    snapshot = usage_reference(uid).get()
    if not snapshot.exists:
        return 0
    data = snapshot.to_dict() or {}
    return max(0, int(data.get("count", 0)))


def save_image_usage(uid, count):
    usage_reference(uid).set({
        "uid": uid,
        "date": today_key(),
        "count": max(0, int(count)),
        "updated_at": firestore.SERVER_TIMESTAMP,
    }, merge=True)

# ============================================================
# IMAGE PROVIDER
# ============================================================

def request_pollinations_image(prompt):
    encoded_prompt = quote(prompt, safe="")

    if POLLINATIONS_API_KEY:
        # Endpoint unificado atual. A chave fica somente no servidor/Render.
        url = f"https://gen.pollinations.ai/image/{encoded_prompt}"
        headers = {
            "Authorization": f"Bearer {POLLINATIONS_API_KEY}",
            "Accept": "image/*",
            "User-Agent": "JARVIS-IA/1.0",
        }
        params = {"width": 768, "height": 768, "model": "flux"}
    else:
        # Modo clássico gratuito, sem chave. Tem limite do próprio provedor
        # por IP e pode ficar indisponível; não equivale ao limite diário por usuário.
        url = f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        headers = {"Accept": "image/*", "User-Agent": "JARVIS-IA/1.0"}
        params = {"width": 768, "height": 768, "nologo": "true"}

    try:
        response = requests.get(url, params=params, headers=headers, timeout=(15, 180))
    except requests.Timeout as exc:
        raise RuntimeError("O provedor de imagens demorou mais de 180 segundos para responder.") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"Falha de conexão com Pollinations: {exc}") from exc

    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if not response.ok:
        body = response.text[:500].strip() if content_type.startswith("text/") or "json" in content_type else ""
        if response.status_code in (401, 403):
            reason = "A chave Pollinations foi recusada ou não tem permissão. Confira POLLINATIONS_API_KEY no Render."
        elif response.status_code in (402, 429):
            reason = "O limite/crédito do Pollinations foi atingido. Aguarde ou confira a chave e o saldo do provedor."
        else:
            reason = f"Pollinations respondeu HTTP {response.status_code}."
        if body:
            reason += f" Detalhe: {body}"
        raise RuntimeError(reason)

    if not content_type.startswith("image/"):
        body = response.text[:350].strip()
        raise RuntimeError(
            f"Pollinations não retornou arquivo de imagem (Content-Type: {content_type or 'ausente'}). "
            f"Resposta: {body or 'sem conteúdo textual'}"
        )

    if not response.content:
        raise RuntimeError("Pollinations retornou uma imagem vazia.")
    if len(response.content) > 12 * 1024 * 1024:
        raise RuntimeError("A imagem retornada excedeu o tamanho máximo permitido de 12 MB.")

    return response.content, content_type

# ============================================================
# STATUS / AUTH CHECK
# ============================================================

@app.get("/api/status")
def status():
    return jsonify({
        "online": True,
        "firebase": FIREBASE_READY,
        "chat": bool(GEMINI_API_KEY),
        "image_generation": True,
        "image_provider": "Pollinations (API autenticada)" if POLLINATIONS_API_KEY else "Pollinations Classic (gratuito, sujeito a limite por IP)",
        "image_limit": IMAGE_LIMIT,
        "firebase_error": FIREBASE_ERROR,
    })


@app.get("/api/auth-check")
def auth_check():
    uid, error = auth_required_uid()
    if error:
        return error
    return jsonify({"authenticated": True, "uid": uid})

# ============================================================
# IMAGE USAGE
# ============================================================

@app.get("/api/image-usage")
def image_usage():
    uid, error = auth_required_uid()
    if error:
        return error
    if not FIREBASE_READY:
        return jsonify({"error": "Firebase indisponível.", "detail": FIREBASE_ERROR}), 503
    try:
        with IMAGE_GENERATION_LOCK:
            used = get_image_usage(uid)
        return jsonify({"used": used, "limit": IMAGE_LIMIT, "remaining": max(0, IMAGE_LIMIT - used)})
    except Exception as exc:
        logger.exception("Falha ao consultar uso de imagens")
        return jsonify({"error": "Não foi possível verificar seu limite de imagens.", "detail": str(exc)[:400]}), 500

# ============================================================
# GENERATE IMAGE
# ============================================================

@app.post("/api/generate-image")
def generate_image():
    uid, error = auth_required_uid()
    if error:
        return error
    if not FIREBASE_READY:
        return jsonify({"error": "Firebase indisponível.", "detail": FIREBASE_ERROR}), 503

    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()
    if not prompt:
        return jsonify({"error": "Digite uma descrição para a imagem."}), 400
    if len(prompt) > 1000:
        return jsonify({"error": "A descrição deve ter no máximo 1.000 caracteres."}), 400

    # O Render usa um único worker (--workers 1). O lock evita que duas
    # requisições simultâneas do mesmo processo ultrapassem o limite diário.
    # Não usamos firestore.transactional: era essa rotina que terminava com
    # o erro de transaction ID/rollback reportado pelo usuário.
    with IMAGE_GENERATION_LOCK:
        try:
            used_before = get_image_usage(uid)
            if used_before >= IMAGE_LIMIT:
                return jsonify({
                    "error": "Limite diário de imagens atingido.",
                    "used": used_before,
                    "limit": IMAGE_LIMIT,
                    "remaining": 0,
                }), 429

            image_bytes, mime_type = request_pollinations_image(prompt)

            # Só contabiliza depois de receber uma imagem válida.
            new_count = used_before + 1
            save_image_usage(uid, new_count)

            return jsonify({
                "success": True,
                "image": base64.b64encode(image_bytes).decode("ascii"),
                "mime_type": mime_type,
                "used": new_count,
                "limit": IMAGE_LIMIT,
                "remaining": max(0, IMAGE_LIMIT - new_count),
            })
        except Exception as exc:
            logger.exception("Erro ao gerar imagem para uid=%s", uid)
            return jsonify({
                "error": "O serviço de imagens falhou.",
                "detail": str(exc)[:600],
            }), 502

# ============================================================
# GEMINI CHAT
# ============================================================

@app.post("/api/chat")
def chat():
    uid, error = auth_required_uid()
    if error:
        return error
    if not GEMINI_API_KEY:
        return jsonify({"error": "Chave GEMINI_API_KEY não configurada no Render."}), 503

    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify({"error": "Digite uma mensagem."}), 400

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
        if role not in ("user", "model") or not isinstance(text_value, str):
            continue
        if text_value.strip():
            contents.append({"role": role, "parts": [{"text": text_value[:5000]}]})

    contents.append({"role": "user", "parts": [{"text": message[:5000]}]})
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{
            "text": "Você é J.A.R.V.I.S, um assistente de inteligência artificial em português brasileiro. "
                    "Seja inteligente, educado, objetivo e útil. Responda claramente e não invente informações."
        }]},
        "contents": contents,
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 2048},
    }

    try:
        response = requests.post(
            url,
            headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY},
            json=payload,
            timeout=(15, 90),
        )
        if not response.ok:
            try:
                provider_error = response.json().get("error", {}).get("message", response.text[:500])
            except Exception:
                provider_error = response.text[:500]
            logger.error("Gemini HTTP %s: %s", response.status_code, provider_error)
            return jsonify({"error": f"Gemini respondeu HTTP {response.status_code}.", "detail": str(provider_error)[:500]}), 502

        result = response.json()
        candidates = result.get("candidates") or []
        parts = (candidates[0].get("content", {}).get("parts", []) if candidates else [])
        answer = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        if not answer:
            raise RuntimeError("O Gemini retornou uma resposta vazia.")
        return jsonify({"success": True, "response": answer})
    except requests.Timeout:
        return jsonify({"error": "O Gemini demorou demais para responder. Tente novamente."}), 504
    except Exception as exc:
        logger.exception("Erro no chat Gemini")
        return jsonify({"error": "Erro ao conversar com o JARVIS.", "detail": str(exc)[:400]}), 502

# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
