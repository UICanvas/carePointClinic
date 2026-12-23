from types import SimpleNamespace

from app.services.redaction import redact
from app.services.summarizer import AzureOpenAISummarizer, RuleSummarizer

NOTE_TEXT = ("Patient Anita Sen (MRN-1001, DOB 1978-04-12, phone 555-0101-2233) reports frequent headaches. "
             "BP 148/92 today. Assessment: suboptimal blood pressure control. Plan: continue lisinopril 10 mg daily and review in two weeks. "
             "Email anita.sen@example.com for the results. SSN 123-45-6789.")


def test_redaction_removes_direct_identifiers_but_keeps_clinical_content():
    out = redact(NOTE_TEXT, ["Anita Sen"], ["MRN-1001"])
    for leaked in ("Anita", "Sen", "MRN-1001", "1978-04-12", "555-0101", "anita.sen@example.com", "123-45-6789"):
        assert leaked not in out, leaked
    assert "BP 148/92" in out and "lisinopril 10 mg" in out and "[PATIENT]" in out


class Spy:
    name = "spy"

    def __init__(self):
        self.received = []

    def summarize(self, redacted_text):
        self.received.append(redacted_text)
        return "Spy summary of headaches and BP control."


def test_summaries_are_drafts_built_only_from_redacted_text_and_need_approval(ctx):
    spy = Spy()
    ctx.app.state.summarizer = spy
    p = ctx.ids["p_anita"]
    note = ctx.get("rao", f"/patients/{p}/notes").json()[0]
    assert note["summary_status"] == "none" and note["ai_generated"] is False
    draft = ctx.post("rao", f"/patients/{p}/notes/{note['id']}/summary").json()
    assert draft["summary_status"] == "draft" and draft["ai_generated"] is True and draft["draft_summary"].startswith("Spy summary")
    sent = spy.received[0]  # what the summarizer (possibly an external LLM) actually received
    for identifier in ("Anita", "MRN-1001", "1978-04-12", "555-0101", "anita.sen@example.com", "123-45-6789"):
        assert identifier not in sent, identifier
    assert "BP 148/92" in sent  # clinical content is preserved
    approved = ctx.post("rao", f"/patients/{p}/notes/{note['id']}/summary/approve").json()
    assert approved["summary_status"] == "approved"
    assert ctx.post("rao", f"/patients/{p}/notes/{note['id']}/summary/approve").status_code == 409  # nothing left to approve
    assert {"GENERATE_SUMMARY", "APPROVE_SUMMARY"} <= {e["action"] for e in ctx.audit(patient_id=p)}


def test_cannot_approve_a_summary_that_does_not_exist_or_reach_another_clinicians_notes(ctx):
    p = ctx.ids["p_anita"]
    note = ctx.get("rao", f"/patients/{p}/notes").json()[0]
    assert ctx.post("rao", f"/patients/{p}/notes/{note['id']}/summary/approve").status_code == 409
    assert ctx.post("chen", f"/patients/{p}/notes/{note['id']}/summary").status_code == 404
    assert ctx.post("rao", f"/patients/{p}/notes/999/summary").status_code == 404
    assert ctx.post("rao", f"/patients/{ctx.ids['p_ravi']}/notes/{note['id']}/summary").status_code == 404  # note belongs to Anita


def test_regenerating_a_summary_resets_approval(ctx):
    p = ctx.ids["p_anita"]
    nid = ctx.get("rao", f"/patients/{p}/notes").json()[0]["id"]
    ctx.post("rao", f"/patients/{p}/notes/{nid}/summary")
    ctx.post("rao", f"/patients/{p}/notes/{nid}/summary/approve")
    again = ctx.post("rao", f"/patients/{p}/notes/{nid}/summary").json()
    assert again["summary_status"] == "draft"  # a new draft must be re-approved


def test_clinicians_write_and_list_notes_and_validation_applies(ctx):
    p = ctx.ids["p_ravi"]
    assert ctx.post("rao", f"/patients/{p}/notes", {"text": "Reviewed inhaler technique."}).status_code == 201
    assert ctx.post("rao", f"/patients/{p}/notes", {"text": ""}).status_code == 422
    assert ctx.post("rao", f"/patients/{p}/notes", {"text": "x" * 5001}).status_code == 422
    assert [n["text"] for n in ctx.get("rao", f"/patients/{p}/notes").json()] == ["Reviewed inhaler technique."]


def test_rule_summarizer_keeps_the_clinically_relevant_sentences():
    out = RuleSummarizer().summarize("Weather was nice. Patient reports chest pain. Parking was hard. Plan: review in a week.")
    assert "chest pain" in out and "Plan" in out and "Weather" not in out


def test_azure_openai_adapter_sends_only_the_given_text_to_the_configured_deployment():
    calls = []

    class FakeCompletions:
        def create(self, **kw):
            calls.append(kw)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="  Short summary.  "))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    out = AzureOpenAISummarizer(client=client, deployment="gpt-clinical").summarize("[PATIENT] has headaches.")
    assert out == "Short summary." and calls[0]["model"] == "gpt-clinical" and calls[0]["temperature"] == 0
    roles = [m["role"] for m in calls[0]["messages"]]
    assert roles == ["system", "user"] and calls[0]["messages"][1]["content"] == "[PATIENT] has headaches."
    assert "Do not add diagnoses" in calls[0]["messages"][0]["content"]
