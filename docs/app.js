const state = {
  user: null,
  meta: null,
  periodId: null,
  currentTab: null,
  studentsCache: [],
  charts: [],
};

const $ = (sel) => document.querySelector(sel);

function showToast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 3400);
}

async function api(url, opts = {}) {
  if (window.LOCAL_BACKEND) {
    return window.LOCAL_BACKEND.handle(url, opts);
  }
  const res = await fetch(url, {
    credentials: "include",
    headers: opts.body instanceof FormData ? {} : { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) {
    let detail = "Erro ao processar requisição.";
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res;
}

function destroyCharts() {
  state.charts.forEach((c) => { try { c.destroy(); } catch {} });
  state.charts = [];
}

function openModal(title, bodyHtml, footerHtml = "") {
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = bodyHtml;
  $("#modal-footer").innerHTML = footerHtml;
  $("#modal-backdrop").classList.remove("hidden");
}

function closeModal() {
  $("#modal-backdrop").classList.add("hidden");
}

function fmtDate(iso) {
  if (!iso) return "-";
  return new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function alertBadge(alert) {
  if (!alert) return "";
  return `<span class="badge badge-${alert.color}">${alert.label}</span>`;
}

// ---------------------------------------------------------------------------
// Registro PWA / App Android e Inicialização
// ---------------------------------------------------------------------------
let deferredInstallPrompt = null;
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  });
}
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredInstallPrompt = e;
  const btn = document.getElementById("install-android-btn");
  if (btn) btn.classList.remove("hidden");
});

document.addEventListener("DOMContentLoaded", async () => {
  const installBtn = document.getElementById("install-android-btn");
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      if (!deferredInstallPrompt) return;
      deferredInstallPrompt.prompt();
      await deferredInstallPrompt.userChoice;
      deferredInstallPrompt = null;
      installBtn.classList.add("hidden");
    });
  }
  $("#modal-close").addEventListener("click", closeModal);
  $("#menu-toggle").addEventListener("click", () => $("#sidebar").classList.toggle("open"));

  const themeBtn = $("#theme-toggle-btn");
  if (themeBtn) {
    const savedTheme = localStorage.getItem("nexus_theme") || "light";
    if (savedTheme === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
      themeBtn.textContent = "☀️";
    }
    themeBtn.addEventListener("click", () => {
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      document.documentElement.setAttribute("data-theme", isDark ? "light" : "dark");
      localStorage.setItem("nexus_theme", isDark ? "light" : "dark");
      themeBtn.textContent = isDark ? "🌙" : "☀️";
    });
  }

  const gSearch = $("#global-search-input");
  if (gSearch) {
    gSearch.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && state.user && state.user.role !== "estudante") {
        navigate("estudantes", gSearch.value.trim());
      }
    });
  }

  $("#open-register-btn").addEventListener("click", () => {
    openModal(
      "Cadastro de Acesso",
      `
        <form id="register-form">
          <label>Nome Completo</label>
          <input id="reg-name" type="text" required minlength="3" placeholder="Seu nome completo" />
          <label>E-mail Institucional</label>
          <input id="reg-email" type="email" required placeholder="usuario@escola.edu.br" />
          <label>Senha (mínimo 6 caracteres)</label>
          <input id="reg-password" type="password" required minlength="6" placeholder="••••••••" />
          <label>Perfil</label>
          <select id="reg-role">
            <option value="professor">Professor</option>
            <option value="estudante">Estudante</option>
          </select>
          <div id="reg-error" class="alert-box danger hidden"></div>
        </form>
      `,
      `
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancelar</button>
        <button type="button" id="reg-submit-btn" class="btn btn-primary" style="margin-top:0;">Confirmar Cadastro</button>
      `
    );
    $("#reg-submit-btn").addEventListener("click", async () => {
      $("#reg-error").classList.add("hidden");
      try {
        const user = await api("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            name: $("#reg-name").value.trim(),
            email: $("#reg-email").value.trim(),
            password: $("#reg-password").value,
            role: $("#reg-role").value,
          }),
        });
        closeModal();
        state.user = user;
        showToast("Cadastro realizado com sucesso!");
        await initApp();
      } catch (err) {
        $("#reg-error").textContent = err.message;
        $("#reg-error").classList.remove("hidden");
      }
    });
  });

  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#login-error").classList.add("hidden");
    try {
      const user = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: $("#login-email").value.trim(),
          password: $("#login-password").value,
        }),
      });
      state.user = user;
      await initApp();
    } catch (err) {
      $("#login-error").textContent = err.message;
      $("#login-error").classList.remove("hidden");
    }
  });

  $("#logout-btn").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    state.user = null;
    $("#app-shell").classList.add("hidden");
    $("#login-view").classList.remove("hidden");
  });

  $("#global-period-select").addEventListener("change", (e) => {
    state.periodId = Number(e.target.value);
    const activeName = state.meta.periods.find((p) => p.id === state.periodId)?.name || "";
    $("#active-period-label").textContent = activeName;
    navigate(state.currentTab);
  });

  $("#app-shell").classList.add("hidden");
  $("#login-view").classList.remove("hidden");
});

async function initApp() {
  state.meta = await api("/api/meta");
  state.periodId = state.meta.active_period_id;

  $("#login-view").classList.add("hidden");
  $("#app-shell").classList.remove("hidden");
  $("#user-name").textContent = state.user.name;
  $("#user-role").textContent = state.user.role;

  const pSel = $("#global-period-select");
  pSel.innerHTML = state.meta.periods
    .map((p) => `<option value="${p.id}" ${p.id === state.periodId ? "selected" : ""}>${p.name}${p.is_active ? " (Ativo)" : ""}</option>`)
    .join("");
  $("#active-period-label").textContent = state.meta.periods.find((p) => p.id === state.periodId)?.name || "";

  buildNav();
  const defaultTab = state.user.role === "estudante" ? "meu-perfil" : state.user.role === "coordenacao" ? "coordenacao" : "dashboard";
  navigate(defaultTab);
}

function buildNav() {
  const role = state.user.role;
  const items = [];
  if (role !== "estudante") {
    items.push({ id: "dashboard", label: "Visão geral" });
    items.push({ id: "estudantes", label: "Estudantes" });
    items.push({ id: "registrar", label: "Anotações & Ocorrências" });
    items.push({ id: "desenvolvimento", label: "Desenvolvimento (PIDE)" });
    items.push({ id: "mediacao", label: "Mediação Restaurativa" });
    items.push({ id: "inteligencia", label: "Inteligência Pedagógica" });
  } else {
    items.push({ id: "meu-perfil", label: "Meu Desenvolvimento" });
    items.push({ id: "desenvolvimento", label: "Meu PIDE e Recuperação" });
  }
  if (role === "coordenacao" || role === "admin") {
    items.push({ id: "coordenacao", label: "Coordenação & Turmas" });
    items.push({ id: "intervencoes", label: "Planos de Intervenção" });
  }
  items.push({ id: "relatorios", label: "Relatórios" });
  if (role === "admin" || role === "coordenacao") {
    items.push({ id: "auditoria", label: "Configurações & LGPD" });
  }

  const nav = $("#nav-menu");
  nav.innerHTML = items.map((i) => `<button class="nav-item" data-tab="${i.id}">${i.label}</button>`).join("");
  nav.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("#sidebar").classList.remove("open");
      navigate(btn.dataset.tab);
    });
  });
}

