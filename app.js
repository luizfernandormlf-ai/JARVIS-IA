
import { initializeApp } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";

import {
  getAuth,
  GoogleAuthProvider,
  signInWithRedirect,
  getRedirectResult,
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

loginButton?.addEventListener("click", async () => {
  loginButton.disabled = true;
  if (loginError) loginError.textContent = "";

  try {
    await signInWithRedirect(auth, provider);
  } catch (error) {
    if (loginError) loginError.textContent = error.message;
    loginButton.disabled = false;
  }
});

logoutButton?.addEventListener("click", async () => {
  await signOut(auth);
});

getRedirectResult(auth).catch(error => {
  if (loginError) loginError.textContent = error.message;
});

onAuthStateChanged(auth, user => {
  if (loginScreen) loginScreen.style.display = user ? "none" : "flex";
  if (appScreen) appScreen.style.display = user ? "flex" : "none";
});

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

  if (!text || !auth.currentUser || send.disabled) return;

  const welcome = document.getElementById("welcome");
  if (welcome) welcome.remove();

  input.value = "";
  history.push({ role: "user", content: text });
  addMessage(text, "user");

  send.disabled = true;
  send.textContent = "...";

  const pending = addMessage("Pensando...", "assistant");

  try {
    const token = await auth.currentUser.getIdToken();

    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + token
      },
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

form?.addEventListener("submit", event => {
  event.preventDefault();
  submit();
});

input?.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    submit();
  }
});

document.querySelectorAll("[data-prompt]").forEach(button => {
  button.addEventListener("click", () => submit(button.dataset.prompt));
});
