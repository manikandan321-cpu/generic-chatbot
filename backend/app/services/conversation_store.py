
import json
import threading
import time

from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field


class ConversationStoreCapacityError(RuntimeError):
    """Raised when no conversation slot can safely be allocated."""


@dataclass
class _ConversationEntry:
    history: list[dict] = field(default_factory=list)
    last_access: float = 0.0
    active_sessions: int = 0
    lock: threading.RLock = field(
        default_factory=threading.RLock
    )


class ConversationStore:
    """
    Bounded, in-memory conversation storage.

    Features:
    - Idle-session expiration.
    - Maximum conversation count.
    - Maximum stored history length and size.
    - Per-conversation locking.
    - Rollback of newly appended messages when a request fails.

    This store is process-local and is not persistent.
    """

    def __init__(
        self,
        max_conversations: int = 250,
        ttl_seconds: int = 1800,
        max_history_messages: int = 40,
        max_history_chars: int = 100_000,
        clock=None,
    ):
        if max_conversations < 1:
            raise ValueError(
                "max_conversations must be positive."
            )

        if ttl_seconds < 1:
            raise ValueError(
                "ttl_seconds must be positive."
            )

        if max_history_messages < 2:
            raise ValueError(
                "max_history_messages must be at least 2."
            )

        if max_history_chars < 256:
            raise ValueError(
                "max_history_chars must be at least 256."
            )

        self.max_conversations = max_conversations
        self.ttl_seconds = ttl_seconds
        self.max_history_messages = max_history_messages
        self.max_history_chars = max_history_chars

        self._clock = clock or time.monotonic
        self._entries = OrderedDict()
        self._guard = threading.RLock()

    @staticmethod
    def _history_size(history):
        return sum(
            len(
                json.dumps(
                    message,
                    ensure_ascii=False,
                    default=str,
                )
            )
            for message in history
        )

    def _purge_expired_locked(self, now):
        expired_ids = [
            conversation_id
            for conversation_id, entry in self._entries.items()
            if (
                entry.active_sessions == 0
                and now - entry.last_access >= self.ttl_seconds
            )
        ]

        for conversation_id in expired_ids:
            del self._entries[conversation_id]

        return len(expired_ids)

    def cleanup(self):
        """Remove idle, expired conversations and return the count."""

        with self._guard:
            return self._purge_expired_locked(self._clock())

    def _make_room_locked(self):
        while len(self._entries) >= self.max_conversations:
            evict_id = next(
                (
                    conversation_id
                    for conversation_id, entry
                    in self._entries.items()
                    if entry.active_sessions == 0
                ),
                None,
            )

            if evict_id is None:
                raise ConversationStoreCapacityError(
                    "Conversation capacity is temporarily full."
                )

            del self._entries[evict_id]

    @contextmanager
    def session(self, conversation_id: str):
        """
        Get a conversation history while serializing access to that
        conversation. Only successful request changes are retained.
        """

        if not isinstance(conversation_id, str) or not conversation_id:
            raise ValueError(
                "conversation_id must be a non-empty string."
            )

        with self._guard:
            now = self._clock()
            self._purge_expired_locked(now)

            entry = self._entries.get(conversation_id)

            if entry is None:
                self._make_room_locked()

                entry = _ConversationEntry(
                    last_access=now,
                )

                self._entries[conversation_id] = entry

            entry.active_sessions += 1
            entry.last_access = now
            self._entries.move_to_end(conversation_id)

        try:
            with entry.lock:
                original_length = len(entry.history)

                try:
                    yield entry.history
                except BaseException:
                    # The chat handler only appends during a request.
                    # Remove this request's partial messages on failure.
                    del entry.history[original_length:]
                    raise
                else:
                    self._trim_history(entry.history)

        finally:
            with self._guard:
                entry.active_sessions -= 1
                entry.last_access = self._clock()

                if self._entries.get(conversation_id) is entry:
                    self._entries.move_to_end(conversation_id)

    def _compact_latest_turn(self, history):
        """
        Keep the latest user turn and final assistant answer when
        older-turn trimming alone cannot meet the configured limits.
        Intermediate tool-call messages are removed from stored history.
        """

        user_indexes = [
            index
            for index, message in enumerate(history)
            if message.get("role") == "user"
        ]

        if user_indexes:
            start = user_indexes[-1]
            user_message = history[start]

            final_assistant = next(
                (
                    message
                    for message in reversed(history[start + 1:])
                    if (
                        message.get("role") == "assistant"
                        and not message.get("tool_calls")
                    )
                ),
                None,
            )

            compacted = [
                {
                    "role": "user",
                    "content": str(
                        user_message.get("content") or ""
                    ),
                }
            ]

            if final_assistant is not None:
                compacted.append({
                    "role": "assistant",
                    "content": str(
                        final_assistant.get("content") or ""
                    ),
                })

            history[:] = compacted
        else:
            history[:] = history[-self.max_history_messages:]

        # Bound stored text. The response already returned to the
        # user is unaffected; this is only the future model context.
        content_budget = max(
            16,
            (self.max_history_chars - 256) // max(1, len(history)),
        )

        for message in history:
            content = message.get("content")

            if (
                isinstance(content, str)
                and len(content) > content_budget
            ):
                suffix = "… [trimmed from stored context]"
                message["content"] = (
                    content[:max(0, content_budget - len(suffix))]
                    + suffix
                )

        # If JSON overhead still pushes the context above the limit,
        # remove oldest messages until the stored history is bounded.
        while (
            len(history) > self.max_history_messages
            or self._history_size(history) > self.max_history_chars
        ):
            if len(history) <= 1:
                if history:
                    history.clear()
                break

            del history[0]

    def _trim_history(self, history):
        """Trim complete older turns before compacting the latest turn."""

        while (
            len(history) > self.max_history_messages
            or self._history_size(history) > self.max_history_chars
        ):
            user_indexes = [
                index
                for index, message in enumerate(history)
                if message.get("role") == "user"
            ]

            if len(user_indexes) >= 2:
                # Drop the oldest complete user turn.
                del history[:user_indexes[1]]
            else:
                self._compact_latest_turn(history)
                break

    @property
    def conversation_count(self):
        with self._guard:
            self._purge_expired_locked(self._clock())
            return len(self._entries)

    def contains(self, conversation_id: str) -> bool:
        with self._guard:
            self._purge_expired_locked(self._clock())
            return conversation_id in self._entries