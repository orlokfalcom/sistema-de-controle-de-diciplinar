"""Aplicação principal FastAPI — Sistema de Controle Pedagógico e Acompanhamento Comportamental."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import shutil
import string
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, or_, text
from sqlalchemy.orm import Session

from app.config import BACKUP_DIR, DATA_DIR, SESSION_COOKIE_NAME, SESSION_MAX_AGE_SECONDS, UPLOAD_DIR
from app.database import Base, SessionLocal, engine, get_db
from app.models import (
    AcademicPeriod,
    AlertConfig,
    AuditLog,
    DimensionAssessment,
    GovernanceConsent,
    InterventionPlan,
    Occurrence,
    PidePlan,
    RecoveryAction,
    RestorativeMediation,
    Student,
    StudentDimensionScore,
    StudentPeriodScore,
    User,
)
from app.intelligence import (
    DIMENSIONS_CATALOG,
    RECOVERY_ACTION_TYPES,
    RESTORATIVE_STEPS,
    assist_pedagogical_query,
    generate_pedagogical_insights,
)
from app.reports import build_excel_report, build_pdf_report
from app.importer import parse_ded_file
from app.schemas import (
    AlertConfigUpdate,
    AssistantQueryRequest,
    CollectiveOccurrenceCreate,
    CoordinationReviewRequest,
    DedImportConfirmRequest,
    DimensionAssessmentCreate,
    GovernanceConsentCreate,
    InterventionPlanCreate,
    InterventionPlanUpdate,
    LoginRequest,
    MediationCreate,
    MediationUpdate,
    OccurrenceCreate,
    OccurrenceUpdate,
    PeriodCreate,
    PidePlanCreate,
    PidePlanUpdate,
    RecoveryActionCreate,
    RegisterRequest,
    StudentContestationRequest,
    StudentCreate,
    StudentUpdate,
    TeacherAccessBatchRequest,
    UserCreate,
)
from app.scoring import (
    OCCURRENCE_CATEGORIES,
    POSITIVE_RECOGNITIONS,
    classify_alert,
    compute_severity_distribution,
    get_or_create_period_score,
    recalculate_student_period_score,
    validate_and_resolve_delta,
)
from app.security import (
    create_session_token,
    decrypt_sensitive,
    encrypt_sensitive,
    get_current_user,
    hash_password,
    log_audit,
    require_roles,
    verify_password,
)
from app.seed import seed_demo_data

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    insp = inspect(engine)
    if "alert_configs" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("alert_configs")}
        if "max_deduction_limit" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE alert_configs ADD COLUMN max_deduction_limit FLOAT DEFAULT 2.0 NOT NULL"))
        if "max_total_score" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE alert_configs ADD COLUMN max_total_score FLOAT DEFAULT 10.0 NOT NULL"))
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Sistema de Controle Pedagógico e Acompanhamento Comportamental",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _active_period(db: Session, period_id: Optional[int] = None) -> AcademicPeriod:
    if period_id:
        p = db.query(AcademicPeriod).filter(AcademicPeriod.id == period_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="Período avaliativo não encontrado.")
        return p
    p = db.query(AcademicPeriod).filter(AcademicPeriod.is_active.is_(True)).first()
    if not p:
        p = db.query(AcademicPeriod).order_by(AcademicPeriod.id.desc()).first()
    if not p:
        raise HTTPException(status_code=400, detail="Nenhum período avaliativo cadastrado.")
    return p


def _alert_config(db: Session) -> AlertConfig:
    cfg = db.query(AlertConfig).first()
    if not cfg:
        cfg = AlertConfig()
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _serialize_occurrence(occ: Occurrence) -> dict:
    return {
        "id": occ.id,
        "student_id": occ.student_id,
        "student_name": occ.student.full_name if occ.student else None,
        "student_registration": occ.student.registration if occ.student else None,
        "period_id": occ.period_id,
        "period_name": occ.period.name if occ.period else None,
        "teacher_id": occ.teacher_id,
        "teacher_name": occ.teacher.name if occ.teacher else None,
        "class_group": occ.class_group,
        "occurred_at": occ.occurred_at.isoformat() if occ.occurred_at else None,
        "kind": occ.kind,
        "category": occ.category,
        "severity": occ.severity,
        "points_delta": occ.points_delta,
        "score_before": occ.score_before,
        "score_after": occ.score_after,
        "description": occ.description,
        "evidence_filename": occ.evidence_filename,
        "has_evidence": bool(occ.evidence_path),
        "status": occ.status,
        "clarification_requested": occ.clarification_requested,
        "clarification_note": occ.clarification_note,
        "coordination_note": occ.coordination_note,
        "reviewed_by_name": occ.reviewed_by.name if occ.reviewed_by else None,
        "reviewed_at": occ.reviewed_at.isoformat() if occ.reviewed_at else None,
        "student_acknowledged": occ.student_acknowledged,
        "student_acknowledged_at": occ.student_acknowledged_at.isoformat() if occ.student_acknowledged_at else None,
        "student_contestation": occ.student_contestation,
        "student_contestation_at": occ.student_contestation_at.isoformat() if occ.student_contestation_at else None,
        "created_at": occ.created_at.isoformat() if occ.created_at else None,
    }


@app.get("/", response_class=HTMLResponse)
def serve_index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>Sistema Pedagógico em inicialização...</h1>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Autenticação e Sessão
# ---------------------------------------------------------------------------
@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower(), User.active.is_(True)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="E-mail ou senha inválidos.")

    token = create_session_token(user)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_MAX_AGE_SECONDS,
    )
    log_audit(
        db,
        actor=user,
        action="LOGIN",
        entity_type="auth",
        entity_id=user.id,
        details={"email": user.email},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "student_id": user.student_id,
    }


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="E-mail já cadastrado.")
    role = payload.role if payload.role in ("professor", "estudante") else "professor"
    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=role,
        active=True,
    )
    db.add(user)
    db.flush()
    token = create_session_token(user)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_MAX_AGE_SECONDS,
    )
    log_audit(
        db,
        actor=user,
        action="REGISTER_USER",
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email, "role": user.role},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "student_id": user.student_id,
    }


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        user = get_current_user(request, db)
        log_audit(db, actor=user, action="LOGOUT", entity_type="auth", entity_id=user.id)
        db.commit()
    except HTTPException:
        pass
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role,
        "student_id": current_user.student_id,
    }


# ---------------------------------------------------------------------------
# Metadados, Períodos e Configuração de Alertas
# ---------------------------------------------------------------------------
@app.get("/api/meta")
def get_meta(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    periods = db.query(AcademicPeriod).order_by(AcademicPeriod.start_date.desc()).all()
    active = _active_period(db)
    cfg = _alert_config(db)
    classes = [r[0] for r in db.query(Student.class_group).distinct().order_by(Student.class_group).all()]
    teachers = [
        {"id": u.id, "name": u.name}
        for u in db.query(User).filter(User.role.in_(["professor", "coordenacao"])).order_by(User.name).all()
    ]
    return {
        "negative_severities": compute_severity_distribution(cfg.max_deduction_limit),
        "positive_recognitions": POSITIVE_RECOGNITIONS,
        "categories": OCCURRENCE_CATEGORIES,
        "dimensions_catalog": DIMENSIONS_CATALOG,
        "recovery_action_types": RECOVERY_ACTION_TYPES,
        "restorative_steps": RESTORATIVE_STEPS,
        "periods": [
            {
                "id": p.id,
                "name": p.name,
                "start_date": p.start_date.isoformat(),
                "end_date": p.end_date.isoformat(),
                "is_active": p.is_active,
            }
            for p in periods
        ],
        "active_period_id": active.id,
        "classes": classes,
        "teachers": teachers,
        "alert_config": {
            "preventiva_min": cfg.preventiva_min,
            "preventiva_max": cfg.preventiva_max,
            "acompanhamento_min": cfg.acompanhamento_min,
            "acompanhamento_max": cfg.acompanhamento_max,
            "intervencao_min": cfg.intervencao_min,
            "intervencao_max": cfg.intervencao_max,
            "coordenacao_below": cfg.coordenacao_below,
            "max_deduction_limit": cfg.max_deduction_limit,
            "max_total_score": cfg.max_total_score,
            "auto_deduct_absence_allowed": cfg.auto_deduct_absence_allowed,
        },
        "pedagogical_notice": (
            "A pontuação comportamental é instrumento exclusivo de acompanhamento pedagógico "
            "e não integra nota curricular, aprovação, frequência ou histórico escolar."
        ),
    }


@app.post("/api/periods")
def create_period(
    payload: PeriodCreate,
    current_user: User = Depends(require_roles("admin", "coordenacao")),
    db: Session = Depends(get_db),
):
    if db.query(AcademicPeriod).filter(AcademicPeriod.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Já existe um período com esse nome.")
    if payload.is_active:
        db.query(AcademicPeriod).update({AcademicPeriod.is_active: False})
    p = AcademicPeriod(**payload.model_dump())
    db.add(p)
    db.flush()
    for st in db.query(Student).all():
        get_or_create_period_score(db, st.id, p.id)
    log_audit(db, current_user, "CREATE_PERIOD", "academic_period", p.id, {"name": p.name})
    db.commit()
    return {"id": p.id, "name": p.name, "is_active": p.is_active}


@app.post("/api/periods/{period_id}/activate")
def activate_period(
    period_id: int,
    current_user: User = Depends(require_roles("admin", "coordenacao")),
    db: Session = Depends(get_db),
):
    p = db.query(AcademicPeriod).filter(AcademicPeriod.id == period_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Período não encontrado.")
    db.query(AcademicPeriod).update({AcademicPeriod.is_active: False})
    p.is_active = True
    log_audit(db, current_user, "ACTIVATE_PERIOD", "academic_period", p.id, {"name": p.name})
    db.commit()
    return {"ok": True, "active_period_id": p.id}


@app.put("/api/alerts/config")
def update_alert_config(
    payload: AlertConfigUpdate,
    current_user: User = Depends(require_roles("admin", "coordenacao")),
    db: Session = Depends(get_db),
):
    cfg = _alert_config(db)
    if current_user.role != "admin" and round(payload.max_deduction_limit, 2) != round(cfg.max_deduction_limit, 2):
        raise HTTPException(
            status_code=403,
            detail="Apenas o perfil Administrador pode alterar o valor máximo de desconto por ocorrência.",
        )
    if current_user.role != "admin" and round(payload.max_total_score, 2) != round(cfg.max_total_score, 2):
        raise HTTPException(
            status_code=403,
            detail="Apenas o perfil Administrador pode alterar a pontuação máxima total.",
        )
    old_max_total = cfg.max_total_score
    for k, v in payload.model_dump().items():
        setattr(cfg, k, v)
    cfg.updated_by_id = current_user.id
    if round(old_max_total, 2) != round(cfg.max_total_score, 2):
        for p in db.query(AcademicPeriod).all():
            for st in db.query(Student).all():
                recalculate_student_period_score(db, st.id, p.id, max_score=cfg.max_total_score)
    log_audit(db, current_user, "UPDATE_ALERT_CONFIG", "alert_config", cfg.id, payload.model_dump())
    db.commit()
    return {
        "ok": True,
        "max_total_score": cfg.max_total_score,
        "negative_severities": compute_severity_distribution(cfg.max_deduction_limit),
    }


# ---------------------------------------------------------------------------
# Estudantes
# ---------------------------------------------------------------------------
@app.get("/api/students")
def list_students(
    q: Optional[str] = None,
    class_group: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    period_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    cfg = _alert_config(db)
    query = db.query(Student)

    if current_user.role == "estudante":
        if not current_user.student_id:
            return []
        query = query.filter(Student.id == current_user.student_id)
    else:
        if q:
            like = f"%{q.strip()}%"
            query = query.filter(
                or_(
                    Student.full_name.ilike(like),
                    Student.registration.ilike(like),
                    Student.class_group.ilike(like),
                )
            )
        if class_group:
            query = query.filter(Student.class_group == class_group)
        if status_filter:
            query = query.filter(Student.status == status_filter)

    students = query.order_by(Student.full_name.asc()).all()
    results = []
    for st in students:
        score_row = get_or_create_period_score(db, st.id, period.id)
        alert = classify_alert(score_row.current_score, cfg)
        results.append(
            {
                "id": st.id,
                "full_name": st.full_name,
                "registration": st.registration,
                "class_group": st.class_group,
                "school_year": st.school_year,
                "shift": st.shift,
                "guardian_name": st.guardian_name,
                "guardian_contact": decrypt_sensitive(st.guardian_contact_enc) if current_user.role in ("admin", "coordenacao", "professor") else None,
                "institutional_email": st.institutional_email,
                "status": st.status,
                "current_score": score_row.current_score,
                "alert": alert,
                "period_id": period.id,
                "period_name": period.name,
            }
        )
    db.commit()
    return results


@app.post("/api/students", status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    current_user: User = Depends(require_roles("admin", "coordenacao", "professor")),
    db: Session = Depends(get_db),
):
    if db.query(Student).filter(Student.registration == payload.registration.strip()).first():
        raise HTTPException(status_code=400, detail="Já existe estudante cadastrado com esta matrícula.")
    st = Student(
        full_name=payload.full_name.strip(),
        registration=payload.registration.strip(),
        class_group=payload.class_group.strip(),
        school_year=payload.school_year.strip(),
        shift=payload.shift.strip(),
        guardian_name=payload.guardian_name.strip(),
        guardian_contact_enc=encrypt_sensitive(payload.guardian_contact),
        institutional_email=payload.institutional_email.strip() if payload.institutional_email else None,
        status=payload.status,
    )
    db.add(st)
    db.flush()
    for p in db.query(AcademicPeriod).all():
        get_or_create_period_score(db, st.id, p.id)
    log_audit(
        db,
        current_user,
        "CREATE_STUDENT",
        "student",
        st.id,
        {"full_name": st.full_name, "registration": st.registration, "class_group": st.class_group},
    )
    db.commit()
    return {"id": st.id, "full_name": st.full_name, "registration": st.registration}


@app.post("/api/students/import/preview")
async def preview_ded_import(
    file: UploadFile = File(...),
    class_group: str = Form(""),
    school_year: str = Form(""),
    shift: str = Form("Manhã"),
    current_user: User = Depends(require_roles("admin", "coordenacao", "professor")),
    db: Session = Depends(get_db),
):
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Arquivo excede o limite de 10 MB.")
    try:
        parsed = parse_ded_file(
            filename=file.filename or "",
            content=content,
            default_class_group=class_group.strip(),
            default_school_year=school_year.strip(),
            default_shift=shift.strip() or "Manhã",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    existing_regs = {r[0] for r in db.query(Student.registration).all()}
    for item in parsed:
        item["already_exists"] = item["registration"] in existing_regs

    return {
        "filename": file.filename,
        "total": len(parsed),
        "new_count": sum(1 for x in parsed if not x["already_exists"]),
        "existing_count": sum(1 for x in parsed if x["already_exists"]),
        "students": parsed,
    }


@app.post("/api/students/import/confirm")
def confirm_ded_import(
    payload: DedImportConfirmRequest,
    current_user: User = Depends(require_roles("admin", "coordenacao", "professor")),
    db: Session = Depends(get_db),
):
    periods = db.query(AcademicPeriod).all()
    created = 0
    updated = 0
    skipped = 0

    for item in payload.students:
        reg = item.registration.strip()
        existing = db.query(Student).filter(Student.registration == reg).first()
        if existing:
            if not payload.update_existing:
                skipped += 1
                continue
            existing.full_name = item.full_name.strip()
            existing.class_group = item.class_group.strip()
            existing.school_year = item.school_year.strip()
            existing.shift = item.shift.strip()
            existing.status = item.status
            if item.guardian_name and item.guardian_name != "Responsável (DED+)":
                existing.guardian_name = item.guardian_name.strip()
            if item.guardian_contact:
                existing.guardian_contact_enc = encrypt_sensitive(item.guardian_contact)
            if item.institutional_email:
                existing.institutional_email = item.institutional_email.strip()
            updated += 1
        else:
            st = Student(
                full_name=item.full_name.strip(),
                registration=reg,
                class_group=item.class_group.strip(),
                school_year=item.school_year.strip(),
                shift=item.shift.strip(),
                guardian_name=item.guardian_name.strip(),
                guardian_contact_enc=encrypt_sensitive(item.guardian_contact),
                institutional_email=item.institutional_email.strip() if item.institutional_email else None,
                status=item.status,
            )
            db.add(st)
            db.flush()
            for p in periods:
                get_or_create_period_score(db, st.id, p.id)
            created += 1

    log_audit(
        db,
        current_user,
        "IMPORT_STUDENTS_DED",
        "student",
        "batch",
        {"created": created, "updated": updated, "skipped": skipped},
    )
    db.commit()
    return {"ok": True, "created": created, "updated": updated, "skipped": skipped}


@app.put("/api/students/{student_id}")
def update_student(
    student_id: int,
    payload: StudentUpdate,
    current_user: User = Depends(require_roles("admin", "coordenacao")),
    db: Session = Depends(get_db),
):
    st = db.query(Student).filter(Student.id == student_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")
    data = payload.model_dump(exclude_unset=True)
    if "guardian_contact" in data:
        st.guardian_contact_enc = encrypt_sensitive(data.pop("guardian_contact"))
    for k, v in data.items():
        setattr(st, k, v)
    log_audit(db, current_user, "UPDATE_STUDENT", "student", st.id, data)
    db.commit()
    return {"ok": True}


@app.get("/api/students/{student_id}/profile")
def get_student_profile(
    student_id: int,
    period_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "estudante" and current_user.student_id != student_id:
        raise HTTPException(status_code=403, detail="Acesso restrito ao próprio perfil do estudante.")

    st = db.query(Student).filter(Student.id == student_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")

    period = _active_period(db, period_id)
    cfg = _alert_config(db)
    score_row = get_or_create_period_score(db, st.id, period.id, initial_score=cfg.max_total_score)
    alert = classify_alert(score_row.current_score, cfg)

    occurrences = (
        db.query(Occurrence)
        .filter(Occurrence.student_id == st.id, Occurrence.period_id == period.id)
        .order_by(Occurrence.occurred_at.asc(), Occurrence.id.asc())
        .all()
    )

    evolution = [{"label": "Início do período", "score": cfg.max_total_score, "date": period.start_date.isoformat()}]
    for occ in occurrences:
        if occ.status != "anulada":
            evolution.append(
                {
                    "label": f"{occ.severity} ({occ.points_delta:+.2f})",
                    "score": occ.score_after,
                    "date": occ.occurred_at.strftime("%d/%m %H:%M"),
                }
            )

    interventions = (
        db.query(InterventionPlan)
        .filter(InterventionPlan.student_id == st.id, InterventionPlan.period_id == period.id)
        .order_by(InterventionPlan.created_at.desc())
        .all()
    )

    positives = [o for o in occurrences if o.kind == "positiva" and o.status != "anulada"]

    return {
        "student": {
            "id": st.id,
            "full_name": st.full_name,
            "registration": st.registration,
            "class_group": st.class_group,
            "school_year": st.school_year,
            "shift": st.shift,
            "guardian_name": st.guardian_name,
            "institutional_email": st.institutional_email,
            "status": st.status,
        },
        "period": {"id": period.id, "name": period.name},
        "current_score": score_row.current_score,
        "alert": alert,
        "evolution": evolution,
        "occurrences": [_serialize_occurrence(o) for o in reversed(occurrences)],
        "positive_recognitions": [_serialize_occurrence(o) for o in reversed(positives)],
        "interventions": [
            {
                "id": p.id,
                "title": p.title,
                "pedagogical_guidance": p.pedagogical_guidance,
                "improvement_goals": p.improvement_goals,
                "status": p.status,
                "created_by_name": p.created_by.name if p.created_by else None,
                "created_at": p.created_at.isoformat(),
            }
            for p in interventions
        ],
    }


# ---------------------------------------------------------------------------
# Ocorrências e Anotações Positivas
# ---------------------------------------------------------------------------
@app.get("/api/occurrences")
def list_occurrences(
    period_id: Optional[int] = None,
    class_group: Optional[str] = None,
    student_id: Optional[int] = None,
    category: Optional[str] = None,
    kind: Optional[str] = None,
    teacher_id: Optional[int] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    query = db.query(Occurrence).filter(Occurrence.period_id == period.id)

    if current_user.role == "estudante":
        if not current_user.student_id:
            return []
        query = query.filter(Occurrence.student_id == current_user.student_id)
    else:
        if class_group:
            query = query.filter(Occurrence.class_group == class_group)
        if student_id:
            query = query.filter(Occurrence.student_id == student_id)
        if category:
            query = query.filter(Occurrence.category == category)
        if kind:
            query = query.filter(Occurrence.kind == kind)
        if teacher_id:
            query = query.filter(Occurrence.teacher_id == teacher_id)
        if status_filter:
            query = query.filter(Occurrence.status == status_filter)

    items = query.order_by(Occurrence.occurred_at.desc(), Occurrence.id.desc()).all()
    return [_serialize_occurrence(o) for o in items]


@app.post("/api/occurrences", status_code=status.HTTP_201_CREATED)
def create_occurrence(
    payload: OccurrenceCreate,
    request: Request,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")

    period = _active_period(db, payload.period_id)
    cfg = _alert_config(db)

    try:
        delta = validate_and_resolve_delta(
            kind=payload.kind,
            severity=payload.severity,
            custom_delta=payload.points_delta,
            category=payload.category,
            auto_deduct_absence_allowed=cfg.auto_deduct_absence_allowed,
            max_deduction_limit=cfg.max_deduction_limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    occurred_at = payload.occurred_at or datetime.now(timezone.utc)
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)

    score_row = get_or_create_period_score(db, student.id, period.id, initial_score=cfg.max_total_score)
    occ = Occurrence(
        student_id=student.id,
        period_id=period.id,
        teacher_id=current_user.id,
        class_group=payload.class_group or student.class_group,
        occurred_at=occurred_at,
        kind=payload.kind,
        category=payload.category,
        severity=payload.severity,
        points_delta=delta,
        score_before=score_row.current_score,
        score_after=score_row.current_score,
        description=payload.description.strip(),
        status="ativa",
    )
    db.add(occ)
    db.flush()
    new_score = recalculate_student_period_score(db, student.id, period.id, max_score=cfg.max_total_score)
    db.refresh(occ)

    log_audit(
        db,
        current_user,
        "CREATE_OCCURRENCE",
        "occurrence",
        occ.id,
        {
            "student_id": student.id,
            "kind": occ.kind,
            "severity": occ.severity,
            "points_delta": occ.points_delta,
            "score_after": new_score,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return _serialize_occurrence(occ)


@app.post("/api/occurrences/{occurrence_id}/evidence")
async def upload_occurrence_evidence(
    occurrence_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    occ = db.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if not occ:
        raise HTTPException(status_code=404, detail="Ocorrência não encontrada.")
    if current_user.role == "professor" and occ.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Professor não pode anexar evidência em registro de outro docente.")

    allowed_ext = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".docx"}
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed_ext:
        raise HTTPException(status_code=400, detail="Formato de arquivo não permitido.")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Arquivo excede o limite de 5 MB.")

    safe_name = f"occ_{occ.id}_{int(datetime.now().timestamp())}{ext}"
    dest = UPLOAD_DIR / safe_name
    dest.write_bytes(content)
    occ.evidence_filename = file.filename
    occ.evidence_path = safe_name

    log_audit(db, current_user, "UPLOAD_EVIDENCE", "occurrence", occ.id, {"filename": file.filename})
    db.commit()
    return {"ok": True, "evidence_filename": occ.evidence_filename}


@app.get("/api/occurrences/{occurrence_id}/evidence")
def download_occurrence_evidence(
    occurrence_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    occ = db.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if not occ or not occ.evidence_path:
        raise HTTPException(status_code=404, detail="Evidência não encontrada.")
    if current_user.role == "estudante" and occ.student_id != current_user.student_id:
        raise HTTPException(status_code=403, detail="Acesso negado.")
    file_path = UPLOAD_DIR / occ.evidence_path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Arquivo físico não encontrado.")
    return FileResponse(path=str(file_path), filename=occ.evidence_filename or occ.evidence_path)


@app.put("/api/occurrences/{occurrence_id}")
def update_occurrence(
    occurrence_id: int,
    payload: OccurrenceUpdate,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    occ = db.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if not occ:
        raise HTTPException(status_code=404, detail="Ocorrência não encontrada.")

    # Regra de segurança: nenhum professor pode modificar registros de outro professor sem autorização
    if current_user.role == "professor" and occ.teacher_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Nenhum professor pode modificar registros de outro professor sem autorização da coordenação.",
        )

    cfg = _alert_config(db)
    before = {"severity": occ.severity, "points_delta": occ.points_delta, "description": occ.description}

    new_cat = payload.category or occ.category
    new_sev = payload.severity or occ.severity
    if payload.severity is not None or payload.points_delta is not None or payload.category is not None:
        try:
            occ.points_delta = validate_and_resolve_delta(
                kind=occ.kind,
                severity=new_sev,
                custom_delta=payload.points_delta,
                category=new_cat,
                auto_deduct_absence_allowed=cfg.auto_deduct_absence_allowed,
                max_deduction_limit=cfg.max_deduction_limit,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    occ.category = new_cat
    occ.severity = new_sev
    if payload.description is not None:
        if len(payload.description.strip()) < 10:
            raise HTTPException(status_code=400, detail="Justificativa deve ter ao menos 10 caracteres.")
        occ.description = payload.description.strip()

    recalculate_student_period_score(db, occ.student_id, occ.period_id, max_score=cfg.max_total_score)
    log_audit(
        db,
        current_user,
        "UPDATE_OCCURRENCE",
        "occurrence",
        occ.id,
        {"before": before, "after": {"severity": occ.severity, "points_delta": occ.points_delta, "description": occ.description}},
    )
    db.commit()
    db.refresh(occ)
    return _serialize_occurrence(occ)


@app.post("/api/occurrences/{occurrence_id}/review")
def review_occurrence(
    occurrence_id: int,
    payload: CoordinationReviewRequest,
    current_user: User = Depends(require_roles("coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    occ = db.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if not occ:
        raise HTTPException(status_code=404, detail="Ocorrência não encontrada.")

    cfg = _alert_config(db)
    now = datetime.now(timezone.utc)
    occ.coordination_note = payload.coordination_note.strip()
    occ.reviewed_by_id = current_user.id
    occ.reviewed_at = now

    if payload.action == "solicitar_esclarecimento":
        occ.clarification_requested = True
        occ.clarification_note = payload.coordination_note.strip()
        occ.status = "em_revisao"
    elif payload.action == "anular":
        occ.status = "anulada"
        occ.clarification_requested = False
    elif payload.action == "corrigir":
        new_sev = payload.new_severity or occ.severity
        try:
            occ.points_delta = validate_and_resolve_delta(
                kind=occ.kind,
                severity=new_sev,
                custom_delta=payload.new_points_delta,
                category=occ.category,
                auto_deduct_absence_allowed=cfg.auto_deduct_absence_allowed,
                max_deduction_limit=cfg.max_deduction_limit,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        occ.severity = new_sev
        if payload.new_description:
            occ.description = payload.new_description.strip()
        occ.status = "corrigida"
        occ.clarification_requested = False
    elif payload.action == "aprovar":
        occ.status = "ativa"
        occ.clarification_requested = False
    else:
        raise HTTPException(status_code=400, detail="Ação de revisão inválida.")

    recalculate_student_period_score(db, occ.student_id, occ.period_id, max_score=cfg.max_total_score)
    log_audit(
        db,
        current_user,
        f"COORD_REVIEW_{payload.action.upper()}",
        "occurrence",
        occ.id,
        {"note": occ.coordination_note, "new_status": occ.status, "points_delta": occ.points_delta},
    )
    db.commit()
    db.refresh(occ)
    return _serialize_occurrence(occ)


@app.post("/api/occurrences/{occurrence_id}/acknowledge")
def acknowledge_occurrence(
    occurrence_id: int,
    current_user: User = Depends(require_roles("estudante")),
    db: Session = Depends(get_db),
):
    occ = db.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if not occ or occ.student_id != current_user.student_id:
        raise HTTPException(status_code=404, detail="Registro não encontrado.")
    occ.student_acknowledged = True
    occ.student_acknowledged_at = datetime.now(timezone.utc)
    log_audit(db, current_user, "STUDENT_ACKNOWLEDGE", "occurrence", occ.id, {"student_id": occ.student_id})
    db.commit()
    return {"ok": True}


@app.post("/api/occurrences/{occurrence_id}/contestation")
def contest_occurrence(
    occurrence_id: int,
    payload: StudentContestationRequest,
    current_user: User = Depends(require_roles("estudante")),
    db: Session = Depends(get_db),
):
    occ = db.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if not occ or occ.student_id != current_user.student_id:
        raise HTTPException(status_code=404, detail="Registro não encontrado.")
    occ.student_acknowledged = True
    occ.student_acknowledged_at = occ.student_acknowledged_at or datetime.now(timezone.utc)
    occ.student_contestation = payload.contestation.strip()
    occ.student_contestation_at = datetime.now(timezone.utc)
    occ.status = "em_revisao"
    log_audit(
        db,
        current_user,
        "STUDENT_CONTESTATION",
        "occurrence",
        occ.id,
        {"contestation": occ.student_contestation},
    )
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Dashboards: Professor e Coordenação
# ---------------------------------------------------------------------------
@app.get("/api/dashboard/teacher")
def teacher_dashboard(
    period_id: Optional[int] = None,
    class_group: Optional[str] = None,
    student_id: Optional[int] = None,
    category: Optional[str] = None,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    cfg = _alert_config(db)

    st_query = db.query(Student).filter(Student.status == "Ativo")
    if class_group:
        st_query = st_query.filter(Student.class_group == class_group)
    if student_id:
        st_query = st_query.filter(Student.id == student_id)
    students = st_query.all()

    max_score_count = 0
    reduced_score_count = 0
    attention_students = []
    alert_counts = {"regular": 0, "preventiva": 0, "acompanhamento": 0, "intervencao": 0, "coordenacao": 0}

    for st in students:
        score = get_or_create_period_score(db, st.id, period.id, initial_score=cfg.max_total_score).current_score
        alert = classify_alert(score, cfg)
        alert_counts[alert["level"]] = alert_counts.get(alert["level"], 0) + 1
        if score >= cfg.max_total_score:
            max_score_count += 1
        else:
            reduced_score_count += 1
        if alert["needs_attention"]:
            attention_students.append(
                {
                    "id": st.id,
                    "full_name": st.full_name,
                    "registration": st.registration,
                    "class_group": st.class_group,
                    "current_score": score,
                    "alert": alert,
                }
            )

    attention_students.sort(key=lambda x: x["current_score"])

    occ_query = db.query(Occurrence).filter(Occurrence.period_id == period.id, Occurrence.status != "anulada")
    if class_group:
        occ_query = occ_query.filter(Occurrence.class_group == class_group)
    if student_id:
        occ_query = occ_query.filter(Occurrence.student_id == student_id)
    if category:
        occ_query = occ_query.filter(Occurrence.category == category)

    occs = occ_query.order_by(Occurrence.occurred_at.desc(), Occurrence.id.desc()).all()
    pos_count = sum(1 for o in occs if o.kind == "positiva")
    neg_count = sum(1 for o in occs if o.kind == "negativa")

    db.commit()
    return {
        "period": {"id": period.id, "name": period.name},
        "total_students": len(students),
        "max_score_students": max_score_count,
        "reduced_score_students": reduced_score_count,
        "total_occurrences": len(occs),
        "positive_occurrences": pos_count,
        "negative_occurrences": neg_count,
        "students_needing_attention": attention_students,
        "alert_distribution": alert_counts,
        "recent_occurrences": [_serialize_occurrence(o) for o in occs[:12]],
    }


@app.get("/api/dashboard/coordination")
def coordination_dashboard(
    period_id: Optional[int] = None,
    current_user: User = Depends(require_roles("coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    cfg = _alert_config(db)

    students = db.query(Student).filter(Student.status == "Ativo").all()
    turma_stats: dict = {}
    recurrence = []

    occs = (
        db.query(Occurrence)
        .filter(Occurrence.period_id == period.id, Occurrence.status != "anulada")
        .all()
    )

    neg_by_student: dict = {}
    by_category: dict = {}
    by_severity: dict = {}
    by_month: dict = {}

    for o in occs:
        by_category[o.category] = by_category.get(o.category, 0) + 1
        by_severity[o.severity] = by_severity.get(o.severity, 0) + 1
        m_key = o.occurred_at.strftime("%Y-%m") if o.occurred_at else "N/A"
        if m_key not in by_month:
            by_month[m_key] = {"positiva": 0, "negativa": 0}
        by_month[m_key][o.kind] += 1
        if o.kind == "negativa":
            neg_by_student[o.student_id] = neg_by_student.get(o.student_id, 0) + 1

    for st in students:
        score = get_or_create_period_score(db, st.id, period.id).current_score
        alert = classify_alert(score, cfg)
        t = turma_stats.setdefault(
            st.class_group,
            {"class_group": st.class_group, "students": 0, "sum_score": 0.0, "attention": 0},
        )
        t["students"] += 1
        t["sum_score"] += score
        if alert["needs_attention"]:
            t["attention"] += 1

        neg_total = neg_by_student.get(st.id, 0)
        if neg_total >= 2:
            recurrence.append(
                {
                    "student_id": st.id,
                    "full_name": st.full_name,
                    "registration": st.registration,
                    "class_group": st.class_group,
                    "negative_count": neg_total,
                    "current_score": score,
                    "alert": alert,
                }
            )

    turmas_list = [
        {
            "class_group": v["class_group"],
            "students": v["students"],
            "avg_score": round(v["sum_score"] / v["students"], 2) if v["students"] else 10.0,
            "attention": v["attention"],
        }
        for v in sorted(turma_stats.values(), key=lambda x: x["class_group"])
    ]
    recurrence.sort(key=lambda x: (-x["negative_count"], x["current_score"]))

    # Comparativo entre períodos
    periods = db.query(AcademicPeriod).order_by(AcademicPeriod.start_date.asc()).all()
    period_comparison = []
    for p in periods:
        p_occs = db.query(Occurrence).filter(Occurrence.period_id == p.id, Occurrence.status != "anulada").all()
        p_scores = db.query(StudentPeriodScore).filter(StudentPeriodScore.period_id == p.id).all()
        avg = round(sum(s.current_score for s in p_scores) / len(p_scores), 2) if p_scores else 10.0
        period_comparison.append(
            {
                "period_name": p.name,
                "avg_score": avg,
                "positive": sum(1 for o in p_occs if o.kind == "positiva"),
                "negative": sum(1 for o in p_occs if o.kind == "negativa"),
            }
        )

    pending_review = (
        db.query(Occurrence)
        .filter(Occurrence.status == "em_revisao")
        .order_by(Occurrence.occurred_at.desc())
        .all()
    )

    return {
        "period": {"id": period.id, "name": period.name},
        "turmas": turmas_list,
        "recurrence": recurrence,
        "by_category": by_category,
        "by_severity": by_severity,
        "by_month": dict(sorted(by_month.items())),
        "period_comparison": period_comparison,
        "pending_review": [_serialize_occurrence(o) for o in pending_review],
    }


# ---------------------------------------------------------------------------
# Planos de Intervenção Pedagógica
# ---------------------------------------------------------------------------
@app.get("/api/interventions")
def list_interventions(
    student_id: Optional[int] = None,
    period_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    query = db.query(InterventionPlan).filter(InterventionPlan.period_id == period.id)
    if current_user.role == "estudante":
        query = query.filter(InterventionPlan.student_id == current_user.student_id)
    elif student_id:
        query = query.filter(InterventionPlan.student_id == student_id)
    plans = query.order_by(InterventionPlan.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "student_id": p.student_id,
            "student_name": p.student.full_name if p.student else None,
            "class_group": p.student.class_group if p.student else None,
            "period_id": p.period_id,
            "title": p.title,
            "pedagogical_guidance": p.pedagogical_guidance,
            "improvement_goals": p.improvement_goals,
            "status": p.status,
            "created_by_name": p.created_by.name if p.created_by else None,
            "created_at": p.created_at.isoformat(),
        }
        for p in plans
    ]


@app.post("/api/interventions", status_code=status.HTTP_201_CREATED)
def create_intervention(
    payload: InterventionPlanCreate,
    current_user: User = Depends(require_roles("coordenacao", "admin", "professor")),
    db: Session = Depends(get_db),
):
    st = db.query(Student).filter(Student.id == payload.student_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")
    period = _active_period(db, payload.period_id)
    plan = InterventionPlan(
        student_id=st.id,
        period_id=period.id,
        created_by_id=current_user.id,
        title=payload.title.strip(),
        pedagogical_guidance=payload.pedagogical_guidance.strip(),
        improvement_goals=payload.improvement_goals.strip(),
        status="em_andamento",
    )
    db.add(plan)
    db.flush()
    log_audit(db, current_user, "CREATE_INTERVENTION", "intervention_plan", plan.id, {"student_id": st.id, "title": plan.title})
    db.commit()
    return {"id": plan.id, "title": plan.title}


@app.put("/api/interventions/{plan_id}")
def update_intervention(
    plan_id: int,
    payload: InterventionPlanUpdate,
    current_user: User = Depends(require_roles("coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    plan = db.query(InterventionPlan).filter(InterventionPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Plano não encontrado.")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(plan, k, v)
    log_audit(db, current_user, "UPDATE_INTERVENTION", "intervention_plan", plan.id, data)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Relatórios PDF e Excel
# ---------------------------------------------------------------------------
@app.get("/api/reports/export")
def export_report(
    format: str = Query("pdf", pattern="^(pdf|xlsx)$"),
    report_type: str = Query("geral", pattern="^(individual|turma|professor|geral)$"),
    period_id: Optional[int] = None,
    student_id: Optional[int] = None,
    class_group: Optional[str] = None,
    teacher_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)

    if current_user.role == "estudante":
        report_type = "individual"
        student_id = current_user.student_id

    query = db.query(Occurrence).filter(Occurrence.period_id == period.id, Occurrence.status != "anulada")
    subtitle = f"Período: {period.name}"

    if report_type == "individual":
        if not student_id:
            raise HTTPException(status_code=400, detail="Informe student_id para relatório individual.")
        st = db.query(Student).filter(Student.id == student_id).first()
        if not st:
            raise HTTPException(status_code=404, detail="Estudante não encontrado.")
        query = query.filter(Occurrence.student_id == st.id)
        title = f"Relatório Pedagógico Individual — {st.full_name}"
        subtitle += f" | Matrícula: {st.registration} | Turma: {st.class_group}"
    elif report_type == "turma":
        if not class_group:
            raise HTTPException(status_code=400, detail="Informe class_group para relatório por turma.")
        query = query.filter(Occurrence.class_group == class_group)
        title = f"Relatório Pedagógico por Turma — {class_group}"
    elif report_type == "professor":
        tid = teacher_id or current_user.id
        t_user = db.query(User).filter(User.id == tid).first()
        query = query.filter(Occurrence.teacher_id == tid)
        title = f"Relatório de Registros por Professor — {t_user.name if t_user else tid}"
    else:
        title = "Relatório Geral de Acompanhamento Pedagógico"

    occs = query.order_by(Occurrence.occurred_at.desc()).all()
    pos = sum(1 for o in occs if o.kind == "positiva")
    neg = sum(1 for o in occs if o.kind == "negativa")

    summary_pairs = [
        ("Período", period.name),
        ("Total de registros", str(len(occs))),
        ("Anotações positivas", str(pos)),
        ("Ocorrências negativas", str(neg)),
    ]
    if report_type == "individual" and student_id:
        score = get_or_create_period_score(db, student_id, period.id).current_score
        summary_pairs.append(("Pontuação atual", f"{score:.2f} / 10,00"))

    headers = ["Data/Hora", "Estudante", "Turma", "Tipo", "Categoria", "Classificação", "Pontos", "Pontuação Final", "Professor", "Justificativa"]
    rows = [
        [
            o.occurred_at.strftime("%d/%m/%Y %H:%M") if o.occurred_at else "-",
            o.student.full_name if o.student else "-",
            o.class_group,
            "Positiva" if o.kind == "positiva" else "Negativa",
            o.category,
            o.severity,
            f"{o.points_delta:+.2f}",
            f"{o.score_after:.2f}",
            o.teacher.name if o.teacher else "-",
            o.description,
        ]
        for o in occs
    ]

    log_audit(db, current_user, "EXPORT_REPORT", "report", report_type, {"format": format, "period": period.name})
    db.commit()

    if format == "pdf":
        data = build_pdf_report(title=title, subtitle=subtitle, summary_pairs=summary_pairs, headers=headers, rows=rows)
        return StreamingResponse(
            iter([data]),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="relatorio_{report_type}.pdf"'},
        )

    # Excel com abas analíticas extras
    cat_counts: dict = {}
    for o in occs:
        cat_counts[o.category] = cat_counts.get(o.category, 0) + 1
    cat_rows = [[k, v] for k, v in sorted(cat_counts.items(), key=lambda x: -x[1])]

    data = build_excel_report(
        title=title,
        summary_pairs=summary_pairs,
        sheets=[
            {"name": "Ocorrências", "headers": headers, "rows": rows},
            {"name": "Por Categoria", "headers": ["Categoria", "Quantidade"], "rows": cat_rows},
        ],
    )
    return StreamingResponse(
        iter([data]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="relatorio_{report_type}.xlsx"'},
    )


# ---------------------------------------------------------------------------
# Administração, Usuários, Auditoria e Backup
# ---------------------------------------------------------------------------
@app.get("/api/users")
def list_users(current_user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.role, User.name).all()
    return [
        {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active, "student_id": u.student_id}
        for u in users
    ]


@app.post("/api/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if payload.role not in ("admin", "coordenacao", "professor", "estudante"):
        raise HTTPException(status_code=400, detail="Perfil inválido.")
    if db.query(User).filter(User.email == payload.email.strip().lower()).first():
        raise HTTPException(status_code=400, detail="E-mail já cadastrado.")
    u = User(
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        student_id=payload.student_id,
    )
    db.add(u)
    db.flush()
    log_audit(db, current_user, "CREATE_USER", "user", u.id, {"email": u.email, "role": u.role})
    db.commit()
    return {"id": u.id, "email": u.email, "role": u.role}


def _generate_temp_password(length: int = 10) -> str:
    alphabet = string.ascii_letters + string.digits
    return "Prof@" + "".join(secrets.choice(alphabet) for _ in range(length - 5))


@app.post("/api/users/teachers/generate", status_code=status.HTTP_201_CREATED)
def generate_teacher_accesses(
    payload: TeacherAccessBatchRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Recebe perfis de professores (ou coordenação) e gera automaticamente seus acessos."""
    generated = []
    skipped = []
    for item in payload.teachers:
        email = item.email.strip().lower()
        role = item.role if item.role in ("professor", "coordenacao", "admin") else "professor"
        if db.query(User).filter(User.email == email).first():
            skipped.append({"name": item.name.strip(), "email": email, "reason": "E-mail já cadastrado"})
            continue
        raw_pass = item.password.strip() if item.password and len(item.password.strip()) >= 6 else _generate_temp_password()
        u = User(
            name=item.name.strip(),
            email=email,
            password_hash=hash_password(raw_pass),
            role=role,
            active=True,
        )
        db.add(u)
        db.flush()
        generated.append({"id": u.id, "name": u.name, "email": u.email, "role": u.role, "temporary_password": raw_pass})

    log_audit(
        db,
        current_user,
        "GENERATE_TEACHER_ACCESS",
        "user",
        "batch",
        {"created": len(generated), "skipped": len(skipped)},
    )
    db.commit()
    return {"created": generated, "skipped": skipped}