function navigate(tab, extra = null) {
  state.currentTab = tab;
  destroyCharts();
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));

  const titles = {
    dashboard: "Visão Geral — NEXUS EDU",
    registrar: "Anotações, Ocorrências e Reconhecimentos",
    estudantes: "Estudantes",
    "perfil-estudante": "Painel de Desenvolvimento do Estudante",
    "meu-perfil": "Meu Desenvolvimento Pedagógico",
    desenvolvimento: "PIDE, Indicadores e Recuperação Pedagógica",
    mediacao: "Mediação e Justiça Restaurativa",
    inteligencia: "Inteligência Pedagógica & Assistente IA",
    coordenacao: "Centro de Inteligência da Coordenação",
    intervencoes: "Planos de Intervenção Pedagógica",
    relatorios: "Relatórios Avançados (PDF / Excel)",
    auditoria: "Configurações, Governança LGPD e Auditoria",
  };
  $("#page-title").textContent = titles[tab] || "NEXUS EDU";

  if (tab === "dashboard") renderTeacherDashboard();
  else if (tab === "registrar") renderOccurrenceForm();
  else if (tab === "estudantes") renderStudentsPage(extra);
  else if (tab === "perfil-estudante") renderStudentProfile(extra);
  else if (tab === "meu-perfil") renderStudentProfile(state.user.student_id);
  else if (tab === "desenvolvimento") renderDevelopmentPage();
  else if (tab === "mediacao") renderMediationPage();
  else if (tab === "inteligencia") renderIntelligencePage();
  else if (tab === "coordenacao") renderCoordinationDashboard();
  else if (tab === "intervencoes") renderInterventionsPage();
  else if (tab === "relatorios") renderReportsPage();
  else if (tab === "auditoria") renderAuditAndAdminPage();
}

// ---------------------------------------------------------------------------
// Painel do Professor
// ---------------------------------------------------------------------------
async function renderTeacherDashboard() {
  const students = await api(`/api/students?period_id=${state.periodId}`);
  state.studentsCache = students;

  $("#main-content").innerHTML = `
    <div class="filters-bar card">
      <div>
        <label>Turma</label>
        <select id="f-turma"><option value="">Todas as turmas</option>${state.meta.classes.map((c) => `<option value="${c}">${c}</option>`).join("")}</select>
      </div>
      <div>
        <label>Estudante</label>
        <select id="f-student"><option value="">Todos os estudantes</option>${students.map((s) => `<option value="${s.id}">${s.full_name} (${s.class_group})</option>`).join("")}</select>
      </div>
      <div>
        <label>Categoria</label>
        <select id="f-cat"><option value="">Todas as categorias</option>${state.meta.categories.map((c) => `<option value="${c}">${c}</option>`).join("")}</select>
      </div>
      <div>
        <button id="f-apply" class="btn btn-primary">Filtrar</button>
      </div>
    </div>
    <div id="teacher-dash-body">Carregando indicadores...</div>
  `;

  const load = async () => {
    const params = new URLSearchParams({ period_id: state.periodId });
    if ($("#f-turma").value) params.set("class_group", $("#f-turma").value);
    if ($("#f-student").value) params.set("student_id", $("#f-student").value);
    if ($("#f-cat").value) params.set("category", $("#f-cat").value);
    const d = await api(`/api/dashboard/teacher?${params.toString()}`);

    $("#teacher-dash-body").innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Total de Estudantes</div><div class="kpi-value">${d.total_students}</div></div>
        <div class="kpi-card positive"><div class="kpi-label">Pontuação Máxima (${(state.meta.alert_config.max_total_score ?? 10).toFixed(2)})</div><div class="kpi-value">${d.max_score_students}</div></div>
        <div class="kpi-card"><div class="kpi-label">Pontuação Reduzida</div><div class="kpi-value">${d.reduced_score_students}</div></div>
        <div class="kpi-card"><div class="kpi-label">Ocorrências no Período</div><div class="kpi-value">${d.total_occurrences}</div></div>
        <div class="kpi-card positive"><div class="kpi-label">Anotações Positivas</div><div class="kpi-value">${d.positive_occurrences}</div></div>
        <div class="kpi-card negative"><div class="kpi-label">Ocorrências Negativas</div><div class="kpi-value">${d.negative_occurrences}</div></div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Estudantes que Necessitam de Acompanhamento</h3></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Estudante</th><th>Turma</th><th>Pontuação</th><th>Nível de Alerta</th><th></th></tr></thead>
              <tbody>
                ${d.students_needing_attention.length ? d.students_needing_attention.map((s) => `
                  <tr>
                    <td><strong>${s.full_name}</strong><br><small>${s.registration}</small></td>
                    <td>${s.class_group}</td>
                    <td><strong>${s.current_score.toFixed(2)}</strong></td>
                    <td>${alertBadge(s.alert)}</td>
                    <td><button class="btn btn-outline btn-sm" onclick="navigate('perfil-estudante', ${s.id})">Perfil</button></td>
                  </tr>
                `).join("") : `<tr><td colspan="5">Nenhum estudante em faixa de alerta para este filtro.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Distribuição por Faixa de Atenção</h3></div>
          <div class="chart-box"><canvas id="chart-alerts"></canvas></div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Histórico Recente de Registros</h3>
          <button class="btn btn-primary btn-sm" onclick="navigate('registrar')">+ Novo Registro</button>
        </div>
        ${renderOccurrencesTable(d.recent_occurrences)}
      </div>
    `;

    if (window.Chart) {
      const ctx = $("#chart-alerts");
      state.charts.push(new Chart(ctx, {
        type: "doughnut",
        data: {
          labels: ["Regular/Máxima", "Atenção preventiva (8-9)", "Acompanhamento (6-7,99)", "Intervenção (4-5,99)", "Coordenação (<4)"],
          datasets: [{
            data: [
              d.alert_distribution.regular || 0,
              d.alert_distribution.preventiva || 0,
              d.alert_distribution.acompanhamento || 0,
              d.alert_distribution.intervencao || 0,
              d.alert_distribution.coordenacao || 0,
            ],
            backgroundColor: ["#059669", "#0284c7", "#d97706", "#ea580c", "#dc2626"],
          }],
        },
        options: { responsive: true, maintainAspectRatio: false },
      }));
    }
  };

  $("#f-apply").addEventListener("click", load);
  await load();
}

function renderOccurrencesTable(items) {
  if (!items.length) return "<p>Nenhum registro encontrado.</p>";
  return `
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Data/Hora</th><th>Estudante</th><th>Tipo</th><th>Classificação</th><th>Pontos</th><th>Justificativa</th><th>Status</th><th>Ações</th></tr>
        </thead>
        <tbody>
          ${items.map((o) => `
            <tr>
              <td>${fmtDate(o.occurred_at)}</td>
              <td><strong>${o.student_name || "-"}</strong><br><small>${o.class_group}</small></td>
              <td><span class="badge ${o.kind === "positiva" ? "badge-success" : "badge-danger"}">${o.kind === "positiva" ? "Positiva" : "Negativa"}</span></td>
              <td>${o.severity}<br><small>${o.category}</small></td>
              <td><strong>${o.points_delta > 0 ? "+" : ""}${o.points_delta.toFixed(2)}</strong><br><small>Saldo: ${o.score_after.toFixed(2)}</small></td>
              <td>
                ${o.description}
                <br><small>Prof.: ${o.teacher_name || "-"}</small>
                ${o.has_evidence ? `<br><a href="/api/occurrences/${o.id}/evidence" target="_blank">📎 ${o.evidence_filename}</a>` : ""}
                ${o.student_contestation ? `<div class="alert-box warning"><strong>Manifestação do estudante:</strong> ${o.student_contestation}</div>` : ""}
                ${o.coordination_note ? `<div class="alert-box info"><strong>Coordenação:</strong> ${o.coordination_note}</div>` : ""}
              </td>
              <td><span class="badge badge-muted">${o.status}</span></td>
              <td>
                ${state.user.role === "estudante" && !o.student_acknowledged ? `<button class="btn btn-outline btn-sm" onclick="ackOccurrence(${o.id})">Ciente</button> ` : ""}
                ${state.user.role === "estudante" && !o.student_contestation ? `<button class="btn btn-outline btn-sm" onclick="openContestModal(${o.id})">Contestar</button>` : ""}
                ${(state.user.role === "coordenacao" || state.user.role === "admin") ? `<button class="btn btn-outline btn-sm" onclick="openReviewModal(${o.id})">Revisar</button>` : ""}
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
}

// ---------------------------------------------------------------------------
// Registro de Ocorrências (com Modal de Confirmação para Negativas)
// ---------------------------------------------------------------------------
async function renderOccurrenceForm() {
  const students = await api(`/api/students?period_id=${state.periodId}`);
  state.studentsCache = students;
  const nowLocal = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);

  $("#main-content").innerHTML = `
    <div class="card" style="max-width: 780px;">
      <div class="card-header"><h3 class="card-title">Novo Registro Pedagógico</h3></div>
      <form id="occ-form">
        <div class="grid-2">
          <div>
            <label>Tipo de Anotação</label>
            <select id="occ-kind">
              <option value="negativa">Ocorrência Negativa (desconto máx. -2,00)</option>
              <option value="positiva">Reconhecimento Positivo (recuperação até 10,00)</option>
            </select>
          </div>
          <div>
            <label>Estudante</label>
            <select id="occ-student" required>
              ${students.map((s) => `<option value="${s.id}" data-turma="${s.class_group}" data-score="${s.current_score}">${s.full_name} — ${s.class_group} (Saldo: ${s.current_score.toFixed(2)})</option>`).join("")}
            </select>
          </div>
        </div>

        <div class="grid-2">
          <div>
            <label>Data e Horário</label>
            <input id="occ-date" type="datetime-local" value="${nowLocal}" required />
          </div>
          <div>
            <label>Categoria</label>
            <select id="occ-category">${state.meta.categories.map((c) => `<option value="${c}">${c}</option>`).join("")}</select>
          </div>
        </div>

        <div class="grid-2">
          <div>
            <label id="occ-sev-label">Classificação de Gravidade</label>
            <select id="occ-severity"></select>
          </div>
          <div>
            <label>Pontuação Atribuída</label>
            <input id="occ-points" type="number" step="0.25" readonly />
          </div>
        </div>

        <label>Descrição Detalhada / Justificativa Obrigatória (mín. 10 caracteres)</label>
        <textarea id="occ-desc" rows="3" required placeholder="Descreva os fatos de forma objetiva, respeitosa e educativa..."></textarea>

        <label>Anexar Evidência / Documento (opcional — PDF, imagem ou DOCX até 5 MB)</label>
        <input id="occ-file" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.txt,.docx" />

        <div id="occ-error" class="alert-box danger hidden"></div>
        <button type="submit" class="btn btn-primary">Registrar Anotação</button>
      </form>
    </div>
  `;

  const syncSeverities = () => {
    const kind = $("#occ-kind").value;
    const sevSel = $("#occ-severity");
    if (kind === "negativa") {
      $("#occ-sev-label").textContent = "Classificação de Gravidade";
      sevSel.innerHTML = Object.entries(state.meta.negative_severities)
        .map(([k, v]) => `<option value="${k}" data-delta="${v.delta}">${k} (${v.delta.toFixed(2)}) — ${v.examples}</option>`)
        .join("");
    } else {
      $("#occ-sev-label").textContent = "Tipo de Reconhecimento Positivo";
      sevSel.innerHTML = Object.entries(state.meta.positive_recognitions)
        .map(([k, v]) => `<option value="${k}" data-delta="${v}">${k} (+${v.toFixed(2)})</option>`)
        .join("");
    }
    syncPoints();
  };

  const syncPoints = () => {
    const opt = $("#occ-severity").selectedOptions[0];
    $("#occ-points").value = opt ? opt.dataset.delta : "0";
  };

  $("#occ-kind").addEventListener("change", syncSeverities);
  $("#occ-severity").addEventListener("change", syncPoints);
  syncSeverities();

  $("#occ-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#occ-error").classList.add("hidden");

    const stOpt = $("#occ-student").selectedOptions[0];
    const kind = $("#occ-kind").value;
    const delta = Number($("#occ-points").value);
    const currentScore = Number(stOpt.dataset.score);
    const maxTotal = state.meta.alert_config.max_total_score ?? 10;
    const projected = Math.max(0, Math.min(maxTotal, currentScore + delta));

    const payload = {
      student_id: Number($("#occ-student").value),
      period_id: state.periodId,
      class_group: stOpt.dataset.turma,
      occurred_at: new Date($("#occ-date").value).toISOString(),
      kind,
      category: $("#occ-category").value,
      severity: $("#occ-severity").value,
      points_delta: delta,
      description: $("#occ-desc").value.trim(),
    };

    const submitFinal = async () => {
      try {
        const created = await api("/api/occurrences", { method: "POST", body: JSON.stringify(payload) });
        const fileInput = $("#occ-file");
        if (fileInput.files.length > 0) {
          const fd = new FormData();
          fd.append("file", fileInput.files[0]);
          await api(`/api/occurrences/${created.id}/evidence`, { method: "POST", body: fd });
        }
        closeModal();
        showToast("Registro pedagógico salvo com sucesso!");
        navigate("dashboard");
      } catch (err) {
        closeModal();
        $("#occ-error").textContent = err.message;
        $("#occ-error").classList.remove("hidden");
      }
    };

    if (kind === "negativa") {
      openModal(
        "Confirmar Ocorrência Negativa",
        `
          <p>Revise os dados antes de confirmar o desconto pedagógico:</p>
          <ul>
            <li><strong>Estudante:</strong> ${stOpt.textContent}</li>
            <li><strong>Gravidade:</strong> ${payload.severity}</li>
            <li><strong>Desconto aplicado:</strong> <span style="color:#dc2626;font-weight:700;">${delta.toFixed(2)} pontos</span></li>
            <li><strong>Pontuação resultante estimada:</strong> ${projected.toFixed(2)} / ${(state.meta.alert_config.max_total_score ?? 10).toFixed(2)}</li>
          </ul>
          <p><small>Justificativa: "${payload.description}"</small></p>
        `,
        `
          <button class="btn btn-outline" onclick="closeModal()">Cancelar</button>
          <button id="confirm-neg-btn" class="btn btn-danger">Confirmar Registro</button>
        `
      );
      $("#confirm-neg-btn").addEventListener("click", submitFinal);
    } else {
      await submitFinal();
    }
  });
}

