# REDIGE — revisão técnico-normativa de minutas

Versão integrada do REDIGE, com API Python/FastAPI e interface React/TypeScript/Vite. A revisão continua restrita às regras automáticas implementadas no motor existente. A interface não executa regras: envia os arquivos à API e exibe os resultados retornados pelo back-end.

## Requisitos

- Python 3.10 ou superior.
- Node.js 22.12 ou superior (Vite 8); `.nvmrc` indica Node 22.16.0.
- LibreOffice Writer instalado para converter `.doc`, `.odt`, `.rtf`, `.txt` e `.html`.
- Dependências Python listadas em `requirements.txt`.

No Ubuntu, instale o LibreOffice com:

```bash
sudo apt update
sudo apt install libreoffice-writer
```

## Back-end

A partir da raiz do projeto:

```bash
cd src
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r ../requirements.txt
python -m uvicorn backend.api:app --reload --reload-dir backend --host 127.0.0.1 --port 8000
```

Endereços:

- API: `http://127.0.0.1:8000`
- Documentação: `http://127.0.0.1:8000/docs`
- Saúde: `http://127.0.0.1:8000/health`

## Front-end

Abra outro terminal, na raiz do projeto:

```bash
cd src/frontend
npm install
npm test
npm run build
npm run dev
```

Interface: `http://127.0.0.1:5173`.

A URL da API está em `src/frontend/.env`:

```text
VITE_API_URL=http://127.0.0.1:8000
```

Se a API estiver em outro computador/contêiner, ajuste essa variável e a lista de CORS em `src/backend/api.py` para a origem real da interface. Depois de mudar `.env`, reinicie o Vite.

## Anexação e revisão

As telas **Envio e Revisão** e **Conversor para DOCX** usam o mesmo componente de seleção/arraste. O componente trata eventos de arraste, drop, seleção pelo input, rejeição de múltiplos arquivos e realce de foco/arraste. A revisão aceita `.doc` e `.docx`; o botão **Iniciar análise** fica bloqueado enquanto o arquivo não é validado pela API.

## Conversor para DOCX

Formatos aceitos: `.pdf`, `.doc`, `.docx`, `.odt`, `.rtf`, `.txt`, `.html` e `.htm`.

- `.doc`, `.odt`, `.rtf`, `.txt` e `.html`/`.htm`: LibreOffice em modo headless.
- `.pdf`: `pdf2docx`, com limite de páginas e tempo de conversão.
- `.docx`: validação e preservação do documento original, sem reconversão.

A conversão não garante fidelidade de layout de PDF, particularmente em colunas, tabelas, cabeçalhos e paginação. PDFs escaneados sem camada de texto precisam de OCR antes de converter. PDFs protegidos por senha são recusados.

## Testes

Instale as dependências de desenvolvimento e execute os testes Python a partir da raiz do projeto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
PYTHONPATH=src python -m pytest -q
```

Testes da lógica de drop/seleção do front-end (Node nativo, sem instalar dependências do React):

```bash
cd src/frontend
npm test
```

O script `npm run build` realiza o type-check com TypeScript e o bundle Vite. Deve ser executado depois de `npm install`.

## Catálogo normativo e assets

**Atenção:** os dois ZIPs de origem enviados não continham `src/catalog/class_a_catalog.json` oficial. Para conseguir carregar a API e executar os testes, esta entrega contém um catálogo provisório com as regras presentes no código. Ele não substitui o catálogo aprovado pela SODS. Antes de uso institucional, faça backup desse arquivo e substitua-o pelo catálogo oficial. Os assets/logotipos institucionais também não vieram nos ZIPs recebidos; a interface atual não depende deles.

## Limites funcionais preservados

A revisão continua limitada às regras automáticas efetivamente implementadas (A1, A2, A4, A5 e A6 no catálogo provisório). Classes B/C e elementos que não são analisados pelo motor atual continuam fora do escopo. Ausência de alterações não representa certificação de conformidade normativa integral.
