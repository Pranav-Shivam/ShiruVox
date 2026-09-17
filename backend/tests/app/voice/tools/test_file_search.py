import uuid

from app.voice.tools.file_search import FileSearchTool
from core.config import get_settings


async def test_file_search_indexes_and_finds_a_local_text_file(tmp_path):
    settings = get_settings()
    user_id = uuid.uuid4().hex[:32]
    files_root = tmp_path / "voice_files"
    files_root.mkdir()
    (files_root / "notes.txt").write_text("The launch window opens at dawn on Tuesday.", encoding="utf-8")

    tool = FileSearchTool(user_id=user_id, files_root=str(files_root))
    result = await tool.run(query="When does the launch window open?", reindex=True)

    assert result.ok
    assert "dawn" in result.content.lower() or "tuesday" in result.content.lower()
