/* Motor client-side completo (localStorage) para execução 100% estática no GitHub Pages */
(function () {
  const STORAGE_KEY = "pedagogico_ghpages_v1";

  const SEVERITY_WEIGHTS = {
    Leve: { weight: 0.125, examples: "Conversas excessivas, distração, atraso pontual na atividade" },
    Moderada: { weight: 0.25, examples: "Não realização recorrente de atividades, interrupções constantes" },
    Grave: { weight: 0.50, examples: "Desrespeito, desobediência recorrente, comportamento inadequado" },
    "Muito grave": { weight: 0.75, examples: "Agressões verbais, intimidação, desrespeito grave" },
    "Gravíssima": { weight: 1.00, examples: "Agressão física ou ocorrência excepcional de extrema gravidade" },
  };

  const POSITIVE_RECOGNITIONS = {
    "Participação exemplar": 0.25,
    "Colaboração com colegas": 0.25,
    "Excelente desempenho em atividades": 0.50,
    "Liderança positiva": 0.50,
    "Evolução comportamental": 0.50,
    "Atitude de destaque": 1.00,
  };

  const CATEGORIES = [
    "Comportamento em sala",
    "Participação e engajamento",
    "Cumprimento de atividades",
    "Convivência e respeito",
    "Responsabilidade e organização",
    "Colaboração e liderança",
    "Normas escolares",
    "Falta / Atraso (requer critério configurado)",
  ];

  function computeSeverities(maxLimit) {
    const cap = Math.max(0.25, Math.min(10, Number(maxLimit) || 2.0));
    const out = {};
    for (const [k, v] of Object.entries(SEVERITY_WEIGHTS)) {
      const val = Math.max(0.05, Number((cap * v.weight).toFixed(2)));
      out[k] = { delta: -val, examples: v.examples, weight: v.weight };
    }
    return out;
  }

  function clamp(val, maxTotal = 10) {
    return Math.round(Math.max(0, Math.min(maxTotal, val)) * 100) / 100;
  }

  function classifyAlert(score, cfg) {
    const maxTotal = cfg.max_total_score ?? 10.0;
    if (score < cfg.coordenacao_below) {
      return { level: "coordenacao", label: "Encaminhamento para análise da coordenação", color: "danger", needs_attention: true };
    }
    if (score >= cfg.intervencao_min && score <= cfg.intervencao_max) {
      return { level: "intervencao", label: "Intervenção pedagógica", color: "orange", needs_attention: true };
    }
    if (score >= cfg.acompanhamento_min && score <= cfg.acompanhamento_max) {
      return { level: "acompanhamento", label: "Acompanhamento", color: "warning", needs_attention: true };
    }
    if (score >= cfg.preventiva_min && score <= cfg.preventiva_max) {
      return { level: "preventiva", label: "Atenção preventiva", color: "info", needs_attention: true };
    }
    return { level: "regular", label: score < maxTotal ? "Adequado" : "Pontuação máxima", color: "success", needs_attention: false };
  }

  function seedDb() {
    const now = Date.now();
    const day = 86400000;
    const db = {
      currentUserId: null,
      nextId: 100,
      periods: [
        { id: 1, name: "1º Bimestre 2026", start_date: "2026-02-01", end_date: "2026-04-15", is_active: false },
        { id: 2, name: "2º Bimestre 2026", start_date: "2026-04-16", end_date: "2026-07-10", is_active: true },
      ],
      alert_config: {
        preventiva_min: 8.0,
        preventiva_max: 9.0,
        acompanhamento_min: 6.0,
        acompanhamento_max: 7.99,
        intervencao_min: 4.0,
        intervencao_max: 5.99,
        coordenacao_below: 4.0,
        max_deduction_limit: 2.0,
        max_total_score: 10.0,
        auto_deduct_absence_allowed: false,
      },
      users: [
        { id: 1, name: "Administrador Escolar", email: "admin@escola.edu.br", password: "Admin@2026", role: "admin", active: true, student_id: null },
        { id: 7, name: "Usuário de Teste (Acesso Completo)", email: "teste@escola.edu.br", password: "Teste@2026", role: "admin", active: true, student_id: null },
        { id: 2, name: "Profa. Beatriz Mendes (Coordenação)", email: "coordenacao@escola.edu.br", password: "Coord@2026", role: "coordenacao", active: true, student_id: null },
        { id: 3, name: "Profa. Ana Silva", email: "ana.silva@escola.edu.br", password: "Prof@2026", role: "professor", active: true, student_id: null },
        { id: 4, name: "Prof. Carlos Lima", email: "carlos.lima@escola.edu.br", password: "Prof@2026", role: "professor", active: true, student_id: null },
        { id: 5, name: "Lucas Pereira de Souza", email: "lucas.souza@aluno.escola.edu.br", password: "Aluno@2026", role: "estudante", active: true, student_id: 1 },
        { id: 6, name: "Mariana Oliveira Costa", email: "mariana.oliveira@aluno.escola.edu.br", password: "Aluno@2026", role: "estudante", active: true, student_id: 2 },
      ],
      students: [
        { id: 1, full_name: "Lucas Pereira de Souza", registration: "2026001", class_group: "9º Ano A", school_year: "9º Ano", shift: "Manhã", guardian_name: "Marcos Souza", guardian_contact: "(11) 98765-1101", institutional_email: "lucas.souza@aluno.escola.edu.br", status: "Ativo" },
        { id: 2, full_name: "Mariana Oliveira Costa", registration: "2026002", class_group: "9º Ano A", school_year: "9º Ano", shift: "Manhã", guardian_name: "Cláudia Oliveira", guardian_contact: "(11) 98765-1102", institutional_email: "mariana.oliveira@aluno.escola.edu.br", status: "Ativo" },
        { id: 3, full_name: "Gabriel Santos Almeida", registration: "2026003", class_group: "9º Ano A", school_year: "9º Ano", shift: "Manhã", guardian_name: "Fernanda Santos", guardian_contact: "(11) 98765-1103", institutional_email: "gabriel.almeida@aluno.escola.edu.br", status: "Ativo" },
        { id: 4, full_name: "Sofia Rodrigues Ferreira", registration: "2026004", class_group: "9º Ano A", school_year: "9º Ano", shift: "Manhã", guardian_name: "Ricardo Ferreira", guardian_contact: "(11) 98765-1104", institutional_email: "sofia.ferreira@aluno.escola.edu.br", status: "Ativo" },
        { id: 5, full_name: "Rafael Martins Ribeiro", registration: "2026005", class_group: "9º Ano B", school_year: "9º Ano", shift: "Tarde", guardian_name: "Patrícia Martins", guardian_contact: "(11) 98765-1105", institutional_email: "rafael.ribeiro@aluno.escola.edu.br", status: "Ativo" },
        { id: 6, full_name: "Isabela Carvalho Gomes", registration: "2026006", class_group: "9º Ano B", school_year: "9º Ano", shift: "Tarde", guardian_name: "Eduardo Gomes", guardian_contact: "(11) 98765-1106", institutional_email: "isabela.gomes@aluno.escola.edu.br", status: "Ativo" },
        { id: 7, full_name: "Matheus Rocha Barbosa", registration: "2026007", class_group: "9º Ano B", school_year: "9º Ano", shift: "Tarde", guardian_name: "Sandra Rocha", guardian_contact: "(11) 98765-1107", institutional_email: "matheus.barbosa@aluno.escola.edu.br", status: "Ativo" },
        { id: 8, full_name: "Helena Dias Monteiro", registration: "2026008", class_group: "1º Ano EM", school_year: "1º Ano EM", shift: "Manhã", guardian_name: "Juliana Monteiro", guardian_contact: "(11) 98765-1108", institutional_email: "helena.monteiro@aluno.escola.edu.br", status: "Ativo" },
        { id: 9, full_name: "Pedro Henrique Castro", registration: "2026009", class_group: "1º Ano EM", school_year: "1º Ano EM", shift: "Manhã", guardian_name: "Roberto Castro", guardian_contact: "(11) 98765-1109", institutional_email: "pedro.castro@aluno.escola.edu.br", status: "Ativo" },
        { id: 10, full_name: "Laura Fernandes Teixeira", registration: "2026010", class_group: "1º Ano EM", school_year: "1º Ano EM", shift: "Manhã", guardian_name: "Vanessa Teixeira", guardian_contact: "(11) 98765-1110", institutional_email: "laura.teixeira@aluno.escola.edu.br", status: "Ativo" },
      ],
      occurrences: [
        { id: 1, student_id: 1, period_id: 1, teacher_id: 3, class_group: "9º Ano A", occurred_at: "2026-03-10T10:00:00Z", kind: "negativa", category: "Comportamento em sala", severity: "Leve", points_delta: -0.25, description: "Conversas paralelas durante a explicação de Matemática.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 2, student_id: 1, period_id: 1, teacher_id: 4, class_group: "9º Ano A", occurred_at: "2026-03-15T10:00:00Z", kind: "positiva", category: "Participação e engajamento", severity: "Participação exemplar", points_delta: 0.25, description: "Contribuiu com resolução no quadro e auxiliou colegas.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 3, student_id: 1, period_id: 2, teacher_id: 3, class_group: "9º Ano A", occurred_at: new Date(now - 18 * day).toISOString(), kind: "negativa", category: "Comportamento em sala", severity: "Leve", points_delta: -0.25, description: "Distração recorrente durante leitura.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 4, student_id: 1, period_id: 2, teacher_id: 4, class_group: "9º Ano A", occurred_at: new Date(now - 12 * day).toISOString(), kind: "negativa", category: "Cumprimento de atividades", severity: "Moderada", points_delta: -0.50, description: "Deixou de realizar as atividades propostas em duas aulas consecutivas.", status: "ativa", student_acknowledged: true, student_contestation: "Tive dificuldade na tarefa, mas já conversei com o professor.", coordination_note: null },
        { id: 5, student_id: 1, period_id: 2, teacher_id: 3, class_group: "9º Ano A", occurred_at: new Date(now - 7 * day).toISOString(), kind: "negativa", category: "Convivência e respeito", severity: "Grave", points_delta: -1.00, description: "Desobediência recorrente às orientações de organização da sala.", status: "em_revisao", student_acknowledged: false, student_contestation: null, coordination_note: "Coordenação solicita detalhamento das mediações realizadas." },
        { id: 6, student_id: 1, period_id: 2, teacher_id: 4, class_group: "9º Ano A", occurred_at: new Date(now - 2 * day).toISOString(), kind: "positiva", category: "Colaboração e liderança", severity: "Evolução comportamental", points_delta: 0.50, description: "Demonstrou melhora significativa na postura e ajudou o grupo.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 7, student_id: 2, period_id: 2, teacher_id: 3, class_group: "9º Ano A", occurred_at: new Date(now - 14 * day).toISOString(), kind: "positiva", category: "Participação e engajamento", severity: "Atitude de destaque", points_delta: 1.00, description: "Apoio voluntário aos colegas com maior dificuldade em leitura.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 8, student_id: 3, period_id: 2, teacher_id: 3, class_group: "9º Ano A", occurred_at: new Date(now - 16 * day).toISOString(), kind: "negativa", category: "Convivência e respeito", severity: "Muito grave", points_delta: -1.50, description: "Agressão verbal e intimidação contra colega no intervalo.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 9, student_id: 3, period_id: 2, teacher_id: 4, class_group: "9º Ano A", occurred_at: new Date(now - 9 * day).toISOString(), kind: "negativa", category: "Comportamento em sala", severity: "Grave", points_delta: -1.00, description: "Comportamento inadequado persistente após advertência verbal.", status: "ativa", student_acknowledged: false, student_contestation: null, coordination_note: null },
        { id: 10, student_id: 5, period_id: 2, teacher_id: 4, class_group: "9º Ano B", occurred_at: new Date(now - 15 * day).toISOString(), kind: "negativa", category: "Normas escolares", severity: "Gravíssima", points_delta: -2.00, description: "Envolvimento em agressão física no pátio escolar; família comunicada.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 11, student_id: 5, period_id: 2, teacher_id: 3, class_group: "9º Ano B", occurred_at: new Date(now - 10 * day).toISOString(), kind: "negativa", category: "Convivência e respeito", severity: "Muito grave", points_delta: -1.50, description: "Desrespeito grave à equipe docente durante mediação.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 12, student_id: 5, period_id: 2, teacher_id: 4, class_group: "9º Ano B", occurred_at: new Date(now - 6 * day).toISOString(), kind: "negativa", category: "Comportamento em sala", severity: "Grave", points_delta: -1.00, description: "Recusa reiterada em permanecer na atividade proposta.", status: "ativa", student_acknowledged: false, student_contestation: null, coordination_note: null },
        { id: 13, student_id: 9, period_id: 2, teacher_id: 3, class_group: "1º Ano EM", occurred_at: new Date(now - 14 * day).toISOString(), kind: "negativa", category: "Normas escolares", severity: "Gravíssima", points_delta: -2.00, description: "Ocorrência de extrema gravidade envolvendo danos ao patrimônio.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 14, student_id: 9, period_id: 2, teacher_id: 4, class_group: "1º Ano EM", occurred_at: new Date(now - 11 * day).toISOString(), kind: "negativa", category: "Convivência e respeito", severity: "Muito grave", points_delta: -1.50, description: "Intimidação e hostilidade verbal recorrente com colegas.", status: "ativa", student_acknowledged: true, student_contestation: null, coordination_note: null },
        { id: 15, student_id: 9, period_id: 2, teacher_id: 3, class_group: "1º Ano EM", occurred_at: new Date(now - 5 * day).toISOString(), kind: "negativa", category: "Convivência e respeito", severity: "Muito grave", points_delta: -1.50, description: "Nova reincidência de agressão verbal em atividade coletiva.", status: "ativa", student_acknowledged: false, student_contestation: null, coordination_note: null },
        { id: 16, student_id: 9, period_id: 2, teacher_id: 4, class_group: "1º Ano EM", occurred_at: new Date(now - 1 * day).toISOString(), kind: "negativa", category: "Convivência e respeito", severity: "Muito grave", points_delta: -1.50, description: "Desrespeito grave durante atendimento pedagógico.", status: "ativa", student_acknowledged: false, student_contestation: null, coordination_note: null },
      ],
      interventions: [
        { id: 1, student_id: 1, period_id: 2, created_by_id: 2, title: "Acompanhamento de foco e organização em sala", pedagogical_guidance: "Sentar próximo ao quadro e reforçar feedbacks positivos semanais.", improvement_goals: "Manter participação construtiva por 3 semanas consecutivas e recuperar pontuação para >= 9,50.", status: "em_andamento", created_at: new Date(now - 5 * day).toISOString() },
        { id: 2, student_id: 9, period_id: 2, created_by_id: 2, title: "Acompanhamento intensivo da coordenação", pedagogical_guidance: "Reunião presencial com responsáveis e práticas restaurativas.", improvement_goals: "Cumprir combinados de convivência e iniciar recuperação gradual.", status: "em_andamento", created_at: new Date(now - 3 * day).toISOString() },
      ],
      audit_logs: [
        { id: 1, timestamp: new Date(now - 20 * day).toISOString(), actor_name: "Administrador Escolar", actor_role: "admin", action: "SEED_DEMO_DATA", entity_type: "system", entity_id: "init", details: { students: 10, mode: "GitHub Pages LocalStorage" } },
      ],
    };
    recalcAll(db);
    return db;
  }

  function loadDb() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (!parsed.users.some((u) => u.email === "teste@escola.edu.br")) {
          parsed.users.push({ id: ++parsed.nextId, name: "Usuário de Teste (Acesso Completo)", email: "teste@escola.edu.br", password: "Teste@2026", role: "admin", active: true, student_id: null });
          localStorage.setItem(STORAGE_KEY, JSON.stringify(parsed));
        }
        return parsed;
      }
    } catch {}
    const db = seedDb();
    localStorage.setItem(STORAGE_KEY, JSON.stringify(db));
    return db;
  }

  function saveDb(db) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(db));
  }

  function recalcAll(db) {
    const maxTotal = (db.alert_config && db.alert_config.max_total_score) || 10.0;
    const grouped = {};
    for (const o of db.occurrences) {
      const key = `${o.student_id}_${o.period_id}`;
      (grouped[key] = grouped[key] || []).push(o);
    }
    for (const list of Object.values(grouped)) {
      list.sort((a, b) => new Date(a.occurred_at) - new Date(b.occurred_at) || a.id - b.id);
      let score = maxTotal;
      for (const o of list) {
        if (o.status === "anulada") {
          o.score_before = score;
          o.score_after = score;
          continue;
        }
        o.score_before = score;
        score = clamp(score + o.points_delta, maxTotal);
        o.score_after = score;
      }
    }
  }

  function getStudentScore(db, studentId, periodId) {
    const maxTotal = (db.alert_config && db.alert_config.max_total_score) || 10.0;
    const list = db.occurrences
      .filter((o) => o.student_id === studentId && o.period_id === periodId && o.status !== "anulada")
      .sort((a, b) => new Date(a.occurred_at) - new Date(b.occurred_at) || a.id - b.id);
    if (!list.length) return maxTotal;
    return list[list.length - 1].score_after;
  }

  function audit(db, user, action, entityType, entityId, details = {}) {
    db.audit_logs.unshift({
      id: ++db.nextId,
      timestamp: new Date().toISOString(),
      actor_name: user ? user.name : "Sistema",
      actor_role: user ? user.role : "sistema",
      action,
      entity_type: entityType,
      entity_id: String(entityId),
      details,
    });
  }

  function serializeOcc(db, o) {
    const st = db.students.find((s) => s.id === o.student_id);
    const tc = db.users.find((u) => u.id === o.teacher_id);
    return {
      ...o,
      student_name: st ? st.full_name : "-",
      student_registration: st ? st.registration : "-",
      teacher_name: tc ? tc.name : "-",
      has_evidence: false,
    };
  }

  function activePeriod(db, pid) {
    if (pid) return db.periods.find((p) => p.id === Number(pid)) || db.periods[db.periods.length - 1];
    return db.periods.find((p) => p.is_active) || db.periods[db.periods.length - 1];
  }

  function requireUser(db) {
    const u = db.users.find((x) => x.id === db.currentUserId && x.active);
    if (!u) throw new Error("Autenticação necessária.");
    return u;
  }

  async function parseDedFileBrowser(file, defaultTurma, defaultYear, defaultShift) {
    const name = (file.name || "").toLowerCase();
    let rows = [];
    if (name.endsWith(".csv")) {
      const txt = await file.text();
      const sep = txt.includes(";") ? ";" : ",";
      rows = txt.split(/\r?\n/).filter((l) => l.trim()).map((l) => l.split(sep).map((c) => c.replace(/^"|"$/g, "").trim()));
    } else if (name.endsWith(".xlsx") && window.XLSX) {
      const buf = await file.arrayBuffer();
      const wb = XLSX.read(buf, { type: "array" });
      const ws = wb.Sheets[wb.SheetNames[0]];
      rows = XLSX.utils.sheet_to_json(ws, { header: 1 });
    } else {
      throw new Error("No modo estático GitHub Pages, envie listas DED+ em .csv ou .xlsx.");
    }

    let detectedTurma = defaultTurma;
    let headerIdx = -1;
    let colMap = {};
    const norm = (s) => String(s || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

    for (let i = 0; i < Math.min(rows.length, 20); i++) {
      const lineTxt = rows[i].join(" ");
      const m = lineTxt.match(/turma\s*[:\-]\s*([^|;\n]+)/i);
      if (m && !detectedTurma) detectedTurma = m[1].trim();
      const map = {};
      rows[i].forEach((cell, idx) => {
        const c = norm(cell).replace(/[.:]/g, "");
        if (["nome", "aluno", "estudante", "nome do aluno", "nome completo"].includes(c)) map.full_name = idx;
        else if (["matricula", "codigo", "ra", "id", "codigo do aluno"].includes(c)) map.registration = idx;
        else if (["turma", "classe"].includes(c)) map.class_group = idx;
        else if (["turno", "periodo"].includes(c)) map.shift = idx;
        else if (["responsavel", "filiacao"].includes(c)) map.guardian_name = idx;
        else if (["situacao", "status"].includes(c)) map.status = idx;
      });
      if (map.full_name !== undefined) {
        headerIdx = i;
        colMap = map;
        break;
      }
    }
    if (headerIdx === -1) throw new Error("Coluna de Nome/Estudante não encontrada no arquivo DED+.");

    const parsed = [];
    for (let i = headerIdx + 1; i < rows.length; i++) {
      const r = rows[i];
      const fullName = String(r[colMap.full_name] || "").trim();
      if (!fullName || fullName.length < 3 || norm(fullName).startsWith("total")) continue;
      const reg = colMap.registration !== undefined && r[colMap.registration] ? String(r[colMap.registration]).trim() : `DED-${i}`;
      const turma = (colMap.class_group !== undefined && r[colMap.class_group] ? String(r[colMap.class_group]).trim() : detectedTurma) || "Turma DED+";
      parsed.push({
        full_name: fullName,
        registration: reg,
        class_group: turma,
        school_year: defaultYear || turma.split(" ")[0],
        shift: (colMap.shift !== undefined && r[colMap.shift] ? String(r[colMap.shift]).trim() : defaultShift) || "Manhã",
        guardian_name: (colMap.guardian_name !== undefined && r[colMap.guardian_name] ? String(r[colMap.guardian_name]).trim() : "Responsável (DED+)"),
        guardian_contact: null,
        institutional_email: null,
        status: "Ativo",
      });
    }
    return parsed;
  }

  window.LOCAL_BACKEND = {
    async handle(url, opts = {}) {
      const db = loadDb();
      const [path, qs] = url.split("?");
      const params = new URLSearchParams(qs || "");
      const method = (opts.method || "GET").toUpperCase();
      const body = opts.body && !(opts.body instanceof FormData) ? JSON.parse(opts.body) : opts.body;

      // Auth
      if (path === "/api/auth/login" && method === "POST") {
        const u = db.users.find((x) => x.email === body.email.toLowerCase() && x.password === body.password && x.active);
        if (!u) throw new Error("E-mail ou senha inválidos.");
        db.currentUserId = u.id;
        audit(db, u, "LOGIN", "auth", u.id, { email: u.email });
        saveDb(db);
        return { id: u.id, name: u.name, email: u.email, role: u.role, student_id: u.student_id };
      }
      if (path === "/api/auth/register" && method === "POST") {
        const em = body.email.trim().toLowerCase();
        if (db.users.some((x) => x.email === em)) throw new Error("E-mail já cadastrado.");
        const role = ["professor", "estudante"].includes(body.role) ? body.role : "professor";
        const u = { id: ++db.nextId, name: body.name.trim(), email: em, password: body.password, role, active: true, student_id: null };
        db.users.push(u);
        db.currentUserId = u.id;
        audit(db, u, "REGISTER_USER", "user", u.id, { email: u.email, role: u.role });
        saveDb(db);
        return { id: u.id, name: u.name, email: u.email, role: u.role, student_id: u.student_id };
      }
      if (path === "/api/auth/logout" && method === "POST") {
        db.currentUserId = null;
        saveDb(db);
        return { ok: true };
      }
      if (path === "/api/auth/me") {
        const u = requireUser(db);
        return { id: u.id, name: u.name, email: u.email, role: u.role, student_id: u.student_id };
      }

      const user = requireUser(db);

      if (path === "/api/meta") {
        const active = activePeriod(db);
        const classes = [...new Set(db.students.map((s) => s.class_group))].sort();
        const teachers = db.users.filter((u) => ["professor", "coordenacao"].includes(u.role)).map((u) => ({ id: u.id, name: u.name }));
        return {
          negative_severities: computeSeverities(db.alert_config.max_deduction_limit),
          positive_recognitions: POSITIVE_RECOGNITIONS,
          categories: CATEGORIES,
          dimensions_catalog: {
            desenvolvimento_academico: { label: "Desenvolvimento Acadêmico" },
            convivencia_responsabilidade: { label: "Comportamento e Convivência" },
            desenvolvimento_socioemocional: { label: "Desenvolvimento Socioemocional (CASEL/BNCC)" },
            participacao_comprometimento: { label: "Participação, Protagonismo e Comprometimento" },
          },
          recovery_action_types: [
            { key: "reflexao_orientada", label: "Reflexão orientada", default_reward: 0.5 },
            { key: "atividade_responsabilidade", label: "Atividade de responsabilidade", default_reward: 0.5 },
            { key: "projeto_colaborativo", label: "Projeto colaborativo", default_reward: 0.75 },
            { key: "mediacao_conflitos", label: "Mediação de conflitos", default_reward: 0.5 },
            { key: "acao_reparacao", label: "Ação de reparação", default_reward: 0.75 },
          ],
          periods: db.periods,
          active_period_id: active.id,
          classes,
          teachers,
          alert_config: db.alert_config,
        };
      }

      if (path === "/api/alerts/config" && method === "PUT") {
        if (user.role !== "admin" && Number(body.max_deduction_limit) !== Number(db.alert_config.max_deduction_limit)) {
          throw new Error("Apenas o Administrador pode alterar o teto máximo de desconto.");
        }
        if (user.role !== "admin" && Number(body.max_total_score) !== Number(db.alert_config.max_total_score ?? 10)) {
          throw new Error("Apenas o Administrador pode alterar a pontuação máxima total.");
        }
        db.alert_config = { ...db.alert_config, ...body };
        recalcAll(db);
        audit(db, user, "UPDATE_ALERT_CONFIG", "alert_config", 1, body);
        saveDb(db);
        return { ok: true, max_total_score: db.alert_config.max_total_score, negative_severities: computeSeverities(db.alert_config.max_deduction_limit) };
      }

      if (path === "/api/students" && method === "GET") {
        const p = activePeriod(db, params.get("period_id"));
        const q = (params.get("q") || "").toLowerCase();
        const cg = params.get("class_group") || "";
        let list = db.students;
        if (user.role === "estudante") list = list.filter((s) => s.id === user.student_id);
        if (q) list = list.filter((s) => s.full_name.toLowerCase().includes(q) || s.registration.toLowerCase().includes(q) || s.class_group.toLowerCase().includes(q));
        if (cg) list = list.filter((s) => s.class_group === cg);
        return list.map((s) => {
          const sc = getStudentScore(db, s.id, p.id);
          return { ...s, current_score: sc, alert: classifyAlert(sc, db.alert_config), period_id: p.id, period_name: p.name };
        });
      }

      if (path === "/api/students" && method === "POST") {
        if (db.students.some((s) => s.registration === body.registration)) throw new Error("Matrícula já cadastrada.");
        const st = { id: ++db.nextId, status: "Ativo", ...body };
        db.students.push(st);
        audit(db, user, "CREATE_STUDENT", "student", st.id, { full_name: st.full_name });
        saveDb(db);
        return st;
      }

      if (path === "/api/students/import/preview" && method === "POST") {
        const file = body.get("file");
        const parsed = await parseDedFileBrowser(file, body.get("class_group") || "", body.get("school_year") || "", body.get("shift") || "Manhã");
        const regs = new Set(db.students.map((s) => s.registration));
        parsed.forEach((x) => { x.already_exists = regs.has(x.registration); });
        return {
          filename: file.name,
          total: parsed.length,
          new_count: parsed.filter((x) => !x.already_exists).length,
          existing_count: parsed.filter((x) => x.already_exists).length,
          students: parsed,
        };
      }

      if (path === "/api/students/import/confirm" && method === "POST") {
        let created = 0, updated = 0, skipped = 0;
        for (const item of body.students) {
          const ex = db.students.find((s) => s.registration === item.registration);
          if (ex) {
            if (!body.update_existing) { skipped++; continue; }
            Object.assign(ex, item);
            updated++;
          } else {
            db.students.push({ id: ++db.nextId, ...item });
            created++;
          }
        }
        audit(db, user, "IMPORT_STUDENTS_DED", "student", "batch", { created, updated, skipped });
        saveDb(db);
        return { ok: true, created, updated, skipped };
      }

      const profMatch = path.match(/^\/api\/students\/(\d+)\/profile$/);
      if (profMatch) {
        const sid = Number(profMatch[1]);
        if (user.role === "estudante" && user.student_id !== sid) throw new Error("Acesso restrito ao próprio perfil.");
        const st = db.students.find((s) => s.id === sid);
        const p = activePeriod(db, params.get("period_id"));
        const sc = getStudentScore(db, sid, p.id);
        const occs = db.occurrences
          .filter((o) => o.student_id === sid && o.period_id === p.id)
          .sort((a, b) => new Date(a.occurred_at) - new Date(b.occurred_at));
        const evo = [{ label: "Início", score: (db.alert_config && db.alert_config.max_total_score) || 10.0, date: p.start_date }];
        occs.filter((o) => o.status !== "anulada").forEach((o) => {
          evo.push({ label: o.severity, score: o.score_after, date: new Date(o.occurred_at).toLocaleDateString("pt-BR") });
        });
        return {
          student: st,
          period: p,
          current_score: sc,
          alert: classifyAlert(sc, db.alert_config),
          evolution: evo,
          occurrences: [...occs].reverse().map((o) => serializeOcc(db, o)),
          positive_recognitions: [...occs].reverse().filter((o) => o.kind === "positiva" && o.status !== "anulada").map((o) => serializeOcc(db, o)),
          interventions: db.interventions.filter((i) => i.student_id === sid && i.period_id === p.id),
        };
      }

      if (path === "/api/occurrences" && method === "POST") {
        if (body.kind === "negativa" && /falta|atraso/i.test(body.category) && !db.alert_config.auto_deduct_absence_allowed) {
          throw new Error("Descontos por faltas ou atrasos não são permitidos sem critério configurado.");
        }
        const sevs = computeSeverities(db.alert_config.max_deduction_limit);
        let delta = body.kind === "negativa" ? sevs[body.severity].delta : (POSITIVE_RECOGNITIONS[body.severity] || 0.25);
        if (body.kind === "negativa" && Math.abs(delta) > db.alert_config.max_deduction_limit) {
          throw new Error(`Desconto excede o teto de ${db.alert_config.max_deduction_limit} pontos.`);
        }
        const occ = {
          id: ++db.nextId,
          student_id: body.student_id,
          period_id: body.period_id || activePeriod(db).id,
          teacher_id: user.id,
          class_group: body.class_group,
          occurred_at: body.occurred_at || new Date().toISOString(),
          kind: body.kind,
          category: body.category,
          severity: body.severity,
          points_delta: delta,
          description: body.description,
          status: "ativa",
          student_acknowledged: false,
          student_contestation: null,
          coordination_note: null,
        };
        db.occurrences.push(occ);
        recalcAll(db);
        audit(db, user, "CREATE_OCCURRENCE", "occurrence", occ.id, { student_id: occ.student_id, delta });
        saveDb(db);
        return serializeOcc(db, occ);
      }

      const revMatch = path.match(/^\/api\/occurrences\/(\d+)\/review$/);
      if (revMatch && method === "POST") {
        const occ = db.occurrences.find((o) => o.id === Number(revMatch[1]));
        occ.coordination_note = body.coordination_note;
        if (body.action === "anular") occ.status = "anulada";
        else if (body.action === "solicitar_esclarecimento") occ.status = "em_revisao";
        else if (body.action === "corrigir") {
          if (body.new_severity) {
            occ.severity = body.new_severity;
            occ.points_delta = computeSeverities(db.alert_config.max_deduction_limit)[body.new_severity].delta;
          }
          occ.status = "corrigida";
        } else occ.status = "ativa";
        recalcAll(db);
        audit(db, user, `COORD_REVIEW_${body.action.toUpperCase()}`, "occurrence", occ.id, { note: body.coordination_note });
        saveDb(db);
        return serializeOcc(db, occ);
      }

      const ackMatch = path.match(/^\/api\/occurrences\/(\d+)\/acknowledge$/);
      if (ackMatch && method === "POST") {
        const occ = db.occurrences.find((o) => o.id === Number(ackMatch[1]));
        occ.student_acknowledged = true;
        audit(db, user, "STUDENT_ACKNOWLEDGE", "occurrence", occ.id, {});
        saveDb(db);
        return { ok: true };
      }

      const contMatch = path.match(/^\/api\/occurrences\/(\d+)\/contestation$/);
      if (contMatch && method === "POST") {
        const occ = db.occurrences.find((o) => o.id === Number(contMatch[1]));
        occ.student_acknowledged = true;
        occ.student_contestation = body.contestation;
        occ.status = "em_revisao";
        audit(db, user, "STUDENT_CONTESTATION", "occurrence", occ.id, { contestation: body.contestation });
        saveDb(db);
        return { ok: true };
      }

      if (path === "/api/dashboard/teacher") {
        const p = activePeriod(db, params.get("period_id"));
        const cg = params.get("class_group") || "";
        const sid = Number(params.get("student_id") || 0);
        const cat = params.get("category") || "";
        let sts = db.students.filter((s) => s.status === "Ativo");
        if (cg) sts = sts.filter((s) => s.class_group === cg);
        if (sid) sts = sts.filter((s) => s.id === sid);

        const dist = { regular: 0, preventiva: 0, acompanhamento: 0, intervencao: 0, coordenacao: 0 };
        const attn = [];
        let maxC = 0, redC = 0;
        sts.forEach((s) => {
          const sc = getStudentScore(db, s.id, p.id);
          const al = classifyAlert(sc, db.alert_config);
          dist[al.level]++;
          if (sc >= ((db.alert_config && db.alert_config.max_total_score) || 10.0)) maxC++; else redC++;
          if (al.needs_attention) attn.push({ ...s, current_score: sc, alert: al });
        });
        let occs = db.occurrences.filter((o) => o.period_id === p.id && o.status !== "anulada");
        if (cg) occs = occs.filter((o) => o.class_group === cg);
        if (sid) occs = occs.filter((o) => o.student_id === sid);
        if (cat) occs = occs.filter((o) => o.category === cat);
        occs.sort((a, b) => new Date(b.occurred_at) - new Date(a.occurred_at));

        return {
          period: p,
          total_students: sts.length,
          max_score_students: maxC,
          reduced_score_students: redC,
          total_occurrences: occs.length,
          positive_occurrences: occs.filter((o) => o.kind === "positiva").length,
          negative_occurrences: occs.filter((o) => o.kind === "negativa").length,
          students_needing_attention: attn.sort((a, b) => a.current_score - b.current_score),
          alert_distribution: dist,
          recent_occurrences: occs.slice(0, 12).map((o) => serializeOcc(db, o)),
        };
      }

      if (path === "/api/dashboard/coordination") {
        const p = activePeriod(db, params.get("period_id"));
        const occs = db.occurrences.filter((o) => o.period_id === p.id && o.status !== "anulada");
        const byCat = {}, negBySt = {}, turmas = {};
        occs.forEach((o) => {
          byCat[o.category] = (byCat[o.category] || 0) + 1;
          if (o.kind === "negativa") negBySt[o.student_id] = (negBySt[o.student_id] || 0) + 1;
        });
        const recurrence = [];
        db.students.forEach((s) => {
          const sc = getStudentScore(db, s.id, p.id);
          const al = classifyAlert(sc, db.alert_config);
          const t = (turmas[s.class_group] = turmas[s.class_group] || { class_group: s.class_group, students: 0, sum: 0, attention: 0 });
          t.students++; t.sum += sc; if (al.needs_attention) t.attention++;
          if ((negBySt[s.id] || 0) >= 2) {
            recurrence.push({ student_id: s.id, full_name: s.full_name, class_group: s.class_group, negative_count: negBySt[s.id], current_score: sc, alert: al });
          }
        });
        const periodComp = db.periods.map((pr) => {
          const po = db.occurrences.filter((o) => o.period_id === pr.id && o.status !== "anulada");
          return { period_name: pr.name, positive: po.filter((o) => o.kind === "positiva").length, negative: po.filter((o) => o.kind === "negativa").length };
        });
        return {
          turmas: Object.values(turmas).map((t) => ({ ...t, avg_score: t.sum / t.students })),
          recurrence,
          by_category: byCat,
          period_comparison: periodComp,
          pending_review: db.occurrences.filter((o) => o.status === "em_revisao").map((o) => serializeOcc(db, o)),
        };
      }

      if (path === "/api/interventions" && method === "GET") {
        const p = activePeriod(db, params.get("period_id"));
        return db.interventions.filter((i) => i.period_id === p.id).map((i) => {
          const st = db.students.find((s) => s.id === i.student_id);
          return { ...i, student_name: st ? st.full_name : "-", class_group: st ? st.class_group : "-" };
        });
      }
      if (path === "/api/interventions" && method === "POST") {
        const plan = { id: ++db.nextId, created_by_id: user.id, status: "em_andamento", created_at: new Date().toISOString(), ...body };
        db.interventions.push(plan);
        audit(db, user, "CREATE_INTERVENTION", "intervention_plan", plan.id, { title: plan.title });
        saveDb(db);
        return plan;
      }

      if (path === "/api/users" && method === "GET") return db.users;
      if (path === "/api/users/teachers/generate" && method === "POST") {
        const created = [], skipped = [];
        for (const t of body.teachers) {
          const em = t.email.trim().toLowerCase();
          if (db.users.some((u) => u.email === em)) { skipped.push({ name: t.name, email: em }); continue; }
          const pwd = "Prof@" + Math.random().toString(36).slice(2, 7).toUpperCase();
          const u = { id: ++db.nextId, name: t.name, email: em, password: pwd, role: t.role || "professor", active: true, student_id: null };
          db.users.push(u);
          created.push({ id: u.id, name: u.name, email: u.email, role: u.role, temporary_password: pwd });
        }
        audit(db, user, "GENERATE_TEACHER_ACCESS", "user", "batch", { created: created.length });
        saveDb(db);
        return { created, skipped };
      }
      const togMatch = path.match(/^\/api\/users\/(\d+)\/toggle-active$/);
      if (togMatch && method === "PATCH") {
        const u = db.users.find((x) => x.id === Number(togMatch[1]));
        u.active = !u.active;
        saveDb(db);
        return { ok: true, active: u.active };
      }

      if (path === "/api/audit") {
        if (!["admin", "coordenacao"].includes(user.role)) throw new Error("Permissão negada.");
        return db.audit_logs.slice(0, 50);
      }
      if (path === "/api/backup" && method === "POST") {
        const blob = new Blob([JSON.stringify(db, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `backup_pedagogico_${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        return { ok: true, files: [a.download] };
      }

      // NEXUS EDU: PIDE, Mediação, Recuperação, Dimensões e Inteligência
      db.pide_plans = db.pide_plans || [];
      db.mediations = db.mediations || [];
      db.recoveries = db.recoveries || [];
      db.dimension_scores = db.dimension_scores || {};

      const dimMatch = path.match(/^\/api\/dimensions\/(\d+)$/);
      if (dimMatch) {
        const sid = Number(dimMatch[1]);
        const maxT = db.alert_config.max_total_score || 10;
        const keys = {
          desenvolvimento_academico: "Desenvolvimento Acadêmico",
          convivencia_responsabilidade: "Comportamento e Convivência",
          desenvolvimento_socioemocional: "Desenvolvimento Socioemocional (CASEL/BNCC)",
          participacao_comprometimento: "Participação, Protagonismo e Comprometimento",
        };
        const indicators = {};
        for (const [k, label] of Object.entries(keys)) {
          const val = db.dimension_scores[`${sid}_${k}`] ?? maxT;
          indicators[k] = { label, score: val };
        }
        return { indicators, assessments: [] };
      }
      if (path === "/api/dimensions/assess" && method === "POST") {
        const maxT = db.alert_config.max_total_score || 10;
        const key = `${body.student_id}_${body.dimension}`;
        const cur = db.dimension_scores[key] ?? maxT;
        db.dimension_scores[key] = clamp(cur + (body.points_delta || 0), maxT);
        saveDb(db);
        return { id: ++db.nextId, new_score: db.dimension_scores[key] };
      }
      if (path === "/api/pide" && method === "GET") {
        let list = db.pide_plans;
        if (user.role === "estudante") list = list.filter((p) => p.student_id === user.student_id);
        return list.map((p) => {
          const st = db.students.find((s) => s.id === p.student_id);
          return { ...p, student_name: st ? st.full_name : "-", class_group: st ? st.class_group : "-" };
        });
      }
      if (path === "/api/pide" && method === "POST") {
        const p = { id: ++db.nextId, status: "ativo", ...body };
        db.pide_plans.unshift(p);
        saveDb(db);
        return p;
      }
      if (path === "/api/mediations" && method === "GET") {
        if (user.role === "estudante") throw new Error("Acesso restrito.");
        return db.mediations;
      }
      if (path === "/api/mediations" && method === "POST") {
        const m = { id: ++db.nextId, step: "registro", status: body.safety_risk_flag ? "protocolo_protecao" : "em_andamento", ...body };
        db.mediations.unshift(m);
        saveDb(db);
        return m;
      }
      if (path === "/api/recovery" && method === "GET") {
        let list = db.recoveries;
        if (user.role === "estudante") list = list.filter((r) => r.student_id === user.student_id);
        return list.map((r) => {
          const st = db.students.find((s) => s.id === r.student_id);
          return { ...r, student_name: st ? st.full_name : "-" };
        });
      }
      if (path === "/api/recovery" && method === "POST") {
        const r = { id: ++db.nextId, status: "pendente", ...body };
        db.recoveries.unshift(r);
        saveDb(db);
        return r;
      }
      const recComp = path.match(/^\/api\/recovery\/(\d+)\/complete$/);
      if (recComp && method === "POST") {
        const r = db.recoveries.find((x) => x.id === Number(recComp[1]));
        r.status = "concluida";
        const st = db.students.find((s) => s.id === r.student_id);
        db.occurrences.push({
          id: ++db.nextId,
          student_id: r.student_id,
          period_id: r.period_id || activePeriod(db).id,
          teacher_id: user.id,
          class_group: st ? st.class_group : "-",
          occurred_at: new Date().toISOString(),
          kind: "positiva",
          category: "Colaboração e liderança",
          severity: `Recuperação: ${r.action_type}`,
          points_delta: r.points_reward,
          description: `Recuperação pedagógica concluída: ${r.description}`,
          status: "ativa",
        });
        recalcAll(db);
        saveDb(db);
        return { ok: true };
      }
      if (path === "/api/intelligence/insights") {
        const insights = db.students.slice(0, 3).map((s) => ({
          student_id: s.id,
          student_name: s.full_name,
          title: "Acompanhamento Preventivo NEXUS EDU",
          priority: "media",
          explanation: `Saldo atual ${getStudentScore(db, s.id, activePeriod(db).id).toFixed(2)} no período.`,
          recommendation: "Manter feedbacks positivos semanais e metas de evolução individual.",
        }));
        return {
          total_insights: insights.length,
          insights,
          disclaimer: "Recomendações explicáveis baseadas nos registros pedagógicos, sem diagnósticos ou punições automáticas.",
        };
      }
      if (path === "/api/intelligence/assistant" && method === "POST") {
        const st = body.student_id ? db.students.find((s) => s.id === Number(body.student_id)) : null;
        return {
          title: st ? `Assistente NEXUS EDU — ${st.full_name}` : "Síntese Inteligente da Escola",
          content: st
            ? `Recomenda-se acompanhamento formativo contínuo para ${st.full_name} (${st.class_group}), valorizando conquistas e metas de curto prazo.`
            : "Priorize os estudantes com necessidade de PIDE ativo e ações restaurativas preventivas.",
        };
      }
      return {};
    },

    exportReport({ format, reportType, periodId, studentId, classGroup, teacherId }) {
      const db = loadDb();
      const p = activePeriod(db, periodId);
      let occs = db.occurrences.filter((o) => o.period_id === p.id && o.status !== "anulada");
      if (reportType === "individual" && studentId) occs = occs.filter((o) => o.student_id === Number(studentId));
      else if (reportType === "turma" && classGroup) occs = occs.filter((o) => o.class_group === classGroup);
      else if (reportType === "professor" && teacherId) occs = occs.filter((o) => o.teacher_id === Number(teacherId));

      const rows = occs.map((o) => {
        const s = serializeOcc(db, o);
        return [
          new Date(s.occurred_at).toLocaleString("pt-BR"),
          s.student_name,
          s.class_group,
          s.kind === "positiva" ? "Positiva" : "Negativa",
          s.category,
          s.severity,
          s.points_delta.toFixed(2),
          s.score_after.toFixed(2),
          s.teacher_name,
          s.description,
        ];
      });
      const headers = ["Data/Hora", "Estudante", "Turma", "Tipo", "Categoria", "Classificação", "Pontos", "Saldo", "Professor", "Justificativa"];

      if (format === "xlsx" && window.XLSX) {
        const ws = XLSX.utils.aoa_to_sheet([headers, ...rows]);
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "Relatório");
        XLSX.writeFile(wb, `relatorio_${reportType}.xlsx`);
        return;
      }
      if (format === "pdf" && window.jspdf) {
        const { jsPDF } = window.jspdf;
        const doc = new jsPDF({ orientation: "landscape" });
        doc.setFontSize(14);
        doc.text(`Relatório Pedagógico (${reportType.toUpperCase()}) - ${p.name}`, 14, 16);
        doc.autoTable({ head: [headers], body: rows, startY: 22, styles: { fontSize: 7.5 } });
        doc.save(`relatorio_${reportType}.pdf`);
        return;
      }
      window.print();
    },
  };
})();
