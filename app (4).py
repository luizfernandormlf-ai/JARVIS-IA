import os
import requests
from flask import Flask, request, jsonify, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
SYSTEM_PROMPT = (
    "Você é o J.A.R.V.I.S, um assistente de inteligência artificial avançado, "
    "direto, preciso e útil. Responda em português do Brasil com clareza e objetividade. "
    "Use títulos, listas e blocos de código quando ajudarem."
)

@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")

@app.get("/static/<path:filename>")
def static_files(filename):
    allowed = {"style.css", "app.js", "manifest.json"}
    if filename not in allowed:
        return jsonify({"error": "Arquivo não encontrado."}), 404
    return send_from_directory(BASE_DIR, filename)

@app.post("/api/chat")
def chat():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return jsonify({"error": "O administrador ainda não configurou a chave Gemini."}), 503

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
        return jsonify({"error": "A última mensagem precisa ser do usuário."}), 400

    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.45, "maxOutputTokens": 2048}
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    try:
        response = requests.post(
            url,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            json=payload,
            timeout=75
        )
        if response.status_code != 200:
            try:
                detail = response.json().get("error", {}).get("message", response.text[:400])
            except Exception:
                detail = response.text[:400]
            return jsonify({"error": f"Gemini HTTP {response.status_code}: {detail}"}), 502

        data = response.json()
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        answer = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        if not answer:
            return jsonify({"error": "O Gemini não retornou texto. Tente novamente."}), 502
        return jsonify({"reply": answer})
    except requests.Timeout:
        return jsonify({"error": "O Gemini demorou demais para responder. Tente novamente."}), 504
    except requests.RequestException:
        return jsonify({"error": "Falha de conexão com o Gemini. Tente novamente."}), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
