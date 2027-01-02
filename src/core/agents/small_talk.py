"""Fixed replies to greetings, only for when the small open-weight model answers: it needs minutes for a "hi" and then
searches the documents for it. The whole message must match, so "chào bạn, nghỉ phép mấy ngày?" is still a question."""
import os
import re

from core.agents.guardrails import _plain
from core.llm import key_store
from core.llm.groq_provider import on_backup

_TAIL = r"( (ban|bot|em|ad|admin|a|nha|nhe|nhieu|there|all|you))*"
_HELLO = re.compile(rf"(hi+|hello+|helo|hey+|alo|a lo|chao|xin chao|good (morning|afternoon|evening)){_TAIL}"
                    r"|(ban|m|may|bot) (la|ten) (ai|gi)( (vay|the|z|v))?"
                    r"|ban (co the )?(lam|giup) (duoc |minh |toi )*(gi|nhung gi)( (vay|the))?"
                    r"|who are you|what can you do")
_THANKS = re.compile(rf"(ok |oke )?(cam on|thanks|thank you|tks)( so much| very much)?{_TAIL}|(ok |oke )?(bye+|goodbye|tam biet){_TAIL}|ok|oke|okay")
_ENGLISH = re.compile(r"\b(good|goodbye|thanks|thank|you|there|all)\b")


def _small_model_answers() -> bool:
    return bool(os.getenv("LOCAL_LLM_URL")) and (on_backup() or not (key_store.server_keys() or key_store.web_keys()))


def reply(question: str) -> str | None:
    """The reply to a message that is only a greeting or thanks; None for every question, and always None with Groq."""
    plain = " ".join(re.sub(r"[^\w\s]", " ", _plain(question)).split())
    hello = _HELLO.fullmatch(plain)
    if not (hello or _THANKS.fullmatch(plain)) or not _small_model_answers():
        return None
    if _ENGLISH.search(plain):
        return ("Hello! I answer questions about the company's documents and sales data. What would you like to know?" if hello
                else "You're welcome. Ask me whenever you need something else.")
    return ("Chào bạn! Mình trả lời câu hỏi về tài liệu và số liệu của công ty. Bạn cần tìm gì?" if hello
            else "Không có gì, bạn cần thêm gì cứ hỏi mình nhé.")
