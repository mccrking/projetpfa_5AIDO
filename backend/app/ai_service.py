import logging, sys, threading
from pathlib import Path
from fastapi import HTTPException
from .journal import fail, to_core


class AIService:
    def __init__(self, settings):
        self.settings = settings
        self.state = "disabled"
        self.lock = threading.Lock()
        if settings.enable_ai:
            self.state = "starting"
            if settings.ai_runtime == "lightweight":
                self._initialize()
            else:
                threading.Thread(
                    target=self._initialize, daemon=True, name="pfa-ai-initializer"
                ).start()

    def _initialize(self):
        try:
            if self.settings.ai_module_root:
                root = Path(self.settings.ai_module_root).resolve()
                if not (root / "ai/inference.py").is_file():
                    raise ValueError("Configured AI module directory missing")
                sys.path.insert(0, str(root))
            from ai.inference import make_analyzer
            from ai.assistant import ConsultationAssistant, HybridRouter, RuleRouter, SemanticRouter
            from ai.journal_tools import JournalTools

            if self.settings.ai_runtime == "lightweight":
                self.tools = JournalTools(make_analyzer(kind="baseline_v2"))
                self.assistant = ConsultationAssistant(RuleRouter())
            else:
                self.tools = JournalTools(make_analyzer(device=self.settings.ai_device))
                self.assistant = ConsultationAssistant(
                    HybridRouter(SemanticRouter(device=self.settings.ai_device))
                )
            # Warm model weights before accepting private requests. These strings
            # are software warm-up fixtures, never added to training or reports.
            for language in ["fr", "en", "ar"]:
                self.tools.analyzer.analyze("Journal entry.", language)
            self.state = "ready"
        except Exception as exc:
            logging.getLogger("pfa").warning(
                "ai_initialization_failed type=%s", type(exc).__name__
            )
            self.state = "unavailable"

    def _run(self, callback):
        if self.state != "ready":
            fail(503, "ai_unavailable", "Analysis service is not ready")
        if not self.lock.acquire(timeout=1):
            fail(429, "ai_busy", "Analysis service is busy; retry later")
        try:
            return callback()
        except HTTPException:
            raise
        except Exception as exc:
            # Third-party model exceptions may contain source text. Retain only
            # their class, never their message or traceback, in server logs.
            logging.getLogger("pfa").warning(
                "ai_request_failed type=%s", type(exc).__name__
            )
            fail(503, "ai_unavailable", "Analysis could not be completed; retry later")
        finally:
            self.lock.release()

    def analyze(self, data, entry_id):
        core = {
            "id": entry_id,
            "text": data.text,
            "language": data.language,
            "date": data.journal_date.isoformat(),
            "self_rating": data.self_rating,
        }
        return self._run(
            lambda: self.tools.run(
                {"action": "analyze_entry", "consent": True, "entries": [core]}
            )["entries"][0]
        )

    def review(self, items, owner):
        def calculate():
            if not items:
                return {"review": {"status": "no_entries"}, "trends": {"weeks": []}}
            return self.tools.run(
                {
                    "action": "review_period",
                    "consent": True,
                    "entries": to_core(items, owner),
                }
            )

        return self._run(calculate)

    def consult(self, request, items, owner, today):
        body = request.model_dump(mode="json", exclude_none=True)
        body["consent"] = True
        return self._run(
            lambda: self.assistant.run(
                body, actor_id=owner, entries=to_core(items, owner), today=today
            )
        )
