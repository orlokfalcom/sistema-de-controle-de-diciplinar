"""Modelos ORM SQLAlchemy para o sistema pedagógico."""
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(30), nullable=False, index=True)  # admin, coordenacao, professor, estudante
    active = Column(Boolean, default=True, nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    student = relationship("Student", foreign_keys=[student_id])


class AcademicPeriod(Base):
    __tablename__ = "academic_periods"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    is_active = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AlertConfig(Base):
    __tablename__ = "alert_configs"

    id = Column(Integer, primary_key=True, index=True)
    preventiva_min = Column(Float, default=8.0, nullable=False)
    preventiva_max = Column(Float, default=9.0, nullable=False)
    acompanhamento_min = Column(Float, default=6.0, nullable=False)
    acompanhamento_max = Column(Float, default=7.99, nullable=False)
    intervencao_min = Column(Float, default=4.0, nullable=False)
    intervencao_max = Column(Float, default=5.99, nullable=False)
    coordenacao_below = Column(Float, default=4.0, nullable=False)
    max_deduction_limit = Column(Float, default=2.0, nullable=False)
    max_total_score = Column(Float, default=10.0, nullable=False)
    auto_deduct_absence_allowed = Column(Boolean, default=False, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(200), nullable=False, index=True)
    registration = Column(String(50), unique=True, nullable=False, index=True)  # Matrícula
    class_group = Column(String(50), nullable=False, index=True)  # Turma
    school_year = Column(String(50), nullable=False)  # Ano escolar
    shift = Column(String(30), nullable=False)  # Turno: Manhã, Tarde, Noite, Integral
    guardian_name = Column(String(180), nullable=False)  # Responsável
    guardian_contact_enc = Column(Text, nullable=True)  # Contato criptografado (LGPD)
    institutional_email = Column(String(180), nullable=True)
    status = Column(String(30), default="Ativo", nullable=False)  # Ativo, Transferido, Afastado, Concluído
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    period_scores = relationship("StudentPeriodScore", back_populates="student", cascade="all, delete-orphan")
    occurrences = relationship("Occurrence", back_populates="student", cascade="all, delete-orphan")
    interventions = relationship("InterventionPlan", back_populates="student", cascade="all, delete-orphan")


class StudentPeriodScore(Base):
    __tablename__ = "student_period_scores"
    __table_args__ = (UniqueConstraint("student_id", "period_id", name="uq_student_period"),)

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    current_score = Column(Float, default=10.0, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student = relationship("Student", back_populates="period_scores")
    period = relationship("AcademicPeriod")


class Occurrence(Base):
    __tablename__ = "occurrences"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    class_group = Column(String(50), nullable=False, index=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False, index=True)
    kind = Column(String(20), nullable=False, index=True)  # negativa | positiva
    category = Column(String(100), nullable=False, index=True)
    severity = Column(String(60), nullable=False)  # Leve, Moderada, Grave, Muito grave, Gravíssima, ou tipo positivo
    points_delta = Column(Float, nullable=False)
    score_before = Column(Float, nullable=False)
    score_after = Column(Float, nullable=False)
    description = Column(Text, nullable=False)  # Justificativa obrigatória
    evidence_filename = Column(String(255), nullable=True)
    evidence_path = Column(String(500), nullable=True)
    status = Column(String(30), default="ativa", nullable=False, index=True)  # ativa, em_revisao, corrigida, anulada
    clarification_requested = Column(Boolean, default=False, nullable=False)
    clarification_note = Column(Text, nullable=True)
    coordination_note = Column(Text, nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    student_acknowledged = Column(Boolean, default=False, nullable=False)
    student_acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    student_contestation = Column(Text, nullable=True)
    student_contestation_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student = relationship("Student", back_populates="occurrences")
    period = relationship("AcademicPeriod")
    teacher = relationship("User", foreign_keys=[teacher_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id])


class InterventionPlan(Base):
    __tablename__ = "intervention_plans"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    title = Column(String(200), nullable=False)
    pedagogical_guidance = Column(Text, nullable=False)
    improvement_goals = Column(Text, nullable=False)
    status = Column(String(30), default="em_andamento", nullable=False)  # em_andamento, concluido, arquivado
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student = relationship("Student", back_populates="interventions")
    period = relationship("AcademicPeriod")
    created_by = relationship("User", foreign_keys=[created_by_id])


class AuditLog(Base):
    """Registro imutável de auditoria (append-only)."""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    actor_id = Column(Integer, nullable=True, index=True)
    actor_name = Column(String(150), nullable=False)
    actor_role = Column(String(30), nullable=False)
    action = Column(String(80), nullable=False, index=True)
    entity_type = Column(String(60), nullable=False, index=True)
    entity_id = Column(String(60), nullable=True)
    details_json = Column(Text, nullable=False)
    ip_address = Column(String(64), nullable=True)


class StudentDimensionScore(Base):
    """4 indicadores independentes de desenvolvimento por estudante e período."""
    __tablename__ = "student_dimension_scores"
    __table_args__ = (UniqueConstraint("student_id", "period_id", "dimension_key", name="uq_student_period_dim"),)

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    dimension_key = Column(String(60), nullable=False, index=True)
    score = Column(Float, default=10.0, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class DimensionAssessment(Base):
    """Registros formativos nas 6 dimensões pedagógicas (sem diagnóstico psicológico)."""
    __tablename__ = "dimension_assessments"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    dimension = Column(String(60), nullable=False, index=True)
    competency = Column(String(120), nullable=False)
    observation = Column(Text, nullable=False)
    evidence_note = Column(Text, nullable=True)
    points_delta = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    student = relationship("Student")
    teacher = relationship("User", foreign_keys=[teacher_id])


class PidePlan(Base):
    """PIDE — Plano Individual de Desenvolvimento do Estudante."""
    __tablename__ = "pide_plans"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    descriptive_diagnosis = Column(Text, nullable=False)
    strengths = Column(Text, nullable=False)
    development_areas = Column(Text, nullable=False)
    short_term_objectives = Column(Text, nullable=False)
    measurable_goals = Column(Text, nullable=False)
    strategies = Column(Text, nullable=False)
    responsible_parties = Column(String(255), nullable=False)
    review_deadline = Column(Date, nullable=True)
    evolution_log = Column(Text, default="", nullable=False)
    status = Column(String(30), default="ativo", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student = relationship("Student")
    created_by = relationship("User", foreign_keys=[created_by_id])


class RestorativeMediation(Base):
    """Sistema de Mediação e Justiça Restaurativa com proteção de identidade e risco."""
    __tablename__ = "restorative_mediations"

    id = Column(Integer, primary_key=True, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    title = Column(String(200), nullable=False)
    involved_student_ids_json = Column(Text, default="[]", nullable=False)  # Acesso restrito
    situation_summary = Column(Text, nullable=False)
    accounts_and_listening = Column(Text, default="", nullable=False)
    analysis = Column(Text, default="", nullable=False)
    mediation_proposal = Column(Text, default="", nullable=False)
    commitments = Column(Text, default="", nullable=False)
    followup_notes = Column(Text, default="", nullable=False)
    safety_risk_flag = Column(Boolean, default=False, nullable=False)
    step = Column(String(40), default="registro", nullable=False)
    status = Column(String(30), default="em_andamento", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class RecoveryAction(Base):
    """Ações educativas de recuperação pedagógica (sem tarefas humilhantes)."""
    __tablename__ = "recovery_actions"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_id = Column(Integer, ForeignKey("academic_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    action_type = Column(String(80), nullable=False)
    description = Column(Text, nullable=False)
    points_reward = Column(Float, default=0.5, nullable=False)
    status = Column(String(30), default="pendente", nullable=False)  # pendente | concluida
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    student = relationship("Student")


class GovernanceConsent(Base):
    """Registro de consentimento e conformidade LGPD/ECA/LDB."""
    __tablename__ = "governance_consents"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True)
    guardian_name = Column(String(180), nullable=False)
    purpose = Column(String(200), nullable=False)
    granted = Column(Boolean, default=True, nullable=False)
    retention_days = Column(Integer, default=1825, nullable=False)  # 5 anos
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