// ---------------------------------------------------------------------------
// Estudantes & Perfil Individual
// ---------------------------------------------------------------------------
async function renderStudentsPage(initialQuery = "") {
  $("#main-content").innerHTML = `
    <div class="card">
      <div class="card-header">
        <h3 class="card-title">Estudantes Cadastrados</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button id="btn-import-ded" class="btn btn-outline btn-sm">📥 Importar Lista DED+</button>
          <button id="btn-new-student" class="btn btn-primary btn-sm">+ Cadastrar Estudante</button>
        </div>
      </div>
      <div class="filters-bar">
        <div>
          <label>Pesquisa instantânea (Nome, Matrícula ou Turma)</label>
          <input id="st-search" type="search" value="${initialQuery || ""}" placeholder="Digite para pesquisar..." />
        </div>
        <div>
          <label>Turma</label>
          <select id="st-turma"><option value="">Todas</option>${state.meta.classes.map((c) => `<option value="${c}">${c}</option>`).join("")}</select>
        </div>
      </div>
      <div id="students-table-wrap">Carregando...</div>
    </div>
  `;

  const load = async () => {
    const p = new URLSearchParams({ period_id: state.periodId });
    if ($("#st-search").value.trim()) p.set("q", $("#st-search").value.trim());
    if ($("#st-turma").value) p.set("class_group", $("#st-turma").value);
    const list = await api(`/api/students?${p.toString()}`);

    $("#students-table-wrap").innerHTML = `
      <div class="table-wrap">
        <table>
          <thead><tr><th>Nome</th><th>Matrícula</th><th>Turma / Turno</th><th>Responsável</th><th>Situação</th><th>Pontuação</th><th>Alerta</th><th></th></tr></thead>
          <tbody>
            ${list.map((s) => `
              <tr>
                <td><strong>${s.full_name}</strong><br><small>${s.institutional_email || ""}</small></td>
                <td>${s.registration}</td>
                <td>${s.class_group}<br><small>${s.school_year} — ${s.shift}</small></td>
                <td>${s.guardian_name}<br><small>${s.guardian_contact || ""}</small></td>
                <td><span class="badge badge-muted">${s.status}</span></td>
                <td><strong>${s.current_score.toFixed(2)}</strong></td>
                <td>${alertBadge(s.alert)}</td>
                <td><button class="btn btn-outline btn-sm" onclick="navigate('perfil-estudante', ${s.id})">Abrir Perfil</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  };

  $("#st-search").addEventListener("input", load);
  $("#st-turma").addEventListener("change", load);
  $("#btn-new-student").addEventListener("click", openNewStudentModal);
  $("#btn-import-ded").addEventListener("click", openDedImportModal);
  await load();
}