@app.patch("/api/users/{user_id}/toggle-active")
def toggle_user_active(
    user_id: int,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    if u.id == current_user.id:
        raise HTTPException(status_code=400, detail="Não é possível desativar o próprio usuário administrador.")
    u.active = not u.active
    log_audit(db, current_user, "TOGGLE_USER_ACTIVE", "user", u.id, {"active": u.active})
    db.commit()
    return {"ok": True, "active": u.active}


@app.get("/api/audit")
def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(require_roles("admin", "coordenacao")),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "timestamp": l.timestamp.isoformat(),
            "actor_name": l.actor_name,
            "actor_role": l.actor_role,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": json.loads(l.details_json or "{}"),
        }
        for l in logs
    ]


@app.post("/api/backup")
def create_backup(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    db_file = DATA_DIR / "pedagogico.db"
    created_files = []
    if db_file.exists():
        dest_db = BACKUP_DIR / f"pedagogico_{stamp}.db"
        shutil.copy2(db_file, dest_db)
        created_files.append(dest_db.name)

    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "students_count": db.query(Student).count(),
        "occurrences_count": db.query(Occurrence).count(),
        "audit_logs_count": db.query(AuditLog).count(),
    }
    dest_json = BACKUP_DIR / f"snapshot_{stamp}.json"
    dest_json.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")
    created_files.append(dest_json.name)

    log_audit(db, current_user, "CREATE_BACKUP", "system", stamp, {"files": created_files})
    db.commit()
    return {"ok": True, "files": created_files}


