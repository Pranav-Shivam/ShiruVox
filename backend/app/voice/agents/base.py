import abc
from typing import Any, Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider


class Agent(abc.ABC):
    name: str = "agent"
    system_prompt: str = ""

    def __init__(self, provider_name: str = "openai", model: Optional[str] = None) -> None:
        self.provider_name = provider_name
        self.model = model

    def _complete_sync(self, messages: list[ChatMessage]) -> str:
        provider = get_provider(self.provider_name)
        return provider.complete(messages, model=self.model).text

    @abc.abstractmethod
    async def act(self, *args: Any, **kwargs: Any) -> Any: ...
