# J.A.R.V.I.S AI Studio — versão Web

Versão responsiva para celular e computador. A chave Gemini fica no servidor e nunca é enviada ao navegador.

## Publicar gratuitamente no Render
1. Crie uma conta em https://github.com e um repositório novo.
2. Extraia este ZIP e envie os arquivos para o repositório.
3. Entre em https://render.com e conecte sua conta GitHub.
4. Escolha **New + → Blueprint** e selecione o repositório.
5. O Render lerá `render.yaml`. Na configuração do serviço, informe `GEMINI_API_KEY` como variável secreta usando sua chave do Google AI Studio.
6. Aguarde a publicação. O Render fornecerá um endereço `https://...onrender.com` para compartilhar.

## Importante
- Não coloque sua chave em `app.py`, no HTML ou no GitHub.
- Configure a chave em Environment Variables no painel do Render.
- O plano gratuito pode entrar em repouso após inatividade e demorar para abrir na primeira visita.
- O uso da API Gemini pode ter limites e custos conforme a conta/projeto. Verifique o painel do Google AI Studio.
- Esta versão web é uma interface nova e leve; ainda não transfere automaticamente o histórico local nem todos os recursos avançados do aplicativo Tkinter.
