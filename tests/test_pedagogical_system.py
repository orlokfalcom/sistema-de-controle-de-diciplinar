"""Testes automatizados das regras de pontuação, permissões, auditoria e relatórios."""
import os
import tempfile
import unittest

_TMP_DIR = tempfile.mkdtemp(prefix="pedagogico_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP_DIR, 'test.db').replace(os.sep, '/')}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.scoring import classify_alert  # noqa: E402


class TestPedagogicalSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._ctx = TestClient(app)
        cls.client = cls._ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._ctx.__exit__(None, None, None)

    def _login(self, email: str, password: str):
        r = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_01_demo_data_and_alert_tiers(self):
        self._login("ana.silva@escola.edu.br", "Prof@2026")
        dash = self.client.get("/api/dashboard/teacher")
        self.assertEqual(dash.status_code, 200)
        data = dash.json()
        self.assertEqual(data["total_students"], 10)
        self.assertGreaterEqual(data["positive_occurrences"], 4)
        self.assertGreaterEqual(data["negative_occurrences"], 10)

        # Classificação exata de alertas
        self.assertEqual(classify_alert(8.5)["level"], "preventiva")
        self.assertEqual(classify_alert(7.0)["level"], "acompanhamento")
        self.assertEqual(classify_alert(5.0)["level"], "intervencao")
        self.assertEqual(classify_alert(3.5)["level"], "coordenacao")

    def test_02_scoring_rules_max_deduction_floor_zero_and_ceiling_ten(self):
        self._login("ana.silva@escola.edu.br", "Prof@2026")

        # Cria estudante novo -> deve iniciar com 10.00
        st_res = self.client.post(
            "/api/students",
            json={
                "full_name": "Estudante Teste Regras",
                "registration": "TEST-999",
                "class_group": "9º Ano A",
                "school_year": "9º Ano",
                "shift": "Manhã",
                "guardian_name": "Responsável Teste",
                "guardian_contact": "(11) 99999-0000",
            },
        )
        self.assertEqual(st_res.status_code, 201, st_res.text)
        sid = st_res.json()["id"]

        profile = self.client.get(f"/api/students/{sid}/profile").json()
        self.assertEqual(profile["current_score"], 10.0)

        # Regra: nenhuma marcação pode retirar mais de 2 pontos
        over_deduct = self.client.post(
            "/api/occurrences",
            json={
                "student_id": sid,
                "kind": "negativa",
                "category": "Normas escolares",
                "severity": "Gravíssima",
                "points_delta": -2.50,
                "description": "Tentativa de desconto acima de 2 pontos deve ser bloqueada.",
            },
        )
        self.assertEqual(over_deduct.status_code, 400)

        # Regra: não permitir desconto por falta/atraso sem critério configurado
        absence_deduct = self.client.post(
            "/api/occurrences",
            json={
                "student_id": sid,
                "kind": "negativa",
                "category": "Falta / Atraso (requer critério configurado)",
                "severity": "Leve",
                "description": "Tentativa de desconto automático por atraso sem critério.",
            },
        )
        self.assertEqual(absence_deduct.status_code, 400)

        # Aplica 6 ocorrências gravíssimas (-2.00 cada = -12.00) -> piso deve permanecer 0.00
        for i in range(6):
            r = self.client.post(
                "/api/occurrences",
                json={
                    "student_id": sid,
                    "kind": "negativa",
                    "category": "Normas escolares",
                    "severity": "Gravíssima",
                    "description": f"Ocorrência gravíssima de teste #{i+1} com justificativa completa.",
                },
            )
            self.assertEqual(r.status_code, 201, r.text)

        profile = self.client.get(f"/api/students/{sid}/profile").json()
        self.assertEqual(profile["current_score"], 0.0)

        # Recuperação positiva (+1.00) -> deve subir para 1.00
        pos = self.client.post(
            "/api/occurrences",
            json={
                "student_id": sid,
                "kind": "positiva",
                "category": "Participação e engajamento",
                "severity": "Atitude de destaque",
                "description": "Recuperação positiva com atitude exemplar em sala de aula.",
            },
        )
        self.assertEqual(pos.status_code, 201)
        profile = self.client.get(f"/api/students/{sid}/profile").json()
        self.assertEqual(profile["current_score"], 1.0)

        # Estudante com nota 10 recebe anotação positiva -> teto deve permanecer 10.00
        mariana = self.client.get("/api/students?q=Mariana").json()[0]
        self.assertEqual(mariana["current_score"], 10.0)

    def test_03_professor_cannot_modify_other_professor_record_and_audit_trail(self):
        # Ana cria uma ocorrência
        self._login("ana.silva@escola.edu.br", "Prof@2026")
        st = self.client.get("/api/students?q=2026004").json()[0]
        created = self.client.post(
            "/api/occurrences",
            json={
                "student_id": st["id"],
                "kind": "negativa",
                "category": "Comportamento em sala",
                "severity": "Leve",
                "description": "Registro criado pela Profa. Ana para teste de permissão.",
            },
        )
        self.assertEqual(created.status_code, 201)
        occ_id = created.json()["id"]

        # Carlos tenta editar ocorrência da Ana -> 403 Forbidden
        self._login("carlos.lima@escola.edu.br", "Prof@2026")
        forbidden = self.client.put(
            f"/api/occurrences/{occ_id}",
            json={"description": "Tentativa indevida de alteração por outro professor."},
        )
        self.assertEqual(forbidden.status_code, 403)

        # Coordenação anula registro com justificativa -> pontuação volta a 10.00 e gera auditoria
        self._login("coordenacao@escola.edu.br", "Coord@2026")
        rev = self.client.post(
            f"/api/occurrences/{occ_id}/review",
            json={"action": "anular", "coordination_note": "Registro anulado após mediação pedagógica."},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.json()["status"], "anulada")

        profile = self.client.get(f"/api/students/{st['id']}/profile").json()
        self.assertEqual(profile["current_score"], 10.0)

        audit = self.client.get("/api/audit?limit=20").json()
        actions = [a["action"] for a in audit]
        self.assertIn("COORD_REVIEW_ANULAR", actions)
        self.assertIn("CREATE_OCCURRENCE", actions)

    def test_04_student_rights_and_reports_pdf_excel(self):
        self._login("lucas.souza@aluno.escola.edu.br", "Aluno@2026")
        occs = self.client.get("/api/occurrences").json()
        self.assertTrue(len(occs) > 0)

        # Estudante não pode acessar perfil de outro colega
        other = self.client.get("/api/students/2/profile")
        self.assertEqual(other.status_code, 403)

        # Estudante registra ciência
        ack = self.client.post(f"/api/occurrences/{occs[0]['id']}/acknowledge")
        self.assertEqual(ack.status_code, 200)

        # Relatórios PDF e Excel
        self._login("coordenacao@escola.edu.br", "Coord@2026")
        pdf = self.client.get("/api/reports/export?format=pdf&report_type=geral")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

        xlsx = self.client.get("/api/reports/export?format=xlsx&report_type=turma&class_group=9%C2%BA%20Ano%20A")
        self.assertEqual(xlsx.status_code, 200)
        self.assertTrue(xlsx.content.startswith(b"PK"))

    def test_05_ded_plus_import_csv_xlsx_and_pdf(self):
        from io import BytesIO
        from openpyxl import Workbook
        import fitz

        self._login("coordenacao@escola.edu.br", "Coord@2026")

        # 1) CSV estilo DED+ (separado por ponto e vírgula, com cabeçalho de turma)
        csv_content = (
            "DIÁRIO ESCOLAR DIGITAL - DED+\n"
            "Turma: 8º Ano C\n"
            "Matrícula;Nome do Aluno;Responsável;Situação\n"
            "DED801;Alice Nogueira Mendes;Patrícia Nogueira;Ativo\n"
            "DED802;Bruno Henrique Dias;Carlos Dias;Matriculado\n"
        ).encode("utf-8")

        prev_csv = self.client.post(
            "/api/students/import/preview",
            files={"file": ("turma_8c.csv", csv_content, "text/csv")},
            data={"class_group": "", "school_year": "8º Ano", "shift": "Manhã"},
        )
        self.assertEqual(prev_csv.status_code, 200, prev_csv.text)
        data_csv = prev_csv.json()
        self.assertEqual(data_csv["total"], 2)
        self.assertEqual(data_csv["students"][0]["class_group"], "8º Ano C")

        conf = self.client.post(
            "/api/students/import/confirm",
            json={"students": data_csv["students"], "update_existing": True},
        )
        self.assertEqual(conf.status_code, 200, conf.text)
        self.assertEqual(conf.json()["created"], 2)

        # Verifica pontuação inicial 10.00 para estudante importado
        alice = self.client.get("/api/students?q=DED801").json()[0]
        self.assertEqual(alice["current_score"], 10.0)

        # 2) XLSX estilo DED+
        wb = Workbook()
        ws = wb.active
        ws.append(["Código", "Estudante", "Turma", "Turno", "Situação"])
        ws.append(["DED803", "Camila Duarte Souza", "8º Ano C", "Tarde", "Ativo"])
        buf = BytesIO()
        wb.save(buf)
        prev_xlsx = self.client.post(
            "/api/students/import/preview",
            files={"file": ("lista_ded.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        self.assertEqual(prev_xlsx.status_code, 200, prev_xlsx.text)
        self.assertEqual(prev_xlsx.json()["total"], 1)

        # 3) PDF estilo DED+
        pdf_doc = fitz.open()
        page = pdf_doc.new_page()
        page.insert_text((50, 50), "Diário Escolar Digital - DED+\nTurma: 7º Ano A\n01 700123 Daniela Moraes Costa Ativo\n02 700124 Eduardo Lima Silva Ativo")
        pdf_bytes = pdf_doc.tobytes()
        prev_pdf = self.client.post(
            "/api/students/import/preview",
            files={"file": ("lista_ded.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(prev_pdf.status_code, 200, prev_pdf.text)
        self.assertEqual(prev_pdf.json()["total"], 2)
        self.assertEqual(prev_pdf.json()["students"][0]["class_group"], "7º Ano A")

    def test_06_admin_teacher_access_generation_and_dynamic_severity_cap(self):
        # 1) Admin gera acessos de novos professores automaticamente
        self._login("admin@escola.edu.br", "Admin@2026")
        gen = self.client.post(
            "/api/users/teachers/generate",
            json={
                "teachers": [
                    {"name": "Prof. Roberto Alves", "email": "roberto.alves@escola.edu.br"},
                    {"name": "Profa. Julia Costa", "email": "julia.costa@escola.edu.br"},
                ]
            },
        )
        self.assertEqual(gen.status_code, 201, gen.text)
        created = gen.json()["created"]
        self.assertEqual(len(created), 2)
        roberto_pass = created[0]["temporary_password"]
        self.assertTrue(len(roberto_pass) >= 6)

        # 2) Admin define teto máximo de abatimento = 4.00 -> distribuição automática proporcional
        cfg_res = self.client.put(
            "/api/alerts/config",
            json={
                "preventiva_min": 8.0,
                "preventiva_max": 9.0,
                "acompanhamento_min": 6.0,
                "acompanhamento_max": 7.99,
                "intervencao_min": 4.0,
                "intervencao_max": 5.99,
                "coordenacao_below": 4.0,
                "max_deduction_limit": 4.0,
                "auto_deduct_absence_allowed": False,
            },
        )
        self.assertEqual(cfg_res.status_code, 200, cfg_res.text)
        sevs = cfg_res.json()["negative_severities"]
        self.assertEqual(sevs["Leve"]["delta"], -0.50)
        self.assertEqual(sevs["Moderada"]["delta"], -1.00)
        self.assertEqual(sevs["Grave"]["delta"], -2.00)
        self.assertEqual(sevs["Muito grave"]["delta"], -3.00)
        self.assertEqual(sevs["Gravíssima"]["delta"], -4.00)

        # 3) Novo professor faz login com a senha gerada e lança ocorrência "Moderada" (-1.00)
        self._login("roberto.alves@escola.edu.br", roberto_pass)
        st = self.client.get("/api/students?q=2026006").json()[0]
        occ = self.client.post(
            "/api/occurrences",
            json={
                "student_id": st["id"],
                "kind": "negativa",
                "category": "Comportamento em sala",
                "severity": "Moderada",
                "description": "Lançamento com distribuição automática para teto 4.00.",
            },
        )
        self.assertEqual(occ.status_code, 201, occ.text)
        self.assertEqual(occ.json()["points_delta"], -1.00)

        # Tentativa acima do teto configurado (-4.50) deve ser bloqueada
        over = self.client.post(
            "/api/occurrences",
            json={
                "student_id": st["id"],
                "kind": "negativa",
                "category": "Normas escolares",
                "severity": "Gravíssima",
                "points_delta": -4.50,
                "description": "Tentativa acima do teto definido pelo administrador.",
            },
        )
        self.assertEqual(over.status_code, 400)

        # Restaura teto padrão 2.00 e testa pontuação máxima total controlada pelo administrador
        self._login("coordenacao@escola.edu.br", "Coord@2026")
        forbidden_total = self.client.put(
            "/api/alerts/config",
            json={
                "preventiva_min": 8.0,
                "preventiva_max": 9.0,
                "acompanhamento_min": 6.0,
                "acompanhamento_max": 7.99,
                "intervencao_min": 4.0,
                "intervencao_max": 5.99,
                "coordenacao_below": 4.0,
                "max_deduction_limit": 4.0,
                "max_total_score": 20.0,
                "auto_deduct_absence_allowed": False,
            },
        )
        self.assertEqual(forbidden_total.status_code, 403)

        self._login("admin@escola.edu.br", "Admin@2026")
        up_total = self.client.put(
            "/api/alerts/config",
            json={
                "preventiva_min": 8.0,
                "preventiva_max": 9.0,
                "acompanhamento_min": 6.0,
                "acompanhamento_max": 7.99,
                "intervencao_min": 4.0,
                "intervencao_max": 5.99,
                "coordenacao_below": 4.0,
                "max_deduction_limit": 2.0,
                "max_total_score": 20.0,
                "auto_deduct_absence_allowed": False,
            },
        )
        self.assertEqual(up_total.status_code, 200, up_total.text)
        self.assertEqual(up_total.json()["max_total_score"], 20.0)

        mariana_20 = self.client.get("/api/students?q=Mariana").json()[0]
        self.assertEqual(mariana_20["current_score"], 20.0)

        # Restaura pontuação máxima padrão 10.00
        self.client.put(
            "/api/alerts/config",
            json={
                "preventiva_min": 8.0,
                "preventiva_max": 9.0,
                "acompanhamento_min": 6.0,
                "acompanhamento_max": 7.99,
                "intervencao_min": 4.0,
                "intervencao_max": 5.99,
                "coordenacao_below": 4.0,
                "max_deduction_limit": 2.0,
                "max_total_score": 10.0,
                "auto_deduct_absence_allowed": False,
            },
        )

    def test_07_nexus_edu_modules_pide_mediation_recovery_dimensions_ai_governance(self):
        self._login("coordenacao@escola.edu.br", "Coord@2026")
        students = self.client.get("/api/students").json()
        s1, s2 = students[0]["id"], students[1]["id"]

        # 1) Ocorrência coletiva apenas para estudantes selecionados
        coll = self.client.post(
            "/api/occurrences/collective",
            json={
                "student_ids": [s1, s2],
                "kind": "positiva",
                "category": "Colaboração e liderança",
                "severity": "Participação exemplar",
                "description": "Projeto coletivo de ciências apresentado com excelência.",
            },
        )
        self.assertEqual(coll.status_code, 201, coll.text)
        self.assertEqual(coll.json()["created_count"], 2)

        # 2) 4 Indicadores independentes e avaliação formativa
        assess = self.client.post(
            "/api/dimensions/assess",
            json={
                "student_id": s1,
                "dimension": "desenvolvimento_socioemocional",
                "competency": "Empatia",
                "observation": "Auxiliou colega recém-chegado na adaptação escolar.",
                "points_delta": 0.0,
            },
        )
        self.assertEqual(assess.status_code, 201, assess.text)
        dims = self.client.get(f"/api/dimensions/{s1}").json()
        self.assertEqual(len(dims["indicators"]), 4)

        # 3) PIDE
        pide = self.client.post(
            "/api/pide",
            json={
                "student_id": s1,
                "descriptive_diagnosis": "Estudante com bom potencial colaborativo e necessidade de organização.",
                "strengths": "Comunicação e trabalho em equipe",
                "development_areas": "Gestão de tempo",
                "short_term_objectives": "Entregar todas as tarefas no prazo por 3 semanas",
                "measurable_goals": "100% das entregas em dia",
                "strategies": "Agenda guiada e feedback semanal",
                "responsible_parties": "Coordenação e Professores",
            },
        )
        self.assertEqual(pide.status_code, 201, pide.text)

        # 4) Mediação e Justiça Restaurativa (regra de segurança para risco)
        med = self.client.post(
            "/api/mediations",
            json={
                "title": "Conflito com risco de segurança",
                "involved_student_ids": [s1, s2],
                "situation_summary": "Situação encaminhada para protocolo de proteção institucional.",
                "safety_risk_flag": True,
            },
        )
        self.assertEqual(med.status_code, 201)
        mid = med.json()["id"]
        blocked_med = self.client.put(f"/api/mediations/{mid}", json={"step": "proposta_mediacao"})
        self.assertEqual(blocked_med.status_code, 400)

        # 5) Recuperação pedagógica concluída
        rec = self.client.post(
            "/api/recovery",
            json={
                "student_id": s1,
                "action_type": "Projeto colaborativo",
                "description": "Organização da feira cultural da turma.",
                "points_reward": 0.5,
            },
        )
        self.assertEqual(rec.status_code, 201)
        comp = self.client.post(f"/api/recovery/{rec.json()['id']}/complete")
        self.assertEqual(comp.status_code, 200)

        # 6) Inteligência Pedagógica e Assistente Explicável
        ins = self.client.get("/api/intelligence/insights")
        self.assertEqual(ins.status_code, 200)
        ai = self.client.post("/api/intelligence/assistant", json={"student_id": s1, "task": "pide"})
        self.assertEqual(ai.status_code, 200)
        self.assertIn("PIDE", ai.json()["title"])

        # 7) Governança LGPD/ECA/LDB
        cons = self.client.post(
            "/api/governance/consents",
            json={"student_id": s1, "guardian_name": "Marcos Souza", "purpose": "Acompanhamento pedagógico", "granted": True},
        )
        self.assertEqual(cons.status_code, 201)


if __name__ == "__main__":
    unittest.main()
