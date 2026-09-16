import hashlib
import uuid


def generate_id() -> str:
    return hashlib.sha256(uuid.uuid4().bytes).hexdigest()[:32]
