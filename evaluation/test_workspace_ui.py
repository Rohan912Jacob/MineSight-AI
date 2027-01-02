"""Offline UI checks. No reports, Ollama process or writable index required."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from streamlit.testing.v1 import AppTest
from src import minesight_workspace as ui

APP = Path(__file__).resolve().parents[1] / "app_minesight.py"


def state():
    return SimpleNamespace(pending_question="",pending_clarification="",intent="",
                           companies=[],original_question="",resolved_question="")


class Workspace(unittest.TestCase):
    def setUp(self):
        self.ask = Mock(return_value=dict(answer="An example answer."))
        self.index = Mock(return_value=(None,[dict(filename="doc")]))
        self.server = Mock()
        docs = {"doc":dict(company="BHP", title="Sample report")}
        fakes = {
            "src.company_search": SimpleNamespace(ask=self.ask,catalogue=lambda rows:docs,ROUTER_VERSION="test"),
            "src.conversation_state": SimpleNamespace(ConversationState=state,
                resolve_conversation=lambda q,*args:q,update_clarification_state=Mock()),
            "src.llm": SimpleNamespace(MODEL_NAME="test"),
            "src.index_manager": SimpleNamespace(load_combined_index=self.index),
            "src.production_dashboard": SimpleNamespace(render_dashboard=Mock()),
            "src.multi_upload": SimpleNamespace(render_document_manager=Mock()),
            "src.report_explorer": SimpleNamespace(render_explorer=Mock()),
            "src.ui_components": SimpleNamespace(display_assistant_response=Mock()),
        }
        for ctx in (patch.dict(sys.modules,fakes),patch.object(ui,"cached_model",Mock()),
                    patch.object(ui,"ensure_server",self.server)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.app=AppTest.from_file(str(APP),default_timeout=15).run()
        self.assertFalse(self.app.exception)
        self.fakes=fakes

    def submit(self,q):
        self.app.chat_input[0].set_value(q).run()
        self.assertFalse(self.app.exception)

    def click(self,key):
        self.app.button(key=key).click().run()
        self.assertFalse(self.app.exception)

    def test_chat_lands_first(self):
        self.assertEqual(len(self.app.chat_input),1)
        self.assertEqual(len(self.app.session_state["messages"]),0)
        self.server.assert_not_called()

    def test_greeting_and_company(self):
        self.submit("Hello!")
        self.submit("bhp")
        self.assertIn("Sample report",self.app.session_state["messages"][-1]["content"])
        self.server.assert_not_called()
        self.click("starter_4_0")
        self.assertEqual(self.ask.call_count,1)

    def test_upload_shortcut(self):
        self.click("ms_upload")
        self.fakes["src.multi_upload"].render_document_manager.assert_called_once()
        self.click("ms_return")
        self.submit("hello")
        saved = ui.transcript(self.app.session_state["messages"])
        self.click("ms_upload")
        self.assertEqual(self.app.session_state["ms_page"], "documents")
        self.click("ms_return")
        self.assertEqual(saved, ui.transcript(self.app.session_state["messages"]))
        self.server.assert_not_called()

    def test_navigation_and_reset(self):
        self.click("ms_card_share")
        self.assertEqual(self.ask.call_count,1)
        for name in ("analytics","explore","documents","chat"):
            self.click("ms_"+name)
        self.fakes["src.production_dashboard"].render_dashboard.assert_called_once()
        self.fakes["src.multi_upload"].render_document_manager.assert_called_once()
        self.fakes["src.report_explorer"].render_explorer.assert_called_once()
        self.assertIn("An example answer.",ui.transcript(self.app.session_state["messages"]))
        self.click("ms_plus")
        self.assertEqual(self.app.session_state["messages"],[])

    def test_empty_answer_can_retry(self):
        self.ask.return_value={"answer":None}
        self.submit("What was production?")
        self.assertEqual(self.app.session_state["messages"],[])
        self.assertTrue(self.app.warning)
        self.ask.return_value={"answer":"Recovered"}
        next(b for b in self.app.button if b.label=="Retry question").click().run()
        self.assertEqual(self.app.session_state["messages"][-1]["content"],"Recovered")

    def test_index_failure_leaves_navigation(self):
        self.index.side_effect=ValueError("Missing index")
        self.app.run()
        self.assertTrue(self.app.warning)
        self.click("ms_explore")
        self.fakes["src.report_explorer"].render_explorer.assert_called_once()

    def test_render_fallback(self):
        self.fakes["src.ui_components"].display_assistant_response.side_effect=ValueError("bad chart")
        self.submit("What was production?")
        self.assertTrue(self.app.warning)
        self.assertTrue(any("An example answer." in el.value for el in self.app.markdown))
