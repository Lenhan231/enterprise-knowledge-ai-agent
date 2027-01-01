"""Bounded process-local context; prior turns are never source evidence."""
from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from core.agents.decision_support.context_compression import History


@dataclass
class _Conversation:
    fingerprint: tuple
    touched: float
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    history: History = field(default_factory=History)
    users: int = 0


class ConversationStore:
    def __init__(self, *, capacity=100, ttl=1800, max_turns=24, max_chars=16_000, clock=time.monotonic):
        self.entries = OrderedDict()
        self.capacity, self.ttl, self.max_turns, self.max_chars, self.clock = (
            capacity, ttl, max_turns, max_chars, clock)

    @asynccontextmanager
    async def session(self, request):
        identity = request.identity
        if identity is None or not request.conversation_id:
            yield History()
            return
        now = self.clock()
        key = (identity.subject, request.conversation_id)
        fingerprint = (tuple(sorted(identity.permissions)), tuple(sorted(identity.document_roles)))
        for candidate, entry in list(self.entries.items()):
            if not entry.users and now - entry.touched >= self.ttl:
                del self.entries[candidate]
        if key not in self.entries:
            if len(self.entries) >= self.capacity:
                victim = next((k for k, v in self.entries.items() if not v.users), None)
                if victim is None:
                    raise RuntimeError('Conversation service is busy')
                del self.entries[victim]
            self.entries[key] = _Conversation(fingerprint, now)
        entry = self.entries[key]
        if entry.users >= 8:
            raise RuntimeError('Conversation is busy')
        entry.users += 1
        try:
            async with entry.lock:
                if entry.fingerprint != fingerprint:
                    entry.history.clear()
                    entry.fingerprint = fingerprint
                yield entry.history
        finally:
            entry.users -= 1
            entry.touched = self.clock()
            entry.history[:] = entry.history[-self.max_turns:]
            while entry.history and sum(len(v) for turn in entry.history for v in turn.values()) > self.max_chars:
                entry.history.pop(0)
            self.entries.move_to_end(key)


def resolve_clarification_choice(selection, history):
    """Resolve a UI choice against the clarification turn that offered it."""
    if not isinstance(selection, dict) or not history:
        return None
    index = selection.get('index')
    question = selection.get('question')
    if type(index) is not int or not 0 <= index < 3 or not isinstance(question, str) or not question.strip():
        return None
    for turn in reversed(history):
        if turn.get('question') != question:
            continue
        options = turn.get('clarification_options')
        scope = turn.get('scope') or turn.get('question')
        if (isinstance(options, list) and index < len(options)
                and isinstance(options[index], str) and isinstance(scope, str) and scope.strip()):
            return scope.strip(), index + 1, options[index], turn
    return None
