
import { initializeApp } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";

import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  onAuthStateChanged,
  signOut
} from "https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js";

// ========================================
// FIREBASE
// ========================================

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

// ========================================
// ELEMENTOS
// ========================================

const loginScreen = document.getElementById("login-screen");
const loginButton = document.getElementById("google-login");
const loginError = document.getElementById("login-error");

const appScreen = document.getElementById("app");
const logoutButton = document.getElementById("logout");

const chat = document.getElementById("chat");
const welcome = document.getElementById("welcome");

const composer = document.getElementById("composer");
const messageInput = document.getElementById("message");
const sendButton = document.getElementById("send");

let currentUser = null;
let history = [];
let busy = false;

// ========================================
// LOGIN
// ========================================

loginButton.addEventListener("click", async () => {
  loginButton.disabled = true;
  loginError.textContent = "";

  try {
    await signInWithPopup(auth, provider);
  } catch (error) {
    console.error("Erro login:", error);
    loginError.textContent =
      "Não foi possível entrar. Tente novamente.";
  } finally {
    loginButton.disabled = false;
  }
});

onAuthStateChanged(auth, async user => {
  currentUser = user;

  if (user) {
    loginScreen.style.display = "none";
    appScreen.style.display = "flex";

    await updateImageUsage();
  } else {
    loginScreen.style.display = "flex";
    appScreen.style.display = "none";
  }
});

logoutButton.addEventListener("click", async () => {
  await signOut(auth);
  history = [];
});

// ========================================
// AUTENTICAÇÃO DAS REQUISIÇÕES
// ========================================

async function authenticatedFetch(url, options = {}) {
  if (!currentUser) {
    throw new Error("Faça login novamente.");
  }

  const token = await currentUser.getIdToken();

  const headers = {
    ...(options.headers || {}),
    Authorization: `Bearer ${token}`
  };

  if (options.body) {
    headers["Content-Type"] = "application/json";
  }

  return fetch(url, {
    ...options,
    headers
  });
}

// ========================================
// ADICIONAR MENSAGEM
// ========================================

function addMessage(text, sender) {
  const element = document.createElement("div");

  element.className = `message ${sender}`;
  element.textContent = text;

  chat.appendChild(element);
  chat.scrollTop = chat.scrollHeight;

  return element;
}

// ========================================
// ENVIAR MENSAGEM
// ========================================

composer.addEventListener("submit", async event => {
  event.preventDefault();

  const message = messageInput.value.trim();

  if (!message || busy) {
    return;
  }

  busy = true;
  sendButton.disabled = true;

  if (welcome) {
    welcome.style.display = "none";
  }

  addMessage(message, "user");
  messageInput.value = "";

  const loading = addMessage("JARVIS está pensando...", "assistant");

  try {
    const response = await authenticatedFetch("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        message: message,
        history: history
      })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Erro ao conversar.");
    }

    loading.textContent = data.response;

    history.push(
      { role: "user", text: message },
      { role: "model", text: data.response }
    );

    if (history.length > 24) {
      history = history.slice(-24);
    }

  } catch (error) {
    console.error("Erro chat:", error);
    loading.textContent = "Erro: " + error.message;

  } finally {
    busy = false;
    sendButton.disabled = false;
    messageInput.focus();
    chat.scrollTop = chat.scrollHeight;
  }
});

// ========================================
// SUGESTÕES
// ========================================

document.querySelectorAll("[data-prompt]").forEach(button => {
  button.addEventListener("click", () => {
    messageInput.value = button.dataset.prompt;
    messageInput.focus();
  });
});

// ========================================
// CONTADOR DE IMAGENS
// ========================================

async function updateImageUsage() {
  try {
    const response = await authenticatedFetch("/api/image-usage");
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Erro no contador.");
    }

    console.log(
      `Imagens utilizadas: ${data.used}/${data.limit}`
    );

  } catch (error) {
    console.error("Erro no contador:", error);
  }
}

// ========================================
// GERAR IMAGEM
// ========================================

async function generateImage(prompt) {
  const response = await authenticatedFetch(
    "/api/generate-image",
    {
      method: "POST",
      body: JSON.stringify({ prompt })
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || "Erro ao gerar imagem.");
  }

  const image = document.createElement("img");

  image.src =
    `data:${data.mime_type};base64,${data.image}`;

  image.alt = prompt;
  image.style.maxWidth = "100%";
  image.style.borderRadius = "14px";
  image.style.marginTop = "12px";

  const container = document.createElement("div");
  container.className = "message assistant";
  container.appendChild(image);

  chat.appendChild(container);
  chat.scrollTop = chat.scrollHeight;

  await updateImageUsage();

  return data;
}

// ========================================
// ATALHO ENTER
// ========================================

messageInput.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composer.requestSubmit();
  }
});

console.log("JARVIS AI Studio iniciado.");
