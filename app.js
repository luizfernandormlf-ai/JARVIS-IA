import { initializeApp } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";
import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  onAuthStateChanged,
  signOut
} from "https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js";

const firebaseConfig = {
  apiKey: "AIzaSyANo6y9hAVyRPAouKvx1wuJzxDHWr5t3jE",
  authDomain: "jarvis-ia-914a0.firebaseapp.com",
  projectId: "jarvis-ia-914a0",
  storageBucket: "jarvis-ia-914a0.firebasestorage.app",
  messagingSenderId: "541303655058",
  appId: "1:541303655058:web:8587d6e6fd57df357a744b",
  measurementId: "G-VJ4LY35FN0"
};

const firebaseApp = initializeApp(firebaseConfig);
const auth = getAuth(firebaseApp);
const provider = new GoogleAuthProvider();
provider.setCustomParameters({ prompt: "select_account" });

const $ = (id) => document.getElementById(id);
const loginScreen = $("login-screen");
const loginButton = $("google-login");
const loginError = $("login-error");
const appScreen = $("app");
const logoutButton = $("logout");
const chat = $("chat");
const welcome = $("welcome");
const composer = $("composer");
const messageInput = $("message");
const sendButton = $("send");

let currentUser = null;
let history = [];
let busy = false;

function showLoginError(message) {
  if (loginError) loginError.textContent = message;
}

loginButton?.addEventListener("click", async () => {
  showLoginError("");
  loginButton.disabled = true;
  try {
    await signInWithPopup(auth, provider);
  } catch (error) {
    console.error("Falha no login Google:", error);
    const messages = {
      "auth/unauthorized-domain": "Este domínio não está autorizado no Firebase Authentication.",
      "auth/popup-blocked": "O navegador bloqueou a janela de login. Permita pop-ups e tente novamente.",
      "auth/popup-closed-by-user": "A janela de login foi fechada antes de concluir.",
      "auth/operation-not-allowed": "O login com Google não está ativado no Firebase."
    };
    showLoginError(messages[error.code] || `Não foi possível entrar (${error.code || "erro"}). ${error.message || ""}`);
  } finally {
    loginButton.disabled = false;
  }
});

onAuthStateChanged(auth, async (user) => {
  currentUser = user;
  if (user) {
    loginScreen.style.display = "none";
    appScreen.style.display = "flex";
    history = [];
    await updateImageUsage();
  } else {
    loginScreen.style.display = "flex";
    appScreen.style.display = "none";
    history = [];
  }
});

logoutButton?.addEventListener("click", async () => {
  try {
    await signOut(auth);
  } catch (error) {
    console.error("Erro ao sair:", error);
  }
});

async function authenticatedFetch(url, options = {}) {
  if (!currentUser) throw new Error("Sua sessão expirou. Entre novamente.");
  const token = await currentUser.getIdToken();
  const headers = new Headers(options.headers || {});
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(url, { ...options, headers });
}

function addMessage(text, sender) {
  const element = document.createElement("div");
  element.className = `msg ${sender}`;
  element.textContent = text;
  chat.appendChild(element);
  chat.scrollTop = chat.scrollHeight;
  return element;
}

function addImage(base64, mimeType = "image/png") {
  const container = document.createElement("div");
  container.className = "msg assistant";
  const image = document.createElement("img");
  image.src = `data:${mimeType};base64,${base64}`;
  image.alt = "Imagem gerada pelo JARVIS";
  image.style.maxWidth = "100%";
  image.style.width = "min(500px, 100%)";
  image.style.borderRadius = "14px";
  image.style.display = "block";
  container.appendChild(image);
  chat.appendChild(container);
  chat.scrollTop = chat.scrollHeight;
}

function isImageRequest(message) {
  return /\b(gerar|gere|criar|crie|desenhar|desenhe|produzir|produza|fazer|faça)\b.*\b(imagem|foto|figura|ilustra[cç][aã]o|desenho|arte)\b/i.test(message)
    || /\b(imagem|foto|ilustra[cç][aã]o|desenho)\s+de\b/i.test(message);
}

