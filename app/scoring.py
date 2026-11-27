"""Regras pedagógicas de pontuação, cálculo cronológico e classificação de alertas."""
from typing import Optional
from sqlalchemy.orm import Session

from app.config import INITIAL_SCORE, MAX_DEDUCTION_PER_OCCURRENCE, MAX_SCORE, MIN_SCORE
from app.models import AlertConfig, Occurrence, StudentPeriodScore

NEGATIVE_SEVERITY_WEIGHTS = {
    "Leve": {
        "weight": 0.125,
        "examples": "Conversas excessivas, distração, atraso pontual na atividade",
    },
    "Moderada": {
        "weight": 0.25,
        "examples": "Não realização recorrente de atividades, interrupções constantes",
    },
    "Grave": {
        "weight": 0.50,
        "examples": "Desrespeito, desobediência recorrente, comportamento inadequado",
    },
    "Muito grave": {
        "weight": 0.75,
        "examples": "Agressões verbais, intimidação, desrespeito grave",
    },
    "Gravíssima": {
        "weight": 1.00,
        "examples": "Agressão física ou ocorrência excepcional de extrema gravidade",
    },
}


def compute_severity_distribution(max_deduction: float = MAX_DEDUCTION_PER_OCCURRENCE) -> dict:
    """Gera automaticamente a distribuição dos valores de gravidade até o teto máximo definido."""
    cap = round(max(0.25, min(MAX_SCORE, float(max_deduction))), 2)
    dist = {}
    for name, info in NEGATIVE_SEVERITY_WEIGHTS.items():
        val = round(cap * info["weight"], 2)
        if val < 0.05:
            val = 0.05
        dist[name] = {
            "delta": -val,
            "examples": info["examples"],
            "weight": info["weight"],
        }
    return dist


NEGATIVE_SEVERITIES = compute_severity_distribution(MAX_DEDUCTION_PER_OCCURRENCE)

POSITIVE_RECOGNITIONS = {
    "Participação exemplar": 0.25,
    "Colaboração com colegas": 0.25,
    "Excelente desempenho em atividades": 0.50,
    "Liderança positiva": 0.50,
    "Evolução comportamental": 0.50,
    "Atitude de destaque": 1.00,
}

OCCURRENCE_CATEGORIES = [
    "Comportamento em sala",
    "Participação e engajamento",
    "Cumprimento de atividades",
    "Convivência e respeito",
    "Responsabilidade e organização",
    "Colaboração e liderança",
    "Normas escolares",
    "Falta / Atraso (requer critério configurado)",
]


def validate_and_resolve_delta(
    kind: str,
    severity: str,
    custom_delta: Optional[float] = None,
    category: str = "",
    auto_deduct_absence_allowed: bool = False,
    max_deduction_limit: float = MAX_DEDUCTION_PER_OCCURRENCE,
) -> float:
    """Valida tipo, gravidade, justificativa de faltas e limite máximo configurado pelo administrador."""
    if kind not in ("negativa", "positiva"):
        raise ValueError("Tipo de ocorrência deve ser 'negativa' ou 'positiva'.")

    if kind == "negativa":
        if (
            "falta" in category.lower() or "atraso" in category.lower()
        ) and not auto_deduct_absence_allowed:
            raise ValueError(
                "Descontos por faltas ou atrasos não são permitidos sem critério escolar previamente configurado."
            )

        severities_map = compute_severity_distribution(max_deduction_limit)
        if severity not in severities_map:
            raise ValueError(f"Gravidade inválida: {severity}.")

        default_delta = severities_map[severity]["delta"]
        delta = default_delta if custom_delta is None else float(custom_delta)
        if delta >= 0:
            delta = -abs(delta)
        if abs(delta) > round(max_deduction_limit, 2):
            raise ValueError(
                f"Nenhuma marcação negativa pode retirar mais de {max_deduction_limit:.2f} pontos."
            )
        if delta == 0:
            raise ValueError("O desconto deve ser maior que zero.")
        return round(delta, 2)

    # Positiva
    if severity not in POSITIVE_RECOGNITIONS and custom_delta is None:
        raise ValueError(f"Classificação positiva inválida: {severity}.")
    delta = POSITIVE_RECOGNITIONS.get(severity, 0.25) if custom_delta is None else float(custom_delta)
    if delta <= 0:
        raise ValueError("Anotação positiva deve adicionar pontuação maior que zero.")
    if delta > MAX_DEDUCTION_PER_OCCURRENCE:
        raise ValueError("Anotação positiva não pode exceder 2,00 pontos por registro.")
    return round(delta, 2)


