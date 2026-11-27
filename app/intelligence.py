"""Módulo de Inteligência Pedagógica e Assistente Explicável (NEXUS EDU)."""
from collections import Counter
from typing import List, Optional
from sqlalchemy.orm import Session

from app.models import AlertConfig, Occurrence, PidePlan, Student, StudentDimensionScore
from app.scoring import classify_alert, get_or_create_period_score

DIMENSIONS_CATALOG = {
    "desenvolvimento_academico": {
        "label": "Desenvolvimento Acadêmico",
        "competencies": ["Participação nas aulas", "Realização de atividades", "Resolução de problemas", "Pensamento crítico e criatividade", "Autonomia intelectual"],
    },
    "convivencia_responsabilidade": {
        "label": "Comportamento e Convivência",
        "competencies": ["Respeito aos colegas", "Respeito aos professores", "Cumprimento dos combinados", "Organização e pontualidade", "Resolução de conflitos"],
    },
    "desenvolvimento_socioemocional": {
        "label": "Desenvolvimento Socioemocional (CASEL/BNCC)",
        "competencies": ["Autoconhecimento", "Autocontrole", "Empatia", "Relacionamento interpessoal", "Tomada de decisões responsáveis", "Resiliência"],
    },
    "participacao_comprometimento": {
        "label": "Participação, Protagonismo e Comprometimento",
        "competencies": ["Iniciativa", "Liderança positiva", "Participação em projetos", "Ajuda aos colegas", "Cumprimento de prazos", "Responsabilidade social"],
    },
}

RECOVERY_ACTION_TYPES = [
    {"key": "reflexao_orientada", "label": "Reflexão orientada", "default_reward": 0.50},
    {"key": "atividade_responsabilidade", "label": "Atividade de responsabilidade", "default_reward": 0.50},
    {"key": "projeto_colaborativo", "label": "Projeto colaborativo", "default_reward": 0.75},
    {"key": "mediacao_conflitos", "label": "Mediação de conflitos", "default_reward": 0.50},
    {"key": "acao_reparacao", "label": "Ação de reparação", "default_reward": 0.75},
    {"key": "meta_individual", "label": "Meta individual cumprida", "default_reward": 0.50},
    {"key": "acompanhamento_docente", "label": "Acompanhamento com professor", "default_reward": 0.50},
]

RESTORATIVE_STEPS = [
    "registro",
    "identificacao_restrita",
    "relatos",
    "escuta",
    "analise",
    "proposta_mediacao",
    "compromissos",
    "acompanhamento",
    "encerrado",
]


def generate_pedagogical_insights(db: Session, period_id: int, cfg: Optional[AlertConfig] = None) -> dict:
    """Analisa padrões reais do banco e gera recomendações explicáveis (sem diagnósticos ou punições)."""
    students = db.query(Student).filter(Student.status == "Ativo").all()
    occs = db.query(Occurrence).filter(Occurrence.period_id == period_id, Occurrence.status != "anulada").all()

    insights: List[dict] = []
    turma_neg = Counter()
    turma_total = Counter()

    for st in students:
        turma_total[st.class_group] += 1
        st_occs = [o for o in occs if o.student_id == st.id]
        neg_occs = [o for o in st_occs if o.kind == "negativa"]
        pos_occs = [o for o in st_occs if o.kind == "positiva"]
        score = get_or_create_period_score(db, st.id, period_id, initial_score=cfg.max_total_score if cfg else 10.0).current_score
        alert = classify_alert(score, cfg)

        if neg_occs:
            turma_neg[st.class_group] += len(neg_occs)
            top_cat, top_cnt = Counter(o.category for o in neg_occs).most_common(1)[0]
            if top_cnt >= 2:
                insights.append({
                    "type": "recorrencia",
                    "priority": "alta" if top_cnt >= 3 else "media",
                    "student_id": st.id,
                    "student_name": st.full_name,
                    "class_group": st.class_group,
                    "title": f"Repetição em '{top_cat}' ({top_cnt}x)",
                    "explanation": f"Foram observados {top_cnt} registros na categoria '{top_cat}' neste período.",
                    "recommendation": "Recomenda-se diálogo individual, revisão de combinados e plano de recuperação orientada.",
                })

        if len(pos_occs) >= 2 and not neg_occs:
            insights.append({
                "type": "protagonismo",
                "priority": "positiva",
                "student_id": st.id,
                "student_name": st.full_name,
                "class_group": st.class_group,
                "title": "Potencial de protagonismo e liderança",
                "explanation": f"Estudante acumula {len(pos_occs)} reconhecimentos positivos sem ocorrências negativas.",
                "recommendation": "Convidar para monitoria colaborativa ou liderança de projetos coletivos.",
            })

        if len(neg_occs) >= 1 and len(pos_occs) >= 1 and st_occs and sorted(st_occs, key=lambda x: x.occurred_at)[-1].kind == "positiva":
            insights.append({
                "type": "evolucao",
                "priority": "positiva",
                "student_id": st.id,
                "student_name": st.full_name,
                "class_group": st.class_group,
                "title": "Evolução positiva em curso",
                "explanation": "O registro mais recente do estudante é um reconhecimento positivo após desafios anteriores.",
                "recommendation": "Reforçar o reconhecimento junto à família e manter acompanhamento construtivo.",
            })

        if alert["level"] in ("intervencao", "coordenacao"):
            has_pide = db.query(PidePlan).filter(PidePlan.student_id == st.id, PidePlan.period_id == period_id, PidePlan.status == "ativo").first()
            if not has_pide:
                insights.append({
                    "type": "apoio_individual",
                    "priority": "alta",
                    "student_id": st.id,
                    "student_name": st.full_name,
                    "class_group": st.class_group,
                    "title": "Necessidade de PIDE e acompanhamento",
                    "explanation": f"Pontuação atual ({score:.2f}) encontra-se na faixa '{alert['label']}' sem PIDE ativo.",
                    "recommendation": "Elaborar Plano Individual de Desenvolvimento do Estudante (PIDE) com metas de curto prazo.",
                })

    for turma, cnt in turma_neg.items():
        if turma_total[turma] and cnt / turma_total[turma] >= 1.5:
            insights.append({
                "type": "estrategia_coletiva",
                "priority": "media",
                "student_id": None,
                "student_name": turma,
                "class_group": turma,
                "title": f"Turma {turma} demanda estratégia coletiva",
                "explanation": f"Média de {cnt / turma_total[turma]:.1f} ocorrências negativas por estudante no período.",
                "recommendation": "Realizar roda de conversa, pactuação coletiva de combinados e projeto socioemocional.",
            })

    return {
        "total_insights": len(insights),
        "insights": insights,
        "disclaimer": (
            "As recomendações são explicáveis e baseadas exclusivamente nos registros pedagógicos. "
            "Não realizam diagnósticos psicológicos nem aplicam decisões disciplinares automáticas."
        ),
    }


