from typing import Iterator, Optional

from app.chat.persona import PERSONAS
from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.schema import MessageSchema
from app.llm.base import ChatMessage, LLMError
from app.llm.registry import get_provider
from app.retrieval.service import RetrievalService
from core.config import get_settings
from core.utils.id import generate_id

HISTORY_LIMIT = 10


class ChatService:
    def __init__(self) -> None:
        self._conversations = ConversationRepository()
        self._messages = MessageRepository()
        self._retrieval = RetrievalService()

    def send_message(
        self,
        client,
        user_id: str,
        source_type: str,
        source_id: str,
        content: str,
        persona_id: Optional[str] = None,
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> Iterator[str]:
        provider_name = provider_name or get_settings().llm_default_provider
        conversation = self._conversations.get_or_create(client, user_id, source_type, source_id)
        self._messages.insert(
            client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="user", content=content)
        )

        hits = self._retrieval.hybrid_search(
            client, source_type, source_id, content, page_number=page_number, page_window=page_window,
            provider_name=provider_name, api_key=api_key,
        )
        context_text = "\n\n".join(h.text for h in hits)
        citations = [{"chunk_id": h.chunk_id, "page_number": h.page_number, "timestamp_seconds": h.timestamp_seconds}
                     for h in hits]

        # NOTE: list_by_conversation returns the OLDEST page first (ORDER BY created_at ASC).
        # Fetch everything and take the last HISTORY_LIMIT in Python — page=1,page_size=HISTORY_LIMIT
        # would silently drop the just-inserted current message once a conversation exceeds
        # HISTORY_LIMIT messages, which would break correctness (the LLM would never see the
        # actual current question). This has no dedicated test in this task's brief; do not
        # "simplify" it back to a single paginated call.
        history_items, _ = self._messages.list_by_conversation(client, conversation.id, page=1, page_size=10_000)
        history = [ChatMessage(role=m.role, content=m.content) for m in history_items[-HISTORY_LIMIT:]]

        persona = PERSONAS.get(persona_id) if persona_id else None
        system_prompt = persona.system_prompt if persona else "You are a helpful tutor answering questions about the provided material."
        messages = [
            ChatMessage(role="system", content=f"{system_prompt}\n\nRelevant context:\n{context_text}"),
            *history,
        ]

        provider = get_provider(provider_name, api_key=api_key)
        accumulated = []
        try:
            for text_chunk in provider.stream(messages):
                accumulated.append(text_chunk)
                yield text_chunk
            self._messages.insert(
                client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                       persona_id=persona_id, content="".join(accumulated), citations=citations,
                                       status="ok")
            )
        except LLMError:
            self._messages.insert(
                client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                       persona_id=persona_id, content="".join(accumulated), citations=citations,
                                       status="failed")
            )
            raise

    def _build_context_and_history(self, client, source_type, source_id, query, page_number, page_window, provider_name, api_key=None):
        hits = self._retrieval.hybrid_search(
            client, source_type, source_id, query, page_number=page_number, page_window=page_window,
            provider_name=provider_name, api_key=api_key,
        )
        context_text = "\n\n".join(h.text for h in hits)
        citations = [{"chunk_id": h.chunk_id, "page_number": h.page_number, "timestamp_seconds": h.timestamp_seconds}
                     for h in hits]
        return context_text, citations

    def dual_learner_turn(
        self,
        client,
        user_id: str,
        source_type: str,
        source_id: str,
        user_message: Optional[str] = None,
        persona_a: str = "lucas",
        persona_b: str = "marcus",
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> Iterator[tuple[str, str]]:
        provider_name = provider_name or get_settings().llm_default_provider
        conversation = self._conversations.get_or_create(client, user_id, source_type, source_id)

        if user_message:
            self._messages.insert(
                client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="user", content=user_message)
            )

        query_text = user_message or "Continue the discussion."
        context_text, citations = self._build_context_and_history(
            client, source_type, source_id, query_text, page_number, page_window, provider_name, api_key,
        )
        provider = get_provider(provider_name, api_key=api_key)

        for persona_id in (persona_a, persona_b):
            persona = PERSONAS[persona_id]
            # Same fix as Task 5's send_message: list_by_conversation returns oldest-first,
            # so fetch everything and slice the most recent HISTORY_LIMIT in Python — do not
            # revert to a naive page_size=HISTORY_LIMIT call.
            history_items, _ = self._messages.list_by_conversation(client, conversation.id, page=1, page_size=10_000)
            history = [ChatMessage(role=m.role, content=m.content) for m in history_items[-HISTORY_LIMIT:]]
            messages = [
                ChatMessage(role="system", content=f"{persona.system_prompt}\n\nRelevant context:\n{context_text}"),
                *history,
            ]
            accumulated = []
            try:
                for text_chunk in provider.stream(messages):
                    accumulated.append(text_chunk)
                    yield persona_id, text_chunk
                self._messages.insert(
                    client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                           persona_id=persona_id, content="".join(accumulated), citations=citations,
                                           status="ok")
                )
            except LLMError:
                self._messages.insert(
                    client, MessageSchema(id=generate_id(), conversation_id=conversation.id, role="assistant",
                                           persona_id=persona_id, content="".join(accumulated), citations=citations,
                                           status="failed")
                )
                raise
