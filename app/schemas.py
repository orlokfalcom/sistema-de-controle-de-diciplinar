"""Esquemas Pydantic de entrada e saída da API."""
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=150)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=6, max_length=100)
    role: str = "professor"


class StudentCreate(BaseModel):
    full_name: str = Field(..., min_length=3, max_length=200)
    registration: str = Field(..., min_length=2, max_length=50)
    class_group: str = Field(..., min_length=1, max_length=50)
    school_year: str = Field(..., min_length=1, max_length=50)
    shift: str = Field(..., min_length=1, max_length=30)
    guardian_name: str = Field(..., min_length=3, max_length=180)
    guardian_contact: Optional[str] = None
    institutional_email: Optional[str] = None
    status: str = "Ativo"


class StudentUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=3, max_length=200)
    class_group: Optional[str] = None
    school_year: Optional[str] = None
    shift: Optional[str] = None
    guardian_name: Optional[str] = None
    guardian_contact: Optional[str] = None
    institutional_email: Optional[str] = None
    status: Optional[str] = None


class OccurrenceCreate(BaseModel):
    student_id: int
    period_id: Optional[int] = None
    class_group: Optional[str] = None
    occurred_at: Optional[datetime] = None
    kind: str  # negativa | positiva
    category: str = Field(..., min_length=2, max_length=100)
    severity: str = Field(..., min_length=2, max_length=60)
    points_delta: Optional[float] = None
    description: str = Field(..., min_length=10)

    @field_validator("description")
    @classmethod
    def description_must_not_be_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 10:
            raise ValueError("A justificativa detalhada deve possuir ao menos 10 caracteres.")
        return cleaned


class OccurrenceUpdate(BaseModel):
    category: Optional[str] = None
    severity: Optional[str] = None
    points_delta: Optional[float] = None
    description: Optional[str] = None


class CoordinationReviewRequest(BaseModel):
    action: str  # solicitar_esclarecimento | corrigir | anular | aprovar
    coordination_note: str = Field(..., min_length=5)
    new_severity: Optional[str] = None
    new_points_delta: Optional[float] = None
    new_description: Optional[str] = None


class StudentContestationRequest(BaseModel):
    contestation: str = Field(..., min_length=5, max_length=2000)


class InterventionPlanCreate(BaseModel):
    student_id: int
    period_id: Optional[int] = None
    title: str = Field(..., min_length=4, max_length=200)
    pedagogical_guidance: str = Field(..., min_length=10)
    improvement_goals: str = Field(..., min_length=10)


class InterventionPlanUpdate(BaseModel):
    title: Optional[str] = None
    pedagogical_guidance: Optional[str] = None
    improvement_goals: Optional[str] = None
    status: Optional[str] = None


class AlertConfigUpdate(BaseModel):
    preventiva_min: float = Field(..., ge=0, le=10)
    preventiva_max: float = Field(..., ge=0, le=10)
    acompanhamento_min: float = Field(..., ge=0, le=10)
    acompanhamento_max: float = Field(..., ge=0, le=10)
    intervencao_min: float = Field(..., ge=0, le=10)
    intervencao_max: float = Field(..., ge=0, le=10)
    coordenacao_below: float = Field(..., ge=0, le=1000)
    max_deduction_limit: float = Field(2.0, gt=0, le=1000)
    max_total_score: float = Field(10.0, gt=0, le=1000)
    auto_deduct_absence_allowed: bool = False


class PeriodCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    start_date: date
    end_date: date
    is_active: bool = False


class UserCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=150)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=6, max_length=100)
    role: str
    student_id: Optional[int] = None


class DedImportConfirmRequest(BaseModel):
    students: list[StudentCreate]
    update_existing: bool = True


class TeacherProfileInput(BaseModel):
    name: str = Field(..., min_length=3, max_length=150)
    email: str = Field(..., min_length=5, max_length=180)
    password: Optional[str] = None
    role: str = "professor"


class TeacherAccessBatchRequest(BaseModel):
    teachers: list[TeacherProfileInput]