def assist_pedagogical_query(db: Session, period_id: int, student_id: Optional[int], task: str, cfg: Optional[AlertConfig] = None) -> dict:
    """Assistente pedagógico explicável para planos PIDE, reuniões, recuperação e resumos."""
    st = db.query(Student).filter(Student.id == student_id).first() if student_id else None
    if st:
        occs = db.query(Occurrence).filter(Occurrence.student_id == st.id, Occurrence.period_id == period_id, Occurrence.status != "anulada").all()
        neg = [o for o in occs if o.kind == "negativa"]
        pos = [o for o in occs if o.kind == "positiva"]
        score = get_or_create_period_score(db, st.id, period_id, initial_score=cfg.max_total_score if cfg else 10.0).current_score
        cats = ", ".join(sorted({o.category for o in neg})) or "nenhuma recorrência negativa"

        if task == "pide":
            return {
                "title": f"Sugestão de PIDE — {st.full_name}",
                "content": (
                    f"Diagnóstico descritivo: Estudante da turma {st.class_group} com pontuação atual {score:.2f}, "
                    f"{len(pos)} reconhecimento(s) positivo(s) e {len(neg)} ocorrência(s) negativa(s) ({cats}).\n"
                    f"Objetivos de curto prazo: Fortalecer autorregulação e participação ativa nas aulas nas próximas 3 semanas.\n"
                    f"Estratégias sugeridas: Feedback positivo semanal, combinados claros e ação de recuperação colaborativa."
                ),
            }
        if task == "reuniao":
            return {
                "title": f"Pauta de Reunião Pedagógica — {st.full_name}",
                "content": (
                    f"1. Contextualização: Saldo atual {score:.2f} | Positivos: {len(pos)} | Negativos: {len(neg)}.\n"
                    f"2. Pontos de atenção observados: {cats}.\n"
                    f"3. Escuta ativa da família e do estudante para alinhamento de metas educativas."
                ),
            }
        return {
            "title": f"Resumo de Acompanhamento — {st.full_name}",
            "content": (
                f"Estudante {st.full_name} ({st.class_group}) apresenta {len(pos)} registro(s) positivo(s) e "
                f"{len(neg)} negativo(s) no período, com saldo {score:.2f}. "
                f"Sugestão: incentivar participação em projetos colaborativos e acompanhamento docente contínuo."
            ),
        }

    # Visão geral institucional
    all_insights = generate_pedagogical_insights(db, period_id, cfg)
    return {
        "title": "Síntese Inteligente da Escola",
        "content": (
            f"Foram identificados {all_insights['total_insights']} pontos de atenção e oportunidades pedagógicas no período. "
            f"Priorize os estudantes com necessidade de PIDE ativo e as turmas indicadas para mediação coletiva."
        ),
    }
