
import { initializeApp } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";

import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  signInWithRedirect,
  getRedirectResult,
  onAuthStateChanged,
  signOut
} from "https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js";

const firebaseConfig = {
  apiKey: "AIzaSyDmt7utkiXQYJJQYrO3VAR_9Zlr1v-qEW0",
  authDomain: "jarvis-ia-f09d7.firebaseapp.com",
  databaseURL: "https://jarvis-ia-f09d7-default-rtdb.firebaseio.com",
  projectId: "jarvis-ia-f09d7",
  storageBucket: "jarvis-ia-f09d7.firebasestorage.app",
  messagingSenderId: "904144066249",
  appId: "1:904144066249:web:3ecd77f8343483f3415f18",
  measurementId: "G-DBS65V68Q5"
};

const firebaseApp = initializeApp(firebaseConfig);
const auth = getAuth(firebaseApp);
const provider = new GoogleAuthProvider();

const loginScreen = document.getElementById("login-screen");
const appScreen = document.getElementById("app");
const loginButton = document.getElementById("google-login");
const logoutButton = document.getElementById("logout");
const loginError = document.getElementById("login-error");

const form = document.getElementById("composer");
const input = document.getElementById("message");
const send = document.getElementById("send");
const chat = document.getElementById("chat");

let welcome = document.getElementById("welcome");
let history = [];
let currentUser = null;

function showError(message) {
  loginError.textContent = message;
}

async function loginGoogle() {
  showError("");
  loginButton.disabled = true;
  loginButton.textContent = "Conectando...";

  try {
    await signInWithRedirect(auth, provider);
  } catch (error) {
    showError(error.message);
    loginButton.disabled = false;
    loginButton.textContent = "Entrar com Google";
  }
}

loginButton.addEventListener("click", loginGoogle);

getRedirectResult(auth).catch(error => {
  showError("Erro no login: " + error.message);
});

onAuthStateChanged(auth, user => {
  currentUser = user;

  if (user) {
    loginScreen.style.display = "none";
    appScreen.style.display = "flex";
    loadImageUsage();
  } else {
    loginScreen.style.display = "flex";
    appScreen.style.display = "none";
  }
});

logoutButton.addEventListener("click", async () => {
  await signOut(auth);
  history = [];
});

async function getAuthHeaders() {
  if (!currentUser) {
    throw new Error("Entre com sua conta Google.");
  }

  const token = await currentUser.getIdToken();

  return {
    "Content-Type": "application/json",
    "Authorization": "Bearer " + token
  };
}

async function loadImageUsage() {
  try {
    const response = await fetch("/api/image-usage", {
      headers: await getAuthHeaders()
    });

    const data = await response.json();

    if (response.ok) {
      console.log("Imagens disponíveis hoje:", data.remaining);
    } else {
      console.warn(data.error);
    }
  } catch (error) {
    console.warn("Não foi possível consultar o limite:", error);
  }
}

function addMessage(text, role) {
  const el = document.createElement("div");
  el.className = "msg " + role;
  el.textContent = text;
  chat.appendChild(el);
  chat.scrollTop = chat.scrollHeight;
  return el;
}

async function submit(text) {
  text = (text || input.value).trim();

  if (!text || send.disabled) return;

  if (!currentUser) {
    addMessage("Entre com Google para conversar.", "assistant");
    return;
  }

  if (welcome) {
    welcome.remove();
    welcome = null;
  }

  input.value = "";
  history.push({ role: "user", content: text });
  addMessage(text, "user");

  send.disabled = true;
  send.textContent = "...";

  const pending = addMessage("Pensando...", "assistant");

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: await getAuthHeaders(),
      body: JSON.stringify({ messages: history })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Falha ao conversar com o JARVIS.");
    }

    pending.textContent = data.reply;
    history.push({ role: "assistant", content: data.reply });

  } catch (error) {
    pending.textContent = "Erro: " + error.message;
    history.pop();

  } finally {
    send.disabled = false;
    send.textContent = "ENVIAR ↑";
    input.focus();
    chat.scrollTop = chat.scrollHeight;
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  submit();
});

input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    submit();
  }
});

document.querySelectorAll("[data-prompt]").forEach(button => {
  button.addEventListener("click", () => submit(button.dataset.prompt));
});
