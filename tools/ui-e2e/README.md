# Roteiro de verificação da interface em navegador (opcional)

Ferramentas usadas no desenvolvimento para abrir a interface num Chromium de verdade, clicar nas telas e tirar
capturas de tela. **Não fazem parte da aplicação** e não precisam ser usadas para rodar o sistema.

Requisitos: Node 18+, `puppeteer-core` e um Chromium (ou o pacote `@sparticuz/chromium`). O `lib.mjs` usa este último.

1. Suba a API em `localhost:8801` com um banco novo, `API_KEY=chave-de-teste` e a interface compilada.
2. Cadastre pela interface o feed `https://pypi.org/rss/updates.xml` e espere a coleta terminar.
3. Rode `python ../tools/ui-e2e/seed.py` (dentro de `backend/`) para semear séries, afirmações e revisões.
4. Suba o servidor de IA falso: `python mock_llm.py` e inicie a API com
   `LLM_PROVIDER=openai_compatible LLM_MODEL=modelo-falso-1 LLM_BASE_URL=http://127.0.0.1:9999/v1`.
5. `node smoke.mjs` percorre todas as telas e imprime `OK`/`ERRO` por passo, além de erros de console.

O roteiro depende do estado semeado (e de acesso à internet para o feed do PyPI): serve como verificação manual
assistida, não como teste automatizado de regressão.
