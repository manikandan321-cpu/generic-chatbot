
import json

import pytest

from app.services.conversation_store import (
    ConversationStore,
    ConversationStoreCapacityError,
)


def test_history_is_retained_between_sessions():
    store = ConversationStore()

    with store.session("conversation-1") as history:
        history.append({
            "role": "user",
            "content": "Hello",
        })

    with store.session("conversation-1") as history:
        assert history == [{
            "role": "user",
            "content": "Hello",
        }]


def test_failed_request_rolls_back_new_messages():
    store = ConversationStore()

    with store.session("conversation-1") as history:
        history.append({
            "role": "user",
            "content": "First question",
        })

    with pytest.raises(RuntimeError):
        with store.session("conversation-1") as history:
            history.append({
                "role": "user",
                "content": "Failed question",
            })
            raise RuntimeError("Simulated request failure")

    with store.session("conversation-1") as history:
        assert [m["content"] for m in history] == [
            "First question"
        ]


def test_old_complete_turns_are_removed():
    store = ConversationStore(max_history_messages=4)

    with store.session("conversation-1") as history:
        for number in range(1, 4):
            history.extend([
                {
                    "role": "user",
                    "content": f"Question {number}",
                },
                {
                    "role": "assistant",
                    "content": f"Answer {number}",
                },
            ])

    with store.session("conversation-1") as history:
        assert history == [
            {"role": "user", "content": "Question 2"},
            {"role": "assistant", "content": "Answer 2"},
            {"role": "user", "content": "Question 3"},
            {"role": "assistant", "content": "Answer 3"},
        ]


def test_history_size_is_bounded():
    store = ConversationStore(
        max_history_messages=10,
        max_history_chars=256,
    )

    with store.session("conversation-1") as history:
        history.extend([
            {"role": "user", "content": "Question " * 100},
            {"role": "assistant", "content": "Answer " * 1000},
        ])

    with store.session("conversation-1") as history:
        serialized = json.dumps(
            history,
            ensure_ascii=False,
        )

        assert len(serialized) <= 256
        assert len(history) <= 10


def test_expired_conversations_are_removed():
    now = [100.0]

    store = ConversationStore(
        ttl_seconds=10,
        clock=lambda: now[0],
    )

    with store.session("old-conversation"):
        pass

    now[0] = 111.0

    assert store.cleanup() == 1
    assert not store.contains("old-conversation")


def test_least_recently_used_idle_session_is_evicted():
    store = ConversationStore(max_conversations=2)

    with store.session("first"):
        pass

    with store.session("second"):
        pass

    # Make "first" the most recently used conversation.
    with store.session("first"):
        pass

    with store.session("third"):
        pass

    assert store.contains("first")
    assert not store.contains("second")
    assert store.contains("third")
    assert store.conversation_count == 2


def test_capacity_error_when_all_sessions_are_active():
    store = ConversationStore(max_conversations=1)

    with store.session("active"):
        with pytest.raises(ConversationStoreCapacityError):
            with store.session("another"):
                pass


def test_invalid_conversation_id_is_rejected():
    store = ConversationStore()

    with pytest.raises(ValueError):
        with store.session(""):
            pass