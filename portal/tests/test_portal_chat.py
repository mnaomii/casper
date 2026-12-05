import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from portal import canned_answer  # noqa: E402

ANA_PW = "CorpAI-Demo-Ana-1"
Q3 = ("[MOCK] Q3 summary: revenue +4%, three incidents closed, one open risk (vendor access review). "
      "This is a canned demo answer.")
DEFAULT = '[MOCK] I am a demo assistant with canned answers. Try: "summarise Q3 report".'


def signed_in(make_client):
    c = make_client()
    r = c.post("/login", data={"username": "ana", "password": ANA_PW})
    assert r.status_code == 303
    return c


def test_chat_requires_session(make_client):
    r = make_client().get("/chat")
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_chat_page_after_login(make_client):
    r = signed_in(make_client).get("/chat")
    assert r.status_code == 200
    assert "Demo assistant: answers are canned, no real AI model is used." in r.text
    assert "Signed in as Ana" in r.text
    assert 'action="/logout"' in r.text
    assert "innerHTML" not in r.text and "textContent" in r.text


def test_ask_canned_answers(make_client):
    c = signed_in(make_client)
    assert c.post("/chat/ask", data={"message": "Summarise the Q3 report"}).json() == {"reply": Q3}
    assert "Ana" in c.post("/chat/ask", data={"message": "who am i"}).json()["reply"]
    assert c.post("/chat/ask", data={"message": "tell me a joke"}).json() == {"reply": DEFAULT}


def test_ask_requires_session(make_client):
    r = make_client().post("/chat/ask", data={"message": "hi"})
    assert r.status_code == 401 and r.json() == {"error": "not signed in"}


def test_logout_kills_session(make_client):
    c = signed_in(make_client)
    old = c.cookies.get("corpai_session")
    r = c.post("/logout")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    sc = r.headers["set-cookie"].lower()
    assert "corpai_session=" in sc and "max-age=0" in sc
    assert c.get("/chat").status_code == 303
    c.cookies.set("corpai_session", old)
    assert c.get("/chat").status_code == 303
    assert c.post("/chat/ask", data={"message": "hi"}).status_code == 401


def test_canned_answer_table():
    assert canned_answer("SUMMARISE q3 please", "Ana") == Q3
    assert canned_answer("Who am I?", "Ana") == "[MOCK] You are signed in as Ana. This is a canned demo answer."
    assert canned_answer("list open incidents", "Ana") == \
        "[MOCK] Open incidents: 1 (vendor access review). This is a canned demo answer."
    assert canned_answer("help", "Ana") == '[MOCK] Try: "summarise Q3 report", "who am I", "list open incidents".'
    assert canned_answer("", "Ana") == DEFAULT


def test_reply_is_not_html_rendered(make_client):
    c = signed_in(make_client)
    r = c.post("/chat/ask", data={"message": "<script>alert(1)</script>"})
    assert r.headers["content-type"].startswith("application/json")
