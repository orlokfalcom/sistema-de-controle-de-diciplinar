"""Importador inteligente de listas de turma do DED+ (XLSX, CSV e PDF)."""
import csv
from io import BytesIO, StringIO
import re
import unicodedata
from typing import Any, Dict, List, Optional

import fitz  # PyMuPDF
from openpyxl import load_workbook


def _norm(text: Any) -> str:
    if text is None:
        return ""
    s = str(text).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s)


_HEADER_ALIASES = {
    "full_name": {"nome", "aluno", "estudante", "nome do aluno", "nome completo", "nome do estudante", "discente"},
    "registration": {"matricula", "codigo", "ra", "id", "id aluno", "codigo aluno", "codigo do aluno", "n matricula", "num matricula"},
    "class_group": {"turma", "classe", "serie turma", "turma/ano"},
    "school_year": {"ano", "ano escolar", "serie", "etapa"},
    "shift": {"turno", "periodo"},
    "guardian_name": {"responsavel", "filiacao", "mae", "pai", "nome do responsavel"},
    "guardian_contact": {"telefone", "contato", "celular", "fone"},
    "institutional_email": {"email", "e-mail", "email institucional", "e-mail institucional"},
    "status": {"situacao", "status", "situacao matricula"},
}


def _map_headers(raw_headers: List[Any]) -> Dict[int, str]:
    mapping: Dict[int, str] = {}
    for idx, h in enumerate(raw_headers):
        nh = _norm(h).replace(".", "").replace(":", "")
        for field, aliases in _HEADER_ALIASES.items():
            if nh in aliases and field not in mapping.values():
                mapping[idx] = field
                break
    return mapping


def _normalize_status(val: str) -> str:
    n = _norm(val)
    if not n or "ativ" in n or "matricul" in n or "cursando" in n:
        return "Ativo"
    if "transfer" in n:
        return "Transferido"
    if "afast" in n or "aband" in n or "evad" in n:
        return "Afastado"
    if "concl" in n:
        return "Concluído"
    return "Ativo"


def _row_to_student(
    row_dict: Dict[str, str],
    default_class_group: str = "",
    default_school_year: str = "",
    default_shift: str = "Manhã",
    row_num: int = 1,
) -> Optional[Dict[str, str]]:
    name = (row_dict.get("full_name") or "").strip()
    if not name or len(name) < 3:
        return None
    # Ignora linhas de totalização comuns em relatórios DED+
    if _norm(name).startswith(("total", "turma", "escola", "secretaria", "emitido")):
        return None

    reg = (row_dict.get("registration") or "").strip()
    if not reg:
        # Gera matrícula determinística caso a lista do DED+ venha apenas com Nº de chamada + Nome
        slug = re.sub(r"[^A-Z0-9]", "", _norm(name).upper())[:6]
        reg = f"DED-{row_num:03d}-{slug}"

    class_group = (row_dict.get("class_group") or default_class_group or "Turma DED+").strip()
    school_year = (row_dict.get("school_year") or default_school_year or class_group.split(" ")[0]).strip()
    shift = (row_dict.get("shift") or default_shift or "Manhã").strip()
    guardian = (row_dict.get("guardian_name") or "Responsável (DED+)").strip()

    return {
        "full_name": name,
        "registration": reg,
        "class_group": class_group,
        "school_year": school_year,
        "shift": shift,
        "guardian_name": guardian,
        "guardian_contact": (row_dict.get("guardian_contact") or "").strip() or None,
        "institutional_email": (row_dict.get("institutional_email") or "").strip() or None,
        "status": _normalize_status(row_dict.get("status") or "Ativo"),
    }


def _parse_rows_table(
    rows: List[List[Any]],
    default_class_group: str = "",
    default_school_year: str = "",
    default_shift: str = "Manhã",
) -> List[Dict[str, str]]:
    header_idx = None
    col_map: Dict[int, str] = {}
    detected_turma = default_class_group

    for idx, r in enumerate(rows[:25]):
        row_text = " ".join(str(c or "") for c in r)
        m_turma = re.search(r"turma\s*[:\-]\s*([^\|\;\n]+)", row_text, flags=re.IGNORECASE)
        if m_turma and not detected_turma:
            detected_turma = m_turma.group(1).strip()

        candidate = _map_headers(r)
        if "full_name" in candidate.values():
            header_idx = idx
            col_map = candidate
            break

    if header_idx is None:
        raise ValueError(
            "Não foi possível localizar a coluna de 'Nome' / 'Estudante' no arquivo DED+. "
            "Verifique se o arquivo possui cabeçalho de turma."
        )

    students: List[Dict[str, str]] = []
    for r_num, r in enumerate(rows[header_idx + 1 :], start=1):
        row_dict: Dict[str, str] = {}
        for col_idx, field in col_map.items():
            if col_idx < len(r) and r[col_idx] is not None:
                row_dict[field] = str(r[col_idx]).strip()
        parsed = _row_to_student(
            row_dict,
            default_class_group=detected_turma,
            default_school_year=default_school_year,
            default_shift=default_shift,
            row_num=r_num,
        )
        if parsed:
            students.append(parsed)
    return students


