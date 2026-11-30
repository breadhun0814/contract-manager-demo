import io
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import unittest
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from alembic import command
from alembic.config import Config
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import select, text
from sqlalchemy.engine import make_url

from api import create_app
from calendar_export import render_schedule
from clause_links import ClauseLinks
from deadlines import calculate
from documents import parse
from evidence import guarded_candidates
from manage import create_user, purge, seed
from store import access, configure, evidence_files, jobs, obligations, sessions, transaction, versions

class DeadlineTests(unittest.TestCase):
    def test_named_actor_and_exemption_keep_temporal_evidence_scoped(self):
        hits = [
            {"id": 1, "text": "도로 담당자는 2065-01-16까지 배수 상황표를 발송한다."},
            {"id": 2, "text": "경비 담당자는 2065-01-28까지 배수 상황표를 발송한다."},
        ]
        explicit = guarded_candidates("경비 담당자가 배수 상황표를 발송하는 기한은?", hits)
        self.assertEqual([(offer["id"], offer["quote"]) for offer in explicit], [(2, "2065-01-28까지")])
        self.assertEqual(guarded_candidates("하역 담당자가 배수 상황표를 발송하는 기한은?", hits), [])
        self.assertEqual(guarded_candidates("발송 의무가 면제된 대상의 배수 상황표 기한은?", hits), [])
        self.assertEqual(guarded_candidates("배수 상황표 발송 기한은?", hits), [])

    def test_calendar_date_question_defers_without_an_absolute_date(self):
        relative = {"id": 1, "text": "관리실은 열쇠 수령 후 4영업일 이내 정류장 열쇠를 반납한다."}
        fixed = {"id": 2, "text": "관리실은 2063-02-07까지 정류장 열쇠를 반납한다."}
        question = "정류장 열쇠를 반납해야 하는 달력 날짜는?"
        self.assertEqual(guarded_candidates(question, [relative]), [])
        self.assertEqual([offer["quote"] for offer in guarded_candidates(question, [fixed])],
                         ["2063-02-07까지"])
        damaged = {"id": 3, "text": fixed["text"].replace("2063-02-07", "2063-02-29")}
        self.assertEqual(guarded_candidates(question, [damaged]), [])
        self.assertEqual([offer["quote"] for offer in
                          guarded_candidates("정류장 열쇠 반납 기한은?", [relative])], ["4영업일 이내"])

    def test_calendar_text_escapes_and_folds_utf8(self):
        row = {"id":3,"title":"가상 계약, 설명;\n이번 회차","action":"보고서 제출" * 20,
               "date":"2033-05-15","progress":"todo","explanation":"원문에 명시"}
        rendered = render_schedule([row])
        self.assertIn("DTSTART;VALUE=DATE:20330515", rendered)
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in rendered.split("\r\n")))
        unfolded = rendered.replace("\r\n ", "")
        self.assertIn(r"SUMMARY:가상 계약\, 설명\;\n이번 회차 · " + row["action"], unfolded)
    def test_calendar_and_events(self):
        calendar = {"holidays":["2032-03-01"], "weekend":[5,6]}
        rule = {"kind":"relative","event":"납품","days":2,"unit":"business","inclusive":True,"adjust":"none"}
        self.assertEqual(calculate(rule, {}, calendar)[0], [])
        self.assertEqual(calculate(rule, {"납품":"2032-02-27"}, calendar)[0], ["2032-03-02"])
        self.assertEqual(calculate(dict(rule,inclusive=False), {"납품":"2032-02-27"}, calendar)[0], ["2032-03-03"])
        adjusted = dict(rule, days=2, unit="calendar", adjust="next")
        self.assertEqual(calculate(adjusted, {"납품":"2032-02-27"}, calendar)[0], ["2032-03-02"])
        monthly = {"kind":"monthly","start":"2031-12-31","count":3,"short_month":"last"}
        self.assertEqual(calculate(monthly, {}, calendar)[0], ["2031-12-31","2032-01-31","2032-02-29"])
        self.assertEqual(calculate(dict(monthly,short_month="skip"), {}, calendar)[0], ["2031-12-31","2032-01-31"])

    def test_document_formats_and_blank_scan(self):
        doc = Document()
        doc.add_paragraph("가상 계약")
        table = doc.add_table(rows=1, cols=2)
        table.cell(0, 0).text, table.cell(0, 1).text = "대상", "품목"
        raw = io.BytesIO()
        doc.save(raw)
        self.assertEqual([b["text"] for b in parse("sample.docx", raw.getvalue())[0]], ["가상 계약","대상 | 품목"])
        writer = PdfWriter()
        writer.add_blank_page(100,100)
        raw = io.BytesIO()
        writer.write(raw)
        self.assertEqual(parse("scan.pdf", raw.getvalue()), ([], "ocr_required"))
        with self.assertRaises(ValueError):
            parse("fake.txt", raw.getvalue())

class SimulatedModel:
    name = "test-model"
    def embed(self, texts):
        return [[1.0, float("대금" in text)] for text in texts]
    def generate(self, prompt):
        if "citations" in prompt:
            return '{"quote":"대금을 지급한다.","citations":[1]}'
        return json.dumps({"obligations":[{"party":"구매자","action":"대금 지급",
            "refs":[{"id":1,"quote":"구매자는 2032-02-29까지 대금을 지급한다."}]}]}, ensure_ascii=False)

