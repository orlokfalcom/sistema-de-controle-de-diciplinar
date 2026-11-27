"""População inicial de dados demonstrativos para testes e uso imediato."""
from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models import (
    AcademicPeriod,
    AlertConfig,
    InterventionPlan,
    Occurrence,
    Student,
    User,
)
from app.scoring import get_or_create_period_score, recalculate_student_period_score
from app.security import encrypt_sensitive, hash_password, log_audit


def seed_demo_data(db: Session) -> None:
    """Popula o banco de dados apenas se estiver vazio e garante usuário de teste."""
    if db.query(User).first() is not None:
        if not db.query(User).filter(User.email == "teste@escola.edu.br").first():
            db.add(
                User(
                    name="Usuário de Teste (Acesso Completo)",
                    email="teste@escola.edu.br",
                    password_hash=hash_password("Teste@2026"),
                    role="admin",
                )
            )
            db.commit()
        return

    # 1. Períodos avaliativos
    p1 = AcademicPeriod(
        name="1º Bimestre 2026",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 4, 15),
        is_active=False,
    )
    p2 = AcademicPeriod(
        name="2º Bimestre 2026",
        start_date=date(2026, 4, 16),
        end_date=date(2026, 7, 10),
        is_active=True,
    )
    db.add_all([p1, p2])
    db.flush()

    # 2. Configuração de alertas padrão
    alert_cfg = AlertConfig(
        preventiva_min=8.0,
        preventiva_max=9.0,
        acompanhamento_min=6.0,
        acompanhamento_max=7.99,
        intervencao_min=4.0,
        intervencao_max=5.99,
        coordenacao_below=4.0,
        auto_deduct_absence_allowed=False,
    )
    db.add(alert_cfg)

    # 3. Usuários (Admin, Coordenação, Professores)
    admin = User(
        name="Administrador Escolar",
        email="admin@escola.edu.br",
        password_hash=hash_password("Admin@2026"),
        role="admin",
    )
    teste_user = User(
        name="Usuário de Teste (Acesso Completo)",
        email="teste@escola.edu.br",
        password_hash=hash_password("Teste@2026"),
        role="admin",
    )
    coord = User(
        name="Profa. Beatriz Mendes (Coordenação)",
        email="coordenacao@escola.edu.br",
        password_hash=hash_password("Coord@2026"),
        role="coordenacao",
    )
    prof_ana = User(
        name="Profa. Ana Silva",
        email="ana.silva@escola.edu.br",
        password_hash=hash_password("Prof@2026"),
        role="professor",
    )
    prof_carlos = User(
        name="Prof. Carlos Lima",
        email="carlos.lima@escola.edu.br",
        password_hash=hash_password("Prof@2026"),
        role="professor",
    )
    db.add_all([admin, teste_user, coord, prof_ana, prof_carlos])
    db.flush()

    # 4. Estudantes
    students_data = [
        ("Lucas Pereira de Souza", "2026001", "9º Ano A", "9º Ano", "Manhã", "Marcos Souza", "(11) 98765-1101", "lucas.souza@aluno.escola.edu.br"),
        ("Mariana Oliveira Costa", "2026002", "9º Ano A", "9º Ano", "Manhã", "Cláudia Oliveira", "(11) 98765-1102", "mariana.oliveira@aluno.escola.edu.br"),
        ("Gabriel Santos Almeida", "2026003", "9º Ano A", "9º Ano", "Manhã", "Fernanda Santos", "(11) 98765-1103", "gabriel.almeida@aluno.escola.edu.br"),
        ("Sofia Rodrigues Ferreira", "2026004", "9º Ano A", "9º Ano", "Manhã", "Ricardo Ferreira", "(11) 98765-1104", "sofia.ferreira@aluno.escola.edu.br"),
        ("Rafael Martins Ribeiro", "2026005", "9º Ano B", "9º Ano", "Tarde", "Patrícia Martins", "(11) 98765-1105", "rafael.ribeiro@aluno.escola.edu.br"),
        ("Isabela Carvalho Gomes", "2026006", "9º Ano B", "9º Ano", "Tarde", "Eduardo Gomes", "(11) 98765-1106", "isabela.gomes@aluno.escola.edu.br"),
        ("Matheus Rocha Barbosa", "2026007", "9º Ano B", "9º Ano", "Tarde", "Sandra Rocha", "(11) 98765-1107", "matheus.barbosa@aluno.escola.edu.br"),
        ("Helena Dias Monteiro", "2026008", "1º Ano EM", "1º Ano EM", "Manhã", "Juliana Monteiro", "(11) 98765-1108", "helena.monteiro@aluno.escola.edu.br"),
        ("Pedro Henrique Castro", "2026009", "1º Ano EM", "1º Ano EM", "Manhã", "Roberto Castro", "(11) 98765-1109", "pedro.castro@aluno.escola.edu.br"),
        ("Laura Fernandes Teixeira", "2026010", "1º Ano EM", "1º Ano EM", "Manhã", "Vanessa Teixeira", "(11) 98765-1110", "laura.teixeira@aluno.escola.edu.br"),
    ]

    students = []
    for full_name, reg, cls, yr, shift, guardian, contact, email in students_data:
        st = Student(
            full_name=full_name,
            registration=reg,
            class_group=cls,
            school_year=yr,
            shift=shift,
            guardian_name=guardian,
            guardian_contact_enc=encrypt_sensitive(contact),
            institutional_email=email,
            status="Ativo",
        )
        db.add(st)
        students.append(st)
    db.flush()

    for st in students:
        get_or_create_period_score(db, st.id, p1.id)
        get_or_create_period_score(db, st.id, p2.id)

    # Contas de acesso para estudantes demonstrativos
    u_lucas = User(
        name="Lucas Pereira de Souza",
        email="lucas.souza@aluno.escola.edu.br",
        password_hash=hash_password("Aluno@2026"),
        role="estudante",
        student_id=students[0].id,
    )
    u_mariana = User(
        name="Mariana Oliveira Costa",
        email="mariana.oliveira@aluno.escola.edu.br",
        password_hash=hash_password("Aluno@2026"),
        role="estudante",
        student_id=students[1].id,
    )
    db.add_all([u_lucas, u_mariana])
    db.flush()

    now = datetime.now(timezone.utc)

    # 5. Ocorrências no 1º Bimestre (histórico para comparativo)
    p1_base = datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc)
    demo_occurrences = [
        # 1º Bimestre
        (students[0], p1, prof_ana, p1_base, "negativa", "Comportamento em sala", "Leve", -0.25, "Conversas paralelas durante a explicação de Matemática.", True, None, False),
        (students[0], p1, prof_carlos, p1_base + timedelta(days=5), "positiva", "Participação e engajamento", "Participação exemplar", 0.25, "Contribuiu com resolução no quadro e auxiliou colegas.", True, None, False),
        (students[2], p1, prof_ana, p1_base + timedelta(days=2), "negativa", "Cumprimento de atividades", "Moderada", -0.50, "Não entregou duas listas de exercícios seguidas sem justificativa.", True, None, False),
        (students[4], p1, prof_carlos, p1_base + timedelta(days=7), "negativa", "Convivência e respeito", "Grave", -1.00, "Desrespeito verbal com colega durante trabalho em grupo.", True, None, False),

        # 2º Bimestre (Ativo) - criando distribuição realista entre os níveis de alerta
        # Lucas (students[0]): 10 - 0.25 - 0.50 - 1.00 + 0.50 = 8.75 (Atenção preventiva)
        (students[0], p2, prof_ana, now - timedelta(days=18), "negativa", "Comportamento em sala", "Leve", -0.25, "Distração recorrente e uso inadequado de material durante leitura.", True, None, False),
        (students[0], p2, prof_carlos, now - timedelta(days=12), "negativa", "Cumprimento de atividades", "Moderada", -0.50, "Deixou de realizar as atividades propostas em duas aulas consecutivas.", True, "Tive dificuldade na tarefa, mas já conversei com o professor para recuperar.", False),
        (students[0], p2, prof_ana, now - timedelta(days=7), "negativa", "Convivência e respeito", "Grave", -1.00, "Desobediência recorrente às orientações de organização da sala.", False, None, True),
        (students[0], p2, prof_carlos, now - timedelta(days=2), "positiva", "Colaboração e liderança", "Evolução comportamental", 0.50, "Demonstrou melhora significativa na postura e ajudou na organização do grupo.", True, None, False),

        # Mariana (students[1]): mantém 10.00 com reconhecimentos positivos
        (students[1], p2, prof_ana, now - timedelta(days=14), "positiva", "Participação e engajamento", "Atitude de destaque", 1.00, "Apoio voluntário aos colegas com maior dificuldade em leitura.", True, None, False),
        (students[1], p2, prof_carlos, now - timedelta(days=4), "positiva", "Colaboração e liderança", "Liderança positiva", 0.50, "Coordenou o projeto interdisciplinar com empatia e responsabilidade.", True, None, False),

        # Gabriel (students[2]): 10 - 1.50 - 1.00 - 0.50 = 7.00 (Acompanhamento)
        (students[2], p2, prof_ana, now - timedelta(days=16), "negativa", "Convivência e respeito", "Muito grave", -1.50, "Agressão verbal e intimidação contra colega no intervalo.", True, None, False),
        (students[2], p2, prof_carlos, now - timedelta(days=9), "negativa", "Comportamento em sala", "Grave", -1.00, "Comportamento inadequado persistente após advertência verbal.", False, None, False),
        (students[2], p2, prof_ana, now - timedelta(days=3), "negativa", "Cumprimento de atividades", "Moderada", -0.50, "Interrupções constantes durante apresentação dos colegas.", False, None, False),

        # Rafael (students[4]): 10 - 2.00 - 1.50 - 1.00 - 0.50 = 5.00 (Intervenção pedagógica)
        (students[4], p2, prof_carlos, now - timedelta(days=15), "negativa", "Normas escolares", "Gravíssima", -2.00, "Envolvimento em agressão física no pátio escolar; família comunicada.", True, None, False),
        (students[4], p2, prof_ana, now - timedelta(days=10), "negativa", "Convivência e respeito", "Muito grave", -1.50, "Desrespeito grave à equipe docente durante mediação de conflito.", True, None, False),
        (students[4], p2, prof_carlos, now - timedelta(days=6), "negativa", "Comportamento em sala", "Grave", -1.00, "Recusa reiterada em permanecer na atividade proposta.", False, None, False),
        (students[4], p2, prof_ana, now - timedelta(days=2), "negativa", "Responsabilidade e organização", "Moderada", -0.50, "Não realização recorrente de atividades em sala.", False, None, False),

        # Pedro (students[8]): 10 - 2.00 - 1.50 - 1.50 - 1.50 = 3.50 (Encaminhamento para coordenação)
        (students[8], p2, prof_ana, now - timedelta(days=14), "negativa", "Normas escolares", "Gravíssima", -2.00, "Ocorrência de extrema gravidade envolvendo danos ao patrimônio escolar.", True, None, False),
        (students[8], p2, prof_carlos, now - timedelta(days=11), "negativa", "Convivência e respeito", "Muito grave", -1.50, "Intimidação e hostilidade verbal recorrente com colegas.", True, None, False),
        (students[8], p2, prof_ana, now - timedelta(days=5), "negativa", "Convivência e respeito", "Muito grave", -1.50, "Nova reincidência de agressão verbal em atividade coletiva.", False, None, False),
        (students[8], p2, prof_carlos, now - timedelta(days=1), "negativa", "Convivência e respeito", "Muito grave", -1.50, "Desrespeito grave durante atendimento pedagógico.", False, None, False),

        # Helena (students[7]): 10 - 0.25 + 0.25 = 10.00
        (students[7], p2, prof_carlos, now - timedelta(days=8), "negativa", "Responsabilidade e organização", "Leve", -0.25, "Atraso pontual na entrega da atividade prática.", True, None, False),
        (students[7], p2, prof_ana, now - timedelta(days=3), "positiva", "Participação e engajamento", "Participação exemplar", 0.25, "Excelente participação no debate sobre cidadania.", True, None, False),
    ]

    for st, per, teacher, dt, kind, cat, sev, delta, desc, ack, contest, clarif in demo_occurrences:
        occ = Occurrence(
            student_id=st.id,
            period_id=per.id,
            teacher_id=teacher.id,
            class_group=st.class_group,
            occurred_at=dt,
            kind=kind,
            category=cat,
            severity=sev,
            points_delta=delta,
            score_before=10.0,
            score_after=10.0,
            description=desc,
            status="em_revisao" if clarif else "ativa",
            clarification_requested=clarif,
            clarification_note="Coordenação solicita detalhamento sobre as mediações realizadas antes da marcação." if clarif else None,
            student_acknowledged=ack,
            student_acknowledged_at=dt + timedelta(hours=4) if ack else None,
            student_contestation=contest,
            student_contestation_at=dt + timedelta(hours=6) if contest else None,
        )
        db.add(occ)

    db.flush()

    # Recalcular todas as pontuações cronologicamente
    for st in students:
        recalculate_student_period_score(db, st.id, p1.id)
        recalculate_student_period_score(db, st.id, p2.id)

    # 6. Planos de intervenção pedagógica
    plans = [
        InterventionPlan(
            student_id=students[0].id,
            period_id=p2.id,
            created_by_id=coord.id,
            title="Acompanhamento de foco e organização em sala",
            pedagogical_guidance="Sentar próximo ao quadro, combinar pausas estruturadas e reforçar feedbacks positivos semanais.",
            improvement_goals="Manter participação construtiva por 3 semanas consecutivas e recuperar pontuação para >= 9,50.",
            status="em_andamento",
        ),
        InterventionPlan(
            student_id=students[4].id,
            period_id=p2.id,
            created_by_id=coord.id,
            title="Plano de mediação socioemocional e diálogo",
            pedagogical_guidance="Encontros quinzenais com orientação educacional, práticas restaurativas e alinhamento com a família.",
            improvement_goals="Reduzir conflitos interpessoais a zero e participar de atividades colaborativas.",
            status="em_andamento",
        ),
        InterventionPlan(
            student_id=students[8].id,
            period_id=p2.id,
            created_by_id=coord.id,
            title="Encaminhamento e acompanhamento intensivo da coordenação",
            pedagogical_guidance="Reunião presencial com responsáveis, acompanhamento diário de rotina e escuta ativa.",
            improvement_goals="Cumprir combinados de convivência e iniciar recuperação gradual com ações positivas.",
            status="em_andamento",
        ),
    ]
    db.add_all(plans)

    log_audit(
        db,
        actor=admin,
        action="SEED_DEMO_DATA",
        entity_type="system",
        entity_id="init",
        details={"students": len(students), "periods": 2},
    )
    db.commit()
