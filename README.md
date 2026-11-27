# Sistema de Controle Pedagógico e Acompanhamento Comportamental

Plataforma web responsiva para acompanhamento pedagógico e socioemocional de estudantes, com cálculo automático de pontuação, trilha de auditoria imutável, alertas preventivos, planos de intervenção e geração de relatórios em PDF e Excel.

## Arquitetura

- **Back-end:** Python 3 + FastAPI + SQLAlchemy (suporte a SQLite por padrão e PostgreSQL via `DATABASE_URL`)
- **Front-end:** Interface web moderna e responsiva (HTML5, CSS3, JavaScript ES6+, Chart.js) servida pelo FastAPI
- **Relatórios:** `reportlab` (PDF) e `openpyxl` (Excel `.xlsx`)
- **Segurança:** Autenticação por sessão assinada (`itsdangerous`), hash de senha PBKDF2-HMAC-SHA256, controle de acesso por perfil (`admin`, `coordenacao`, `professor`, `estudante`), auditoria imutável e proteção LGPD.

## Como executar

1. Instalar dependências (caso necessário):
   ```bash
   pip install -r requirements.txt
   ```
2. Iniciar o servidor:
   ```bash
   python -m uvicorn app.main:app --reload --port 8000
   ```
3. Acessar no navegador: `http://127.0.0.1:8000`

## Credenciais de Demonstração

| Perfil | E-mail | Senha |
|---|---|---|
| Acesso de Teste (Completo) | `teste@escola.edu.br` | `Teste@2026` |
| Administrador | `admin@escola.edu.br` | `Admin@2026` |
| Coordenação | `coordenacao@escola.edu.br` | `Coord@2026` |
| Professor (Ana) | `ana.silva@escola.edu.br` | `Prof@2026` |
| Professor (Carlos) | `carlos.lima@escola.edu.br` | `Prof@2026` |
| Estudante (Lucas) | `lucas.souza@aluno.escola.edu.br` | `Aluno@2026` |

## Publicação no GitHub Pages (Versão Web Estática)

O diretório `docs/` contém a versão web 100% estática e integrada (com persistência em `localStorage`, gráficos Chart.js, importação DED+ em `.csv`/`.xlsx`, geração de acessos e exportação em PDF/Excel), já configurada com:
- `.github/workflows/pages.yml` para deploy automático no push para `main`.
- `docs/.nojekyll` e caminhos relativos para funcionar em repositórios de projeto (`https://<usuario>.github.io/<repositorio>/`).

## Versão Android (Aplicativo PWA + APK Nativo)

1. **Instalação direta no Android (PWA offline):**
   - Ao abrir a versão publicada no GitHub Pages pelo Chrome no Android, o aplicativo exibe o botão **📲 Instalar App Android** (ou via menu *Adicionar à tela inicial*), funcionando em tela cheia (`standalone`), com ícone próprio e cache offline (`docs/sw.js` e `docs/manifest.webmanifest`).
2. **APK Nativo Android (Capacitor):**
   - O projeto já possui `capacitor.config.json`, `package.json` e o workflow `.github/workflows/android-apk.yml`, que gera automaticamente o arquivo `app-debug.apk` como artefato na aba **Actions** do GitHub.

## Testes Automatizados

```bash
python -m unittest discover -s tests -v
```
