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