def parse_ded_xlsx(
    content: bytes,
    default_class_group: str = "",
    default_school_year: str = "",
    default_shift: str = "Manhã",
) -> List[Dict[str, str]]:
    wb = load_workbook(filename=BytesIO(content), data_only=True)
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    return _parse_rows_table(rows, default_class_group, default_school_year, default_shift)


def parse_ded_csv(
    content: bytes,
    default_class_group: str = "",
    default_school_year: str = "",
    default_shift: str = "Manhã",
) -> List[Dict[str, str]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Codificação de arquivo CSV não suportada.")

    sample = text[:2048]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.reader(StringIO(text), delimiter=delimiter)
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    return _parse_rows_table(rows, default_class_group, default_school_year, default_shift)


def parse_ded_pdf(
    content: bytes,
    default_class_group: str = "",
    default_school_year: str = "",
    default_shift: str = "Manhã",
) -> List[Dict[str, str]]:
    doc = fitz.open(stream=content, filetype="pdf")
    all_lines: List[str] = []
    detected_turma = default_class_group

    for page in doc:
        txt = page.get_text("text")
        for line in txt.splitlines():
            clean = line.strip()
            if clean:
                all_lines.append(clean)
                m_turma = re.search(r"turma\s*[:\-]\s*([^\|\;\n]+)", clean, flags=re.IGNORECASE)
                if m_turma and not detected_turma:
                    detected_turma = m_turma.group(1).strip()

    students: List[Dict[str, str]] = []
    # Padrões comuns em PDF do DED+:
    # 1) "01  1234567  NOME COMPLETO DO ESTUDANTE  Ativo"
    # 2) "1234567 - NOME COMPLETO DO ESTUDANTE"
    # 3) "01  NOME COMPLETO DO ESTUDANTE"
    p_full = re.compile(r"^(?:\d{1,3}\s+)?(\d{4,15})\s*[-–]?\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\s'.]{4,}?)(?:\s+(Ativo|Matriculado|Transferido|Afastado|Conclu[ií]do))?$", re.IGNORECASE)
    p_num_name = re.compile(r"^(\d{1,3})\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\s'.]{5,}?)(?:\s+(Ativo|Matriculado|Transferido|Afastado))?$", re.IGNORECASE)

    idx = 0
    for line in all_lines:
        if any(skip in _norm(line) for skip in ("lista de turma", "diario escolar", "secretaria de estado", "pagina ", "emitido em", "assinatura")):
            continue
        m1 = p_full.match(line)
        if m1:
            idx += 1
            parsed = _row_to_student(
                {"registration": m1.group(1), "full_name": m1.group(2), "status": m1.group(3) or "Ativo"},
                default_class_group=detected_turma,
                default_school_year=default_school_year,
                default_shift=default_shift,
                row_num=idx,
            )
            if parsed:
                students.append(parsed)
            continue

        m2 = p_num_name.match(line)
        if m2:
            idx += 1
            parsed = _row_to_student(
                {"full_name": m2.group(2), "status": m2.group(3) or "Ativo"},
                default_class_group=detected_turma,
                default_school_year=default_school_year,
                default_shift=default_shift,
                row_num=idx,
            )
            if parsed:
                students.append(parsed)

    if not students:
        raise ValueError(
            "Não foram encontrados estudantes legíveis no PDF. "
            "Para melhores resultados, exporte a lista do DED+ em Excel (.xlsx) ou CSV."
        )
    return students


def parse_ded_file(
    filename: str,
    content: bytes,
    default_class_group: str = "",
    default_school_year: str = "",
    default_shift: str = "Manhã",
) -> List[Dict[str, str]]:
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    if ext == "xlsx":
        return parse_ded_xlsx(content, default_class_group, default_school_year, default_shift)
    if ext == "csv":
        return parse_ded_csv(content, default_class_group, default_school_year, default_shift)
    if ext == "pdf":
        return parse_ded_pdf(content, default_class_group, default_school_year, default_shift)
    raise ValueError("Formato não suportado para importação DED+. Utilize arquivos .xlsx, .csv ou .pdf.")
