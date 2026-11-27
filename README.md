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
| Administrador | `admin@escola.edu.br` | `Admin@2026` |
| Coordenação | `coordenacao@escola.edu.br` | `Coord@2026` |
| Professor (Ana) | `ana.silva@escola.edu.br` | `Prof@2026` |
| Professor (Carlos) | `carlos.lima@escola.edu.br` | `Prof@2026` |
| Estudante (Lucas) | `lucas.souza@aluno.escola.edu.br` | `Aluno@2026` |

## Testes Automatizados

```bash
python -m unittest discover -s tests -v
```