function openDedImportModal() {
  let previewData = null;
  openModal(
    "Importar Lista de Turma do DED+",
    `
      <p style="margin-top:0;font-size:13px;color:var(--muted);">
        Envie a lista de turma exportada do <strong>DED+</strong> nos formatos <strong>Excel (.xlsx)</strong>, <strong>CSV (.csv)</strong> ou <strong>PDF (.pdf)</strong>.
      </p>
      <label>Arquivo DED+ (.xlsx, .csv ou .pdf)</label>
      <input id="ded-file" type="file" accept=".xlsx,.csv,.pdf" required />
      <div class="grid-2">
        <div><label>Turma padrão (se não constar no arquivo)</label><input id="ded-turma" placeholder="Ex: 8º Ano A" /></div>
        <div><label>Ano Escolar padrão</label><input id="ded-year" placeholder="Ex: 8º Ano" /></div>
      </div>
      <div class="grid-2">
        <div>
          <label>Turno padrão</label>
          <select id="ded-shift"><option>Manhã</option><option>Tarde</option><option>Noite</option><option>Integral</option></select>
        </div>
        <div style="display:flex;align-items:end;padding-bottom:6px;">
          <label style="display:flex;align-items:center;gap:6px;margin:0;cursor:pointer;">
            <input id="ded-update" type="checkbox" checked style="width:auto;" /> Atualizar matrículas existentes
          </label>
        </div>
      </div>
      <div id="ded-preview-box" style="margin-top:12px;"></div>
    `,
    `
      <button class="btn btn-outline" onclick="closeModal()">Cancelar</button>
      <button id="ded-preview-btn" class="btn btn-primary">Pré-visualizar Lista</button>
      <button id="ded-confirm-btn" class="btn btn-success hidden">Confirmar Importação</button>
    `
  );

  $("#ded-preview-btn").addEventListener("click", async () => {
    const f = $("#ded-file").files[0];
    if (!f) { alert("Selecione um arquivo .xlsx, .csv ou .pdf do DED+."); return; }
    const fd = new FormData();
    fd.append("file", f);
    fd.append("class_group", $("#ded-turma").value);
    fd.append("school_year", $("#ded-year").value);
    fd.append("shift", $("#ded-shift").value);
    try {
      previewData = await api("/api/students/import/preview", { method: "POST", body: fd });
      $("#ded-preview-box").innerHTML = `
        <div class="alert-box info">
          <strong>${previewData.total}</strong> estudante(s) identificado(s):
          <strong>${previewData.new_count}</strong> novo(s), <strong>${previewData.existing_count}</strong> já cadastrado(s).
        </div>
        <div class="table-wrap" style="max-height:220px;overflow-y:auto;">
          <table>
            <thead><tr><th>Matrícula</th><th>Nome</th><th>Turma</th><th>Situação</th></tr></thead>
            <tbody>
              ${previewData.students.slice(0, 50).map((s) => `
                <tr>
                  <td>${s.registration}</td>
                  <td>${s.full_name} ${s.already_exists ? '<span class="badge badge-warning">Existente</span>' : '<span class="badge badge-success">Novo</span>'}</td>
                  <td>${s.class_group}</td>
                  <td>${s.status}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
      $("#ded-confirm-btn").classList.remove("hidden");
    } catch (err) {
      $("#ded-preview-box").innerHTML = `<div class="alert-box danger">${err.message}</div>`;
    }
  });

  $("#ded-confirm-btn").addEventListener("click", async () => {
    if (!previewData || !previewData.students.length) return;
    try {
      const res = await api("/api/students/import/confirm", {
        method: "POST",
        body: JSON.stringify({
          students: previewData.students,
          update_existing: $("#ded-update").checked,
        }),
      });
      closeModal();
      showToast(`Importação DED+ concluída: ${res.created} criado(s), ${res.updated} atualizado(s), ${res.skipped} ignorado(s).`);
      state.meta = await api("/api/meta");
      renderStudentsPage();
    } catch (err) {
      alert(err.message);
    }
  });
}

function openNewStudentModal() {
  openModal(
    "Cadastrar Novo Estudante",
    `
      <form id="new-st-form">
        <label>Nome Completo</label><input id="ns-name" required />
        <div class="grid-2">
          <div><label>Matrícula</label><input id="ns-reg" required /></div>
          <div><label>Turma</label><input id="ns-turma" required placeholder="Ex: 9º Ano A" /></div>
        </div>
        <div class="grid-2">
          <div><label>Ano Escolar</label><input id="ns-year" required placeholder="Ex: 9º Ano" /></div>
          <div><label>Turno</label><select id="ns-shift"><option>Manhã</option><option>Tarde</option><option>Noite</option><option>Integral</option></select></div>
        </div>
        <div class="grid-2">
          <div><label>Responsável</label><input id="ns-guard" required /></div>
          <div><label>Contato do Responsável (criptografado LGPD)</label><input id="ns-contact" /></div>
        </div>
        <label>E-mail Institucional</label><input id="ns-email" type="email" />
      </form>
    `,
    `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="ns-save" class="btn btn-primary">Salvar</button>`
  );
  $("#ns-save").addEventListener("click", async () => {
    try {
      await api("/api/students", {
        method: "POST",
        body: JSON.stringify({
          full_name: $("#ns-name").value,
          registration: $("#ns-reg").value,
          class_group: $("#ns-turma").value,
          school_year: $("#ns-year").value,
          shift: $("#ns-shift").value,
          guardian_name: $("#ns-guard").value,
          guardian_contact: $("#ns-contact").value,
          institutional_email: $("#ns-email").value || null,
        }),
      });
      closeModal();
      showToast("Estudante cadastrado com sucesso!");
      state.meta = await api("/api/meta");
      renderStudentsPage();
    } catch (err) {
      alert(err.message);
    }
  });
}