# ---------------------------------------------------------------------------
# NEXUS EDU: Ocorrências Coletivas, 6 Dimensões, PIDE, Mediação, Recuperação e IA
# ---------------------------------------------------------------------------
@app.post("/api/occurrences/collective", status_code=status.HTTP_201_CREATED)
def create_collective_occurrence(
    payload: CollectiveOccurrenceCreate,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    """Registra ocorrência individualmente para estudantes explicitamente selecionados."""
    period = _active_period(db, payload.period_id)
    cfg = _alert_config(db)
    try:
        delta = validate_and_resolve_delta(
            kind=payload.kind,
            severity=payload.severity,
            custom_delta=payload.points_delta,
            category=payload.category,
            auto_deduct_absence_allowed=cfg.auto_deduct_absence_allowed,
            max_deduction_limit=cfg.max_deduction_limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    occurred_at = payload.occurred_at or datetime.now(timezone.utc)
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)

    created_ids = []
    for sid in set(payload.student_ids):
        st = db.query(Student).filter(Student.id == sid).first()
        if not st:
            continue
        score_row = get_or_create_period_score(db, st.id, period.id, initial_score=cfg.max_total_score)
        occ = Occurrence(
            student_id=st.id,
            period_id=period.id,
            teacher_id=current_user.id,
            class_group=st.class_group,
            occurred_at=occurred_at,
            kind=payload.kind,
            category=payload.category,
            severity=payload.severity,
            points_delta=delta,
            score_before=score_row.current_score,
            score_after=score_row.current_score,
            description=payload.description.strip(),
            status="ativa",
        )
        db.add(occ)
        db.flush()
        recalculate_student_period_score(db, st.id, period.id, max_score=cfg.max_total_score)
        created_ids.append(occ.id)

    log_audit(db, current_user, "CREATE_COLLECTIVE_OCCURRENCE", "occurrence", "batch", {"count": len(created_ids), "ids": created_ids})
    db.commit()
    return {"ok": True, "created_count": len(created_ids), "occurrence_ids": created_ids}


@app.get("/api/dimensions/{student_id}")
def get_student_dimensions(
    student_id: int,
    period_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "estudante" and current_user.student_id != student_id:
        raise HTTPException(status_code=403, detail="Acesso restrito.")
    period = _active_period(db, period_id)
    cfg = _alert_config(db)
    scores = {}
    for key in DIMENSIONS_CATALOG:
        row = (
            db.query(StudentDimensionScore)
            .filter(
                StudentDimensionScore.student_id == student_id,
                StudentDimensionScore.period_id == period.id,
                StudentDimensionScore.dimension_key == key,
            )
            .first()
        )
        if not row:
            row = StudentDimensionScore(
                student_id=student_id,
                period_id=period.id,
                dimension_key=key,
                score=cfg.max_total_score,
            )
            db.add(row)
            db.flush()
        scores[key] = {"label": DIMENSIONS_CATALOG[key]["label"], "score": row.score}

    assessments = (
        db.query(DimensionAssessment)
        .filter(DimensionAssessment.student_id == student_id, DimensionAssessment.period_id == period.id)
        .order_by(DimensionAssessment.created_at.desc())
        .all()
    )
    db.commit()
    return {
        "indicators": scores,
        "assessments": [
            {
                "id": a.id,
                "dimension": a.dimension,
                "dimension_label": DIMENSIONS_CATALOG.get(a.dimension, {}).get("label", a.dimension),
                "competency": a.competency,
                "observation": a.observation,
                "evidence_note": a.evidence_note,
                "points_delta": a.points_delta,
                "teacher_name": a.teacher.name if a.teacher else "-",
                "created_at": a.created_at.isoformat(),
            }
            for a in assessments
        ],
    }


@app.post("/api/dimensions/assess", status_code=status.HTTP_201_CREATED)
def create_dimension_assessment(
    payload: DimensionAssessmentCreate,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    if payload.dimension not in DIMENSIONS_CATALOG:
        raise HTTPException(status_code=400, detail="Dimensão pedagógica inválida.")
    period = _active_period(db, payload.period_id)
    cfg = _alert_config(db)

    row = (
        db.query(StudentDimensionScore)
        .filter(
            StudentDimensionScore.student_id == payload.student_id,
            StudentDimensionScore.period_id == period.id,
            StudentDimensionScore.dimension_key == payload.dimension,
        )
        .first()
    )
    if not row:
        row = StudentDimensionScore(
            student_id=payload.student_id,
            period_id=period.id,
            dimension_key=payload.dimension,
            score=cfg.max_total_score,
        )
        db.add(row)
        db.flush()

    row.score = round(max(0.0, min(cfg.max_total_score, row.score + payload.points_delta)), 2)
    assess = DimensionAssessment(
        student_id=payload.student_id,
        period_id=period.id,
        teacher_id=current_user.id,
        dimension=payload.dimension,
        competency=payload.competency.strip(),
        observation=payload.observation.strip(),
        evidence_note=payload.evidence_note.strip() if payload.evidence_note else None,
        points_delta=payload.points_delta,
    )
    db.add(assess)
    db.flush()
    log_audit(db, current_user, "CREATE_DIMENSION_ASSESSMENT", "dimension_assessment", assess.id, {"dimension": payload.dimension, "new_score": row.score})
    db.commit()
    return {"id": assess.id, "dimension": payload.dimension, "new_score": row.score}


@app.get("/api/pide")
def list_pide(
    student_id: Optional[int] = None,
    period_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    q = db.query(PidePlan).filter(PidePlan.period_id == period.id)
    if current_user.role == "estudante":
        q = q.filter(PidePlan.student_id == current_user.student_id)
    elif student_id:
        q = q.filter(PidePlan.student_id == student_id)
    items = q.order_by(PidePlan.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "student_id": p.student_id,
            "student_name": p.student.full_name if p.student else "-",
            "class_group": p.student.class_group if p.student else "-",
            "descriptive_diagnosis": p.descriptive_diagnosis,
            "strengths": p.strengths,
            "development_areas": p.development_areas,
            "short_term_objectives": p.short_term_objectives,
            "measurable_goals": p.measurable_goals,
            "strategies": p.strategies,
            "responsible_parties": p.responsible_parties,
            "review_deadline": p.review_deadline.isoformat() if p.review_deadline else None,
            "evolution_log": p.evolution_log,
            "status": p.status,
            "created_at": p.created_at.isoformat(),
        }
        for p in items
    ]


@app.post("/api/pide", status_code=status.HTTP_201_CREATED)
def create_pide(
    payload: PidePlanCreate,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, payload.period_id)
    plan = PidePlan(
        student_id=payload.student_id,
        period_id=period.id,
        created_by_id=current_user.id,
        **payload.model_dump(exclude={"student_id", "period_id"}),
    )
    db.add(plan)
    db.flush()
    log_audit(db, current_user, "CREATE_PIDE", "pide_plan", plan.id, {"student_id": payload.student_id})
    db.commit()
    return {"id": plan.id}


@app.put("/api/pide/{plan_id}")
def update_pide(
    plan_id: int,
    payload: PidePlanUpdate,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    plan = db.query(PidePlan).filter(PidePlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="PIDE não encontrado.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(plan, k, v)
    log_audit(db, current_user, "UPDATE_PIDE", "pide_plan", plan.id, payload.model_dump(exclude_unset=True))
    db.commit()
    return {"ok": True}


@app.get("/api/mediations")
def list_mediations(
    period_id: Optional[int] = None,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    items = db.query(RestorativeMediation).filter(RestorativeMediation.period_id == period.id).order_by(RestorativeMediation.created_at.desc()).all()
    return [
        {
            "id": m.id,
            "title": m.title,
            "involved_student_ids": json.loads(m.involved_student_ids_json or "[]") if current_user.role in ("coordenacao", "admin") else [],
            "situation_summary": m.situation_summary,
            "accounts_and_listening": m.accounts_and_listening,
            "analysis": m.analysis,
            "mediation_proposal": m.mediation_proposal,
            "commitments": m.commitments,
            "followup_notes": m.followup_notes,
            "safety_risk_flag": m.safety_risk_flag,
            "step": m.step,
            "status": m.status,
            "created_at": m.created_at.isoformat(),
        }
        for m in items
    ]


@app.post("/api/mediations", status_code=status.HTTP_201_CREATED)
def create_mediation(
    payload: MediationCreate,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, payload.period_id)
    m = RestorativeMediation(
        period_id=period.id,
        created_by_id=current_user.id,
        title=payload.title.strip(),
        involved_student_ids_json=json.dumps(payload.involved_student_ids),
        situation_summary=payload.situation_summary.strip(),
        safety_risk_flag=payload.safety_risk_flag,
        step="registro",
        status="protocolo_protecao" if payload.safety_risk_flag else "em_andamento",
    )
    db.add(m)
    db.flush()
    log_audit(db, current_user, "CREATE_MEDIATION", "restorative_mediation", m.id, {"safety_risk_flag": m.safety_risk_flag})
    db.commit()
    return {"id": m.id, "status": m.status}


@app.put("/api/mediations/{mediation_id}")
def update_mediation(
    mediation_id: int,
    payload: MediationUpdate,
    current_user: User = Depends(require_roles("coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    m = db.query(RestorativeMediation).filter(RestorativeMediation.id == mediation_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Registro de mediação não encontrado.")
    data = payload.model_dump(exclude_unset=True)
    if m.safety_risk_flag and data.get("step") == "proposta_mediacao":
        raise HTTPException(status_code=400, detail="Situações com risco/violência seguem protocolo de proteção institucional sem exigir mediação entre partes.")
    for k, v in data.items():
        setattr(m, k, v)
    log_audit(db, current_user, "UPDATE_MEDIATION", "restorative_mediation", m.id, data)
    db.commit()
    return {"ok": True}


@app.get("/api/recovery")
def list_recovery_actions(
    student_id: Optional[int] = None,
    period_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    q = db.query(RecoveryAction).filter(RecoveryAction.period_id == period.id)
    if current_user.role == "estudante":
        q = q.filter(RecoveryAction.student_id == current_user.student_id)
    elif student_id:
        q = q.filter(RecoveryAction.student_id == student_id)
    items = q.order_by(RecoveryAction.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "student_id": r.student_id,
            "student_name": r.student.full_name if r.student else "-",
            "action_type": r.action_type,
            "description": r.description,
            "points_reward": r.points_reward,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in items
    ]


@app.post("/api/recovery", status_code=status.HTTP_201_CREATED)
def create_recovery_action(
    payload: RecoveryActionCreate,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, payload.period_id)
    rec = RecoveryAction(
        student_id=payload.student_id,
        period_id=period.id,
        created_by_id=current_user.id,
        action_type=payload.action_type,
        description=payload.description.strip(),
        points_reward=round(payload.points_reward, 2),
        status="pendente",
    )
    db.add(rec)
    db.flush()
    log_audit(db, current_user, "CREATE_RECOVERY_ACTION", "recovery_action", rec.id, {"student_id": payload.student_id, "reward": rec.points_reward})
    db.commit()
    return {"id": rec.id}


@app.post("/api/recovery/{action_id}/complete")
def complete_recovery_action(
    action_id: int,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    rec = db.query(RecoveryAction).filter(RecoveryAction.id == action_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Ação de recuperação não encontrada.")
    if rec.status == "concluida":
        raise HTTPException(status_code=400, detail="Ação já concluída.")

    cfg = _alert_config(db)
    rec.status = "concluida"
    rec.completed_at = datetime.now(timezone.utc)

    st = db.query(Student).filter(Student.id == rec.student_id).first()
    occ = Occurrence(
        student_id=rec.student_id,
        period_id=rec.period_id,
        teacher_id=current_user.id,
        class_group=st.class_group if st else "-",
        occurred_at=datetime.now(timezone.utc),
        kind="positiva",
        category="Colaboração e liderança",
        severity=f"Recuperação: {rec.action_type}",
        points_delta=rec.points_reward,
        score_before=0.0,
        score_after=0.0,
        description=f"Recuperação pedagógica concluída: {rec.description}",
        status="ativa",
    )
    db.add(occ)
    db.flush()
    new_score = recalculate_student_period_score(db, rec.student_id, rec.period_id, max_score=cfg.max_total_score)
    log_audit(db, current_user, "COMPLETE_RECOVERY_ACTION", "recovery_action", rec.id, {"new_score": new_score})
    db.commit()
    return {"ok": True, "new_score": new_score}


@app.get("/api/intelligence/insights")
def get_intelligence_insights(
    period_id: Optional[int] = None,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, period_id)
    cfg = _alert_config(db)
    return generate_pedagogical_insights(db, period.id, cfg)


@app.post("/api/intelligence/assistant")
def query_pedagogical_assistant(
    payload: AssistantQueryRequest,
    current_user: User = Depends(require_roles("professor", "coordenacao", "admin")),
    db: Session = Depends(get_db),
):
    period = _active_period(db, payload.period_id)
    cfg = _alert_config(db)
    return assist_pedagogical_query(db, period.id, payload.student_id, payload.task, cfg)


@app.get("/api/governance/consents")
def list_governance_consents(
    current_user: User = Depends(require_roles("admin", "coordenacao")),
    db: Session = Depends(get_db),
):
    items = db.query(GovernanceConsent).order_by(GovernanceConsent.recorded_at.desc()).all()
    return {
        "policy": {
            "frameworks": ["LGPD (Lei 13.709/2018)", "ECA (Lei 8.069/1990)", "LDB (Lei 9.394/1996)", "BNCC"],
            "default_retention_days": 1825,
            "behavioral_separation": "Pontuação comportamental nunca determina aprovação, reprovação ou nota curricular.",
        },
        "consents": [
            {
                "id": c.id,
                "student_id": c.student_id,
                "guardian_name": c.guardian_name,
                "purpose": c.purpose,
                "granted": c.granted,
                "retention_days": c.retention_days,
                "recorded_at": c.recorded_at.isoformat(),
            }
            for c in items
        ],
    }


@app.post("/api/governance/consents", status_code=status.HTTP_201_CREATED)
def create_governance_consent(
    payload: GovernanceConsentCreate,
    current_user: User = Depends(require_roles("admin", "coordenacao")),
    db: Session = Depends(get_db),
):
    c = GovernanceConsent(**payload.model_dump(), recorded_by_id=current_user.id)
    db.add(c)
    db.flush()
    log_audit(db, current_user, "RECORD_CONSENT", "governance_consent", c.id, {"guardian": c.guardian_name, "granted": c.granted})
    db.commit()
    return {"id": c.id}
