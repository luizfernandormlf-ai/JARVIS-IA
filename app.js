
import { initializeApp } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";

import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  onAuthStateChanged,
  signOut
} from "https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js";

// CONFIGURAÇÃO PÚBLICA DO FIREBASE
const firebaseConfig = {
  apiKey: "AIzaSyANo6y9hAVyRPAouKvx1wuJzxDHWr5t3jE",
  authDomain: "jarvis-ia-914a0.firebaseapp.com",
  projectId: "jarvis-ia-914a0",
  storageBucket: "jarvis-ia-914a0.firebasestorage.app",
  messagingSenderId: "541303655058",
  appId: "1:541303655058:web:8587d6e6fd57df357a744b",
  measurementId: "G-VJ4LY35FN0"
};

// INICIALIZAÇÃO
const firebaseApp = initializeApp(firebaseConfig);
const auth = getAuth(firebaseApp);
const provider = new GoogleAuthProvider();

provider.setCustomParameters({
  prompt: "select_account"
});

// ELEMENTOS DA INTERFACE
const loginScreen = document.getElementById("login-screen");
const appScreen = document.getElementById("app");
const loginButton = document.getElementById("google-login");
const logoutButton = document.getElementById("logout");
const loginError = document.getElementById("login-error");

const form = document.getElementById("composer");
const input = document.getElementById("message");
const send = document.getElementById("send");
const chat = document.getElementById("chat");

let history = [];
let currentUser = null;

// CONTROLE DAS TELAS
function showLogin() {
  if (loginScreen) loginScreen.style.display = "flex";
  if (appScreen) appScreen.style.display = "none";
}

function showApp() {
  if (loginScreen) loginScreen.style.display = "none";
  if (appScreen) appScreen.style.display = "flex";
}

// LOGIN GOOGLE
loginButton?.addEventListener("click", async () => {
  loginButton.disabled = true;
  if (loginError) loginError.textContent = "";

  try {
    const result = await signInWithPopup(auth, provider);
    currentUser = result.user;
    showApp();

  } catch (error) {
    console.error("Erro Firebase:", error);

    if (loginError) {
      loginError.textContent =
        "Erro no login: " + error.code + " — " + error.message;
    }

    loginButton.disabled = false;
  }
});

// LOGOUT
logoutButton?.addEventListener("click", async () => {
  try {
    await signOut(auth);
    history = [];
    currentUser = null;
    showLogin();
  } catch (error) {
    console.error("Erro ao sair:", error);
  }
});

// MONITORAMENTO DA SESSÃO
onAuthStateChanged(auth, user => {
  currentUser = user;

  if (user) {
    showApp();

    console.log("JARVIS conectado:", user.email);

    if (loginError) loginError.textContent = "";

  } else {
    showLogin();
    console.log("Usuário não autenticado.");
  }

  if (loginButton) loginButton.disabled = false;
});

// ADICIONAR MENSAGENS
function addMessage(text, role) {
  const element = document.createElement("div");
  element.className = "msg " + role;
  element.textContent = text;

  chat.appendChild(element);
  chat.scrollTop = chat.scrollHeight;

  return element;
}

// ENVIAR MENSAGEM PARA A IA
async function submit(text) {
  text = (text || input.value).trim();

  if (!text || !currentUser || send.disabled) return;

  const welcome = document.getElementById("welcome");
  if (welcome) welcome.remove();

  input.value = "";

  history.push({
    role: "user",
    content: text
  });

  addMessage(text, "user");

  send.disabled = true;
  send.textContent = "...";

  const pending = addMessage("JARVIS está pensando...", "assistant");

  try {
    const token = await currentUser.getIdToken();

    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + token
      },
      body: JSON.stringify({
        messages: history
      })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Falha ao conversar com o JARVIS.");
    }

    pending.textContent = data.reply || "Não recebi uma resposta da IA.";

    history.push({
      role: "assistant",
      content: data.reply
    });

  } catch (error) {
    console.error("Erro na IA:", error);

    pending.textContent = "Erro: " + error.message;
    history.pop();

  } finally {
    send.disabled = false;
    send.textContent = "ENVIAR ↑";
    input.focus();
    chat.scrollTop = chat.scrollHeight;
  }
}

// FORMULÁRIO
form?.addEventListener("submit", event => {
  event.preventDefault();
  submit();
});

// ENTER PARA ENVIAR
input?.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    submit();
  }
});

// SUGESTÕES DE MENSAGENS
document.querySelectorAll("[data-prompt]").forEach(button => {
  button.addEventListener("click", () => {
    submit(button.dataset.prompt);
  });
});

console.log("J.A.R.V.I.S AI Studio iniciado.");
