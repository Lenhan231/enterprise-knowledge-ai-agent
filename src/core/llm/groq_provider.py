import os
import re
import threading
import time
from types import SimpleNamespace

from dotenv import load_dotenv
from openai import APIConnectionError, APITimeoutError, AuthenticationError, InternalServerError, OpenAI, RateLimitError

from core.database import search_settings
from core.llm import key_store, usage_log
from core.llm.llm_interface import LLMInterface
from core.agents.runtime import remaining, time_scale
from core.prompts.examples import GROQ_SMOKE_PROMPT


load_dotenv()


# Per-call timeout; eval raises it for slower self-hosted serving (quality runs, not latency runs).
CALL_TIMEOUT = float(os.getenv('LLM_CALL_TIMEOUT', '60'))
MAX_KEY_WAIT = 30  # seconds to wait for a key when all are rate-limited; a per-minute limit frees up within this
_out_until: dict[str, float] = {}  # Groq model -> when to ask Groq again; until then the open-weight model answers


def on_backup() -> bool:
    """Whether the open-weight model answers chat questions now: the administrator chose it, or Groq is down or used up."""
    mode = search_settings.local_model() if os.getenv("LOCAL_LLM_URL") else "off"
    return mode == "always" or mode == "backup" and any(until > time.monotonic() for until in _out_until.values())


