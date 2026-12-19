```javascript
import { initializeApp } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";

import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  onAuthStateChanged,
  signOut
} from "https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js";

// CONFIGURAÇÃO FIREBASE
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

// ELEMENTOS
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

// LOGIN GOOGLE
loginButton.addEventListener("click", async () => {
  loginError.textContent = "";

  try {
    await signInWithPopup(auth, provider);
  } catch (error) {
    console.error(error);
    loginError.textContent = "Não foi possível entrar: " + error.message;
  }
});

// ESTADO DE LOGIN
onAuthStateChanged(auth, async (user) => {
  currentUser = user;

  if (user) {
    loginScreen.style.display = "none";
    appScreen.style.display = "flex";

    await updateImageUsage();
  } else {
    loginScreen.style.display = "flex";
    appScreen.style.display = "none";
    history = [];
  }
});

// SAIR
logoutButton.addEventListener("click", async () => {
  await signOut(auth);
});

// REQUISIÇÕES AUTENTICADAS
async function authenticatedFetch(url, options = {}) {
  if (!currentUser) {
    throw new Error("Faça login para continuar.");
  }

  const token = await currentUser.getIdToken();

  const headers = {
    ...(options.headers || {}),
    Authorization: `Bearer ${token}`
  };

  return fetch(url, {
    ...options,
    headers
  });
}

// ADICIONAR MENSAGEM
function addMessage(text, sender) {
  const element = document.createElement("div");

  element.className = `message ${sender}`;
  element.textContent = text;

  chat.appendChild(element);
  chat.scrollTop = chat.scrollHeight;

  return element;
}

// ADICIONAR IMAGEM
function addImage(imageUrl) {
  const container = document.createElement("div");
  container.className = "message assistant";

  const image = document.createElement("img");
  image.src = imageUrl;
  image.alt = "Imagem gerada pelo JARVIS";

  image.style.maxWidth = "100%";
  image.style.width = "500px";
  image.style.borderRadius = "14px";
  image.style.display = "block";

  container.appendChild(image);
  chat.appendChild(container);

  chat.scrollTop = chat.scrollHeight;
}

// DETECTAR PEDIDOS DE IMAGEM
function isImageRequest(message) {
  const text = message.toLowerCase();

  const imageWords =
    /\b(imagem|foto|figura|ilustração|desenho|arte)\b/i;

  const actionWords =
    /\b(gerar|gere|criar|crie|desenhar|desenhe|produzir|produza|fazer|faça)\b/i;

  return (
    (imageWords.test(text) && actionWords.test(text)) ||
    /\b(imagem|foto|ilustração|desenho)\s+de\b/i
  );
}

// GERAR IMAGEM
async function generateImage(prompt) {
  const response = await authenticatedFetch("/api/generate-image", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ prompt })
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || "Não foi possível gerar a imagem.");
  }

  if (!data.image) {
    throw new Error("O servidor não retornou uma imagem.");
  }

  const mimeType = data.mime_type || "image/png";
  const imageUrl = `data:${mimeType};base64,${data.image}`;

  addImage(imageUrl);

  await updateImageUsage();
}

// CONSULTAR LIMITE DE IMAGENS
async function updateImageUsage() {
  try {
    const response = await authenticatedFetch("/api/image-usage");
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Erro ao consultar limite.");
    }

    console.log("Uso de imagens:", data);
  } catch (error) {
    console.error("Erro no limite de imagens:", error);
  }
}

// ENVIAR MENSAGEM
composer.addEventListener("submit", async (event) => {
  event.preventDefault();

  const message = messageInput.value.trim();

  if (!message || busy) return;

  if (welcome) {
    welcome.style.display = "none";
  }

  // MOSTRAR MENSAGEM DO USUÁRIO
  addMessage(message, "user");

  messageInput.value = "";
  busy = true;
  sendButton.disabled = true;

  // DETECTAR GERAÇÃO DE IMAGEM
  if (isImageRequest(message)) {
    const loading = addMessage(
      "JARVIS está criando sua imagem. Aguarde...",
      "assistant"
    );

    try {
      await generateImage(message);
      loading.remove();
    } catch (error) {
      console.error("Erro na geração de imagem:", error);
      loading.textContent = "Erro ao gerar imagem: " + error.message;
    } finally {
      busy = false;
      sendButton.disabled = false;
      messageInput.focus();
    }

    return;
  }

  // CHAT NORMAL
  const loading = addMessage("JARVIS está pensando...", "assistant");

  try {
    const response = await authenticatedFetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        message: message,
        history: history
      })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Erro na comunicação com o JARVIS.");
    }

    const answer = data.response || "Não recebi uma resposta.";

    loading.textContent = answer;

    history.push(
      { role: "user", content: message },
      { role: "assistant", content: answer }
    );

  } catch (error) {
    console.error("Erro no chat:", error);
    loading.textContent = "Erro: " + error.message;
  } finally {
    busy = false;
    sendButton.disabled = false;
    messageInput.focus();
    chat.scrollTop = chat.scrollHeight;
  }
});

// SUGESTÕES
document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => {
    messageInput.value = button.dataset.prompt;
    messageInput.focus();
  });
});

// ENTER ENVIA / SHIFT + ENTER QUEBRA LINHA
messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composer.requestSubmit();
  }
});
```
