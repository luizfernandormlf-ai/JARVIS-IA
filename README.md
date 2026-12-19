# J.A.R.V.I.S AI Studio — versão corrigida

Projeto web Flask com login Google via Firebase Authentication, chat Gemini e geração de imagens via Pollinations.

## Arquivos

- `app.py`: backend Flask, validação do token Firebase, chat Gemini e geração de imagens.
- `app.js`: interface, login Google, chat e exibição de imagens.
- `index.html`, `style.css`, `manifest.json`: interface web.
- `render.yaml`: configuração de deploy no Render.

## Variáveis no Render

Obrigatórias:

- `GEMINI_API_KEY`: chave do Google AI Studio.
- `FIREBASE_PROJECT_ID`: `jarvis-ia-914a0`.
- `FIREBASE_SERVICE_ACCOUNT_BASE64` **ou** `FIREBASE_SERVICE_ACCOUNT_JSON`: credencial de serviço do mesmo projeto Firebase.

Opcionais:

- `TAVILY_API_KEY`: habilita a pesquisa na internet. Crie uma conta gratuita em https://app.tavily.com, copie a chave (`tvly-...`) e cadastre-a como variável secreta no Render. Sem ela, o JARVIS responde normalmente e informa claramente quando uma pesquisa não pôde ser feita.
- `GEMINI_MODEL`: padrão `gemini-3.5-flash-lite`.
- `POLLINATIONS_API_KEY`: chave secreta do Pollinations (`sk_...`). Se configurada, o backend usa `https://gen.pollinations.ai/image/...` com autenticação. Cadastre-a somente como variável secreta no Render, nunca no GitHub ou no JavaScript.

Sem `POLLINATIONS_API_KEY`, o projeto tenta o endpoint clássico gratuito do Pollinations. Esse modo pode estar sujeito a limite por IP do provedor e não garante dez imagens por usuário por dia; o limite interno do JARVIS continua sendo dez imagens por usuário/dia.

## Deploy

1. Substitua os arquivos do repositório pelos arquivos desta pasta.
2. Preserve as variáveis secretas já cadastradas no Render.
3. Confirme que o serviço usa `gunicorn app:app --workers 1 --threads 4 --timeout 90`.
4. Faça o deploy e teste login, chat e imagem.

O contador de imagens usa leitura/gravação simples no Firestore protegida por lock no processo. Isso evita o caminho `firestore.transactional` que causou o erro de transaction ID/rollback. Por isso, mantenha `--workers 1`; não aumente o número de workers sem trocar o mecanismo de concorrência por um contador distribuído.

## Observação de testes

A sintaxe Python/JavaScript e as rotas locais são verificadas antes da entrega. A geração real depende das credenciais e da disponibilidade do Firebase, Gemini e Pollinations no ambiente do Render; isso não pode ser comprovado apenas pelo ZIP.
