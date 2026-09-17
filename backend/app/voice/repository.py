from app.voice.schema import VoiceFactSchema, VoiceTurnSchema
from core.utils.id import generate_id

VOICE_TURNS_TABLE = "public.shiruvox_voice_turns"
VOICE_FACTS_TABLE = "public.shiruvox_voice_facts"


def _dict_to_turn(r: dict) -> VoiceTurnSchema:
    return VoiceTurnSchema(id=r["id"], user_id=r["user_id"], session_id=r["session_id"],
                            role=r["role"], content=r["content"], salience=r["salience"],
                            created_at=r.get("created_at"))


def _dict_to_fact(r: dict) -> VoiceFactSchema:
    return VoiceFactSchema(id=r["id"], user_id=r["user_id"], text=r["text"],
                            source_turn_id=r.get("source_turn_id"), created_at=r.get("created_at"))


class VoiceTurnRepository:
    def insert(self, client, turn: VoiceTurnSchema) -> VoiceTurnSchema:
        turn_id = turn.id or generate_id()
        client.execute(
            f"INSERT INTO {VOICE_TURNS_TABLE} (id, user_id, session_id, role, content, salience) "
            f"VALUES (%s, %s, %s, %s, %s, %s)",
            [turn_id, turn.user_id, turn.session_id, turn.role, turn.content, turn.salience],
        )
        cols, rows = client.fetch(f"SELECT * FROM {VOICE_TURNS_TABLE} WHERE id=%s", [turn_id])
        return _dict_to_turn(dict(zip(cols, rows[0])))

    def recent_by_session(self, client, user_id: str, session_id: str, limit: int = 50) -> list[VoiceTurnSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {VOICE_TURNS_TABLE} WHERE user_id=%s AND session_id=%s "
            f"ORDER BY created_at ASC LIMIT %s",
            [user_id, session_id, limit],
        )
        return [_dict_to_turn(dict(zip(cols, row))) for row in rows]


class VoiceFactRepository:
    def insert(self, client, fact: VoiceFactSchema) -> VoiceFactSchema:
        fact_id = fact.id or generate_id()
        client.execute(
            f"INSERT INTO {VOICE_FACTS_TABLE} (id, user_id, text, source_turn_id) VALUES (%s, %s, %s, %s)",
            [fact_id, fact.user_id, fact.text, fact.source_turn_id],
        )
        cols, rows = client.fetch(f"SELECT * FROM {VOICE_FACTS_TABLE} WHERE id=%s", [fact_id])
        return _dict_to_fact(dict(zip(cols, rows[0])))

    def list_by_user(self, client, user_id: str, limit: int = 20) -> list[VoiceFactSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {VOICE_FACTS_TABLE} WHERE user_id=%s ORDER BY created_at DESC LIMIT %s",
            [user_id, limit],
        )
        return [_dict_to_fact(dict(zip(cols, row))) for row in rows]
