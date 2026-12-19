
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

function showLogin() {
  if (loginScreen) loginScreen.style.display = "flex";
  if (appScreen) appScreen.style.display = "none";
}

function showApp() {
  if (loginScreen) loginScreen.style.display = "none";
  if (appScreen) appScreen.style.display = "flex";
}

loginButton?.addEventListener("click", async () => {
  loginButton.disabled = true;
  if (loginError) loginError.textContent = "";

  try {
    await signInWithPopup(auth, provider);
  } catch (error) {
    console.error("Erro Firebase:", error);
    if (loginError) {
      loginError.textContent = error.code + ": " + error.message;
    }
    loginButton.disabled = false;
  }
});

logoutButton?.addEventListener("click", async () => {
  try {
    await signOut(auth);
    history = [];
  } catch (error) {
    console.error("Erro ao sair:", error);
  }
});

onAuthStateChanged(auth, async user => {
  currentUser = user;

  if (user) {
    showApp();
    await updateImageUsage();
  } else {
    showLogin();
  }

  if (loginButton) loginButton.disabled = false;
});

function addMessage(text, role) {
  const element = document.createElement("div");
  element.className = "msg " + role;
  element.textContent = text;
  chat.appendChild(element);
  chat.scrollTop = chat.scrollHeight;
  return element;
}

function addImage(imageData, mimeType, prompt) {
  const wrapper = document.createElement("div");
  wrapper.className = "msg assistant";

  const title = document.createElement("p");
  title.textContent = "Imagem gerada pelo JARVIS";
  wrapper.appendChild(title);

  const image = document.createElement("img");
  image.src = `data:${mimeType};base64,${imageData}`;
  image.alt = prompt;
  image.style.width = "100%";
  image.style.maxWidth = "512px";
  image.style.borderRadius = "12px";
  image.style.display = "block";
  wrapper.appendChild(image);

  const download = document.createElement("a");
  download.href = image.src;
  download.download = "jarvis-imagem.png";
  download.textContent = "⬇ Baixar imagem";
  download.style.display = "inline-block";
  download.style.marginTop = "12px";
  wrapper.appendChild(download);

  chat.appendChild(wrapper);
  chat.scrollTop = chat.scrollHeight;
}

async function getToken() {
  if (!currentUser) throw new Error("Faça login para continuar.");
  return await currentUser.getIdToken();
}

async function updateImageUsage() {
  if (!currentUser) return;

  try {
    const token = await getToken();

    const response = await fetch("/api/image-usage", {
      headers: { Authorization: "Bearer " + token }
    });

    const data = await response.json();

    if (!response.ok) throw new Error(data.error);

    let counter = document.getElementById("image-counter");

    if (!counter) {
      counter = document.createElement("div");
      counter.id = "image-counter";
      counter.style.textAlign = "center";
      counter.style.padding = "8px";
      counter.style.fontSize = "13px";

      const composer = document.getElementById("composer");
      composer?.parentNode.insertBefore(counter, composer);
    }

    counter.textContent =
      `Imagens disponíveis hoje: ${data.remaining} de ${data.limit}`;

  } catch (error) {
    console.error("Erro no contador:", error);
  }
}

async function generateImage(prompt) {
  prompt = prompt.trim();

  if (!prompt) {
    addMessage("Descreva a imagem que deseja gerar.", "assistant");
    return;
  }

  if (!currentUser) {
    addMessage("Faça login para gerar imagens.", "assistant");
    return;
  }

  const welcome = document.getElementById("welcome");
  if (welcome) welcome.remove();

  const pending = addMessage("Criando sua imagem... aguarde.", "assistant");

  try {
    const token = await getToken();

    const response = await fetch("/api/generate-image", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + token
      },
      body: JSON.stringify({ prompt })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Falha ao gerar imagem.");
    }

    pending.remove();

    addImage(data.image, data.mime_type, prompt);
    await updateImageUsage();

  } catch (error) {
    console.error("Erro na geração:", error);
    pending.textContent = "Erro ao gerar imagem: " + error.message;
    await updateImageUsage();
  }
}

async function submit(text) {
  text = (text || input.value).trim();

  if (!text || !currentUser || send.disabled) return;

  const welcome = document.getElementById("welcome");
  if (welcome) welcome.remove();

  input.value = "";

  history.push({ role: "user", content: text });
  addMessage(text, "user");

  send.disabled = true;
  send.textContent = "...";

  const pending = addMessage("JARVIS está pensando...", "assistant");

  try {
    const token = await getToken();

    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + token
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

// BOTÃO DE GERAR IMAGEM
const imageButton = document.createElement("button");
imageButton.type = "button";
imageButton.id = "generate-image-button";
imageButton.textContent = "GERAR IMAGEM";
imageButton.style.padding = "12px 18px";
imageButton.style.margin = "8px";
imageButton.style.cursor = "pointer";
imageButton.style.borderRadius = "10px";

form?.parentNode.insertBefore(imageButton, form);

imageButton.addEventListener("click", () => {
  generateImage(input.value);
  input.value = "";
});

// FORMULÁRIO DO CHAT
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

console.log("JARVIS AI Studio iniciado com geração de imagens.");