def clamp_score(score: float, max_score: float = MAX_SCORE) -> float:
    """Garante que a pontuação permaneça estritamente entre 0.00 e o teto máximo configurado."""
    return round(max(MIN_SCORE, min(max_score, score)), 2)


def get_or_create_period_score(
    db: Session,
    student_id: int,
    period_id: int,
    initial_score: float = INITIAL_SCORE,
) -> StudentPeriodScore:
    record = (
        db.query(StudentPeriodScore)
        .filter(StudentPeriodScore.student_id == student_id, StudentPeriodScore.period_id == period_id)
        .first()
    )
    if not record:
        record = StudentPeriodScore(
            student_id=student_id,
            period_id=period_id,
            current_score=round(initial_score, 2),
        )
        db.add(record)
        db.flush()
    return record


def recalculate_student_period_score(
    db: Session,
    student_id: int,
    period_id: int,
    max_score: float = INITIAL_SCORE,
) -> float:
    """Recalcula cronologicamente a pontuação do estudante no período, garantindo piso 0 e teto configurável."""
    occurrences = (
        db.query(Occurrence)
        .filter(
            Occurrence.student_id == student_id,
            Occurrence.period_id == period_id,
        )
        .order_by(Occurrence.occurred_at.asc(), Occurrence.id.asc())
        .all()
    )

    running = round(max_score, 2)
    for occ in occurrences:
        if occ.status == "anulada":
            occ.score_before = round(running, 2)
            occ.score_after = round(running, 2)
            continue
        occ.score_before = round(running, 2)
        running = clamp_score(running + occ.points_delta, max_score=max_score)
        occ.score_after = round(running, 2)

    score_row = get_or_create_period_score(db, student_id, period_id, initial_score=max_score)
    score_row.current_score = round(running, 2)
    db.flush()
    return score_row.current_score


def classify_alert(score: float, config: Optional[AlertConfig] = None) -> dict:
    """Classifica o nível de alerta preventivo com base na pontuação atual."""
    prev_min = config.preventiva_min if config else 8.0
    prev_max = config.preventiva_max if config else 9.0
    acomp_min = config.acompanhamento_min if config else 6.0
    acomp_max = config.acompanhamento_max if config else 7.99
    interv_min = config.intervencao_min if config else 4.0
    interv_max = config.intervencao_max if config else 5.99
    coord_below = config.coordenacao_below if config else 4.0
    max_total = config.max_total_score if config else MAX_SCORE

    if score < coord_below:
        return {
            "level": "coordenacao",
            "label": "Encaminhamento para análise da coordenação",
            "color": "danger",
            "needs_attention": True,
        }
    if interv_min <= score <= interv_max:
        return {
            "level": "intervencao",
            "label": "Intervenção pedagógica",
            "color": "orange",
            "needs_attention": True,
        }
    if acomp_min <= score <= acomp_max:
        return {
            "level": "acompanhamento",
            "label": "Acompanhamento",
            "color": "warning",
            "needs_attention": True,
        }
    if prev_min <= score <= prev_max:
        return {
            "level": "preventiva",
            "label": "Atenção preventiva",
            "color": "info",
            "needs_attention": True,
        }
    return {
        "level": "regular",
        "label": "Adequado" if score < max_total else "Pontuação máxima",
        "color": "success",
        "needs_attention": False,
    }