class WorkflowTests(unittest.TestCase):
    def postgres_schema(self, postgres):
        base = configure(postgres)
        self.addCleanup(base.dispose)
        schema = "contract_test_" + uuid4().hex
        with base.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        def drop_schema():
            with base.begin() as connection:
                connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        self.addCleanup(drop_schema)
        url = make_url(postgres).update_query_dict({"options": f"-csearch_path={schema}"})
        return url.render_as_string(hide_password=False)

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        folder = Path(self.directory.name)
        postgres = os.getenv("CONTRACT_TEST_POSTGRES_URL")
        if postgres:
            self.url = self.postgres_schema(postgres)
        else:
            self.url = f"sqlite:///{(folder/'db.sqlite').as_posix()}"
        self.engine = configure(self.url)
        self.addCleanup(self.engine.dispose)
        with patch.dict(os.environ, DATABASE_URL=self.url):
            command.upgrade(Config("alembic.ini"), "head")
        patches = patch.dict(os.environ, AI_CHECKPOINT_PATH=str(folder/"graph.sqlite"),
                             AI_INDEX_PATH=str(folder/"qdrant"), AI_LOCAL_MODEL="", AI_ALLOW_OPENAI="0")
        patches.start()
        self.addCleanup(patches.stop)
        with transaction(self.engine) as connection:
            create_user(connection,"owner","secret","reviewer")
            create_user(connection,"other","secret","reviewer")
        self.client = TestClient(create_app(self.engine))
        self.addCleanup(self.client.close)
        self.owner = self.auth("owner")
        self.other = self.auth("other")
        self.raw = "구매자는 2032-02-29까지 대금을 지급한다."
        response = self.client.post("/api/contracts",headers=self.owner,
            data={"info":json.dumps({"title":"가상 지급 계약"})},files={"file":("spec.txt",self.raw.encode())})
        self.assertEqual(response.status_code,200,response.text)
        self.contract, self.version = response.json().values()
        self.base = {"party":"구매자","action":"대금 지급","rule":{"kind":"fixed","date":"2032-02-29"},
                     "refs":[{"id":1,"quote":self.raw}]}

    def auth(self, name):
        value = self.client.post("/api/login",json={"name":name,"password":"secret"})
        self.assertEqual(value.status_code,200)
        return {"Authorization":"Bearer "+value.json()["token"]}

    def post(self, path, payload, headers=None):
        return self.client.post("/api"+path, json=payload, headers=headers or self.owner)

    def test_persistent_mvp(self):
        route = f"/versions/{self.version}/obligations"
        bad = self.post(route, dict(self.base, refs=[{"id":1,"quote":"없는 원문"}]))
        self.assertEqual(bad.status_code,422)
        mismatch = self.post(route, dict(self.base, rule={"kind":"fixed","date":"2032-03-01"}))
        self.assertEqual(mismatch.status_code,422)
        result = self.post(route,self.base)
        self.assertEqual(result.status_code,200,result.text)
        identifier = result.json()["id"]
        self.assertEqual(self.client.get("/api/agenda",headers=self.owner).json(),[])
        revised = self.client.put(f"/api/obligations/{identifier}",headers=self.owner,json={
            **self.base,"revision":1,"assignee":"가상 담당","reason":"근거 확인"})
        self.assertEqual(revised.status_code,200,revised.text)
        approval = f"/obligations/{identifier}/review"
        for _ in range(2):
            result = self.post(approval, {"state":"approved","revision":2,"note":"원문 확인"})
            self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(len(result.json()["history"]),3)
        self.assertEqual(self.client.get("/api/agenda",headers=self.owner).json()[0]["date"],"2032-02-29")
        self.assertIn("20320229",self.client.get("/api/agenda.ics",headers=self.owner).text)
        missing = self.post(f"/obligations/{identifier}/progress", {"state":"done","revision":3,"note":"검토"})
        self.assertEqual(missing.status_code,422)
        done = self.post(f"/obligations/{identifier}/progress",{"state":"done","revision":3,"note":"지급 확인","evidence":"전표 1"})
        self.assertEqual(done.status_code,200,done.text)
        second = self.client.post(f"/api/contracts/{self.contract}/versions",headers=self.owner,
            files={"file":("v2.txt",b"Fictional new version.")})
        retry = self.client.post(f"/api/contracts/{self.contract}/versions",headers=self.owner,
            files={"file":("renamed.txt",b"Fictional new version.")})
        self.assertEqual(second.json(),retry.json())
        with TestClient(create_app(self.engine)) as restarted:
            detail = restarted.get(f"/api/contracts/{self.contract}",headers=self.owner).json()
            self.assertEqual(detail["versions"][0]["obligations"],[])
            self.assertEqual(detail["versions"][1]["obligations"][0]["history"][-1]["evidence"],"전표 1")
        self.assertEqual(self.post(f"/obligations/{identifier}/progress",{"state":"doing","revision":4,
            "note":"증빙 재확인"}).status_code,200)

    def test_review_and_progress_reject_blank_audit_notes_before_mutation(self):
        created = self.post(f"/versions/{self.version}/obligations", self.base)
        created.raise_for_status()
        identifier = created.json()["id"]
        review = f"/obligations/{identifier}/review"
        request = {"state": "approved", "revision": 1, "note": " \t\n\u00a0\u3000"}
        self.assertEqual(self.post(review, request).status_code, 422)
        approved = self.post(review, {**request, "note": "  원문 대조 완료  "})
        approved.raise_for_status()
        self.assertEqual(approved.json()["history"][-1]["note"], "원문 대조 완료")
        retry = self.post(review, {**request, "note": "원문 대조 완료"})
        self.assertEqual(retry.json()["revision"], approved.json()["revision"])
        blank_progress = {"state": "done", "revision": approved.json()["revision"],
                          "note": " \t\n\u00a0", "evidence": "합성 증빙"}
        progress = f"/obligations/{identifier}/progress"
        self.assertEqual(self.post(progress, blank_progress).status_code, 422)
        attached = self.client.post(f"/api/obligations/{identifier}/progress-with-file", headers=self.owner,
            data={"info": json.dumps(blank_progress)}, files={"file": ("fiction.txt", b"synthetic")})
        self.assertEqual(attached.status_code, 422)
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(select(evidence_files.c.id)).all(), [])
            row = connection.execute(select(obligations).where(obligations.c.id == identifier)).mappings().one()
            self.assertEqual((row["revision"], row["progress"], len(row["history"])), (2, "todo", 2))
        completed = self.post(progress, {**blank_progress, "note": "  합성 이행 확인  "})
        completed.raise_for_status()
        self.assertEqual(completed.json()["history"][-1]["note"], "합성 이행 확인")
        retry = self.post(progress, {**blank_progress, "note": "합성 이행 확인"})
        self.assertEqual(retry.json()["revision"], completed.json()["revision"])

    def test_graph_resume_search_and_access(self):
        with patch("ai_routes.provider",return_value=SimulatedModel()) as factory, patch(
                "ai_routes.settings", return_value={"provider": "local","ready": True,"external": False}):
            for route in (f"/contracts/{self.contract}", f"/versions/{self.version}/original"):
                self.assertEqual(self.client.get("/api"+route,headers=self.other).status_code,404)
            self.assertEqual(self.post(f"/versions/{self.version}/ask",{"text":"지급 근거"},self.other).status_code,404)
            factory.assert_not_called()
            self.assertEqual(self.post(f"/versions/{self.version}/analyze",{}).status_code,200)
            self.assertEqual(self.post(f"/versions/{self.version}/analyze",{}).json()["state"],"waiting")
            result = self.post(f"/versions/{self.version}/ask",{"text":"대금 조항"})
            self.assertEqual(result.status_code,200,result.text)
            self.assertTrue(result.json()["verified_answer"])
            self.assertEqual(result.json()["answer"],"대금을 지급한다.")
            self.assertEqual(result.json()["refs"][0]["text"],self.raw)
        finish = f"/versions/{self.version}/finish-review"
        self.assertEqual(self.post(finish,{}).status_code,409)
        with TestClient(create_app(self.engine)) as restarted:
            detail = restarted.get(f"/api/contracts/{self.contract}",headers=self.owner).json()
            item, = detail["versions"][0]["obligations"]
            approved = restarted.post(f"/api/obligations/{item['id']}/review",headers=self.owner,
                json={"state":"approved","revision":1,"note":"수동 근거 확인"})
            self.assertEqual(approved.status_code,200)
            self.assertEqual(restarted.post("/api"+finish,headers=self.owner).json()["state"],"finished")
            self.assertIsNone(restarted.get("/api/agenda",headers=self.owner).json()[0]["date"])

        today = datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
        payment = f"구매자는 {today}까지 대금을 지급한다."
        delivery = "공급자는 교환 부품을 직접 납품한다."
        upload = self.client.post(f"/api/contracts/{self.contract}/versions", headers=self.owner,
            files={"file": ("next.txt", f"{payment}\n{delivery}".encode())})
        upload.raise_for_status()
        version = upload.json()["version"]
        ask = f"/versions/{version}/ask"
        comparison = self.post(ask, {"text": "새 버전에서 달라진 납품 조건"}).json()
        self.assertIn("v1 → v2", comparison["answer"])
        self.assertEqual([ref["text"] for ref in comparison["refs"]], [delivery])
        draft = self.post(f"/versions/{version}/obligations", dict(
            self.base, rule={"kind": "fixed", "date": today}, refs=[{"id": 1, "quote": payment}]))
        draft.raise_for_status()
        month = {"text": "이번 달 지급 의무"}
        self.assertEqual(self.post(ask, month).json()["items"], [])
        review = self.post(f"/obligations/{draft.json()['id']}/review",
                           {"state": "approved", "revision": 1, "note": "원문 확인"})
        review.raise_for_status()
        due, = self.post(ask, month).json()["items"]
        self.assertEqual(due["date"], today)
        self.assertEqual(due["refs"][0]["quote"], payment)
        self.assertEqual(self.post(ask, month, self.other).status_code, 404)

    def test_ask_defers_ambiguous_actor_and_condition_with_source_refs(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"

        upload = self.client.post(f"/api/contracts/{self.contract}/versions", headers=self.owner,
            files={"file": ("scope.txt", "해든센터는 2071-04-18까지 점검표를 제출한다.".encode())})
        upload.raise_for_status()
        ask = f"/versions/{upload.json()['version']}/ask"
        model = FirstOfferModel()
        with patch("ai_routes.provider", return_value=model) as factory, patch(
                "ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}):
            self.assertEqual(self.post(ask, {"text": "해든센터의 점검표 제출 기한은?"}, self.other).status_code, 404)
            factory.assert_not_called()
            for question in ("은솔센터의 점검표 제출 기한은?",
                             "해든센터의 출입증 제출 기한은?",
                             "해든센터의 점검표 보관 기한은?",
                             "검수 불합격 시 해든센터의 점검표 제출 기한은?"):
                with self.subTest(question=question), patch.object(model, "choose", wraps=model.choose) as choose:
                    result = self.post(ask, {"text": question})
                    self.assertEqual(result.status_code, 200, result.text)
                    self.assertFalse(result.json()["verified_answer"])
                    self.assertTrue(result.json()["refs"])
                    choose.assert_not_called()
            result = self.post(ask, {"text": "해든센터의 점검표 제출 기한은?"})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertTrue(result.json()["verified_answer"])
            self.assertEqual(result.json()["answer"], "2071-04-18까지")

            linked = self.upload_version("adjacent-exception.txt", (
                "제7조 (배송) 수탁자는 2087-06-11까지 고정 장치표를 송부한다.\n"
                "다만 공급이 중단된 경우 고정 장치표를 송부하지 않는다."
            ).encode())
            with (patch("ai_routes.search", side_effect=lambda *args: args[3][:1]),
                  patch.object(model, "choose", wraps=model.choose) as choose):
                answer = self.post(f"/versions/{linked}/ask", {"text": "고정 장치표 발송 기한은?"})
                self.assertEqual(answer.status_code, 200, answer.text)
                self.assertFalse(answer.json()["verified_answer"])
                self.assertEqual([ref["id"] for ref in answer.json()["refs"]], [1, 2])
                self.assertIn("기한·조건·예외를 함께 확인", answer.json()["answer"])
                choose.assert_not_called()

    def test_ask_defers_unresolved_deadline_references_without_crossing_versions(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"

        source = "제6조 (검사) 구매자는 2091-08-07까지 정밀 점검표를 제출한다."
        plain_version = self.upload_version("plain.txt", source.encode())
        cases = [
            ([source, "다만 정전이 발생한 경우 위 의무를 면제한다."], [1, 2]),
            ([source + " 「제출 정지」에 따른다.",
              "제7조 (제출 정지) 정전인 경우 정밀 점검표를 제출하지 않는다.",
              "제8조 (제출 정지) 폐업인 경우 정밀 점검표를 제출하지 않는다."], [1, 2, 3]),
            ([source, *(f"제{n + 10}조 구매자는 정전인 경우 간이 점검표를 제출하지 않는다." for n in range(12)),
              "제40조 구매자는 정전인 경우 정밀 점검표를 제출하지 않는다."], [1, 14]),
        ]
        question = {"text": "구매자의 정밀 점검표 제출 기한은?"}
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            denied = self.post(f"/versions/{plain_version}/ask", question, self.other)
            self.assertEqual(denied.status_code, 404)
            factory.assert_not_called()
            for index, (paragraphs, identifiers) in enumerate(cases):
                version = self.upload_version(f"reference-{index}.txt", "\n".join(paragraphs).encode())
                with self.subTest(index=index), patch.object(model, "choose", wraps=model.choose) as choose:
                    result = self.post(f"/versions/{version}/ask", question)
                    self.assertEqual(result.status_code, 200, result.text)
                    self.assertFalse(result.json()["verified_answer"])
                    self.assertEqual([ref["id"] for ref in result.json()["refs"]], identifiers)
                    self.assertIn("기한·조건·예외를 함께 확인", result.json()["answer"])
                    choose.assert_not_called()
            original = self.post(f"/versions/{plain_version}/ask", question)
            self.assertEqual(original.status_code, 200, original.text)
            self.assertTrue(original.json()["verified_answer"])
            self.assertEqual(original.json()["answer"], "2091-08-07까지")
            self.assertEqual([ref["id"] for ref in original.json()["refs"]], [1])

    def test_mixed_paragraph_conditions_and_explicit_denials_are_scoped_before_model_choice(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        duty = "매수인은 2096-07-14까지 교정 기록표를 제출한다."
        cases = [
            (duty + " 다만 정전인 경우 공급자는 예비 부품을 반환한다.", True, [1]),
            (duty + " 다만 정전인 경우 그 서류를 제출하지 않는다.", False, [1]),
            (duty + "\n매수인은 교정 기록표 제출 의무를 면제받는다.", False, [1, 2]),
            (duty + "\n다만 정전인 경우 제출하지 않는다.", False, [1, 2]),
            ("매수인은 2096-07-14까지 교정 기록표를 제출해서는 안 된다.", False, [1]),
            (duty + "\n매수인은 교정 기록표 제출 의무가 없다.", False, [1, 2]),
            ("매수인은 2096-07-14까지 교정 기록표를 제출하여서는 아니 된다.", False, [1]),
            (duty + "\n매수인은 교정 기록표 제출을 금한다.", False, [1, 2]),
            (duty + " 다만 이를 갈음하는 경우 공급자는 예비 부품을 반환한다.", False, [1]),
            (duty + " 다만 공급자는 이를 대신하여 예비부품을 반환한다.", False, [1]),
        ]
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            for index, (source, verified, ids) in enumerate(cases):
                version = self.upload_version(f"mixed-{index}.txt", source.encode())
                with self.subTest(index=index), patch.object(model, "choose", wraps=model.choose) as choose:
                    result = self.post(f"/versions/{version}/ask", {"text": "매수인의 교정 기록표 제출 기한은?"})
                    self.assertEqual(result.status_code, 200, result.text)
                    self.assertEqual(result.json()["verified_answer"], verified)
                    self.assertEqual([ref["id"] for ref in result.json()["refs"]], ids)
                    if verified:
                        self.assertEqual(result.json()["answer"], "2096-07-14까지")
                        choose.assert_called_once()
                    else:
                        choose.assert_not_called()

    def test_action_forms_keep_denials_and_conflicts_scoped_to_the_selected_version(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "운영자는 2093-09-23까지 센서 배열도를 등록합니다."
        original = self.upload_version("formal-action.txt", raw.encode())
        question = {"text": "운영자는 센서 배열도를 언제까지 등록해야하나요?"}
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            self.assertEqual(self.post(f"/versions/{original}/ask", question, self.other).status_code, 404)
            factory.assert_not_called()
            answer = self.post(f"/versions/{original}/ask", question).json()
            self.assertTrue(answer["verified_answer"])
            self.assertEqual(answer["answer"], "2093-09-23까지")
            label_source = "운영자는 2093-09-23까지 센서 배열도에 「등록합니다」 문구를 표기한다."
            label_version = self.upload_version("quoted-action-label.txt", label_source.encode())
            with patch.object(model, "choose", wraps=model.choose) as choose:
                label_answer = self.post(f"/versions/{label_version}/ask", question).json()
                self.assertFalse(label_answer["verified_answer"])
                self.assertEqual(label_answer["refs"][0]["text"], label_source)
                choose.assert_not_called()
            for index, suffix in enumerate(("운영자는 센서 배열도를 등록하지아니한다.",
                                             "운영자는 2093-09-27까지 센서 배열도를 등록해야한다.")):
                version = self.upload_version(f"formal-conflict-{index}.txt", (raw + "\n" + suffix).encode())
                with self.subTest(suffix=suffix), patch.object(model, "choose", wraps=model.choose) as choose:
                    response = self.post(f"/versions/{version}/ask", question)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertFalse(response.json()["verified_answer"])
                    self.assertEqual([ref["id"] for ref in response.json()["refs"]], [1, 2])
                    choose.assert_not_called()
            self.assertTrue(self.post(f"/versions/{original}/ask", question).json()["verified_answer"])

    def test_action_forms_use_the_latest_ocr_correction_without_rewriting_the_original(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "운영자는 2093-09-23까지 센서 배열도를 등록합니다."
        version = self.upload_version("formal-ocr-synthetic.txt", raw.encode())
        with transaction(self.engine) as connection:
            connection.execute(versions.update().where(versions.c.id == version).values(
                state="parsed_ocr", blocks=[{"id": 1, "text": raw, "page": 1, "box": [0, 0, 100, 20],
                                             "source": "ocr", "engine": "synthetic-action-test", "language": "kor"}]))
        model = FirstOfferModel()
        question = {"text": "운영자는 센서 배열도를 언제까지 등록합니까?"}
        with (patch("ai_routes.provider", return_value=model),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            self.assertTrue(self.post(f"/versions/{version}/ask", question).json()["verified_answer"])
            corrected = raw + " 운영자는 센서 배열도를 등록하지아니한다."
            self.post(f"/versions/{version}/ocr/1/corrections", {"text": corrected, "reason": "합성 부정문 대조"}).raise_for_status()
            with patch.object(model, "choose", wraps=model.choose) as choose:
                result = self.post(f"/versions/{version}/ask", question).json()
                self.assertFalse(result["verified_answer"])
                self.assertEqual(result["refs"][0]["text"], corrected)
                self.assertEqual(result["refs"][0]["correction_id"], 1)
                choose.assert_not_called()
            with self.engine.connect() as connection:
                original = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            self.assertEqual(original[0]["text"], raw)

    def test_coordinated_dates_remain_version_and_access_scoped(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "임차인은 2124-04-12까지 점유 증서를 송부하고 2124-05-19까지 인도 명부를 반환한다."
        original = self.upload_version("synthetic-coordination.txt", raw.encode())
        conflict = self.upload_version("synthetic-coordination-conflict.txt",
                                       (raw + "\n임차인은 2124-06-22까지 점유 증서를 송부한다.").encode())
        question = {"text": "임차인의 점유 증서 송부 기한은?"}
        with (patch("ai_routes.provider", return_value=FirstOfferModel()) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            self.assertEqual(self.post(f"/versions/{original}/ask", question, self.other).status_code, 404)
            factory.assert_not_called()
            result = self.post(f"/versions/{original}/ask", question).json()
            self.assertEqual(result["answer"], "2124-04-12까지")
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["refs"][0]["text"], raw)
            result = self.post(f"/versions/{conflict}/ask", question).json()
            self.assertFalse(result["verified_answer"])
            self.assertEqual([ref["id"] for ref in result["refs"]], [1, 2])
            self.assertTrue(self.post(f"/versions/{original}/ask", question).json()["verified_answer"])

    def test_coordinated_dates_follow_latest_ocr_correction_and_keep_original(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "임차인은 2124-04-12까지 점유 증서를 송부하고 2124-05-19까지 인도 명부를 반환한다."
        version = self.upload_version("synthetic-coordinate-ocr.txt", raw.encode())
        with transaction(self.engine) as connection:
            connection.execute(versions.update().where(versions.c.id == version).values(
                state="parsed_ocr", blocks=[{"id": 1, "text": raw, "page": 1, "box": [0, 0, 100, 20],
                                             "source": "ocr", "engine": "synthetic-coordination", "language": "kor"}]))
        question = {"text": "임차인의 점유 증서 송부 기한은?"}
        with (patch("ai_routes.provider", return_value=FirstOfferModel()),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False})):
            self.assertEqual(self.post(f"/versions/{version}/ask", question).json()["answer"], "2124-04-12까지")
            corrected = raw.replace("2124-04-12", "2124-07-24")
            self.post(f"/versions/{version}/ocr/1/corrections", {"text": corrected, "reason": "합성 기한 보정"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["answer"], "2124-07-24까지")
            self.assertEqual((result["refs"][0]["text"], result["refs"][0]["correction_id"]), (corrected, 1))
            with self.engine.connect() as connection:
                original = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            self.assertEqual(original[0]["text"], raw)

    def test_documentary_dates_follow_latest_ocr_deadline_correction(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자는 2162-03-12에 작성한 성분 일람표를 제출한다."
        version = self.upload_version("synthetic-event-date.txt", raw.encode())
        with transaction(self.engine) as connection:
            connection.execute(versions.update().where(versions.c.id == version).values(
                state="parsed_ocr", blocks=[{"id": 1, "text": raw, "page": 1, "box": [0, 0, 100, 20],
                                             "source": "ocr", "engine": "synthetic-date-role", "language": "kor"}]))
        model = FirstOfferModel()
        question = {"text": "구매자의 성분 일람표 제출 기한은?"}
        with (patch("ai_routes.provider", return_value=model),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False})):
            with patch.object(model, "choose", wraps=model.choose) as choose:
                self.assertFalse(self.post(f"/versions/{version}/ask", question).json()["verified_answer"])
                choose.assert_not_called()
            corrected = raw.replace("제출한다", "2162-05-21까지 제출한다")
            self.post(f"/versions/{version}/ocr/1/corrections", {"text": corrected, "reason": "합성 기한 대조"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["answer"], "2162-05-21까지")
            self.assertEqual((result["refs"][0]["text"], result["refs"][0]["correction_id"]), (corrected, 1))
            with self.engine.connect() as connection:
                original = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            self.assertEqual(original[0]["text"], raw)

    def test_company_subjects_and_full_source_conflicts_remain_access_and_version_scoped(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = ("주식회사 자작정밀은 2162-05-21까지 성분 일람표를 제출한다.\n"
               "주식회사 구름정밀은 2162-03-12까지 성분 일람표를 제출한다.")
        original = self.upload_version("synthetic-companies.txt", raw.encode())
        conflict = self.upload_version("synthetic-company-conflict.txt",
            (raw + "\n주식회사 자작정밀은 2162-06-25까지 성분 일람표를 제출한다.").encode())
        question = {"text": "주식회사 자작정밀의 성분 일람표 제출 기한은?"}
        with (patch("ai_routes.provider", return_value=FirstOfferModel()) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            self.assertEqual(self.post(f"/versions/{original}/ask", question, self.other).status_code, 404)
            factory.assert_not_called()
            result = self.post(f"/versions/{original}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["answer"], "2162-05-21까지")
            result = self.post(f"/versions/{conflict}/ask", question).json()
            self.assertFalse(result["verified_answer"])
            self.assertEqual([ref["id"] for ref in result["refs"]], [1, 3])
            self.assertTrue(self.post(f"/versions/{original}/ask", question).json()["verified_answer"])

    def test_compound_deadline_question_preserves_actor_access_and_exact_quote(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        model = FirstOfferModel()
        question = {"text": "구매자의 대금 지급일은?"}
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False})):
            self.assertEqual(self.post(f"/versions/{self.version}/ask", question, self.other).status_code, 404)
            factory.assert_not_called()
            result = self.post(f"/versions/{self.version}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["answer"], "2032-02-29까지")
            self.assertEqual(result["refs"][0]["text"], self.raw)
            with patch.object(model, "choose", wraps=model.choose) as choose:
                result = self.post(f"/versions/{self.version}/ask", {"text": "매도인의 대금 지급일은?"}).json()
                self.assertFalse(result["verified_answer"])
                choose.assert_not_called()

    def test_literal_objects_follow_ocr_corrections_without_losing_qualifiers(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "임차인은 2212-03-24까지 해외 영업 검사 기록을 제출한다."
        version = self.upload_version("synthetic-object-spacing.txt", raw.encode())
        with transaction(self.engine) as connection:
            connection.execute(versions.update().where(versions.c.id == version).values(
                state="parsed_ocr", blocks=[{"id": 1, "text": raw, "page": 1, "box": [0, 0, 100, 20],
                                             "source": "ocr", "engine": "synthetic-object-identity", "language": "kor"}]))
        model = FirstOfferModel()
        question = {"text": "임차인의 해외영업검사기록 제출일은?"}
        with (patch("ai_routes.provider", return_value=model),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            result = self.post(f"/versions/{version}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["answer"], "2212-03-24까지")
            corrected = raw.replace("해외", "국내")
            self.post(f"/versions/{version}/ocr/1/corrections", {"text": corrected, "reason": "합성 지역 수식어 대조"}).raise_for_status()
            with patch.object(model, "choose", wraps=model.choose) as choose:
                result = self.post(f"/versions/{version}/ask", question).json()
                self.assertFalse(result["verified_answer"])
                self.assertEqual(result["refs"][0]["correction_id"], 1)
                choose.assert_not_called()
            restored = raw.replace("해외 영업 검사 기록", "해외영업 검사기록").replace("03-24", "05-26")
            self.post(f"/versions/{version}/ocr/1/corrections", {"text": restored, "previous_id": 1,
                                                               "reason": "합성 원문 띄어쓰기 대조"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["answer"], "2212-05-26까지")
            self.assertEqual(result["refs"][0]["correction_id"], 2)
            with self.engine.connect() as connection:
                original = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            self.assertEqual(original[0]["text"], raw)

    def test_natural_money_requests_keep_property_bindings_and_latest_ocr(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self,prompt,labels):
                return "B"
        raw="구매자의 보증금 금액은 18,000원이다."
        version=self.upload_version("natural-money-request.txt",raw.encode())
        missing=self.upload_version("money-date-only.txt","구매자는 2293-04-17까지 보증금을 납부한다.".encode())
        with transaction(self.engine) as connection:
            blocks=connection.execute(select(versions.c.blocks).where(versions.c.id==version)).scalar_one()
            blocks[0].update(source="ocr",engine="synthetic-money-request",page=1)
            connection.execute(versions.update().where(versions.c.id==version).values(blocks=blocks,state="parsed_ocr"))
        query={"text":"구매자의 보증금 금액 좀 알려줘"};model=FirstOfferModel()
        with (patch("ai_routes.provider",return_value=model),
              patch("ai_routes.settings",return_value={"provider":"local","ready":True,"external":False})):
            self.assertEqual(self.post(f"/versions/{version}/ask",query).json()["answer"],raw)
            with patch.object(model,"choose",wraps=model.choose) as choose:
                self.assertFalse(self.post(f"/versions/{missing}/ask",query).json()["verified_answer"])
                choose.assert_not_called()
            path=f"/versions/{version}/ocr/1/corrections"
            self.post(path,{"text":raw.replace("보증금","수리비"),"reason":"합성 비용 항목 대조"}).raise_for_status()
            self.assertFalse(self.post(f"/versions/{version}/ask",query).json()["verified_answer"])
            latest=raw.replace("보증금 금액","보증금액수").replace("18,000","−29,000")
            self.post(path,{"text":latest,"previous_id":1,"reason":"합성 최신 금액 속성"}).raise_for_status()
            result=self.post(f"/versions/{version}/ask",query).json()
            self.assertEqual((result["answer"],result["refs"][0]["correction_id"]),(latest,2))

    def test_money_reference_conditions_use_latest_ocr_and_do_not_cross_versions(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self,prompt,labels):
                return "B"
        price="제3조 (정산) 구매자의 보증금은 18,000원이다. 제8조를 적용한다."
        condition="제8조 (특칙) 검사에 불합격한 경우 위 금액을 감액한다."
        version=self.upload_version("financial-reference.txt",(price+"\n"+condition).encode())
        plain=self.upload_version("financial-plain.txt","구매자의 보증금은 18,000원이다.".encode())
        with transaction(self.engine) as connection:
            blocks=connection.execute(select(versions.c.blocks).where(versions.c.id==version)).scalar_one()
            blocks[1].update(source="ocr",engine="synthetic-money-condition",page=1)
            connection.execute(versions.update().where(versions.c.id==version).values(blocks=blocks,state="parsed_ocr"))
        query={"text":"구매자의 보증금은 얼마인가요?"};model=FirstOfferModel()
        with (patch("ai_routes.provider",return_value=model) as factory,
              patch("ai_routes.settings",return_value={"provider":"local","ready":True,"external":False}),
              patch("ai_routes.search",side_effect=lambda *args:args[3][:1])):
            self.assertEqual(self.post(f"/versions/{version}/ask",query,self.other).status_code,404)
            factory.assert_not_called()
            with patch.object(model,"choose",wraps=model.choose) as choose:
                first=self.post(f"/versions/{version}/ask",query).json()
                self.assertFalse(first["verified_answer"])
                self.assertEqual([ref["id"] for ref in first["refs"]],[1,2])
                choose.assert_not_called()
            self.assertTrue(self.post(f"/versions/{plain}/ask",query).json()["verified_answer"])
            path=f"/versions/{version}/ocr/2/corrections"
            self.post(path,{"text":"제8조 (특칙) 변경할 금액 조건은 없다.","reason":"합성 조건 원문 대조"}).raise_for_status()
            allowed=self.post(f"/versions/{version}/ask",query).json()
            self.assertTrue(allowed["verified_answer"])
            self.assertEqual(allowed["answer"],price.split(" 제8조")[0])
            self.post(path,{"text":condition,"previous_id":1,"reason":"합성 최신 조정 조건"}).raise_for_status()
            latest=self.post(f"/versions/{version}/ask",query).json()
            self.assertFalse(latest["verified_answer"])
            self.assertEqual(next(ref for ref in latest["refs"] if ref["id"]==2)["correction_id"],2)
            self.assertTrue(self.post(f"/versions/{plain}/ask",query).json()["verified_answer"])
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(versions.c.blocks).where(versions.c.id==version)).scalar_one()[1]["text"],condition)

    def test_stated_money_kinds_use_latest_ocr_and_never_compute_missing_results(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자의 보증금 반환액은 18,000원이다."
        version = self.upload_version("stated-refund.txt",raw.encode())
        base = self.upload_version("base-not-refund.txt","구매자의 보증금은 18,000원이다.".encode())
        components = self.upload_version("components-not-total.txt","구매자의 대금은 18,000원이며 보증금은 3,000원이다.".encode())
        with transaction(self.engine) as connection:
            blocks = connection.execute(select(versions.c.blocks).where(versions.c.id==version)).scalar_one()
            blocks[0].update(source="ocr",engine="synthetic-stated-kind",page=1)
            connection.execute(versions.update().where(versions.c.id==version).values(blocks=blocks,state="parsed_ocr"))
        query={"text":"구매자의 보증금 반환금액은 얼마인가요?"}
        model=FirstOfferModel()
        with (patch("ai_routes.provider",return_value=model) as factory,
              patch("ai_routes.settings",return_value={"provider":"local","ready":True,"external":False})):
            self.assertEqual(self.post(f"/versions/{version}/ask",query,self.other).status_code,404)
            factory.assert_not_called()
            self.assertEqual(self.post(f"/versions/{version}/ask",query).json()["answer"],raw)
            with patch.object(model,"choose",wraps=model.choose) as choose:
                self.assertFalse(self.post(f"/versions/{base}/ask",query).json()["verified_answer"])
                self.assertFalse(self.post(f"/versions/{components}/ask",{"text":"구매자의 대금과 보증금의 합계는 얼마인가요?"}).json()["verified_answer"])
                choose.assert_not_called()
            path=f"/versions/{version}/ocr/1/corrections"
            self.post(path,{"text":raw.replace("반환액","총액"),"reason":"합성 금액 종류 대조"}).raise_for_status()
            self.assertFalse(self.post(f"/versions/{version}/ask",query).json()["verified_answer"])
            latest=raw.replace("반환액","반환 금액").replace("18,000","−29,000")
            self.post(path,{"text":latest,"previous_id":1,"reason":"합성 최신 반환 금액"}).raise_for_status()
            result=self.post(f"/versions/{version}/ask",query).json()
            self.assertEqual((result["answer"],result["refs"][0]["correction_id"]),(latest,2))
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(versions.c.blocks).where(versions.c.id==version)).scalar_one()[0]["text"],raw)

    def test_joint_money_date_answers_require_both_latest_fields_and_preserve_source(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자의 보증금은 18,000원이며 구매자는 2289-04-17까지 보증금을 납부한다."
        partial = "구매자는 2289-04-17까지 보증금을 납부한다."
        version = self.upload_version("joint-money-date.txt", raw.encode())
        date_version = self.upload_version("partial-money-date.txt", partial.encode())
        with transaction(self.engine) as connection:
            blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            blocks[0].update(source="ocr", engine="synthetic-joint-money-date", page=1)
            connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
        query = {"text": "구매자의 보증금 금액과 납부기한은?"}
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False})):
            self.assertEqual(self.post(f"/versions/{version}/ask", query, self.other).status_code, 404)
            factory.assert_not_called()
            self.assertEqual(self.post(f"/versions/{version}/ask", query).json()["answer"], raw)
            with patch.object(model, "choose", wraps=model.choose) as choose:
                result = self.post(f"/versions/{date_version}/ask", query).json()
                self.assertFalse(result["verified_answer"])
                self.assertIn("금액·기한·조건·예외", result["answer"])
                choose.assert_not_called()
            path = f"/versions/{version}/ocr/1/corrections"
            self.post(path, {"text": partial, "reason": "합성 금액 없는 보정"}).raise_for_status()
            self.assertFalse(self.post(f"/versions/{version}/ask", query).json()["verified_answer"])
            latest = raw.replace("18,000", "−29,000").replace("04-17", "05-19")
            self.post(path, {"text": latest, "previous_id": 1, "reason": "합성 최신 금액과 기한"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", query).json()
            self.assertEqual((result["answer"], result["refs"][0]["correction_id"]), (latest, 2))
            self.assertEqual(self.post(f"/versions/{version}/ask", {"text":"구매자의 보증금 납부기한은?"}).json()["answer"], "2289-05-19까지")
            self.assertFalse(self.post(f"/versions/{date_version}/ask", query).json()["verified_answer"])
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()[0]["text"], raw)

    def test_money_target_qualifiers_and_contrast_keep_latest_ocr_and_version_scope(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        base = "구매자의 보증금은 18,000원이다."
        qualified = "구매자의 추가 보증금은 29,000원이다."
        version = self.upload_version("qualified-money.txt", (base + "\n" + qualified).encode())
        old = self.upload_version("plain-money.txt", base.encode())
        with transaction(self.engine) as connection:
            blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            blocks[1].update(source="ocr", engine="synthetic-money-target", page=1)
            connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
        query = {"text": "구매자의 수리비 말고 추가 보증금은 얼마인가요?"}
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            self.assertEqual(self.post(f"/versions/{version}/ask", query, self.other).status_code, 404)
            factory.assert_not_called()
            first = self.post(f"/versions/{version}/ask", query).json()
            self.assertEqual((first["verified_answer"], first["answer"], first["refs"][0]["id"]), (True, qualified, 2))
            self.assertFalse(self.post(f"/versions/{old}/ask", query).json()["verified_answer"])
            path = f"/versions/{version}/ocr/2/corrections"
            self.post(path, {"text": qualified.replace("추가", "기존"), "reason": "합성 금액 수식어 대조"}).raise_for_status()
            with patch.object(model, "choose", wraps=model.choose) as choose:
                self.assertFalse(self.post(f"/versions/{version}/ask", query).json()["verified_answer"])
                choose.assert_not_called()
            latest = qualified.replace("추가 보증금", "추가보증금").replace("29,000", "−39,000")
            self.post(path, {"text": latest, "previous_id": 1, "reason": "합성 최신 추가 금액"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", query).json()
            self.assertEqual((result["answer"], result["refs"][0]["correction_id"]), (latest, 2))
            self.assertFalse(self.post(f"/versions/{old}/ask", query).json()["verified_answer"])
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()[1]["text"], qualified)

    def test_money_token_validation_applies_to_latest_ocr_without_changing_original(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자의 보증금은 $12.50이다."
        version = self.upload_version("currency-token-ocr.txt", raw.encode())
        with transaction(self.engine) as connection:
            blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            blocks[0].update(source="ocr", engine="synthetic-money-token", page=1)
            connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
        question = {"text": "구매자의 보증금은 얼마인가요?"}
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False})):
            self.assertEqual(self.post(f"/versions/{version}/ask", question).json()["answer"], raw)
            path = f"/versions/{version}/ocr/1/corrections"
            self.post(path, {"text": raw.replace("$12.50", "$12.50.75"), "reason": "합성 잘못된 소수점"}).raise_for_status()
            with patch.object(model, "choose", wraps=model.choose) as choose:
                self.assertFalse(self.post(f"/versions/{version}/ask", question).json()["verified_answer"])
                choose.assert_not_called()
            latest = "구매자의 보증금은 USD 25.75이다."
            self.post(path, {"text": latest, "previous_id": 1, "reason": "합성 최신 통화 금액"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", question).json()
            self.assertEqual((result["answer"], result["refs"][0]["correction_id"]), (latest, 2))
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()[0]["text"], raw)

    def test_money_retrieval_supplements_only_the_selected_version_and_latest_ocr(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        note = "구매자의 보증금 금액은 분류 항목이며 문서 번호는 N021이다."
        raw = "구매자의 보증금은 21,000원이다."
        version = self.upload_version("missed-money-source.txt", (note + "\n" + raw).encode())
        with transaction(self.engine) as connection:
            blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            blocks[1].update(source="ocr", engine="synthetic-retrieval", page=1)
            connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
        other_version = self.upload_version("different-version-money.txt", (note + "\n" + raw.replace("구매자", "공급자")).encode())
        question = {"text": "구매자의 보증금은 얼마인가요?"}
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            self.assertEqual(self.post(f"/versions/{version}/ask", question, self.other).status_code, 404)
            factory.assert_not_called()
            first = self.post(f"/versions/{version}/ask", question).json()
            self.assertEqual((first["verified_answer"], first["answer"], first["refs"][0]["id"]), (True, raw, 2))
            self.assertFalse(self.post(f"/versions/{other_version}/ask", question).json()["verified_answer"])
            path = f"/versions/{version}/ocr/2/corrections"
            self.post(path, {"text": raw.replace("구매자", "공급자"), "reason": "합성 주체 보정"}).raise_for_status()
            with patch.object(model, "choose", wraps=model.choose) as choose:
                self.assertFalse(self.post(f"/versions/{version}/ask", question).json()["verified_answer"])
                choose.assert_not_called()
            revised = raw.replace("21,000", "−37,000")
            self.post(path, {"text": revised, "previous_id": 1, "reason": "합성 최신 금액 보정"}).raise_for_status()
            latest = self.post(f"/versions/{version}/ask", question).json()
            self.assertEqual((latest["verified_answer"], latest["answer"], latest["refs"][0]["correction_id"]), (True, revised, 2))
            self.assertFalse(self.post(f"/versions/{other_version}/ask", question).json()["verified_answer"])
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()[1]["text"], raw)

    def test_money_claims_filter_other_owners_before_model_selection(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자의 보증금은 84,000원이다."
        plain = self.upload_version("owned-money.txt", raw.encode())
        mixed = self.upload_version("other-party-money.txt", (
            raw + "\n공급자의 보증금은 92,000원이다.\n다만 폐업한 경우 공급자의 보증금은 면제된다.").encode())
        wrong = self.upload_version("wrong-money-owner.txt", raw.replace("구매자", "공급자").encode())
        missing = self.upload_version("missing-money-owner.txt", raw.replace("구매자의 ", "").encode())
        question = {"text": "구매자의 보증금은 얼마인가요?"}
        model = FirstOfferModel()
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            self.assertEqual(self.post(f"/versions/{mixed}/ask", question, self.other).status_code, 404)
            factory.assert_not_called()
            for version in (plain, mixed):
                result = self.post(f"/versions/{version}/ask", question).json()
                self.assertTrue(result["verified_answer"])
                self.assertEqual((result["answer"], [ref["id"] for ref in result["refs"]]), (raw, [1]))
            for version in (wrong, missing):
                with patch.object(model, "choose", wraps=model.choose) as choose:
                    self.assertFalse(self.post(f"/versions/{version}/ask", question).json()["verified_answer"])
                    choose.assert_not_called()

    def test_money_claims_review_owned_conflicts_and_latest_ocr_binding(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자의 보증금은 84,000원이다."
        conflict = self.upload_version("conflicting-money.txt", (raw + "\n구매자의 보증금은 92,000원이다.").encode())
        version = self.upload_version("ocr-owned-money.txt", raw.encode())
        with transaction(self.engine) as connection:
            blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            blocks[0].update(source="ocr", engine="synthetic-money-claims", page=1)
            connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
        model = FirstOfferModel()
        question = {"text": "구매자의 보증금은 얼마인가요?"}
        with (patch("ai_routes.provider", return_value=model),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False}),
              patch("ai_routes.search", side_effect=lambda *args: args[3][:1])):
            with patch.object(model, "choose", wraps=model.choose) as choose:
                result = self.post(f"/versions/{conflict}/ask", question).json()
                self.assertFalse(result["verified_answer"])
                self.assertEqual([ref["id"] for ref in result["refs"]], [1, 2])
                self.assertIn("금액·조건·예외", result["answer"])
                self.assertNotIn("기한", result["answer"])
                choose.assert_not_called()
            path = f"/versions/{version}/ocr/1/corrections"
            self.post(path, {"text": raw.replace("구매자", "공급자"), "reason": "합성 계약 주체 대조"}).raise_for_status()
            self.assertFalse(self.post(f"/versions/{version}/ask", question).json()["verified_answer"])
            latest = raw.replace("84,000", "−92,000")
            self.post(path, {"text": latest, "previous_id": 1, "reason": "합성 최신 주체·금액 대조"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", question).json()
            self.assertEqual((result["answer"], result["refs"][0]["correction_id"]), (latest, 2))
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()[0]["text"], raw)

    def test_amount_questions_require_values_and_remain_version_and_access_scoped(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자의 보증금은 350,000원이다."
        original = self.upload_version("synthetic-deposit.txt", raw.encode())
        date_only = self.upload_version("synthetic-deposit-date.txt", "구매자는 2262-04-18까지 보증금을 납부한다.".encode())
        other = self.upload_version("synthetic-other-fee.txt", raw.replace("보증금", "수리비").encode())
        model = FirstOfferModel()
        question = {"text": "구매자의 보증금은 얼마인가요?"}
        with (patch("ai_routes.provider", return_value=model) as factory,
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False})):
            self.assertEqual(self.post(f"/versions/{original}/ask", question, self.other).status_code, 404)
            factory.assert_not_called()
            result = self.post(f"/versions/{original}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual(result["answer"], raw)
            for version in (date_only, other):
                with patch.object(model, "choose", wraps=model.choose) as choose:
                    result = self.post(f"/versions/{version}/ask", question).json()
                    self.assertFalse(result["verified_answer"])
                    choose.assert_not_called()
            self.assertTrue(self.post(f"/versions/{original}/ask", question).json()["verified_answer"])

    def test_amount_question_uses_latest_ocr_value_without_changing_the_original(self):
        class FirstOfferModel(SimulatedModel):
            def choose(self, prompt, labels):
                return "B"
        raw = "구매자는 2262-04-18까지 보증금을 납부한다."
        version = self.upload_version("synthetic-amount-ocr.txt", raw.encode())
        with transaction(self.engine) as connection:
            connection.execute(versions.update().where(versions.c.id == version).values(
                state="parsed_ocr", blocks=[{"id": 1, "text": raw, "page": 1, "box": [0, 0, 100, 20],
                                             "source": "ocr", "engine": "synthetic-amount-evidence", "language": "kor"}]))
        model = FirstOfferModel()
        question = {"text": "구매자의 보증금은 얼마인가요?"}
        with (patch("ai_routes.provider", return_value=model),
              patch("ai_routes.settings", return_value={"provider": "local", "ready": True, "external": False})):
            self.assertFalse(self.post(f"/versions/{version}/ask", question).json()["verified_answer"])
            amended = "구매자의 보증금은 −350,000원이다."
            path = f"/versions/{version}/ocr/1/corrections"
            self.post(path, {"text": amended, "reason": "합성 금액 원문 대조"}).raise_for_status()
            result = self.post(f"/versions/{version}/ask", question).json()
            self.assertTrue(result["verified_answer"])
            self.assertEqual((result["answer"], result["refs"][0]["correction_id"]), (amended, 1))
            self.post(path, {"text": amended.replace("보증금", "수리비"), "previous_id": 1,
                             "reason": "합성 비용 항목 대조"}).raise_for_status()
            with patch.object(model, "choose", wraps=model.choose) as choose:
                result = self.post(f"/versions/{version}/ask", question).json()
                self.assertFalse(result["verified_answer"])
                self.assertEqual(result["refs"][0]["correction_id"], 2)
                choose.assert_not_called()
            with self.engine.connect() as connection:
                original = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
            self.assertEqual(original[0]["text"], raw)

    def test_invalid_span_batch_retries_each_paragraph(self):
        class SingleParagraphModel(SimulatedModel):
            def generate(self, prompt):
                blocks = json.loads(prompt.rsplit("\n", 1)[1])
                if len(blocks) > 1:
                    return "잘못된 묶음 응답"
                if blocks[0]["id"] != 1:
                    return '{"obligations":[]}'
                result = json.loads(super().generate(prompt))
                result["obligations"][0]["action"] = "대금을 지급한다."
                return json.dumps(result, ensure_ascii=False)

        version = self.upload_version("retry-spans.txt", (self.raw + "\n인수증 사본은 목록에 표시한다.").encode())
        options = {"provider": "local", "ready": True, "external": False}
        with patch.dict(os.environ, AI_EXTRACTION_MODE="spans"), patch(
                "ai_routes.provider", return_value=SingleParagraphModel()), patch(
                "ai_routes.settings", return_value=options):
            result = self.post(f"/versions/{version}/analyze", {})
        self.assertEqual(result.status_code, 200, result.text)
        detail = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertEqual(detail["job"]["details"]["issue_count"], 0)
        self.assertEqual(detail["job"]["details"]["retry_batches"], 1)
        self.assertEqual(detail["job"]["details"]["recovered_batches"], 1)
        obligation, = detail["obligations"]
        self.assertEqual(obligation["data"]["refs"][0]["quote"], self.raw)
        self.assertTrue(obligation["data"]["prompt"].endswith("-retry1"))

        many = "\n".join(f"가상 조항 {index}에는 첨부물 목록을 기록한다." for index in range(18))
        limited = self.upload_version("bounded-retry.txt", many.encode())
        with patch.dict(os.environ, AI_EXTRACTION_MODE="spans"), patch(
                "ai_routes.provider", return_value=SingleParagraphModel()), patch(
                "ai_routes.settings", return_value=options):
            self.assertEqual(self.post(f"/versions/{limited}/analyze", {}).status_code, 502)
        failed = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]["job"]
        self.assertEqual(failed["details"]["retry_batches"], 8)
        self.assertEqual(failed["details"]["recovered_batches"], 0)
        self.assertEqual(failed["details"]["issue_count"], 9)

    def test_unquoted_model_exception_is_rejected_for_span_extraction(self):
        class UnfoundedException(SimulatedModel):
            def generate(self, prompt):
                response = json.loads(super().generate(prompt))
                response["obligations"][0]["action"] = "대금을 지급한다."
                response["obligations"][0]["exception"] = "가상으로 지어낸 예외"
                return json.dumps(response, ensure_ascii=False)

        with patch.dict(os.environ, AI_EXTRACTION_MODE="spans"), patch(
                "ai_routes.provider", return_value=UnfoundedException()), patch(
                "ai_routes.settings", return_value={"provider":"local", "ready":True, "external":False}):
            result = self.post(f"/versions/{self.version}/analyze", {})
        self.assertEqual(result.status_code, 502)
        item, = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"]
        self.assertEqual(item["obligations"], [])
        self.assertEqual(item["job"]["details"]["issues"][0]["stage"], "evidence")

    def test_local_model_defaults_to_verbatim_span_extraction(self):
        class SpanModel(SimulatedModel):
            def generate(self, prompt):
                self.prompt = prompt
                return json.dumps({"obligations": [{"party": "구매자", "action": "대금을 지급한다.",
                    "deadline_text": "2032-02-29까지", "refs": [{"id": 1, "quote": self.raw}]}]}, ensure_ascii=False)
        model = SpanModel()
        model.raw = self.raw
        with patch.dict(os.environ, AI_LOCAL_MODEL="configured-local-model", AI_EXTRACTION_MODE=""), patch(
                "ai_routes.provider", return_value=model):
            result = self.post(f"/versions/{self.version}/analyze", {})
        self.assertEqual(result.status_code, 200, result.text)
        item = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertIn("spans", item["job"]["details"]["prompt"])
        self.assertIn("원문에 있는 글자 그대로 복사", model.prompt)
        self.assertEqual(item["obligations"][0]["data"]["rule"]["date"], "2032-02-29")

    def test_explicit_json_extraction_remains_available_for_local_models(self):
        with patch.dict(os.environ, AI_LOCAL_MODEL="configured-local-model", AI_EXTRACTION_MODE="json"), patch(
                "ai_routes.provider", return_value=SimulatedModel()):
            result = self.post(f"/versions/{self.version}/analyze", {})
        self.assertEqual(result.status_code, 200, result.text)
        item = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertNotIn("spans", item["job"]["details"]["prompt"])

    def test_invalid_extraction_mode_is_rejected_before_model_or_job_creation(self):
        with patch.dict(os.environ, AI_EXTRACTION_MODE="invalid-mode"), patch("ai_routes.provider") as factory:
            for background in (False, True):
                with self.subTest(background=background):
                    result = self.post(f"/versions/{self.version}/analyze", {"background": background})
                    self.assertEqual(result.status_code, 503, result.text)
                    self.assertIn("AI_EXTRACTION_MODE", result.json()["detail"])
                    factory.assert_not_called()
        item = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertIsNone(item["job"])

    def test_no_model_and_no_external_consent(self):
        path = f"/versions/{self.version}/analyze"
        self.assertEqual(self.post(path,{}).status_code,503)
        with patch.dict(os.environ,AI_ALLOW_OPENAI="1",OPENAI_API_KEY="fake-not-used"):
            self.assertEqual(self.post(path,{}).status_code,403)
            result = self.post(f"/versions/{self.version}/ask", {"text": "대금"})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["mode"], "keyword")

    def test_chunked_upload_limit(self):
        def stream():
            for _ in range(3):
                yield b"x" * (4 * 1024 * 1024)
        result = self.client.post("/api/contracts", headers=self.owner, content=stream())
        self.assertEqual(result.status_code, 413)

    def test_concurrent_manual_registration_is_idempotent(self):
        route = f"/versions/{self.version}/obligations"
        headers = {**self.owner,"Idempotency-Key":"test-registration-key-original"}
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(self.post, route, self.base, headers) for _ in range(4)]
            responses = [future.result(timeout=10) for future in futures]
        self.assertTrue(all(r.status_code == 200 for r in responses))
        self.assertEqual(len({response.json()["id"] for response in responses}), 1)
        changed = self.post(route, {**self.base,"action":"다른 의무"}, headers)
        self.assertEqual(changed.status_code, 409)
        doc = self.client.get(f"/api/contracts/{self.contract}",headers=self.owner).json()["versions"][0]
        self.assertEqual(len(doc["obligations"]),1)

    def test_analysis_recovers_unpublished_checkpoint_with_partial_result(self):
        raw = self.raw + "\n이 문장은 참고 사항이다.\n정기 점검이 권장된다.\n그 밖의 조항은 별표를 확인한다."
        version = self.upload_version("partial.txt", raw.encode())
        path = f"/versions/{version}/analyze"
        from unittest.mock import Mock
        model = Mock(spec=SimulatedModel, wraps=SimulatedModel())
        model.name = "mock-partial"
        model.generate.side_effect = [SimulatedModel().generate(""), "malformed!"]
        with patch("ai_routes.provider", return_value=model):
            self.assertEqual(self.post(path, {}).status_code, 200)
            with transaction(self.engine) as connection:
                details = connection.scalar(select(jobs.c.details).where(jobs.c.version_id == version))
                running_details = {key: details[key] for key in ("model", "prompt", "model_key")}
                connection.execute(jobs.update().where(jobs.c.version_id == version)
                                   .values(state="running", details=running_details))
                connection.execute(obligations.delete().where(obligations.c.version_id == version))
            self.assertEqual(self.post(path, {}).status_code, 200)
            self.assertEqual(model.generate.call_count, 2)
        document = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertEqual(document["job"]["details"]["issues"][0]["blocks"], [4])
        item, = document["obligations"]
        self.assertEqual(self.post(f"/obligations/{item['id']}/review",
                                   {"state":"approved","revision":1,"note":"원문 검토"}).status_code, 200)
        finish = f"/versions/{version}/finish-review"
        self.assertEqual(self.post(finish, {}).status_code, 409)
        self.assertEqual(self.post(finish, {"acknowledge_partial": True}).json()["state"], "finished")

    def test_background_analysis_persists_state_and_deduplicates(self):
        started, release = Event(), Event()
        class SlowModel(SimulatedModel):
            def generate(self, prompt):
                started.set()
                if not release.wait(10):
                    raise RuntimeError("Test inference was not released")
                return super().generate(prompt)
        query = f"/versions/{self.version}"
        with patch("ai_routes.provider", return_value=SlowModel()), ThreadPoolExecutor(max_workers=1) as pool:
            request = pool.submit(self.post, query + "/analyze", {"background":True})
            try:
                self.assertTrue(started.wait(8))
                status = self.client.get("/api"+query+"/analysis-status", headers=self.owner)
                self.assertEqual(status.json()["job"]["state"], "running")
                self.assertTrue(status.json()["active"])
                forbidden = self.client.get("/api"+query+"/analysis-status", headers=self.other)
                self.assertEqual(forbidden.status_code, 404)
                duplicate = self.post(query+"/analyze", {"background": True})
                self.assertEqual(duplicate.json(), {"state":"running","active":True})
            finally:
                release.set()
            self.assertEqual(request.result(timeout=10).status_code, 202)
        status = self.client.get("/api"+query+"/analysis-status", headers=self.owner).json()
        self.assertEqual(status["job"]["state"], "waiting")
        self.assertFalse(status["active"])

    def upload_version(self, filename, raw):
        response = self.client.post(f"/api/contracts/{self.contract}/versions", headers=self.owner,
                                    files={"file": (filename, raw)})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["version"]

    def make_approved(self, version, payload):
        created = self.post(f"/versions/{version}/obligations", payload)
        self.assertEqual(created.status_code, 200, created.text)
        identifier = created.json()["id"]
        result = self.post(f"/obligations/{identifier}/review",
                           {"state": "approved", "revision": 1, "note": "원문과 일치함",
                            "confirm_clause_qualifiers": True})
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def test_recurring_evidence_is_atomic_and_scoped(self):
        raw = "가상 대행업체는 2031-12-31부터 매월 세 차례 비용 보고서를 제출한다."
        version = self.upload_version("recurring.txt", raw.encode())
        item = self.make_approved(version, {
            **self.base, "refs": [{"id": 1, "quote": raw}],
            "rule": {"kind": "monthly", "start": "2031-12-31", "count": 3, "short_month": "last"},
        })
        identifier = item["id"]
        progress = {"state": "done", "revision": item["revision"], "note": "1월 보고서 제출"}
        per_date = {"occurrence": "2032-01-31", **progress}
        self.assertEqual(self.post(f"/obligations/{identifier}/progress", {**progress, "evidence": "번호"}).status_code, 422)
        path = f"/api/obligations/{identifier}/progress-with-file"
        evidence = "가상 회차 처리 확인서".encode()
        self.assertEqual(self.client.post(path, headers=self.owner, data={"info": json.dumps(per_date)},
            files={"file": ("fake.pdf", b"not pdf")}).status_code, 422)
        results = [self.client.post(path, headers=self.owner, data={"info": json.dumps(per_date)},
            files={"file": ("제출.txt", evidence)}) for _ in range(2)]
        for result in results:
            self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(results[0].json(), results[1].json())
        saved = results[0].json()
        attachment = saved["history"][-1]["attachment"]
        download = f"/api/obligations/{identifier}/evidence/{attachment['id']}"
        self.assertEqual(self.client.get(download, headers=self.other).status_code, 404)
        proof = self.client.get(download, headers=self.owner)
        self.assertEqual(proof.content, evidence)
        self.assertIn("attachment", proof.headers["Content-Disposition"])
        agenda = self.client.get("/api/agenda", headers=self.owner).json()
        self.assertEqual({row["date"]: row["progress"] for row in agenda},
                         {"2031-12-31": "todo", "2032-01-31": "done", "2032-02-29": "todo"})
        exported = self.client.get("/api/agenda.ics", headers=self.owner).text
        self.assertNotIn("20320131", exported)
        self.assertIn("20320229", exported)
        reopen = self.post(f"/obligations/{identifier}/progress", {
            **per_date, "state": "doing", "revision": saved["revision"], "note": "추가 검증"})
        self.assertEqual(reopen.status_code, 200)
        self.assertEqual(self.client.get(download, headers=self.owner).content, evidence)

    def test_replace_and_retire_preserve_old_record(self):
        old = self.make_approved(self.version, self.base)
        raw = "구매자는 2032-03-07까지 대금을 지급한다."
        version = self.upload_version("replacement.txt", raw.encode())
        uncertain = self.post(f"/versions/{version}/obligations", {**self.base,
            "action":"갱신 대금 검토", "exception":"면제 기준 확인 필요", "refs":[{"id":1,"quote":raw}],
            "previous_id":old["id"], "rule":{"kind":"fixed","date":"2032-03-07"}})
        uncertain.raise_for_status()
        blocked = self.post(f"/obligations/{uncertain.json()['id']}/review", {
            "revision":1, "state":"approved", "replace_previous":True, "note":"검토 중",
            "confirm_clause_qualifiers":True,
        })
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual([row["date"] for row in self.client.get("/api/agenda", headers=self.owner).json()],
                         ["2032-02-29"])
        new = self.post(f"/versions/{version}/obligations", {**self.base,
            "refs": [{"id": 1, "quote": raw}], "previous_id": old["id"],
            "rule": {"kind": "fixed", "date": "2032-03-07"}}).json()["id"]
        payload = {"revision": 1, "state": "approved", "replace_previous": True, "note": "갱신 합의 대조"}
        for _ in range(2):
            result = self.post(f"/obligations/{new}/review", payload)
            self.assertEqual(result.status_code, 200, result.text)
        details = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()
        old_row = next(row for v in details["versions"] for row in v["obligations"] if row["id"] == old["id"])
        self.assertEqual(old_row["state"], "superseded")
        self.assertEqual(old_row["schedule"]["dates"], ["2032-02-29"])
        self.assertEqual(old_row["history"][-1]["replacement_id"], new)
        self.assertEqual([row["date"] for row in self.client.get("/api/agenda", headers=self.owner).json()],
                         ["2032-03-07"])
        retired = self.post(f"/obligations/{new}/review", {"revision": 2, "state": "retired", "note": "종료 확인"})
        self.assertEqual(retired.status_code, 200, retired.text)
        self.assertEqual(retired.json()["schedule"]["dates"], ["2032-03-07"])
        self.assertEqual(self.client.get("/api/agenda", headers=self.owner).json(), [])

    def test_version_diff_keeps_duplicate_clause_positions(self):
        version = self.upload_version("repeat.txt", (self.raw + "\n" + self.raw).encode())
        path = f"/api/versions/{version}/comparison"
        self.assertEqual(self.client.get(path, headers=self.other).status_code, 404)
        result = self.client.get(path, headers=self.owner).json()
        self.assertEqual(result["previous"]["id"], self.version)
        self.assertEqual([(op["kind"], op["after"][0]["id"]) for op in result["ops"]], [("added", 2)])

    def test_calendar_revision_impact_requires_reapproval(self):
        with transaction(self.engine) as connection:
            create_user(connection, "admin", "secret", "admin")
        admin = self.auth("admin")
        route = "/admin/calendars"
        definition = {"name":"업무 달력", "weekend":[5,6], "holidays":[]}
        self.assertEqual(self.post(route, definition).status_code, 403)
        created = self.post(route, definition, admin)
        self.assertEqual(created.status_code, 200, created.text)
        first = created.json()
        raw = "정산팀은 접수일 다음 날부터 2영업일 이내에 자료를 전달한다."
        version = self.upload_version("calendar.txt", raw.encode())
        payload = {"action":"정산 자료 전달","events":{"접수":"2032-03-01"},"refs":[{"id":1,"quote":raw}],
                   "calendar_id":first["id"],"rule":{"kind":"relative","event":"접수","days":2,
                         "inclusive":False,"unit":"business","adjust":"none"}}
        item = self.make_approved(version, payload)
        self.assertEqual(item["schedule"]["dates"], ["2032-03-03"])
        new = self.post(route, {**definition,"holidays":["2032-03-02"],"previous_id":first["id"]}, admin)
        self.assertEqual(new.status_code, 200, new.text)
        self.assertEqual(new.json()["revision"], 2)
        self.assertEqual(self.post(route, {**definition,"previous_id":first["id"]}, admin).status_code, 409)
        impact = self.client.get(f"/api/admin/calendars/{new.json()['id']}/impact", headers=admin).json()
        self.assertEqual([(entry["before"],entry["after"]) for entry in impact["items"]], [(["2032-03-03"],["2032-03-04"])])
        selected = self.client.put(f"/api/obligations/{item['id']}", headers=self.owner,
            json={**payload,"revision":item["revision"],"calendar_id":new.json()["id"]})
        self.assertEqual(selected.status_code, 200, selected.text)
        self.assertEqual(self.client.get("/api/agenda", headers=self.owner).json()[0]["date"], "2032-03-03")
        approved = self.post(f"/obligations/{item['id']}/review",
            {"state":"approved","revision":selected.json()["revision"],"note":"새 공휴일 대조"})
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["schedule"]["dates"], ["2032-03-04"])

    def test_review_queue_reports_unresolved_approved_items(self):
        queued = self.make_approved(self.version, {"action":"증표 전달",
            "refs":[{"id":1,"quote":self.raw}], "condition":"물리 검수 완료"})
        candidate = self.post(f"/versions/{self.version}/obligations", self.base).json()["id"]
        result = self.client.get("/api/review-queue", headers=self.owner)
        self.assertEqual(result.status_code, 200, result.text)
        by_id = {row["id"]:row for row in result.json()}
        self.assertIn("기한 미정", by_id[queued["id"]]["reasons"])
        self.assertIn("조건 충족 확인 필요", by_id[queued["id"]]["reasons"])
        self.assertEqual(by_id[queued["id"]]["review_types"], ["deadline", "qualifier"])
        self.assertIn("의무 주체 확인", by_id[queued["id"]]["reasons"])
        self.assertIn("승인 대기", by_id[candidate]["reasons"])
        self.assertEqual(by_id[candidate]["review_types"], [])
        self.assertEqual(self.client.get("/api/review-queue", headers=self.other).json(), [])
        question = {"text": "기한 미정인 의무는?"}
        ask = f"/versions/{self.version}/ask"
        pending, = self.post(ask, question).json()["items"]
        self.assertEqual(pending["action"], "증표 전달")
        self.assertEqual(pending["refs"][0]["quote"], self.raw)
        self.assertEqual(self.post(ask, question, self.other).status_code, 404)

    def test_qualifier_marker_outside_quote_requires_audited_review(self):
        raw = self.raw + " 다만 면제 대상은 지급 의무에서 제외한다."
        version = self.upload_version("exceptions.txt", raw.encode())
        draft = self.post(f"/versions/{version}/obligations", self.base)
        draft.raise_for_status()
        item = draft.json()["id"]
        reasons = self.client.get("/api/review-queue", headers=self.owner).json()
        entry, = [row for row in reasons if row["id"] == item]
        self.assertIn("인용 문단의 조건·예외 표현 확인", entry["reasons"])
        path = f"/obligations/{item}/review"
        approval = {"state": "approved", "revision": 1, "note": "면제 대상 적용 여부 확인"}
        self.assertEqual(self.post(path, approval).status_code, 409)
        approval["confirm_clause_qualifiers"] = True
        for _ in range(2):
            result = self.post(path, approval)
            result.raise_for_status()
            self.assertTrue(result.json()["history"][-1]["clause_qualifiers_checked"])
            self.assertEqual(result.json()["revision"], 2)

    def test_cross_article_qualifiers_are_version_scoped_and_linkable(self):
        payment = "제4조 (지급) 구매자는 2032-02-29까지 대금을 지급한다. 제9조의2를 따른다."
        reverse = "제8조 (면제) 제4조에도 불구하고 면제 대상은 지급 의무에서 제외한다."
        forward = "보류 통지를 받은 경우에만 지급 일정을 다시 확인한다."
        raw = "\n".join((payment, "제7조 (기타) 보존 요청 시 제외한다.", reverse,
                         "제9조의2 (보류)", forward, "제10조 (기타) 제14조에만 적용한다."))
        version = self.upload_version("cross.txt", raw.encode())
        draft = {**self.base, "refs": [{"id": 1, "quote": payment}]}
        item = self.post(f"/versions/{version}/obligations", draft)
        item.raise_for_status()
        identifier = item.json()["id"]
        detail_url = f"/api/contracts/{self.contract}"
        detail = self.client.get(detail_url, headers=self.owner).json()["versions"][0]["obligations"][0]
        self.assertEqual([candidate["id"] for candidate in detail["clause_candidates"]], [3, 5])
        self.assertEqual(self.client.get(detail_url, headers=self.other).status_code, 404)
        queue = self.client.get("/api/review-queue", headers=self.owner).json()
        self.assertIn("다른 조항의 조건·예외 후보 2건", queue[0]["reasons"])
        approve = f"/obligations/{identifier}/review"
        self.assertEqual(self.post(approve, {"state": "approved", "revision": 1, "note": "확인"}).status_code, 409)
        save = self.client.put(f"/api/obligations/{identifier}", headers=self.owner, json={
            **draft, "revision": 1, "refs": [*draft["refs"], {"id": 3, "quote": reverse}, {"id": 5, "quote": forward}],
        })
        save.raise_for_status()
        approved = self.post(approve, {"state": "approved", "revision": 2, "note": "제8조 및 제9조의2 확인",
                                       "confirm_clause_qualifiers": True})
        approved.raise_for_status()
        self.assertEqual([ref["id"] for ref in approved.json()["data"]["refs"]], [1, 3, 5])
        separate = self.post(f"/versions/{version}/obligations", {**draft, "action": "별도 지급"})
        separate.raise_for_status()
        skipped = self.post(f"/obligations/{separate.json()['id']}/review", {
            "state": "approved", "revision": 1, "note": "별도 지급에는 제8조와 제9조의2를 적용하지 않음",
            "confirm_clause_qualifiers": True,
        })
        skipped.raise_for_status()
        self.assertEqual(skipped.json()["history"][-1]["unlinked_clause_candidates"], [3, 5])
        next_version = self.upload_version("cross-v2.txt", payment.encode())
        self.post(f"/versions/{next_version}/obligations", draft).raise_for_status()
        latest = self.client.get(detail_url, headers=self.owner).json()["versions"][0]["obligations"][0]
        self.assertEqual(latest["clause_candidates"], [])

        # OCR blocks arrive after embedded-text blocks even when their pages come first.
        mixed = ClauseLinks([
            {"id": 1, "page": 1, "box": [0, 12, 100, 30], "text": payment},
            {"id": 2, "page": 3, "box": [0, 12, 100, 30], "text": forward},
            {"id": 3, "page": 2, "box": [0, 12, 100, 30], "text": "제9조의2 (보류)"},
        ])
        self.assertEqual([candidate["id"] for candidate in mixed.candidates(draft["refs"])], [2])

    def test_implicit_clause_candidates_require_review_and_remain_version_scoped(self):
        payment = "제3조 (정산) 구매자는 2032-02-29까지 대금을 지급한다."
        condition = "제9조 (지급 보류) 구매자는 검수 미완료 시 대금 지급을 보류한다."
        unrelated = "제12조 (다른 당사자) 공급자는 검수 미완료 시 대금 지급을 보류한다."
        version = self.upload_version("implicit.txt", "\n".join((payment, condition, unrelated)).encode())
        payload = {**self.base, "refs": [{"id": 1, "quote": payment}]}
        created = self.post(f"/versions/{version}/obligations", payload)
        created.raise_for_status()
        identifier = created.json()["id"]
        detail_url = f"/api/contracts/{self.contract}"
        item = self.client.get(detail_url, headers=self.owner).json()["versions"][0]["obligations"][0]
        self.assertEqual([(entry["id"], entry["kind"]) for entry in item["clause_candidates"]], [(2, "topic")])
        self.assertEqual([ref["id"] for ref in item["data"]["refs"]], [1])
        self.assertEqual(item["data"]["condition"], "")
        self.assertEqual(item["schedule"], {})
        self.assertEqual(self.client.get(detail_url, headers=self.other).status_code, 404)
        queued = next(entry for entry in self.client.get("/api/review-queue", headers=self.owner).json()
                      if entry["id"] == identifier)
        self.assertIn("명시적 참조 없는 조건·예외 후보 1건", queued["reasons"])
        review = f"/obligations/{identifier}/review"
        approval = {"state": "approved", "revision": 1, "note": "검수 완료 상태를 따로 확인함"}
        self.assertEqual(self.post(review, approval).status_code, 409)
        approved = self.post(review, {**approval, "confirm_clause_qualifiers": True})
        approved.raise_for_status()
        audit = approved.json()["history"][-1]
        self.assertEqual(audit["unlinked_clause_candidates"], [2])
        self.assertEqual(audit["unlinked_clause_candidate_details"], item["clause_candidates"])
        self.assertEqual(approved.json()["data"]["refs"], item["data"]["refs"])

        linked = self.post(f"/versions/{version}/obligations", {**payload, "action": "별도 정산 검토"})
        linked.raise_for_status()
        linked_id = linked.json()["id"]
        saved = self.client.put(f"/api/obligations/{linked_id}", headers=self.owner, json={
            **payload, "action": "별도 정산 검토", "revision": 1,
            "refs": [*payload["refs"], {"id": 2, "quote": condition}],
        })
        saved.raise_for_status()
        item = next(entry for entry in self.client.get(detail_url, headers=self.owner).json()["versions"][0]["obligations"]
                    if entry["id"] == linked_id)
        self.assertEqual(item["clause_candidates"], [])
        self.assertEqual([ref["id"] for ref in item["data"]["refs"]], [1, 2])

        next_version = self.upload_version("implicit-v2.txt", payment.encode())
        self.post(f"/versions/{next_version}/obligations", payload).raise_for_status()
        latest = self.client.get(detail_url, headers=self.owner).json()["versions"][0]["obligations"][0]
        self.assertEqual(latest["clause_candidates"], [])

    def test_named_clause_references_require_an_unambiguous_title(self):
        lines = [
            "제4조 (대금 지급) 구매자는 대금을 지급한다. 「지급 보류」에 따른다.",
            "【지급 보류】",
            "검수 결과가 확인된 경우에만 대금을 지급한다.",
            "제8조 (입금 제외) ‘대금 지급’에도 불구하고 면제 대상은 제외한다.",
            "제9조 (동일 제목) 반환이 예외다.",
            "제10조 (동일 제목) 수리가 예외다.",
            "제11조 (일반) ‘동일 제목’을 적용한다.",
            "제12조 (무관) ‘지급 보류’라는 표현을 문서에 기록한다.",
        ]
        blocks, _ = parse("named.txt", "\n".join(lines).encode())
        links = ClauseLinks(blocks)
        self.assertEqual([item["id"] for item in links.candidates([{"id": 1}])], [3, 4])
        self.assertEqual(links.candidates([{"id": 7}]), [])
        self.assertEqual(links.candidates([{"id": 8}]), [])
        version = self.upload_version("named.txt", "\n".join(lines).encode())
        response = self.post(f"/versions/{version}/obligations",
                             {"action": "동일 제목 적용 검토", "refs": [{"id": 7, "quote": lines[6]}]})
        response.raise_for_status()
        entry = next(row for row in self.client.get("/api/review-queue", headers=self.owner).json()
                     if row["id"] == response.json()["id"])
        self.assertIn("제목 중복으로 원문 대조 필요 · 「동일 제목」", entry["reasons"])
        self.assertEqual(entry["review_types"], ["qualifier", "deadline"])
        self.assertEqual(self.post(f"/obligations/{response.json()['id']}/review",
                                   {"state": "approved", "revision": 1, "note": "확인 전"}).status_code, 409)
        plain = "\n".join((
            "제1조（정산 지침） 구매자는 지급한다. ‘반품 조정’에서 규정한 경우를 따른다.",
            "제2조. 반품 조정",
            "구매자 과실이 확인된 경우에는 지급을 조정한다.",
        ))
        formatted, _ = parse("plain.txt", plain.encode())
        self.assertEqual([item["id"] for item in ClauseLinks(formatted).candidates([{"id": 1}])], [3])

    def test_exception_review_controls_publication_and_keeps_occurrence_history(self):
        raw = "운영사는 2032-01-31부터 매월 보고한다. 다만 면제 대상은 제외한다."
        version = self.upload_version("exception-recurring.txt", raw.encode())
        payload = {"party": "운영사", "action": "매월 보고", "exception": "면제 대상은 제외한다.",
                   "rule": {"kind": "monthly", "start": "2032-01-31", "count": 2, "short_month": "last"},
                   "refs": [{"id": 1, "quote": raw}]}
        route = f"/versions/{version}/obligations"
        preview = self.post(route + "/preview", payload)
        preview.raise_for_status()
        self.assertEqual(preview.json()["explanation"], "예외 적용 여부 확인 필요")
        created = self.post(route, {**payload, "exception_status": "not_applicable"})
        created.raise_for_status()
        path = f"/obligations/{created.json()['id']}"
        approve = {"state": "approved", "note": "원문 대조", "confirm_clause_qualifiers": True}
        result = self.post(path + "/review", {**approve, "revision": 1})
        result.raise_for_status()
        result = self.post(path + "/progress", {"state": "done", "revision": result.json()["revision"],
                           "occurrence": "2032-01-31", "note": "보고 확인", "evidence": "가상 전표"})
        result.raise_for_status()
        for status in ("applies", "not_applicable"):
            revised = self.client.put("/api" + path, headers=self.owner, json={
                **payload, "revision": result.json()["revision"], "exception_status": status})
            revised.raise_for_status()
            before = self.client.get("/api/agenda", headers=self.owner).json()
            self.assertEqual(bool(before[0]["date"]), status == "applies")
            result = self.post(path + "/review", {**approve, "revision": revised.json()["revision"]})
            result.raise_for_status()
            schedule = result.json()["schedule"]
            if status == "applies":
                self.assertEqual(schedule["dates"], [])
                self.assertEqual(schedule["explanation"], "예외 적용으로 일정 미등록")
                entry, = self.client.get("/api/agenda", headers=self.owner).json()
                self.assertEqual(entry["status"], "예외로 일정 제외")
                self.assertNotIn("DTSTART", self.client.get("/api/agenda.ics", headers=self.owner).text)
                ask = f"/versions/{version}/ask"
                exclusions, = self.post(ask, {"text": "예외로 일정에서 제외된 의무는?"}).json()["items"]
                self.assertEqual(exclusions["reason"], schedule["explanation"])
                self.assertEqual(exclusions["refs"][0]["quote"], raw)
                self.assertEqual(self.post(ask, {"text": "기한 미정인 의무는?"}).json()["items"], [])
        self.assertEqual(schedule["occurrences"], {"2032-01-31": "done", "2032-02-29": "todo"})

    def test_timezone_and_compound_events(self):
        raw = "운영자는 2032-02-29 22:30 UTC까지 접근 내역을 전달한다."
        version = self.upload_version("utc.txt", raw.encode())
        target = {"action":"접근 내역 전달","refs":[{"id":1,"quote":raw}],
                  "rule":{"kind":"fixed","date":"2032-02-29","local_time":"22:30","time_zone":"UTC"}}
        bad = self.post(f"/versions/{version}/obligations", {**target,"rule":{**target["rule"],"time_zone":"Asia/Seoul"}})
        self.assertEqual(bad.status_code, 422)
        timed = self.make_approved(version, target)
        self.assertEqual(timed["schedule"]["dates"], ["2032-03-01"])
        self.assertEqual(timed["schedule"]["local_time"], "07:30")
        self.assertIn("DTSTART:20320229T223000Z", self.client.get("/api/agenda.ics", headers=self.owner).text)
        winter = "2032-11-07 01:30 뉴욕 시간에 보고한다."
        version = self.upload_version("fold.txt", winter.encode())
        ambiguous = self.post(f"/versions/{version}/obligations", {**target,"refs":[{"id":1,"quote":winter}],
                             "rule":{"kind":"fixed","date":"2032-11-07","local_time":"01:30","time_zone":"America/New_York"}})
        self.assertEqual(ambiguous.status_code, 422)
        basis = "검수와 입고가 모두 완료된 날 중 더 늦은 날의 다음 날에 정산한다."
        version = self.upload_version("compound.txt", basis.encode())
        relative = {"action":"정산","refs":[{"id":1,"quote":basis}], "events":{"검수":"2032-03-03"},
                    "rule":{"kind":"relative","event_policy":"all_latest","event_options":["검수","입고"],
                            "days":1,"unit":"calendar","inclusive":False,"adjust":"none"}}
        pending = self.make_approved(version, relative)
        self.assertEqual(pending["schedule"]["dates"], [])
        relative["events"]["입고"] = "2032-03-07"
        later = self.make_approved(version, relative)
        self.assertEqual(later["schedule"]["dates"], ["2032-03-08"])

    def test_unrepresentable_seoul_time_is_rejected_before_publication(self):
        from api import Draft, plan
        raw = "가상 운영자는 9999-12-31 23:00 UTC까지 목록을 제출한다."
        version = self.upload_version("date-boundary.txt", raw.encode())
        target = {"action": "목록 제출", "refs": [{"id": 1, "quote": raw}],
                  "rule": {"kind": "fixed", "date": "9999-12-31", "local_time": "23:00", "time_zone": "UTC"}}
        route = f"/versions/{version}/obligations"
        self.assertEqual(self.post(route, target).status_code, 422)
        self.assertEqual(self.post(route + "/preview", target).status_code, 422)
        with self.assertRaisesRegex(ValueError, "지원.*날짜 범위"):
            plan(Draft.model_validate(target).model_dump(mode="json"))
        current = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertEqual(current["obligations"], [])
        earlier = raw.replace("9999-12-31", "9999-12-30")
        version = self.upload_version("valid-boundary.txt", earlier.encode())
        valid = self.make_approved(version, {**target, "refs": [{"id": 1, "quote": earlier}],
            "rule": {**target["rule"], "date": "9999-12-30"}})
        self.assertEqual(valid["schedule"]["dates"], ["9999-12-31"])
        self.assertEqual(valid["schedule"]["local_time"], "08:00")

    @unittest.skipUnless(os.getenv("CONTRACT_TEST_POSTGRES_URL"), "격리된 PostgreSQL 필요")
    def test_sqlite_upgrade_transfer_preserves_records(self):
        from transfer import sqlite_to_postgres

        folder = Path(self.directory.name)
        sqlite_path = folder / "이전 계약.sqlite"
        sqlite_url = f"sqlite:///{sqlite_path.as_posix()}"
        target = self.postgres_schema(os.environ["CONTRACT_TEST_POSTGRES_URL"])
        with patch.dict(os.environ, DATABASE_URL=sqlite_url):
            command.upgrade(Config("alembic.ini"), "0001")
        origin = configure(sqlite_url)
        self.addCleanup(origin.dispose)
        with transaction(origin) as connection:
            seed(connection)
            raw = connection.scalar(select(versions.c.raw).where(versions.c.id == 1))
        with patch.dict(os.environ, DATABASE_URL=sqlite_url):
            command.upgrade(Config("alembic.ini"), "head")
        with transaction(origin) as connection:
            connection.execute(evidence_files.insert().values(
                obligation_id=1, filename="샘플.txt", sha="example", raw=b"sample", created="2026-11-23"))
        with patch.dict(os.environ, DATABASE_URL=target):
            command.upgrade(Config("alembic.ini"), "head")
        database = configure(target)
        self.addCleanup(database.dispose)
        counts = sqlite_to_postgres(sqlite_path, database)
        self.assertEqual(counts["rows"]["versions"], 9)
        with database.connect() as connection:
            self.assertEqual(connection.scalar(select(versions.c.raw).where(versions.c.id == 1)), raw)
            self.assertEqual(connection.scalar(select(evidence_files.c.raw)), b"sample")
            self.assertIsNone(connection.scalar(select(sessions.c.id)))
        with self.assertRaises(ValueError):
            sqlite_to_postgres(sqlite_path, database)
        with TestClient(create_app(database)) as app:
            login = app.post("/api/login", json={"name":"reviewer","password":"Demo-Contract-2026!"})
            prep = {"Authorization":"Bearer " + login.json()["token"]}
            created = app.post("/api/contracts", headers=prep,data={"info":json.dumps({"title":"새 가상 계약"})},
                               files={"file":("new.txt",self.raw.encode())})
            self.assertEqual(created.status_code, 200, created.text)
            self.assertEqual(created.json(), {"id": 9, "version": 10})

    @unittest.skipUnless(os.getenv("CONTRACT_TEST_POSTGRES_URL"), "격리된 PostgreSQL 필요")
    def test_transfer_preserves_ocr_confirmation_and_replacement_retries(self):
        import hashlib
        from transfer import sqlite_to_postgres
        from tests.restore_rehearsal import open_workspace
        folder = Path(self.directory.name) / "ocr-transfer"
        folder.mkdir()
        raw = "가상 운영자는 2085-08-09까지 자료를 제출한다."
        revised = raw.replace("08-09", "08-16")
        with open_workspace(folder, "", initialize=True) as client:
            def post(path, payload):
                response = client.post("/api" + path, json=payload)
                response.raise_for_status()
                return response.json()
            uploaded = client.post("/api/contracts", data={"info": json.dumps({"title": "가상 OCR 이전"})},
                files={"file": ("source.txt", raw.encode())})
            uploaded.raise_for_status()
            contract, first_version = uploaded.json()["id"], uploaded.json()["version"]
            definition = {"party": "운영자", "assignee": "fiction", "action": "자료 제출",
                "rule": {"kind": "fixed", "date": "2085-08-09"}, "refs": [{"id": 1, "quote": raw}]}
            old = post(f"/versions/{first_version}/obligations", definition)
            post(f"/obligations/{old['id']}/review", {"state": "approved", "revision": 1, "note": "이전 버전 승인"})
            uploaded = client.post(f"/api/contracts/{contract}/versions", files={"file": ("revision.txt", revised.encode())})
            uploaded.raise_for_status()
            version = uploaded.json()["version"]
            origin = configure("sqlite:///" + (folder / "database.sqlite").as_posix())
            try:
                with transaction(origin) as connection:
                    connection.execute(versions.update().where(versions.c.id == version).values(state="parsed_ocr", blocks=[
                        {"id": 1, "text": revised, "page": 1, "box": None, "source": "ocr",
                         "engine": "synthetic-transfer", "language": "kor"}]))
            finally:
                origin.dispose()
            new = post(f"/versions/{version}/obligations", {**definition, "previous_id": old["id"],
                "rule": {"kind": "fixed", "date": "2085-08-16"}, "refs": [{"id": 1, "quote": revised}]})
            path = f"/obligations/{new['id']}/review"
            item = post(path, {"state": "approved", "revision": 1, "note": "새 원본 숫자 확인", "confirm_ocr_numbers": True})
            correction_path = f"/versions/{version}/ocr/1/corrections"
            post(correction_path, {"text": revised.replace("08-16", "08-23"), "reason": "가상 보정"})
            item = post(path, {"state": "approved", "revision": item["revision"], "note": "보정 확인과 기존 일정 유지",
                "confirm_ocr_numbers": True, "ocr_review_versions": {"1": 1}})
            replacement = {"state": "approved", "revision": item["revision"], "note": "이전 일정 대체",
                           "confirm_ocr_numbers": True, "replace_previous": True}
            saved = post(path, replacement)
            self.assertEqual(saved["history"][-1]["ocr_review_carried_versions"], {"1": 1})
            details_before = client.get(f"/api/contracts/{contract}").json()
            old_token = client.headers["Authorization"]
        source = folder / "database.sqlite"
        source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
        target = self.postgres_schema(os.environ["CONTRACT_TEST_POSTGRES_URL"])
        with patch.dict(os.environ, DATABASE_URL=target):
            command.upgrade(Config("alembic.ini"), "head")
        engine = configure(target)
        self.addCleanup(engine.dispose)
        transferred = sqlite_to_postgres(source, engine)
        self.assertEqual(transferred["rows"]["obligations"], 2)
        self.assertEqual(transferred["sessions"], 0)
        with TestClient(create_app(engine)) as client:
            self.assertEqual(client.get("/api/contracts", headers={"Authorization": old_token}).status_code, 401)
            login = client.post("/api/login", json={"name": "fiction", "password": "local-rehearsal-password"})
            login.raise_for_status()
            client.headers["Authorization"] = "Bearer " + login.json()["token"]
            self.assertEqual(client.get(f"/api/contracts/{contract}").json(), details_before)
            retry = client.post("/api" + path, json=replacement)
            self.assertEqual(retry.status_code, 200, retry.text)
            self.assertEqual(retry.json(), saved)
            later = client.post("/api" + correction_path, json={"text": revised.replace("08-16", "08-30"),
                "previous_id": 1, "reason": "이전 후 추가 보정"})
            later.raise_for_status()
            self.assertEqual(client.post("/api" + path, json=replacement).status_code, 409)
            checked = client.post("/api" + path, json={**replacement, "revision": saved["revision"],
                "ocr_review_versions": {"1": 2}})
            checked.raise_for_status()
            retry = client.post("/api" + path, json={**replacement, "revision": saved["revision"],
                "ocr_review_versions": {"1": 2}})
            self.assertEqual(retry.status_code, 200, retry.text)
            self.assertEqual(retry.json(), checked.json())
            self.assertEqual(client.get("/api/review-queue").json(), [])
            previous = next(item for entry in client.get(f"/api/contracts/{contract}").json()["versions"]
                            for item in entry["obligations"] if item["id"] == old["id"])
            self.assertEqual(sum(event["action"] == "superseded" for event in previous["history"]), 1)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_sha)

    @unittest.skipUnless(os.getenv("OCR_TEST_REAL") == "1", "한국어 Tesseract 통합 설정 필요")
    def test_white_pages_do_not_starve_later_ocr_and_nonwhite_pages_remain_pending(self):
        from PIL import Image, ImageDraw, ImageFont
        from pypdf import PdfReader
        writer = PdfWriter()
        for _ in range(20):
            writer.add_blank_page(300, 200)
        image = Image.new("RGB", (1400, 900), "white")
        font = ImageFont.truetype(os.environ["OCR_TEST_FONT"], 48)
        ImageDraw.Draw(image).text((70, 180), "가상 운영자는 문서 27개를 제출한다.", font=font, fill="black")
        scan = io.BytesIO()
        image.save(scan, format="PDF", resolution=160)
        writer.add_page(PdfReader(io.BytesIO(scan.getvalue())).pages[0])
        buffer = io.BytesIO()
        writer.write(buffer)
        raw = buffer.getvalue()
        version = self.upload_version("twenty-blank-before-scan.pdf", raw)
        response = self.post(f"/versions/{version}/ocr", {})
        response.raise_for_status()
        self.assertEqual(response.json()["state"], "parsed_ocr")
        self.assertEqual(response.json()["blank_pages"], list(range(1, 21)))
        current = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertTrue(current["blocks"])
        self.assertEqual({block["page"] for block in current["blocks"]}, {21})
        self.assertEqual(self.client.get(f"/api/versions/{version}/original", headers=self.owner).content, raw)
        # A nonwhite page with no recognized glyphs must not be silently treated as empty.
        image = Image.new("RGB", (600, 400), (254, 254, 254))
        buffer = io.BytesIO()
        image.save(buffer, format="PDF", resolution=160)
        version = self.upload_version("faint-nonwhite.pdf", buffer.getvalue())
        response = self.post(f"/versions/{version}/ocr", {})
        response.raise_for_status()
        self.assertEqual(response.json(), {"state": "ocr_required", "unresolved_pages": [1], "blank_pages": []})
        writer = PdfWriter()
        writer.add_blank_page(300, 200)
        buffer = io.BytesIO()
        writer.write(buffer)
        version = self.upload_version("all-white.pdf", buffer.getvalue())
        response = self.post(f"/versions/{version}/ocr", {})
        self.assertEqual(response.status_code, 422)
        self.assertIn("흰색 빈 페이지", response.json()["detail"])
        current = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertEqual((current["state"], current["blocks"]), ("ocr_required", []))

    @unittest.skipUnless(os.getenv("OCR_TEST_REAL") == "1", "한국어 Tesseract 통합 설정 필요")
    def test_ocr_start_page_can_reach_text_after_unresolved_nonwhite_pages(self):
        from PIL import Image, ImageDraw, ImageFont
        from pypdf import PdfReader
        gray = Image.new("RGB", (600, 400), (254, 254, 254))
        gray_pdf = io.BytesIO()
        gray.save(gray_pdf, format="PDF", resolution=160)
        gray_reader = PdfReader(io.BytesIO(gray_pdf.getvalue()))
        writer = PdfWriter()
        for _ in range(20):
            writer.add_page(gray_reader.pages[0])
        image = Image.new("RGB", (1400, 900), "white")
        font = ImageFont.truetype(os.environ["OCR_TEST_FONT"], 48)
        ImageDraw.Draw(image).text((70, 180), "가상 운영자는 자료 83개를 전달한다.", font=font, fill="black")
        scan = io.BytesIO()
        image.save(scan, format="PDF", resolution=160)
        writer.add_page(PdfReader(io.BytesIO(scan.getvalue())).pages[0])
        buffer = io.BytesIO()
        writer.write(buffer)
        raw = buffer.getvalue()
        version = self.upload_version("unresolved-prefix.pdf", raw)
        path = f"/versions/{version}/ocr"
        initial = self.post(path, {})
        initial.raise_for_status()
        self.assertEqual(initial.json()["unresolved_pages"], list(range(1, 22)))
        for invalid in (0, 22, 101, True, 1.5):
            with self.subTest(start_page=invalid):
                self.assertEqual(self.post(path, {"start_page": invalid}).status_code, 422)
        self.assertEqual(self.post(path, {"start_page": 21}, self.other).status_code, 404)
        later = self.post(path, {"start_page": 21})
        later.raise_for_status()
        self.assertEqual(later.json()["state"], "ocr_required")
        self.assertEqual(later.json()["unresolved_pages"], list(range(1, 21)))
        current = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertTrue(current["blocks"])
        self.assertEqual({block["page"] for block in current["blocks"]}, {21})
        self.assertEqual(self.client.get(f"/api/versions/{version}/original", headers=self.owner).content, raw)

    @unittest.skipUnless(os.getenv("OCR_TEST_REAL") == "1", "한국어 Tesseract 통합 설정 필요")
    def test_korean_tesseract_preserves_raw_and_citations(self):
        from PIL import Image, ImageDraw, ImageFont
        image = Image.new("RGB", (1350, 900), "white")
        font = ImageFont.truetype(os.environ["OCR_TEST_FONT"], 59)
        ImageDraw.Draw(image).text((85, 190), "가상 수급인은 계약 서류를 제출한다.", font=font, fill="black")
        buffer = io.BytesIO()
        image.save(buffer, format="PDF", resolution=160)
        raw = buffer.getvalue()
        version = self.upload_version("scanned-contract.pdf", raw)
        path = f"/versions/{version}/ocr"
        self.assertEqual(self.post(path, {}, self.other).status_code, 404)
        for _ in range(2):
            result = self.post(path, {})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["state"], "parsed_ocr")
        detail = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        self.assertEqual(self.client.get(f"/api/versions/{version}/original", headers=self.owner).content, raw)
        block = next(b for b in detail["blocks"] if "계약서류" in b["text"].replace(" ", ""))
        self.assertEqual(block["source"], "ocr")
        self.assertEqual(block["page"], 1)
        self.assertEqual(self.client.get(f"/api/versions/{version}/regions/{block['id']}", headers=self.owner).status_code, 200)
        draft = self.make_approved(version, {"action": "서류 제출", "refs": [{"id": block["id"], "quote": block["text"]}]})
        self.assertEqual(draft["data"]["refs"][0]["source"], "ocr")
        corrections = f"/versions/{version}/ocr/{block['id']}/corrections"
        amended = "가상 수급인은 계약 서류를 제출한다."
        if amended == block["text"]:
            amended = amended.replace("계약 서류", "계약  서류")
        correction = {"text":amended,"reason":"원본 이미지와 글자를 대조함"}
        self.assertEqual(self.post(corrections, correction, self.other).status_code, 404)
        record = self.post(corrections, correction)
        self.assertEqual(record.status_code, 200, record.text)
        self.assertEqual(self.post(corrections, correction).json()["id"], record.json()["id"])
        replacement = self.make_approved(version, {"action":"보정 대조","refs":[{
            "id":block["id"],"quote":amended,"correction_id":record.json()["id"]}]})
        self.assertEqual(replacement["data"]["refs"][0]["source"], "ocr_corrected")
        saved = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        latest = next(item for item in saved["blocks"] if item["id"] == block["id"])
        self.assertEqual(latest["text"], block["text"])
        self.assertEqual(latest["corrections"][0]["text"], amended)

    def synthetic_ocr_search_version(self):
        raw = "구매자는 2076-01-12까지 시료를 인도한다."
        version = self.upload_version("synthetic-ocr-search.txt", raw.encode())
        with transaction(self.engine) as connection:
            connection.execute(versions.update().where(versions.c.id == version).values(
                state="parsed_ocr", blocks=[{"id": 1, "text": raw, "page": 1, "box": [0, 0, 100, 20],
                    "source": "ocr", "engine": "synthetic-test", "language": "kor"}]))
        return version, raw

    def blank_ocr_version(self, width):
        pdf = PdfWriter()
        pdf.add_blank_page(width=width, height=150)
        stream = io.BytesIO()
        pdf.write(stream)
        return self.upload_version(f"fictional-ocr-{width}.pdf", stream.getvalue())

    def test_ocr_capacity_rejects_excess_and_duplicate_requests_then_releases(self):
        identifiers = [self.blank_ocr_version(width) for width in (150, 151, 152)]
        entered, release = Barrier(3), Event()
        calls = []
        block = {"id": 1, "text": "가상 인식 결과", "page": 1, "box": [0, 0, 10, 10],
                 "source": "ocr", "engine": "synthetic-capacity", "language": "kor"}

        def recognize(*args, **kwargs):
            calls.append(True)
            if len(calls) <= 2:
                entered.wait(timeout=10)
                if not release.wait(10):
                    raise RuntimeError("합성 OCR 작업 해제 실패")
            return [block], [], []

        def run(identifier, headers=None):
            return self.post(f"/versions/{identifier}/ocr", {}, headers)

        with patch("ocr.executable", return_value="synthetic-tool"), patch("ocr.recognize", side_effect=recognize):
            with ThreadPoolExecutor(max_workers=2) as pool:
                running = [pool.submit(run, identifier) for identifier in identifiers[:2]]
                try:
                    entered.wait(timeout=10)
                    self.assertEqual(run(identifiers[0]).status_code, 409)
                    self.assertEqual(run(identifiers[2]).status_code, 503)
                    self.assertEqual(run(identifiers[2], self.other).status_code, 404)
                    with self.engine.connect() as connection:
                        pending = connection.execute(select(versions.c.state, versions.c.blocks).where(
                            versions.c.id.in_(identifiers))).all()
                    self.assertEqual(pending, [("ocr_required", [])] * 3)
                finally:
                    release.set()
                for future in running:
                    response = future.result(timeout=15)
                    self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(run(identifiers[2]).status_code, 200)
            # Already processed documents do not acquire another OCR slot.
            self.assertEqual(run(identifiers[0]).status_code, 200)
        self.assertEqual(len(calls), 3)

    def test_ocr_failure_releases_the_document_slot_for_retry(self):
        identifier = self.blank_ocr_version(155)
        path = f"/versions/{identifier}/ocr"
        block = {"id": 1, "text": "재시도한 가상 문단", "page": 1, "box": None,
                 "source": "ocr", "engine": "synthetic-retry", "language": "kor"}
        with patch("ocr.executable", return_value="synthetic-tool"), patch(
                "ocr.recognize", side_effect=[OSError("synthetic-private-error"), ([block], [], [])]):
            failed = self.post(path, {})
            self.assertEqual(failed.status_code, 502)
            self.assertNotIn("synthetic-private-error", failed.text)
            retry = self.post(path, {})
            self.assertEqual(retry.status_code, 200, retry.text)

    def test_keyword_ask_searches_latest_ocr_correction_with_provenance(self):
        version, raw = self.synthetic_ocr_search_version()
        corrections = f"/versions/{version}/ocr/1/corrections"
        corrected = "구매자는 2076-01-21까지 접수증을 교부한다."
        self.post(corrections, {"text": corrected, "reason": "합성 원본 대조"}).raise_for_status()
        ask = f"/versions/{version}/ask"
        result = self.post(ask, {"text": "접수증 교부 날짜는?"})
        self.assertEqual(result.status_code, 200, result.text)
        ref, = result.json()["refs"]
        self.assertEqual((ref["text"], ref["correction_id"], ref["source"]), (corrected, 1, "ocr_corrected"))
        self.assertFalse(result.json()["verified_answer"])
        pinned = self.post(f"/versions/{version}/obligations", {"action": "보정 근거 검토", "refs": [{
            "id": ref["id"], "quote": ref["text"], "correction_id": ref["correction_id"]}]})
        pinned.raise_for_status()
        second = corrected.replace("2076-01-21", "2076-02-02")
        self.post(corrections, {"text": second, "reason": "추가 숫자 대조", "previous_id": 1}).raise_for_status()
        ref, = self.post(ask, {"text": "접수증 교부 날짜는?"}).json()["refs"]
        self.assertEqual((ref["text"], ref["correction_id"]), (second, 2))
        saved = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]
        obligation = next(item for item in saved["obligations"] if item["id"] == pinned.json()["id"])
        self.assertEqual((obligation["data"]["refs"][0]["quote"], obligation["data"]["refs"][0]["correction_id"]), (corrected, 1))
        with patch("ai_routes.settings", return_value={"provider": "OpenAI", "ready": True, "external": True}), patch(
                "ai_routes.provider") as factory:
            keyword = self.post(ask, {"text": "접수증 교부 날짜는?", "consent": False})
            self.assertEqual(keyword.json()["mode"], "keyword")
            self.assertEqual(keyword.json()["refs"][0]["correction_id"], 2)
            factory.assert_not_called()
        self.assertEqual(self.post(ask, {"text": "접수증 교부 날짜는?"}, self.other).status_code, 404)
        self.assertEqual(self.client.get(f"/api/versions/{version}/original", headers=self.owner).content, raw.encode())
        later = self.upload_version("without-correction.txt", (raw + "\n별도 버전 자료").encode())
        self.assertEqual(self.post(f"/versions/{later}/ask", {"text": "접수증 교부 날짜는?"}).json()["refs"], [])

    def approved_synthetic_ocr_item(self, assignee="owner", previous_id=None):
        version, raw = self.synthetic_ocr_search_version()
        payload = {"party": "구매자", "assignee": assignee, "action": "시료 인도",
                   "rule": {"kind": "fixed", "date": "2076-01-12"}, "refs": [{"id": 1, "quote": raw}]}
        if previous_id is not None:
            payload["previous_id"] = previous_id
        created = self.post(f"/versions/{version}/obligations", payload)
        created.raise_for_status()
        approved = self.post(f"/obligations/{created.json()['id']}/review", {
            "state": "approved", "revision": 1, "note": "원본 PDF 숫자 대조", "confirm_ocr_numbers": True})
        approved.raise_for_status()
        return version, raw, approved.json(), payload

    def test_replacing_previous_after_ocr_review_keeps_acknowledgment_and_retry(self):
        self.replace_after_ocr_review(explicit_versions=False)

    def test_replacing_previous_with_explicit_ocr_map_preserves_request_retries(self):
        self.replace_after_ocr_review(explicit_versions=True)

    def replace_after_ocr_review(self, explicit_versions):
        old = self.make_approved(self.version, self.base)
        version, raw, item, _ = self.approved_synthetic_ocr_item(previous_id=old["id"])
        corrections = f"/versions/{version}/ocr/1/corrections"
        self.post(corrections, {"text": raw.replace("01-12", "01-21"), "reason": "합성 원본 대조"}).raise_for_status()
        path = f"/obligations/{item['id']}/review"
        reviewed = self.post(path, {"state": "approved", "revision": item["revision"],
            "note": "보정 확인 후 기존 근거 유지", "confirm_ocr_numbers": True, "ocr_review_versions": {"1": 1}})
        reviewed.raise_for_status()
        request = {"state": "approved", "revision": reviewed.json()["revision"],
            "note": "이전 버전 일정 대체", "confirm_ocr_numbers": True, "replace_previous": True}
        if explicit_versions:
            request["ocr_review_versions"] = {"1": 1}
        replaced = self.post(path, request)
        replaced.raise_for_status()
        saved = replaced.json()
        self.assertEqual(saved["history"][-1].get("ocr_review_versions"), {"1": 1})
        self.assertEqual(saved["history"][-1]["ocr_review_request_versions"], {"1": 1} if explicit_versions else {})
        self.assertEqual(saved["history"][-1]["ocr_review_carried_versions"], {"1": 1})
        self.assertEqual(saved["history"][-1]["ocr_review_details"], [])
        self.assertEqual(saved["data"], item["data"])
        self.assertEqual(saved["schedule"], item["schedule"])
        self.assertEqual(self.post(path, request).json(), saved)
        # The preceding checkpoint had no explicit request flag. Preserve its
        # retry behavior through the actual previous_id recorded in its audit.
        legacy = {**saved, "history": [dict(event) for event in saved["history"]]}
        legacy["history"][-1].pop("replace_previous_requested")
        with transaction(self.engine) as connection:
            connection.execute(obligations.update().where(obligations.c.id == saved["id"]).values(history=legacy["history"]))
        self.assertEqual(self.post(path, request).json(), legacy)
        self.assertEqual(self.client.get("/api/review-queue", headers=self.owner).json(), [])
        details = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()
        former = next(row for v in details["versions"] for row in v["obligations"] if row["id"] == old["id"])
        self.assertEqual(former["state"], "superseded")
        self.assertEqual(sum(event["action"] == "superseded" for event in former["history"]), 1)
        self.post(corrections, {"text": raw.replace("01-12", "02-02"),
            "reason": "추가 보정은 새 확인 필요", "previous_id": 1}).raise_for_status()
        self.assertEqual(self.post(path, request).status_code, 409)
        # A genuinely newer correction still needs an explicit new confirmation.
        later_request = {**request, "revision": saved["revision"], "ocr_review_versions": {"1": 2}}
        later = self.post(path, later_request)
        later.raise_for_status()
        retry = self.post(path, later_request)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json(), later.json())
        self.assertTrue(later.json()["history"][-1]["replace_previous_requested"])
        self.assertNotIn("previous_id", later.json()["history"][-1])
        self.assertEqual(self.post(path, {**later_request, "replace_previous": False}).status_code, 409)

    def test_editing_or_reopening_review_requires_fresh_ocr_confirmation(self):
        version, raw, item, payload = self.approved_synthetic_ocr_item()
        self.post(f"/versions/{version}/ocr/1/corrections", {
            "text": raw.replace("01-12", "01-21"), "reason": "합성 원본 대조"}).raise_for_status()
        path = f"/obligations/{item['id']}/review"
        request = {"state": "approved", "revision": item["revision"], "note": "현재 근거 유지",
                   "confirm_ocr_numbers": True, "ocr_review_versions": {"1": 1}}
        approved = self.post(path, request)
        approved.raise_for_status()
        for edit in (False, True):
            if edit:
                changed = self.client.put("/api" + path.removesuffix("/review"), headers=self.owner,
                    json={**payload, "revision": approved.json()["revision"], "action": "시료 인도 재검토"})
            else:
                changed = self.post(path, {"state": "review", "revision": approved.json()["revision"],
                    "note": "사람의 재검토 요청"})
            changed.raise_for_status()
            request["revision"] = changed.json()["revision"]
            self.assertEqual(self.post(path, {**request, "ocr_review_versions": {}}).status_code, 409)
            approved = self.post(path, request)
            approved.raise_for_status()
            self.assertEqual(approved.json()["history"][-1]["ocr_review_details"][0]["latest_correction_id"], 1)
            self.assertNotIn("ocr_review_carried_versions", approved.json()["history"][-1])

    def test_ocr_correction_winning_a_replacement_race_requires_new_confirmation(self):
        self.race_ocr_correction_and_replacement(approval_first=False)

    def test_replacement_winning_an_ocr_race_still_requeues_the_new_correction(self):
        self.race_ocr_correction_and_replacement(approval_first=True)

    def race_ocr_correction_and_replacement(self, approval_first):
        import api
        old = self.make_approved(self.version, self.base)
        version, raw, item, _ = self.approved_synthetic_ocr_item(previous_id=old["id"])
        corrections = f"/versions/{version}/ocr/1/corrections"
        self.post(corrections, {"text": raw.replace("01-12", "01-21"), "reason": "첫 합성 보정"}).raise_for_status()
        review = f"/obligations/{item['id']}/review"
        item = self.post(review, {"state": "approved", "revision": item["revision"], "note": "첫 보정 대조",
            "confirm_ocr_numbers": True, "ocr_review_versions": {"1": 1}}).json()
        replacement = {"state": "approved", "revision": item["revision"], "note": "동시 요청의 이전 버전 대체",
                       "replace_previous": True, "confirm_ocr_numbers": True}
        correction = {"text": raw.replace("01-12", "02-02"), "previous_id": 1, "reason": "동시 요청의 추가 보정"}
        entered, release, first_transaction, second_transaction = Event(), Event(), Event(), Event()
        original_transaction = api.transaction
        hook_name = "change" if approval_first else "now"
        original_hook = getattr(api, hook_name)

        @contextmanager
        def observe_transaction(engine):
            if first_transaction.is_set():
                second_transaction.set()
            first_transaction.set()
            with original_transaction(engine) as connection:
                yield connection

        def pause_after_contract_lock(*args, **kwargs):
            if not approval_first or args[1] == "approved":
                entered.set()
                if not release.wait(10):
                    raise RuntimeError("합성 동시 요청의 해제 신호가 없습니다.")
            return original_hook(*args, **kwargs)

        operations = ((review, replacement), (corrections, correction))
        first, second = operations if approval_first else reversed(operations)
        with patch("api.transaction", side_effect=observe_transaction), patch(
                "api." + hook_name, side_effect=pause_after_contract_lock), ThreadPoolExecutor(max_workers=2) as pool:
            first_result = pool.submit(self.post, *first)
            try:
                self.assertTrue(entered.wait(10), "첫 요청이 계약 잠금을 얻지 못했습니다.")
                second_result = pool.submit(self.post, *second)
                self.assertTrue(second_transaction.wait(10), "두 번째 요청이 트랜잭션에 도달하지 못했습니다.")
            finally:
                release.set()
            responses = [first_result.result(timeout=15), second_result.result(timeout=15)]
        expected = [200, 200] if approval_first else [200, 409]
        self.assertEqual([response.status_code for response in responses], expected,
                         [response.text for response in responses])
        details = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"]
        current = next(row for entry in details for row in entry["obligations"] if row["id"] == item["id"])
        former = next(row for entry in details for row in entry["obligations"] if row["id"] == old["id"])
        self.assertEqual(former["state"], "superseded" if approval_first else "approved")
        self.assertEqual(current["ocr_updates"][0]["latest_correction_id"], 2)
        self.assertEqual(current["data"], item["data"])
        self.assertEqual(current["schedule"], item["schedule"])
        self.assertEqual(self.post(review, {**replacement, "revision": current["revision"]}).status_code, 409)
        self.post(review, {**replacement, "revision": current["revision"], "ocr_review_versions": {"1": 2}}).raise_for_status()
        self.assertEqual(self.client.get("/api/review-queue", headers=self.owner).json(), [])

    def test_pending_ocr_review_blocks_new_completion_but_preserves_recorded_retries(self):
        with transaction(self.engine) as connection:
            worker = create_user(connection, "worker", "secret", "assignee")
            connection.execute(access.insert().values(contract_id=self.contract, user_id=worker))
        worker = self.auth("worker")
        version, raw, item, _ = self.approved_synthetic_ocr_item(assignee="worker")
        correction = f"/versions/{version}/ocr/1/corrections"
        self.post(correction, {"text": raw.replace("01-12", "01-21"), "reason": "합성 날짜 대조"}).raise_for_status()
        path = f"/obligations/{item['id']}/progress"
        done = {"state": "done", "revision": item["revision"], "note": "완료 전 대조", "evidence": "합성 증빙"}
        self.assertEqual(self.post(path, done, worker).status_code, 409)
        response = self.client.post("/api" + path + "-with-file", headers=worker,
            data={"info": json.dumps(done)}, files={"file": ("proof.txt", b"synthetic-proof")})
        self.assertEqual(response.status_code, 409)
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(select(evidence_files.c.id)).all(), [])
        doing = self.post(path, {**done, "state": "doing"}, worker)
        doing.raise_for_status()
        reviewed = self.post(f"/obligations/{item['id']}/review", {"state": "approved", "revision": doing.json()["revision"],
            "note": "최신 보정과 대조해 기존 근거 유지", "confirm_ocr_numbers": True, "ocr_review_versions": {"1": 1}})
        reviewed.raise_for_status()
        done["revision"] = reviewed.json()["revision"]
        def attach():
            return self.client.post("/api" + path + "-with-file", headers=worker,
                data={"info": json.dumps(done)}, files={"file": ("proof.txt", b"synthetic-proof")})
        completed = attach()
        completed.raise_for_status()
        self.post(correction, {"text": raw.replace("01-12", "01-28"), "previous_id": 1, "reason": "완료 이후 보정"}).raise_for_status()
        retry = attach()
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["revision"], completed.json()["revision"])
        with self.engine.connect() as connection:
            self.assertEqual(len(connection.execute(select(evidence_files.c.id)).all()), 1)
        reopened = self.post(path, {**done, "state": "doing", "revision": completed.json()["revision"]}, worker)
        reopened.raise_for_status()
        self.assertEqual(self.post(path, {**done, "revision": reopened.json()["revision"]}, worker).status_code, 409)

    def test_pending_ocr_review_blocks_a_new_monthly_completion_but_keeps_retry(self):
        raw = "가상 운영자는 2079-01-31부터 매월 자료를 제출한다."
        version = self.upload_version("monthly-ocr-review.txt", raw.encode())
        with transaction(self.engine) as connection:
            blocks = connection.scalar(select(versions.c.blocks).where(versions.c.id == version))
            blocks = [{**block, "source": "ocr", "engine": "test", "language": "kor"} for block in blocks]
            connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
        created = self.post(f"/versions/{version}/obligations", {"action": "자료 제출", "assignee": "owner",
            "rule": {"kind": "monthly", "start": "2079-01-31", "count": 2, "short_month": "last"},
            "refs": [{"id": 1, "quote": raw}]})
        created.raise_for_status()
        identifier = created.json()["id"]
        review = f"/obligations/{identifier}/review"
        approved = self.post(review, {"state": "approved", "revision": 1, "note": "합성 원본 대조", "confirm_ocr_numbers": True})
        approved.raise_for_status()
        progress = f"/obligations/{identifier}/progress"
        january = {"state": "done", "revision": approved.json()["revision"], "note": "1월 이행 확인",
                   "occurrence": "2079-01-31", "evidence": "합성 1월 증빙"}
        completed = self.post(progress, january)
        completed.raise_for_status()
        self.post(f"/versions/{version}/ocr/1/corrections", {"text": raw.replace("자료", "합성 자료"), "reason": "합성 보정 추가"}).raise_for_status()
        retry = self.post(progress, january)
        self.assertEqual(retry.json()["revision"], completed.json()["revision"])
        february = {**january, "revision": completed.json()["revision"], "occurrence": "2079-02-28", "note": "2월 이행 확인"}
        self.assertEqual(self.post(progress, february).status_code, 409)
        reviewed = self.post(review, {"state": "approved", "revision": completed.json()["revision"],
            "note": "보정 대조와 기존 회차 유지", "confirm_ocr_numbers": True, "ocr_review_versions": {"1": 1}})
        reviewed.raise_for_status()
        finished = self.post(progress, {**february, "revision": reviewed.json()["revision"]})
        finished.raise_for_status()
        self.assertEqual(finished.json()["schedule"]["occurrences"], {"2079-01-31": "done", "2079-02-28": "done"})

    def test_later_ocr_correction_requeues_approved_evidence_until_versioned_review(self):
        version, raw, item, _ = self.approved_synthetic_ocr_item()
        def pending_counts():
            current = next(row for row in self.client.get("/api/contracts", headers=self.owner).json()
                           if row["id"] == self.contract)
            return current["pending"], current["ocr_pending"]
        self.assertEqual(pending_counts(), (0, 0))
        self.assertEqual(self.client.get("/api/review-queue", headers=self.owner).json(), [])
        path = f"/obligations/{item['id']}/review"
        corrections = f"/versions/{version}/ocr/1/corrections"
        self.post(corrections, {"text": raw.replace("01-12", "01-21"), "reason": "날짜 재대조"}).raise_for_status()
        current = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]["obligations"][0]
        self.assertEqual(current["ocr_review_versions"], {"1": 1})
        self.assertEqual(current["ocr_updates"], [{"id": 1, "cited_correction_ids": [0], "latest_correction_id": 1}])
        queue = self.client.get("/api/review-queue", headers=self.owner).json()
        self.assertEqual([(entry["id"], entry["state"], entry["review_types"]) for entry in queue], [(item["id"], "approved", ["ocr"])])
        self.assertIn("근거 이후 OCR 보정 갱신 · 문단 1", queue[0]["reasons"])
        self.assertEqual(pending_counts(), (1, 1))
        self.assertEqual(self.client.get("/api/review-queue", headers=self.other).json(), [])
        self.assertEqual(self.client.get("/api/contracts", headers=self.other).json(), [])
        request = {"state": "approved", "revision": item["revision"], "note": "최근 보정과 대조한 뒤 기존 근거 유지",
                   "confirm_ocr_numbers": True}
        self.assertEqual(self.post(path, request).status_code, 409)
        reviewed = self.post(path, {**request, "ocr_review_versions": {"1": 1}})
        reviewed.raise_for_status()
        self.assertEqual(reviewed.json()["history"][-1]["ocr_review_versions"], {"1": 1})
        self.assertEqual(reviewed.json()["history"][-1]["ocr_review_details"], current["ocr_updates"])
        retry = self.post(path, {**request, "ocr_review_versions": {"1": 1}})
        self.assertEqual(retry.json()["revision"], reviewed.json()["revision"])
        self.assertEqual(self.client.get("/api/review-queue", headers=self.owner).json(), [])
        self.assertEqual(pending_counts(), (0, 0))
        self.assertEqual(self.client.get("/api/agenda", headers=self.owner).json()[0]["date"], "2076-01-12")
        self.post(corrections, {"text": raw.replace("2076-01-12", "2076-02-02"), "reason": "추가 대조", "previous_id": 1}).raise_for_status()
        self.assertEqual(self.post(path, {**request, "ocr_review_versions": {"1": 1}}).status_code, 409)
        request.update(revision=reviewed.json()["revision"], note="두 번째 보정 대조")
        self.assertEqual(self.post(path, {**request, "ocr_review_versions": {"1": 1}}).status_code, 409)
        self.post(path, {**request, "ocr_review_versions": {"1": 2}}).raise_for_status()
        self.assertEqual(self.client.get("/api/review-queue", headers=self.owner).json(), [])

    def test_using_latest_ocr_evidence_changes_schedule_only_after_approval(self):
        version, raw, item, payload = self.approved_synthetic_ocr_item()
        corrected = raw.replace("01-12", "01-21")
        self.post(f"/versions/{version}/ocr/1/corrections", {"text": corrected, "reason": "날짜 대조"}).raise_for_status()
        edit = self.client.put(f"/api/obligations/{item['id']}", headers=self.owner, json={
            **payload, "revision": item["revision"], "rule": {"kind": "fixed", "date": "2076-01-21"},
            "refs": [{"id": 1, "quote": corrected, "correction_id": 1}]})
        edit.raise_for_status()
        current = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]["obligations"][0]
        self.assertEqual(current["ocr_updates"], [])
        summary, = self.client.get("/api/contracts", headers=self.owner).json()
        self.assertEqual((summary["pending"], summary["ocr_pending"]), (1, 0))
        self.assertEqual(self.client.get("/api/agenda", headers=self.owner).json()[0]["date"], "2076-01-12")
        approved = self.post(f"/obligations/{item['id']}/review", {"state": "approved", "revision": edit.json()["revision"],
            "note": "최신 보정 근거와 기한 대조", "confirm_ocr_numbers": True})
        approved.raise_for_status()
        self.assertEqual(self.client.get("/api/agenda", headers=self.owner).json()[0]["date"], "2076-01-21")

    def test_ocr_review_versions_are_scoped_and_completed_work_is_preserved(self):
        version, raw, item, _ = self.approved_synthetic_ocr_item()
        other_version = self.upload_version("another-ocr-version.txt", (raw + "\n다른 버전").encode())
        with transaction(self.engine) as connection:
            blocks = [{"id": 1, "text": raw, "page": 1, "box": None, "source": "ocr", "engine": "test", "language": "kor"}]
            connection.execute(versions.update().where(versions.c.id == other_version).values(state="parsed_ocr", blocks=blocks))
        self.post(f"/versions/{other_version}/ocr/1/corrections", {"text": raw.replace("01-12", "01-21"), "reason": "다른 버전 대조"}).raise_for_status()
        review = f"/obligations/{item['id']}/review"
        request = {"state": "approved", "revision": item["revision"], "note": "다른 버전은 적용하지 않음", "confirm_ocr_numbers": True}
        self.assertEqual(self.post(review, {**request, "ocr_review_versions": {"1": 1}}).status_code, 409)
        self.assertEqual(self.post(review, {**request, "ocr_review_versions": {"1": True}}).status_code, 422)
        self.assertEqual(self.post(review, {**request, "ocr_review_versions": {"1": 0}}).status_code, 422)
        completed = self.post(f"/obligations/{item['id']}/progress", {"state": "done", "revision": item["revision"],
            "note": "합성 이행 완료", "evidence": "합성 증빙"})
        completed.raise_for_status()
        self.post(f"/versions/{version}/ocr/1/corrections", {"text": raw.replace("01-12", "01-21"), "reason": "완료 후 대조"}).raise_for_status()
        self.assertEqual(self.client.get("/api/review-queue", headers=self.owner).json(), [])
        summary, = self.client.get("/api/contracts", headers=self.owner).json()
        self.assertEqual((summary["pending"], summary["ocr_pending"]), (0, 0))
        self.assertEqual(self.post(review, {**request, "revision": completed.json()["revision"], "ocr_review_versions": {"1": 1}}).status_code, 409)

    def test_reviewing_a_second_ocr_block_keeps_previous_acknowledgments(self):
        raw = "구매자는 2076-01-12까지 시료를 인도한다."
        second = "구매자는 2076-04-04까지 비용 장부를 제출한다."
        version = self.upload_version("two-ocr-blocks.txt", (raw + "\n" + second).encode())
        with transaction(self.engine) as connection:
            blocks = [{"id": index, "text": text, "page": 1, "box": None, "source": "ocr", "engine": "test", "language": "kor"}
                      for index, text in enumerate((raw, second), 1)]
            connection.execute(versions.update().where(versions.c.id == version).values(state="parsed_ocr", blocks=blocks))
        created = self.post(f"/versions/{version}/obligations", {"party": "구매자", "assignee": "owner", "action": "시료 인도",
            "rule": {"kind": "fixed", "date": "2076-01-12"}, "refs": [{"id": 1, "quote": raw}, {"id": 2, "quote": second}]})
        created.raise_for_status()
        path = f"/obligations/{created.json()['id']}/review"
        request = {"state": "approved", "revision": 1, "note": "원본 대조", "confirm_ocr_numbers": True}
        first = self.post(path, request)
        first.raise_for_status()
        self.post(f"/versions/{version}/ocr/1/corrections", {"text": raw.replace("01-12", "01-21"), "reason": "첫 문단 대조"}).raise_for_status()
        request.update(revision=first.json()["revision"], ocr_review_versions={"1": 1})
        reviewed = self.post(path, request)
        reviewed.raise_for_status()
        self.post(f"/versions/{version}/ocr/2/corrections", {"text": second.replace("04-04", "04-14"), "reason": "둘째 문단 대조"}).raise_for_status()
        current = self.client.get(f"/api/contracts/{self.contract}", headers=self.owner).json()["versions"][0]["obligations"][0]
        self.assertEqual([entry["id"] for entry in current["ocr_updates"]], [2])
        self.assertEqual(current["ocr_review_versions"], {"1": 1, "2": 1})
        request.update(revision=reviewed.json()["revision"], ocr_review_versions={"2": 1})
        self.assertEqual(self.post(path, request).status_code, 409)
        request["ocr_review_versions"] = {"1": 1, "2": 1}
        self.post(path, request).raise_for_status()
        self.assertEqual(self.client.get("/api/review-queue", headers=self.owner).json(), [])

    def test_model_search_refreshes_ocr_vectors_and_preserves_raw_analysis(self):
        from qdrant_client import QdrantClient
        version, raw = self.synthetic_ocr_search_version()
        class CountingModel(SimulatedModel):
            def __init__(self):
                self.document_batches = []
                self.analysis_prompt = ""
            def embed(self, texts):
                if texts and texts[0].startswith("구매자는"):
                    self.document_batches.append(list(texts))
                return super().embed(texts)
            def choose(self, prompt, labels):
                return "B"
            def generate(self, prompt):
                self.analysis_prompt = prompt
                return '{"obligations":[]}'
        model = CountingModel()
        ask = f"/versions/{version}/ask"
        corrections = f"/versions/{version}/ocr/1/corrections"
        with patch("ai_routes.provider", return_value=model), patch("ai_routes.settings", return_value={
                "provider": "local", "ready": True, "external": False}):
            result = self.post(ask, {"text": "시료 인도 기한은?"})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["answer"], "2076-01-12까지")
            self.assertEqual(result.json()["refs"][0]["source"], "ocr")
            first = raw.replace("2076-01-12", "2076-01-21")
            self.post(corrections, {"text": first, "reason": "합성 날짜 대조"}).raise_for_status()
            result = self.post(ask, {"text": "시료 인도 기한은?"})
            self.assertEqual(result.json()["answer"], "2076-01-21까지")
            self.assertEqual(result.json()["refs"][0]["correction_id"], 1)
            second = first.replace("2076-01-21", "2076-02-02")
            self.post(corrections, {"text": second, "reason": "합성 재대조", "previous_id": 1}).raise_for_status()
            self.assertEqual(self.post(ask, {"text": "시료 인도 기한은?"}).json()["answer"], "2076-02-02까지")
            self.post(f"/versions/{version}/analyze", {}).raise_for_status()
            self.assertIn(raw, model.analysis_prompt)
            self.assertNotIn(second, model.analysis_prompt)
            result = self.post(ask, {"text": "시료 인도 기한은?"})
            self.assertEqual(result.json()["answer"], "2076-02-02까지")
            with closing(QdrantClient(path=os.environ["AI_INDEX_PATH"])) as index:
                name = index.get_collections().collections[0].name
                points, _ = index.scroll(name, limit=2)
                index.delete_payload(name, keys=["source_fingerprint"], points=[point.id for point in points])
            self.assertEqual(self.post(ask, {"text": "시료 인도 기한은?"}).json()["answer"], "2076-02-02까지")
        self.assertEqual(model.document_batches, [[raw], [first], [second], [raw], [second], [second]])
        with closing(QdrantClient(path=os.environ["AI_INDEX_PATH"])) as index:
            collections = index.get_collections().collections
            self.assertEqual(len(collections), 1)
            points, _ = index.scroll(collections[0].name, limit=2, with_payload=True)
            self.assertEqual(points[0].payload["text"], second)
            self.assertEqual(points[0].payload["correction_id"], 2)
            self.assertTrue(points[0].payload["source_fingerprint"])

    def test_ocr_correction_during_model_selection_invalidates_the_answer(self):
        version, raw = self.synthetic_ocr_search_version()
        owner = self
        class UpdatingModel(SimulatedModel):
            def choose(self, prompt, labels):
                owner.post(f"/versions/{version}/ocr/1/corrections", {
                    "text": raw.replace("2076-01-12", "2076-01-21"), "reason": "동시 보정 대조",
                }).raise_for_status()
                return "B"
        with patch("ai_routes.provider", return_value=UpdatingModel()), patch("ai_routes.settings", return_value={
                "provider": "local", "ready": True, "external": False}):
            result = self.post(f"/versions/{version}/ask", {"text": "시료 인도 기한은?"})
        self.assertEqual(result.status_code, 409, result.text)
        self.assertIn("보정", result.json()["detail"])

    def test_timed_deadline_and_reapproval(self):
        raw = "구매자는 2032-02-29 오후 3시 30분까지 목록을 제출한다."
        response = self.client.post(f"/api/contracts/{self.contract}/versions",headers=self.owner,
            files={"file":("clock.txt",raw.encode())})
        version = response.json()["version"]
        payload = {"party":"구매자","action":"목록 제출", "condition":"요청 접수",
                   "rule":{"kind":"fixed","date":"2032-02-29","local_time":"15:30"},
                   "refs":[{"id":1,"quote":raw}]}
        route = f"/versions/{version}/obligations"
        self.assertEqual(self.post(route,{**payload,"rule":{**payload["rule"],"local_time":"03:30"}}).status_code,422)
        response = self.post(route,payload)
        self.assertEqual(response.status_code,200,response.text)
        item = response.json()["id"]
        endpoint = f"/obligations/{item}/review"
        result = self.post(endpoint,{"state":"approved","revision":1,"note":"조건 발생 확인 대기",
                                     "confirm_clause_qualifiers":True})
        self.assertEqual(result.json()["schedule"]["dates"],[])
        result = self.client.put(f"/api/obligations/{item}",headers=self.owner,json={
            **payload,"revision":2,"condition_confirmed":True})
        self.assertEqual(result.status_code,200,result.text)
        self.assertIsNone(self.client.get("/api/agenda",headers=self.owner).json()[0]["date"])
        self.assertEqual(result.json()["history"][-1]["schedule_proposed"],["2032-02-29"])
        result = self.post(endpoint,{"state":"approved","revision":3,"note":"조건 발생 확인",
                                     "confirm_clause_qualifiers":True})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(self.client.get("/api/agenda",headers=self.owner).json()[0]["local_time"],"15:30")
        self.assertIn("DTSTART:20320229T063000Z", self.client.get("/api/agenda.ics",headers=self.owner).text)

    def test_pdf_region_and_scope(self):
        writer = PdfWriter()
        page = writer.add_blank_page(300,200)
        name = NameObject
        page[name("/Resources")] = DictionaryObject({name("/Font"):DictionaryObject({
            name("/F1"):DictionaryObject({name("/Type"):name("/Font"),name("/Subtype"):name("/Type1"),
                                         name("/BaseFont"):name("/Helvetica")})})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 14 Tf 30 130 Td (Fictional payment obligation.) Tj ET")
        page.replace_contents(stream)
        raw = io.BytesIO()
        writer.write(raw)
        result = self.client.post(f"/api/contracts/{self.contract}/versions",headers=self.owner,
            files={"file":("evidence.pdf",raw.getvalue())})
        self.assertEqual(result.status_code,200,result.text)
        region = "/api/versions/"+str(result.json()["version"])+"/regions/1"
        self.assertEqual(self.client.get(region,headers=self.other).status_code,404)
        result = self.client.get(region,headers=self.owner)
        self.assertEqual(result.status_code,200,result.text if result.status_code != 200 else "")
        self.assertTrue(result.content.startswith(b"\x89PNG"))
        stream.set_data(b"BT /F1 14 Tf 30 130 Td (Fictional payment due 2032-02-29.) Tj ET")
        page.replace_contents(stream)
        annotated = io.BytesIO()
        writer.write(annotated)
        processed = self.client.post(f"/api/contracts/{self.contract}/versions",headers=self.owner,data={"ocr":"true"},
                                     files={"file":("scanned-copy.pdf",annotated.getvalue())})
        self.assertEqual(processed.status_code,200,processed.text)
        version = processed.json()["version"]
        draft = self.post(f"/versions/{version}/obligations", {
            **self.base,"refs":[{"id":1,"quote":"Fictional payment due 2032-02-29."}]})
        self.assertEqual(draft.status_code,200,draft.text)
        route = f"/obligations/{draft.json()['id']}/review"
        review = {"state":"approved","revision":1,"note":"원본 이미지와 날짜 대조"}
        self.assertEqual(self.post(route, review).status_code,409)
        confirmed = self.post(route,{**review,"confirm_ocr_numbers":True})
        self.assertEqual(confirmed.status_code,200,confirmed.text)
        self.assertIs(confirmed.json()["history"][-1]["ocr_numbers_checked"],True)
        corrected_text = "Fictional payment due 2032-02-29. Checked."
        corrected = self.post(f"/versions/{version}/ocr/1/corrections",
                              {"text": corrected_text, "reason": "가상 원본 대조"})
        corrected.raise_for_status()
        corrected_draft = self.post(f"/versions/{version}/obligations", {
            **self.base, "action": "보정 원문 대조",
            "refs": [{"id": 1, "quote": corrected_text, "correction_id": corrected.json()["id"]}],
        })
        corrected_draft.raise_for_status()
        corrected_review = f"/obligations/{corrected_draft.json()['id']}/review"
        self.assertEqual(self.post(corrected_review, review).status_code, 409)
        self.post(corrected_review, {**review, "confirm_ocr_numbers": True}).raise_for_status()

    def test_admin_scope_and_purge(self):
        with transaction(self.engine) as connection:
            create_user(connection,"admin","secret","admin")
        admin = self.auth("admin")
        result = self.client.get("/api/admin/users",headers=admin)
        other_id = next(user["id"] for user in result.json() if user["name"]=="other")
        self.assertEqual(self.client.get("/api/admin/activity",headers=self.other).status_code,403)
        self.assertEqual(self.client.get("/api/admin/activity",headers=admin).status_code,200)
        access = f"/api/admin/contracts/{self.contract}/access/{other_id}"
        self.assertEqual(self.client.put(access,headers=self.other).status_code,403)
        self.assertEqual(self.client.put(access,headers=admin).status_code,200)
        self.assertEqual(self.client.get(f"/api/contracts/{self.contract}",headers=self.other).status_code,200)
        self.assertEqual(self.client.delete(access,headers=admin).status_code,200)
        with patch("ai_routes.provider",return_value=SimulatedModel()):
            self.assertEqual(self.post(f"/versions/{self.version}/analyze",{}).status_code,200)
        self.assertEqual(self.client.get("/api/admin/activity",headers=admin).json()["analyses"][0]["state"],"waiting")
        with transaction(self.engine) as connection:
            result = purge(connection,self.contract,str(self.contract))
        self.assertEqual(result["qdrant_collections"],1)
        self.assertEqual(self.client.get(f"/api/contracts/{self.contract}",headers=self.owner).status_code,404)