async function renderStudentProfile(studentId) {
  if (!studentId) {
    $("#main-content").innerHTML = `<div class="card"><p>Nenhum perfil de estudante vinculado.</p></div>`;
    return;
  }
  const p = await api(`/api/students/${studentId}/profile?period_id=${state.periodId}`);
  const s = p.student;

  $("#main-content").innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">${s.full_name}</h3>
          <small>Matrícula: ${s.registration} | Turma: ${s.class_group} (${s.shift}) | Responsável: ${s.guardian_name}</small>
        </div>
        <div style="text-align:right;">
          <div style="font-size:28px;font-weight:800;color:var(--navy);">${p.current_score.toFixed(2)} <small style="font-size:14px;">/ ${(state.meta.alert_config.max_total_score ?? 10).toFixed(2)}</small></div>
          ${alertBadge(p.alert)}
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Evolução da Pontuação no Período</h3></div>
        <div class="chart-box"><canvas id="chart-student-evo"></canvas></div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Orientações Pedagógicas e Metas de Melhoria</h3></div>
        ${p.interventions.length ? p.interventions.map((i) => `
          <div class="alert-box info">
            <strong>${i.title}</strong> (${i.status})<br>
            <small><strong>Orientação:</strong> ${i.pedagogical_guidance}</small><br>
            <small><strong>Meta:</strong> ${i.improvement_goals}</small>
          </div>
        `).join("") : "<p>Nenhum plano de orientação registrado para este período.</p>"}
        <h4 style="margin-top:14px;">Reconhecimentos Positivos (${p.positive_recognitions.length})</h4>
        ${p.positive_recognitions.length ? p.positive_recognitions.map((r) => `
          <div style="padding:6px 0;border-bottom:1px solid #e2e8f0;">
            <span class="badge badge-success">+${r.points_delta.toFixed(2)}</span> <strong>${r.severity}</strong> — ${r.description}
          </div>
        `).join("") : "<p><small>Incentive novas conquistas e participações positivas!</small></p>"}
      </div>
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">Histórico Completo de Anotações</h3></div>
      ${renderOccurrencesTable(p.occurrences)}
    </div>
  `;

  if (window.Chart) {
    state.charts.push(new Chart($("#chart-student-evo"), {
      type: "line",
      data: {
        labels: p.evolution.map((e) => e.date),
        datasets: [{
          label: "Pontuação",
          data: p.evolution.map((e) => e.score),
          borderColor: "#1e3a5f",
          backgroundColor: "rgba(30, 58, 95, 0.12)",
          fill: true,
          tension: 0.25,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { min: 0, max: state.meta.alert_config.max_total_score ?? 10 } },
      },
    }));
  }
}

window.ackOccurrence = async (id) => {
  await api(`/api/occurrences/${id}/acknowledge`, { method: "POST" });
  showToast("Ciência registrada.");
  renderStudentProfile(state.user.student_id);
};

window.openContestModal = (id) => {
  openModal(
    "Manifestação / Contestação do Estudante",
    `<p>Apresente sua versão ou esclarecimento com respeito e objetividade. A coordenação pedagógica irá analisar.</p>
     <textarea id="contest-text" rows="4" required placeholder="Escreva sua manifestação..."></textarea>`,
    `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="contest-send" class="btn btn-primary">Enviar à Coordenação</button>`
  );
  $("#contest-send").addEventListener("click", async () => {
    try {
      await api(`/api/occurrences/${id}/contestation`, {
        method: "POST",
        body: JSON.stringify({ contestation: $("#contest-text").value }),
      });
      closeModal();
      showToast("Manifestação enviada para revisão da coordenação.");
      renderStudentProfile(state.user.student_id);
    } catch (err) {
      alert(err.message);
    }
  });
};

// ---------------------------------------------------------------------------
// Painel da Coordenação & Revisão
// ---------------------------------------------------------------------------
async function renderCoordinationDashboard() {
  const d = await api(`/api/dashboard/coordination?period_id=${state.periodId}`);
  $("#main-content").innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Visão Geral das Turmas</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Turma</th><th>Estudantes</th><th>Média</th><th>Em Atenção</th></tr></thead>
            <tbody>
              ${d.turmas.map((t) => `<tr><td><strong>${t.class_group}</strong></td><td>${t.students}</td><td>${t.avg_score.toFixed(2)}</td><td>${t.attention}</td></tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Comparativo entre Períodos</h3></div>
        <div class="chart-box"><canvas id="chart-periods"></canvas></div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Padrões por Categoria</h3></div>
        <div class="chart-box"><canvas id="chart-categories"></canvas></div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Acompanhamento de Reincidência (2+ negativas)</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Estudante</th><th>Turma</th><th>Negativas</th><th>Saldo</th><th>Alerta</th></tr></thead>
            <tbody>
              ${d.recurrence.length ? d.recurrence.map((r) => `
                <tr>
                  <td><a href="#" onclick="navigate('perfil-estudante', ${r.student_id});return false;"><strong>${r.full_name}</strong></a></td>
                  <td>${r.class_group}</td>
                  <td><strong>${r.negative_count}</strong></td>
                  <td>${r.current_score.toFixed(2)}</td>
                  <td>${alertBadge(r.alert)}</td>
                </tr>
              `).join("") : `<tr><td colspan="5">Sem reincidências no período.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">Registros em Revisão / Contestações</h3></div>
      ${renderOccurrencesTable(d.pending_review)}
    </div>
  `;

  if (window.Chart) {
    state.charts.push(new Chart($("#chart-periods"), {
      type: "bar",
      data: {
        labels: d.period_comparison.map((p) => p.period_name),
        datasets: [
          { label: "Positivas", data: d.period_comparison.map((p) => p.positive), backgroundColor: "#059669" },
          { label: "Negativas", data: d.period_comparison.map((p) => p.negative), backgroundColor: "#dc2626" },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false },
    }));

    const catLabels = Object.keys(d.by_category);
    state.charts.push(new Chart($("#chart-categories"), {
      type: "bar",
      data: {
        labels: catLabels,
        datasets: [{ label: "Ocorrências", data: catLabels.map((k) => d.by_category[k]), backgroundColor: "#1e3a5f" }],
      },
      options: { indexAxis: "y", responsive: true, maintainAspectRatio: false },
    }));
  }
}

window.openReviewModal = (id) => {
  openModal(
    "Revisão da Coordenação",
    `
      <label>Ação</label>
      <select id="rev-action">
        <option value="aprovar">Aprovar e manter registro</option>
        <option value="solicitar_esclarecimento">Solicitar esclarecimento ao professor</option>
        <option value="corrigir">Corrigir gravidade/pontuação</option>
        <option value="anular">Anular registro</option>
      </select>
      <div id="rev-correct-fields" class="hidden">
        <label>Nova Gravidade (opcional)</label>
        <select id="rev-sev">
          <option value="">Manter atual</option>
          ${Object.keys(state.meta.negative_severities).map((k) => `<option value="${k}">${k}</option>`).join("")}
        </select>
      </div>
      <label>Parecer / Justificativa da Coordenação (obrigatório)</label>
      <textarea id="rev-note" rows="3" required></textarea>
    `,
    `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="rev-save" class="btn btn-primary">Salvar Revisão</button>`
  );
  $("#rev-action").addEventListener("change", () => {
    $("#rev-correct-fields").classList.toggle("hidden", $("#rev-action").value !== "corrigir");
  });
  $("#rev-save").addEventListener("click", async () => {
    try {
      await api(`/api/occurrences/${id}/review`, {
        method: "POST",
        body: JSON.stringify({
          action: $("#rev-action").value,
          coordination_note: $("#rev-note").value,
          new_severity: $("#rev-sev").value || null,
        }),
      });
      closeModal();
      showToast("Revisão registrada e pontuação recalculada.");
      navigate(state.currentTab);
    } catch (err) {
      alert(err.message);
    }
  });
};

// ---------------------------------------------------------------------------
// Planos de Intervenção, Relatórios e Auditoria
// ---------------------------------------------------------------------------
async function renderInterventionsPage() {
  const [plans, students] = await Promise.all([
    api(`/api/interventions?period_id=${state.periodId}`),
    api(`/api/students?period_id=${state.periodId}`),
  ]);
  $("#main-content").innerHTML = `
    <div class="card">
      <div class="card-header">
        <h3 class="card-title">Planos de Intervenção Pedagógica</h3>
        <button id="btn-new-plan" class="btn btn-primary btn-sm">+ Novo Plano</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Estudante</th><th>Título</th><th>Orientações</th><th>Metas de Melhoria</th><th>Status</th></tr></thead>
          <tbody>
            ${plans.map((p) => `
              <tr>
                <td><strong>${p.student_name}</strong><br><small>${p.class_group}</small></td>
                <td>${p.title}</td>
                <td>${p.pedagogical_guidance}</td>
                <td>${p.improvement_goals}</td>
                <td><span class="badge badge-info">${p.status}</span></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
  $("#btn-new-plan").addEventListener("click", () => {
    openModal(
      "Novo Plano de Intervenção Pedagógica",
      `
        <label>Estudante</label>
        <select id="ip-st">${students.map((s) => `<option value="${s.id}">${s.full_name} (${s.class_group})</option>`).join("")}</select>
        <label>Título do Plano</label><input id="ip-title" required />
        <label>Orientações Pedagógicas</label><textarea id="ip-guide" rows="3" required></textarea>
        <label>Metas de Melhoria</label><textarea id="ip-goals" rows="3" required></textarea>
      `,
      `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="ip-save" class="btn btn-primary">Criar Plano</button>`
    );
    $("#ip-save").addEventListener("click", async () => {
      try {
        await api("/api/interventions", {
          method: "POST",
          body: JSON.stringify({
            student_id: Number($("#ip-st").value),
            period_id: state.periodId,
            title: $("#ip-title").value,
            pedagogical_guidance: $("#ip-guide").value,
            improvement_goals: $("#ip-goals").value,
          }),
        });
        closeModal();
        showToast("Plano criado com sucesso!");
        renderInterventionsPage();
      } catch (err) {
        alert(err.message);
      }
    });
  });
}

async function renderReportsPage() {
  const students = await api(`/api/students?period_id=${state.periodId}`);
  const isStudent = state.user.role === "estudante";
  $("#main-content").innerHTML = `
    <div class="card" style="max-width:720px;">
      <div class="card-header"><h3 class="card-title">Exportação de Relatórios (PDF e Excel)</h3></div>
      <div class="grid-2">
        <div>
          <label>Tipo de Relatório</label>
          <select id="rep-type" ${isStudent ? "disabled" : ""}>
            ${isStudent ? `<option value="individual">Relatório Individual</option>` : `
              <option value="geral">Relatório Geral e Analítico</option>
              <option value="individual">Relatório Individual do Estudante</option>
              <option value="turma">Relatório por Turma</option>
              <option value="professor">Relatório por Professor</option>
            `}
          </select>
        </div>
        <div id="rep-extra-wrap"></div>
      </div>
      <div style="display:flex;gap:12px;margin-top:16px;flex-wrap:wrap;">
        <button id="dl-pdf" class="btn btn-primary">Baixar Relatório em PDF</button>
        <button id="dl-xlsx" class="btn btn-success">Baixar Planilha Excel (.xlsx)</button>
      </div>
    </div>
  `;

  const syncExtra = () => {
    const t = $("#rep-type").value;
    const w = $("#rep-extra-wrap");
    if (t === "individual") {
      w.innerHTML = `<label>Estudante</label><select id="rep-student">${students.map((s) => `<option value="${s.id}">${s.full_name}</option>`).join("")}</select>`;
    } else if (t === "turma") {
      w.innerHTML = `<label>Turma</label><select id="rep-turma">${state.meta.classes.map((c) => `<option value="${c}">${c}</option>`).join("")}</select>`;
    } else if (t === "professor") {
      w.innerHTML = `<label>Professor</label><select id="rep-teacher">${state.meta.teachers.map((tc) => `<option value="${tc.id}">${tc.name}</option>`).join("")}</select>`;
    } else {
      w.innerHTML = "";
    }
  };
  $("#rep-type").addEventListener("change", syncExtra);
  syncExtra();

  const download = (format) => {
    if (window.LOCAL_BACKEND) {
      window.LOCAL_BACKEND.exportReport({
        format,
        reportType: $("#rep-type").value,
        periodId: state.periodId,
        studentId: $("#rep-student") ? $("#rep-student").value : null,
        classGroup: $("#rep-turma") ? $("#rep-turma").value : null,
        teacherId: $("#rep-teacher") ? $("#rep-teacher").value : null,
      });
      return;
    }
    const p = new URLSearchParams({ format, report_type: $("#rep-type").value, period_id: state.periodId });
    if ($("#rep-student")) p.set("student_id", $("#rep-student").value);
    if ($("#rep-turma")) p.set("class_group", $("#rep-turma").value);
    if ($("#rep-teacher")) p.set("teacher_id", $("#rep-teacher").value);
    window.open(`/api/reports/export?${p.toString()}`, "_blank");
  };
  $("#dl-pdf").addEventListener("click", () => download("pdf"));
  $("#dl-xlsx").addEventListener("click", () => download("xlsx"));
}

async function renderAuditAndAdminPage() {
  const isAdmin = state.user.role === "admin";
  const [logs, users] = await Promise.all([
    api("/api/audit?limit=50"),
    isAdmin ? api("/api/users") : Promise.resolve([]),
  ]);
  const cfg = state.meta.alert_config;
  const maxLimit = cfg.max_deduction_limit ?? 2.0;
  const maxTotal = cfg.max_total_score ?? 10.0;

  $("#main-content").innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Pontuação Máxima Total e Distribuição das Gravidades</h3></div>
        <p style="font-size:13px;color:var(--muted);margin-top:0;">
          O administrador define a pontuação máxima total do período e o valor máximo abatido por ocorrência; o sistema distribui automaticamente os 5 níveis de gravidade.
        </p>
        <div class="grid-2" style="margin-bottom:0;">
          <div>
            <label>Pontuação máxima total do período</label>
            <input id="cfg-max-total" type="number" step="0.5" min="1" max="1000" value="${maxTotal}" ${isAdmin ? "" : "disabled"} />
          </div>
          <div>
            <label>Valor máximo abatido por ocorrência</label>
            <input id="cfg-max-deduct" type="number" step="0.25" min="0.25" max="1000" value="${maxLimit}" ${isAdmin ? "" : "disabled"} />
          </div>
        </div>
        <div class="table-wrap" style="margin-top:12px;">
          <table>
            <thead><tr><th>Gravidade</th><th>Proporção</th><th>Desconto Gerado</th></tr></thead>
            <tbody id="sev-dist-preview"></tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Limites de Alertas Preventivos e Backup</h3></div>
        <div class="grid-2">
          <div><label>Preventiva (mín)</label><input id="cfg-pmin" type="number" step="0.1" value="${cfg.preventiva_min}" /></div>
          <div><label>Preventiva (máx)</label><input id="cfg-pmax" type="number" step="0.1" value="${cfg.preventiva_max}" /></div>
          <div><label>Acompanhamento (mín)</label><input id="cfg-amin" type="number" step="0.1" value="${cfg.acompanhamento_min}" /></div>
          <div><label>Acompanhamento (máx)</label><input id="cfg-amax" type="number" step="0.1" value="${cfg.acompanhamento_max}" /></div>
          <div><label>Intervenção (mín)</label><input id="cfg-imin" type="number" step="0.1" value="${cfg.intervencao_min}" /></div>
          <div><label>Intervenção (máx)</label><input id="cfg-imax" type="number" step="0.1" value="${cfg.intervencao_max}" /></div>
        </div>
        <label>Encaminhamento Coordenação (abaixo de)</label>
        <input id="cfg-cbelow" type="number" step="0.1" value="${cfg.coordenacao_below}" />
        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;">
          <button id="save-cfg" class="btn btn-primary" style="margin-top:0;">Salvar Configurações</button>
          ${isAdmin ? `<button id="run-backup" class="btn btn-success">Gerar Backup Agora</button>` : ""}
        </div>
      </div>
    </div>

    ${isAdmin ? `
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Gerar Acessos para Professores</h3></div>
        <p style="font-size:13px;color:var(--muted);margin-top:0;">
          Informe um ou mais perfis no formato <strong>Nome;E-mail</strong> (um por linha). O sistema gera automaticamente as credenciais de acesso.
        </p>
        <label>Lista de Professores (Nome;E-mail)</label>
        <textarea id="batch-teachers" rows="4" placeholder="Profa. Maria Clara;maria.clara@escola.edu.br&#10;Prof. João Pedro;joao.pedro@escola.edu.br"></textarea>
        <label>Perfil atribuído</label>
        <select id="batch-role">
          <option value="professor">Professor</option>
          <option value="coordenacao">Coordenação</option>
          <option value="admin">Administrador</option>
        </select>
        <button id="btn-gen-teachers" class="btn btn-primary">Gerar Acessos Automaticamente</button>
        <div id="generated-creds-box" style="margin-top:12px;"></div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Usuários Cadastrados (${users.length})</h3></div>
        <div class="table-wrap" style="max-height:320px;overflow-y:auto;">
          <table>
            <thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Status</th><th></th></tr></thead>
            <tbody>
              ${users.map((u) => `
                <tr>
                  <td><strong>${u.name}</strong></td>
                  <td><small>${u.email}</small></td>
                  <td><span class="badge badge-muted">${u.role}</span></td>
                  <td><span class="badge ${u.active ? "badge-success" : "badge-danger"}">${u.active ? "Ativo" : "Inativo"}</span></td>
                  <td>${u.id !== state.user.id ? `<button class="btn btn-outline btn-sm" onclick="toggleUserActive(${u.id})">${u.active ? "Desativar" : "Ativar"}</button>` : ""}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>
    ` : ""}

    <div class="card">
      <div class="card-header"><h3 class="card-title">Trilha Imutável de Auditoria (últimos 50 eventos)</h3></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Data/Hora</th><th>Autor</th><th>Perfil</th><th>Ação</th><th>Entidade</th><th>Detalhes</th></tr></thead>
          <tbody>
            ${logs.map((l) => `
              <tr>
                <td>${fmtDate(l.timestamp)}</td>
                <td>${l.actor_name}</td>
                <td><span class="badge badge-muted">${l.actor_role}</span></td>
                <td><strong>${l.action}</strong></td>
                <td>${l.entity_type} #${l.entity_id || "-"}</td>
                <td><small>${JSON.stringify(l.details)}</small></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  const renderDistPreview = () => {
    const cap = Math.max(0.25, Math.min(10, Number($("#cfg-max-deduct").value) || 2.0));
    const weights = [
      ["Leve", 0.125],
      ["Moderada", 0.25],
      ["Grave", 0.50],
      ["Muito grave", 0.75],
      ["Gravíssima", 1.00],
    ];
    $("#sev-dist-preview").innerHTML = weights.map(([label, w]) => {
      const val = Math.max(0.05, Number((cap * w).toFixed(2)));
      return `<tr><td><strong>${label}</strong></td><td>${Math.round(w * 100)}% do teto</td><td><strong style="color:var(--danger);">-${val.toFixed(2)}</strong></td></tr>`;
    }).join("");
  };
  $("#cfg-max-deduct").addEventListener("input", renderDistPreview);
  renderDistPreview();

  $("#save-cfg").addEventListener("click", async () => {
    try {
      await api("/api/alerts/config", {
        method: "PUT",
        body: JSON.stringify({
          preventiva_min: Number($("#cfg-pmin").value),
          preventiva_max: Number($("#cfg-pmax").value),
          acompanhamento_min: Number($("#cfg-amin").value),
          acompanhamento_max: Number($("#cfg-amax").value),
          intervencao_min: Number($("#cfg-imin").value),
          intervencao_max: Number($("#cfg-imax").value),
          coordenacao_below: Number($("#cfg-cbelow").value),
          max_deduction_limit: Number($("#cfg-max-deduct").value),
          max_total_score: Number($("#cfg-max-total").value),
          auto_deduct_absence_allowed: false,
        }),
      });
      state.meta = await api("/api/meta");
      showToast("Configurações e distribuição de gravidades atualizadas!");
    } catch (err) {
      alert(err.message);
    }
  });

  if (isAdmin && $("#btn-gen-teachers")) {
    $("#btn-gen-teachers").addEventListener("click", async () => {
      const lines = $("#batch-teachers").value.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      const role = $("#batch-role").value;
      const teachers = [];
      for (const line of lines) {
        const parts = line.split(/[;,]/).map((p) => p.trim());
        if (parts.length >= 2) {
          teachers.push({ name: parts[0], email: parts[1], role });
        }
      }
      if (!teachers.length) {
        alert("Informe ao menos um perfil no formato: Nome;E-mail");
        return;
      }
      try {
        const res = await api("/api/users/teachers/generate", {
          method: "POST",
          body: JSON.stringify({ teachers }),
        });
        $("#generated-creds-box").innerHTML = `
          <div class="alert-box info">
            <strong>${res.created.length} acesso(s) gerado(s)</strong>${res.skipped.length ? `, ${res.skipped.length} ignorado(s)` : ""}.
          </div>
          ${res.created.length ? `
            <div class="table-wrap">
              <table>
                <thead><tr><th>Nome</th><th>E-mail</th><th>Senha Temporária</th></tr></thead>
                <tbody>
                  ${res.created.map((c) => `<tr><td>${c.name}</td><td>${c.email}</td><td><code>${c.temporary_password}</code></td></tr>`).join("")}
                </tbody>
              </table>
            </div>
          ` : ""}
        `;
        showToast("Acessos gerados com sucesso!");
      } catch (err) {
        alert(err.message);
      }
    });
  }

  if ($("#run-backup")) {
    $("#run-backup").addEventListener("click", async () => {
      const res = await api("/api/backup", { method: "POST" });
      showToast("Backup gerado: " + res.files.join(", "));
      renderAuditAndAdminPage();
    });
  }
}

window.toggleUserActive = async (id) => {
  await api(`/api/users/${id}/toggle-active`, { method: "PATCH" });
  showToast("Status do usuário atualizado.");
  renderAuditAndAdminPage();
};

// ---------------------------------------------------------------------------
// NEXUS EDU: PIDE, 4 Indicadores, Recuperação, Mediação e Inteligência
// ---------------------------------------------------------------------------
async function renderDevelopmentPage() {
  const isStudent = state.user.role === "estudante";
  const [students, pides, recoveries] = await Promise.all([
    api(`/api/students?period_id=${state.periodId}`),
    api(`/api/pide?period_id=${state.periodId}`),
    api(`/api/recovery?period_id=${state.periodId}`),
  ]);
  const selectedSid = isStudent ? state.user.student_id : (students[0]?.id || null);
  const dims = selectedSid ? await api(`/api/dimensions/${selectedSid}?period_id=${state.periodId}`) : { indicators: {}, assessments: [] };

  $("#main-content").innerHTML = `
    <div class="card">
      <div class="card-header">
        <h3 class="card-title">4 Indicadores Independentes de Desenvolvimento</h3>
        ${!isStudent ? `<button id="btn-new-assess" class="btn btn-primary btn-sm">+ Registrar Avaliação Formativa</button>` : ""}
      </div>
      <div class="kpi-grid">
        ${Object.entries(dims.indicators).map(([k, v]) => `
          <div class="kpi-card positive">
            <div class="kpi-label">${v.label}</div>
            <div class="kpi-value">${Number(v.score).toFixed(2)}</div>
          </div>
        `).join("")}
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">PIDE — Plano Individual de Desenvolvimento</h3>
          ${!isStudent ? `<button id="btn-new-pide" class="btn btn-primary btn-sm">+ Novo PIDE</button>` : ""}
        </div>
        ${pides.length ? pides.map((p) => `
          <div class="alert-box info">
            <strong>${p.student_name}</strong> (${p.class_group}) — <span class="badge badge-info">${p.status}</span><br>
            <small><strong>Diagnóstico:</strong> ${p.descriptive_diagnosis}</small><br>
            <small><strong>Pontos Fortes:</strong> ${p.strengths}</small><br>
            <small><strong>Metas Mensuráveis:</strong> ${p.measurable_goals}</small><br>
            <small><strong>Responsáveis:</strong> ${p.responsible_parties}</small>
          </div>
        `).join("") : "<p>Nenhum PIDE registrado neste período.</p>"}
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Sistema de Recuperação Pedagógica</h3>
          ${!isStudent ? `<button id="btn-new-rec" class="btn btn-success btn-sm">+ Nova Ação Educativa</button>` : ""}
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Estudante</th><th>Ação</th><th>Bônus</th><th>Status</th><th></th></tr></thead>
            <tbody>
              ${recoveries.length ? recoveries.map((r) => `
                <tr>
                  <td><strong>${r.student_name}</strong><br><small>${r.description}</small></td>
                  <td>${r.action_type}</td>
                  <td>+${r.points_reward.toFixed(2)}</td>
                  <td><span class="badge ${r.status === "concluida" ? "badge-success" : "badge-warning"}">${r.status}</span></td>
                  <td>${!isStudent && r.status !== "concluida" ? `<button class="btn btn-success btn-sm" onclick="completeRecovery(${r.id})">Concluir</button>` : ""}</td>
                </tr>
              `).join("") : `<tr><td colspan="5">Nenhuma ação de recuperação cadastrada.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  if (!isStudent && $("#btn-new-pide")) {
    $("#btn-new-pide").addEventListener("click", () => {
      openModal(
        "Novo PIDE — Plano Individual de Desenvolvimento",
        `
          <label>Estudante</label>
          <select id="pide-st">${students.map((s) => `<option value="${s.id}">${s.full_name} (${s.class_group})</option>`).join("")}</select>
          <label>Diagnóstico Pedagógico Descritivo</label><textarea id="pide-diag" rows="2" required></textarea>
          <label>Pontos Fortes</label><input id="pide-str" required />
          <label>Aspectos a Desenvolver</label><input id="pide-dev" required />
          <label>Objetivos de Curto Prazo</label><input id="pide-obj" required />
          <label>Metas Mensuráveis</label><input id="pide-goal" required />
          <label>Estratégias de Acompanhamento</label><input id="pide-strat" required />
          <label>Responsáveis pelo Acompanhamento</label><input id="pide-resp" value="Coordenação e Professores" required />
        `,
        `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="pide-save" class="btn btn-primary" style="margin-top:0;">Salvar PIDE</button>`
      );
      $("#pide-save").addEventListener("click", async () => {
        try {
          await api("/api/pide", {
            method: "POST",
            body: JSON.stringify({
              student_id: Number($("#pide-st").value),
              period_id: state.periodId,
              descriptive_diagnosis: $("#pide-diag").value,
              strengths: $("#pide-str").value,
              development_areas: $("#pide-dev").value,
              short_term_objectives: $("#pide-obj").value,
              measurable_goals: $("#pide-goal").value,
              strategies: $("#pide-strat").value,
              responsible_parties: $("#pide-resp").value,
            }),
          });
          closeModal();
          showToast("PIDE criado com sucesso!");
          renderDevelopmentPage();
        } catch (err) { alert(err.message); }
      });
    });
  }

  if (!isStudent && $("#btn-new-rec")) {
    $("#btn-new-rec").addEventListener("click", () => {
      const types = state.meta.recovery_action_types || [];
      openModal(
        "Nova Ação de Recuperação Pedagógica",
        `
          <label>Estudante</label>
          <select id="rec-st">${students.map((s) => `<option value="${s.id}">${s.full_name}</option>`).join("")}</select>
          <label>Tipo de Ação Educativa</label>
          <select id="rec-type">${types.map((t) => `<option value="${t.label}">${t.label} (+${t.default_reward.toFixed(2)})</option>`).join("")}</select>
          <label>Descrição da Atividade (transparente e construtiva)</label>
          <textarea id="rec-desc" rows="2" required></textarea>
          <label>Pontuação de Recuperação</label>
          <input id="rec-pts" type="number" step="0.25" min="0.25" max="2" value="0.50" />
        `,
        `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="rec-save" class="btn btn-success">Criar Ação</button>`
      );
      $("#rec-save").addEventListener("click", async () => {
        try {
          await api("/api/recovery", {
            method: "POST",
            body: JSON.stringify({
              student_id: Number($("#rec-st").value),
              period_id: state.periodId,
              action_type: $("#rec-type").value,
              description: $("#rec-desc").value,
              points_reward: Number($("#rec-pts").value),
            }),
          });
          closeModal();
          showToast("Ação de recuperação registrada!");
          renderDevelopmentPage();
        } catch (err) { alert(err.message); }
      });
    });
  }

  if (!isStudent && $("#btn-new-assess")) {
    $("#btn-new-assess").addEventListener("click", () => {
      const dimsCat = state.meta.dimensions_catalog || {};
      openModal(
        "Registro Formativo nas 6 Dimensões",
        `
          <label>Estudante</label>
          <select id="dim-st">${students.map((s) => `<option value="${s.id}">${s.full_name}</option>`).join("")}</select>
          <label>Dimensão Pedagógica</label>
          <select id="dim-key">${Object.entries(dimsCat).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join("")}</select>
          <label>Competência Observada (BNCC/CASEL)</label>
          <input id="dim-comp" placeholder="Ex: Empatia, Resolução de problemas, Iniciativa" required />
          <label>Observação Pedagógica Descritiva</label>
          <textarea id="dim-obs" rows="2" required></textarea>
          <label>Variação no Indicador (-2,00 a +2,00)</label>
          <input id="dim-delta" type="number" step="0.25" min="-2" max="2" value="0.25" />
        `,
        `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="dim-save" class="btn btn-primary" style="margin-top:0;">Salvar Registro</button>`
      );
      $("#dim-save").addEventListener("click", async () => {
        try {
          await api("/api/dimensions/assess", {
            method: "POST",
            body: JSON.stringify({
              student_id: Number($("#dim-st").value),
              period_id: state.periodId,
              dimension: $("#dim-key").value,
              competency: $("#dim-comp").value,
              observation: $("#dim-obs").value,
              points_delta: Number($("#dim-delta").value),
            }),
          });
          closeModal();
          showToast("Indicador atualizado!");
          renderDevelopmentPage();
        } catch (err) { alert(err.message); }
      });
    });
  }
}

window.completeRecovery = async (id) => {
  await api(`/api/recovery/${id}/complete`, { method: "POST" });
  showToast("Recuperação concluída e pontos creditados!");
  renderDevelopmentPage();
};

async function renderMediationPage() {
  const items = await api(`/api/mediations?period_id=${state.periodId}`);
  $("#main-content").innerHTML = `
    <div class="card">
      <div class="card-header">
        <h3 class="card-title">Mediação e Justiça Restaurativa (Acesso Restrito)</h3>
        <button id="btn-new-med" class="btn btn-primary btn-sm">+ Registrar Situação</button>
      </div>
      <div class="alert-box info">
        Proteção de identidade ativa: situações com risco ou violência seguem protocolo de proteção institucional sem exigir mediação entre as partes.
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Título / Situação</th><th>Etapa</th><th>Protocolo</th><th>Status</th></tr></thead>
          <tbody>
            ${items.length ? items.map((m) => `
              <tr>
                <td><strong>${m.title}</strong><br><small>${m.situation_summary}</small></td>
                <td><span class="badge badge-info">${m.step}</span></td>
                <td>${m.safety_risk_flag ? '<span class="badge badge-danger">Risco / Proteção</span>' : '<span class="badge badge-success">Mediação Segura</span>'}</td>
                <td><span class="badge badge-muted">${m.status}</span></td>
              </tr>
            `).join("") : `<tr><td colspan="4">Nenhum registro restaurativo no período.</td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;
  $("#btn-new-med").addEventListener("click", () => {
    openModal(
      "Registrar Situação — Mediação e Justiça Restaurativa",
      `
        <label>Título da Situação</label><input id="med-title" required />
        <label>Resumo dos Fatos (sigiloso)</label><textarea id="med-sum" rows="3" required></textarea>
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
          <input id="med-risk" type="checkbox" style="width:auto;" /> Envolve violência ou risco (ativar protocolo de proteção sem mediação entre partes)
        </label>
      `,
      `<button class="btn btn-outline" onclick="closeModal()">Cancelar</button><button id="med-save" class="btn btn-primary" style="margin-top:0;">Registrar</button>`
    );
    $("#med-save").addEventListener("click", async () => {
      try {
        await api("/api/mediations", {
          method: "POST",
          body: JSON.stringify({
            period_id: state.periodId,
            title: $("#med-title").value,
            situation_summary: $("#med-sum").value,
            safety_risk_flag: $("#med-risk").checked,
          }),
        });
        closeModal();
        showToast("Situação registrada com proteção de dados.");
        renderMediationPage();
      } catch (err) { alert(err.message); }
    });
  });
}

async function renderIntelligencePage() {
  const [data, students] = await Promise.all([
    api(`/api/intelligence/insights?period_id=${state.periodId}`),
    api(`/api/students?period_id=${state.periodId}`),
  ]);
  $("#main-content").innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Assistente Pedagógico Explicável (IA)</h3></div>
        <p style="font-size:13px;color:var(--muted);margin-top:0;">${data.disclaimer}</p>
        <label>Estudante (opcional)</label>
        <select id="ai-st">
          <option value="">Visão Geral da Escola</option>
          ${students.map((s) => `<option value="${s.id}">${s.full_name} (${s.class_group})</option>`).join("")}
        </select>
        <label>Objetivo da Análise</label>
        <select id="ai-task">
          <option value="resumo">Resumir histórico de acompanhamento</option>
          <option value="pide">Gerar rascunho de PIDE</option>
          <option value="reuniao">Preparar pauta de reunião pedagógica</option>
        </select>
        <button id="ai-run" class="btn btn-primary">Gerar Recomendação Explicável</button>
        <div id="ai-output" class="alert-box info hidden" style="white-space:pre-line;margin-top:12px;"></div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Padrões Identificados (${data.total_insights})</h3></div>
        ${data.insights.length ? data.insights.map((ins) => `
          <div class="alert-box ${ins.priority === "alta" ? "danger" : ins.priority === "positiva" ? "info" : "warning"}">
            <strong>${ins.student_name}</strong> — ${ins.title}<br>
            <small>${ins.explanation}</small><br>
            <small><strong>Recomendação:</strong> ${ins.recommendation}</small>
          </div>
        `).join("") : "<p>Nenhum padrão crítico identificado no momento.</p>"}
      </div>
    </div>
  `;
  $("#ai-run").addEventListener("click", async () => {
    const res = await api("/api/intelligence/assistant", {
      method: "POST",
      body: JSON.stringify({
        period_id: state.periodId,
        student_id: $("#ai-st").value ? Number($("#ai-st").value) : null,
        task: $("#ai-task").value,
      }),
    });
    const out = $("#ai-output");
    out.innerHTML = `<strong>${res.title}</strong>\n\n${res.content}`;
    out.classList.remove("hidden");
  });
}