class GroqProvider(LLMInterface):
    """OpenAI-compatible Groq provider with benchmark-safe model overrides."""

    def __init__(self, model: str | None = None, temperature: float = 0, api_key: str | None = None,
                 *, api_keys: list[str] | None = None, backup: bool = True):
        self._shared_keys = api_keys is None and api_key is None  # the server's keys plus those added on the page
        keys = api_keys if api_keys is not None else ([api_key] if api_key is not None else [
            *key_store.server_keys(), *key_store.web_keys()])
        keys = list(dict.fromkeys(key for key in keys if key))
        # An open-weight model in a container answers when there is no Groq key, or (backup) when Groq cannot.
        self._local = OpenAI(api_key="local", base_url=os.environ["LOCAL_LLM_URL"]) \
            if self._shared_keys and os.getenv("LOCAL_LLM_URL") and (backup or not keys) else None
        if not keys and self._local is None:
            raise ValueError("GROQ_API_KEY is not set")

        self.model_name = model or os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
        # Keep the historical attribute for existing benchmark callers.
        self.model = self.model_name
        self.temperature = temperature
        self.top_p = 1
        self.reasoning_effort = "none" if self.model_name.startswith("qwen/") else "low"
        self.last_usage: dict[str, int | None] | None = None
        self.last_model = self.model_name  # the model that wrote the last answer
        self.used_local = False
        # Evaluation only: GROQ_BASE_URL points the same calls at a self-hosted copy of the model (vLLM).
        self._self_hosted = bool(os.getenv('GROQ_BASE_URL'))
        self._server_key_count = len(key_store.server_keys()) if self._shared_keys else len(keys)
        self._keys = keys
        self._usable = set(range(len(keys)))
        self._clients = [self._connect(key) for key in keys]
        self.client = self._clients[0] if self._clients else self._local
        self._active = 0
        self._cooldowns = [0.0] * len(keys)
        self._lock = threading.Lock()
        self._last_rate_error = None

    @property
    def has_keys(self) -> bool:
        return bool(self._keys)

    @property
    def small(self) -> bool:
        """Whether the open-weight model would write the next answer."""
        self._sync_web_keys()
        return self._local is not None and (not self._usable or on_backup() and time_scale.get() > 1)

    @staticmethod
    def _connect(key: str) -> OpenAI:
        return OpenAI(api_key=key, base_url=os.getenv('GROQ_BASE_URL') or 'https://api.groq.com/openai/v1')

    def _sync_web_keys(self) -> None:
        """Follow keys added or removed on the page. Positions never change: a call in progress may hold one."""
        if not self._shared_keys:
            return
        web = key_store.web_keys()
        with self._lock:
            for key in web:
                if key not in self._keys:
                    self._keys.append(key)
                    self._cooldowns.append(0.0)
                    self._clients.append(self._connect(key))
            self._usable = {index for index, key in enumerate(self._keys)
                            if index < self._server_key_count or key in web}

    def generate(self, prompt: str, *, max_output_tokens: int = 1000, response_schema: dict | None = None) -> str:
        if not 1 <= max_output_tokens <= 4096:
            raise ValueError("Output token budget must be between 1 and 4096")
        self.last_usage = None
        started = time.monotonic()
        self._sync_web_keys()
        with self._lock:
            order = [index for offset in range(len(self._clients))
                     if (index := (self._active + offset) % len(self._clients)) in self._usable]
        # A request that started while Groq answered has too little time for the slow model; app/agents.py starts it again.
        mode = search_settings.local_model() if self._local is not None else "off"
        can_back_up = mode != "off" and isinstance(prompt, str) and time_scale.get() > 1
        use_local = self._local is not None and not order or (
            can_back_up and (mode == "always" or _out_until.get(self.model_name, 0) > time.monotonic()))
        response = self._create_local(prompt, max_output_tokens, response_schema) if use_local else None
        unreachable = None
        last_rate_error = self._last_rate_error
        rejected = None
        give_up = started + remaining(CALL_TIMEOUT)
        while response is None:
            for index in order:
                remaining(CALL_TIMEOUT)
                with self._lock:
                    cooling = self._cooldowns[index] > time.monotonic()
                if cooling:
                    continue
                try:
                    response = self._create(index, prompt, max_output_tokens, **({'response_schema': response_schema} if response_schema else {}))
                    with self._lock:
                        self._active = index
                    break
                except AuthenticationError as error:  # one revoked key must not stop the others
                    rejected = error
                    order = [other for other in order if other != index]
                except RateLimitError as error:
                    with self._lock:
                        self._cooldowns[index] = time.monotonic() + self._retry_after(error)
                        self._last_rate_error = error
                    last_rate_error = error
                except (APIConnectionError, InternalServerError) as error:
                    if self._local is None or isinstance(error, APITimeoutError):
                        raise
                    unreachable = error  # another key would meet the same problem
                    break
            if unreachable:
                break
            if response is None:
                with self._lock:
                    wait = min((self._cooldowns[index] for index in order), default=float('inf')) - time.monotonic()
                wait = max(0, wait) + 0.5
                # Leave a few seconds for the answer itself.
                if wait > MAX_KEY_WAIT or time.monotonic() + wait + 5 > give_up:
                    break
                time.sleep(wait)
        if response is None and self._local is not None:
            pause = 60 if unreachable else min((self._cooldowns[index] for index in order), default=0) - time.monotonic()
            _out_until[self.model_name] = time.monotonic() + min(max(pause, 60), 300)
            if can_back_up:
                use_local, response = True, self._create_local(prompt, max_output_tokens, response_schema)
        self.used_local = use_local
        self.last_model = os.getenv("LOCAL_LLM_MODEL", "local model") if use_local else self.model_name
        if response is None:
            raise unreachable or last_rate_error or rejected or RuntimeError('No Groq key is currently available')

        answer = response.output_text.strip()
        usage = getattr(response, "usage", None)
        self.last_usage = None if usage is None else {
            "input_tokens": self._token_count(usage, "input_tokens"),
            "output_tokens": self._token_count(usage, "output_tokens"),
            "total_tokens": self._token_count(usage, "total_tokens"),
        }
        usage_log.record(self.last_model, self.last_usage, round((time.monotonic() - started) * 1000))
        if not answer:
            raise RuntimeError(
                f"{'The local model' if use_local else 'Groq'} returned empty output "
                f"(status={getattr(response, 'status', None)}, "
                f"incomplete={getattr(response, 'incomplete_details', None)})"
            )
        return answer

    @staticmethod
    def _retry_after(error) -> float:
        """Seconds until Groq accepts this key again: from the header, else from the message, else a minute."""
        match = re.search(r'try again in ([\d.]+)s', str(error))
        try:
            seconds = float(error.response.headers.get('retry-after') or (match[1] if match else 60))
        except (ValueError, TypeError):
            seconds = 60
        return min(max(1, seconds), 3600)

    def _create(self, index, prompt, max_output_tokens, *, response_schema=None):
        for attempt in range(2):
            client = self._clients[index].with_options(timeout=remaining(CALL_TIMEOUT), max_retries=0)
            try:
                if response_schema:
                    schema = response_schema.copy()
                    instruction = schema.pop('description', 'Return only a response matching the supplied JSON schema.')
                    result = client.chat.completions.create(
                        model=self.model_name, messages=[{'role': 'system', 'content': instruction},
                            {'role': 'user', 'content': prompt}],
                        temperature=self.temperature, **(self._self_hosted_reasoning() if self._self_hosted else {'reasoning_effort': self.reasoning_effort}),
                        max_completion_tokens=max_output_tokens,
                        response_format={'type': 'json_schema', 'json_schema': {
                            'name': 'dashboard_response', 'strict': True, 'schema': schema}},
                    )
                    usage = result.usage
                    return SimpleNamespace(output_text=result.choices[0].message.content or '',
                        usage=None if usage is None else SimpleNamespace(
                            input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens,
                            total_tokens=usage.total_tokens))
                if self._self_hosted:  # vLLM: chat completions; Qwen's thinking off matches Groq's reasoning effort "none"
                    result = client.chat.completions.create(
                        model=self.model_name, messages=[{'role': 'user', 'content': prompt}],
                        temperature=self.temperature, max_tokens=max_output_tokens,
                        **self._self_hosted_reasoning())
                    usage = result.usage
                    return SimpleNamespace(output_text=result.choices[0].message.content or '',
                        usage=None if usage is None else SimpleNamespace(
                            input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens,
                            total_tokens=usage.total_tokens))
                return client.responses.create(
                    model=self.model_name, input=prompt, temperature=self.temperature,
                    reasoning={"effort": self.reasoning_effort}, max_output_tokens=max_output_tokens,
                    **({"top_p": self.top_p} if self.top_p != 1 else {}),
                )
            except InternalServerError as error:
                # 503 "over capacity" is model-wide, so another key does not help; one short retry often does.
                if attempt or error.status_code != 503:
                    raise
                time.sleep(min(1.0, remaining(CALL_TIMEOUT)))

    def _create_local(self, prompt, max_output_tokens, response_schema):
        if not isinstance(prompt, str):
            raise ValueError("The local model reads text only")
        messages, options = [{'role': 'user', 'content': prompt}], {}
        if response_schema:
            schema = response_schema.copy()
            if instruction := schema.pop('description', 'Return only a response matching the supplied JSON schema.'):
                messages.insert(0, {'role': 'system', 'content': instruction})
            options['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'response', 'schema': schema}}
        result = self._local.with_options(timeout=remaining(CALL_TIMEOUT), max_retries=0).chat.completions.create(
            model=os.getenv("LOCAL_LLM_MODEL", "local model"), messages=messages, temperature=self.temperature, max_tokens=max_output_tokens,
            extra_body={'chat_template_kwargs': {'enable_thinking': False}}, **options)
        usage = result.usage
        return SimpleNamespace(output_text=result.choices[0].message.content or '',
            usage=None if usage is None else SimpleNamespace(
                input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens, total_tokens=usage.total_tokens))

    def _self_hosted_reasoning(self):
        # vLLM: Qwen's thinking is a chat-template switch (off = Groq's "none"); gpt-oss takes reasoning_effort as Groq does.
        if self.model_name.startswith('qwen/'):
            return {'extra_body': {'chat_template_kwargs': {'enable_thinking': False}}}
        return {'reasoning_effort': self.reasoning_effort}

    @staticmethod
    def _token_count(usage, field: str) -> int | None:
        value = getattr(usage, field, None)
        return value if isinstance(value, int) else None

    def close(self) -> None:
        for client in [*self._clients, *([self._local] if self._local else [])]:
            client.close()


if __name__ == "__main__":
    provider = GroqProvider()
    try:
        print(provider.generate(GROQ_SMOKE_PROMPT))
    finally:
        provider.close()