async function updateImageUsage() {
  try {
    const response = await authenticatedFetch("/api/image-usage");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falha ao consultar limite de imagens.");
    console.info(`Imagens usadas hoje: ${data.used}/${data.limit}`);
  } catch (error) {
    console.warn("Não foi possível consultar o limite de imagens:", error.message);
  }
}

// Apenas para o indicador visual. Quem decide se pesquisa é o servidor (app.py).
const SEARCH_HINT_RE = /\b(pesquis|consulte fontes|verifique informa|not[ií]cias?|hoje|agora|atual|recentes?|pre[cç]os?|cota[cç][aã]o|novidades?|lan[cç]amentos?|oficiais?|sites?|fontes?)/i;

function renderAnswer(element, answer, search) {
  element.textContent = answer;
  if (!search) return;

  if (search.error) {
    const warning = document.createElement("div");
    warning.className = "search-warning";
    warning.textContent = `Pesquisa não concluída: ${search.error}`;
    element.appendChild(warning);
  }

  if (search.used) {
    const status = document.createElement("div");
    status.className = "search-status";
    let label = search.news ? "✔ Pesquisa concluída · Conteúdo atualizado" : "✔ Pesquisa concluída";
    if (search.from_cache) label += " (cache)";
    status.textContent = label;
    element.appendChild(status);
  }

  const sources = (search.sources || []).filter((s) => /^https?:\/\//i.test(s.url));
  if (sources.length) {
    const box = document.createElement("div");
    box.className = "sources";
    const title = document.createElement("div");
    title.className = "sources-title";
    title.textContent = "Fontes consultadas";
    box.appendChild(title);
    sources.forEach((source, index) => {
      const link = document.createElement("a");
      link.href = source.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = `[${index + 1}] ${source.title}`;
      box.appendChild(link);
    });
    element.appendChild(box);
  }
}

async function generateImage(prompt) {
  const response = await authenticatedFetch("/api/generate-image", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt })
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail ? `\nDetalhe: ${data.detail}` : "";
    throw new Error(`${data.error || `Erro HTTP ${response.status}`}${detail}`);
  }
  if (!data.image) throw new Error(data.detail || "O servidor não retornou a imagem.");
  addImage(data.image, data.mime_type || "image/png");
  await updateImageUsage();
}

composer?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = messageInput.value.trim();
  if (!message || busy) return;
  if (!currentUser) {
    showLoginError("Entre com sua conta Google para usar o JARVIS.");
    return;
  }

  if (welcome) welcome.style.display = "none";
  addMessage(message, "user");
  messageInput.value = "";
  busy = true;
  sendButton.disabled = true;

  try {
    if (isImageRequest(message)) {
      const loading = addMessage("JARVIS está criando sua imagem. Aguarde...", "assistant");
      try {
        await generateImage(message);
        loading.remove();
      } catch (error) {
        console.error("Erro na geração:", error);
        loading.textContent = `Não consegui gerar a imagem: ${error.message}`;
      }
      return;
    }

    const loading = addMessage(
      SEARCH_HINT_RE.test(message) ? "Pesquisando na internet..." : "Consultando conhecimento interno...",
      "assistant"
    );
    const response = await authenticatedFetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, history })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Erro HTTP ${response.status}`);

    const answer = data.response || data.reply || "Não recebi uma resposta.";
    renderAnswer(loading, answer, data.search);
    history.push(
      { role: "user", text: message },
      { role: "model", text: answer }
    );
    history = history.slice(-8);
  } catch (error) {
    console.error("Erro no JARVIS:", error);
    addMessage(`Erro: ${error.message}`, "assistant");
  } finally {
    busy = false;
    sendButton.disabled = false;
    messageInput.focus();
    chat.scrollTop = chat.scrollHeight;
  }
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => {
    messageInput.value = button.dataset.prompt || "";
    messageInput.focus();
  });
});

messageInput?.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composer.requestSubmit();
  }
});
