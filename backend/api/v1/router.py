from fastapi import APIRouter

from api.v1.audio.routes import router as audio_router
from api.v1.auth.routes import router as auth_router
from api.v1.chat.routes import router as chat_router
from api.v1.dictation.routes import router as dictation_router
from api.v1.documents.routes import router as documents_router
from api.v1.eval.routes import router as eval_router
from api.v1.health.routes import router as health_router
from api.v1.notes.routes import router as notes_router
from api.v1.pr_review.routes import router as pr_review_router
from api.v1.retrieval.routes import router as retrieval_router
from api.v1.search.routes import router as search_router
from api.v1.study.routes import router as study_router
from api.v1.system.routes import router as system_router
from api.v1.voice.routes import router as voice_router
from api.v1.youtube.routes import router as youtube_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(retrieval_router, prefix="/retrieval")
api_router.include_router(documents_router, prefix="/documents")
api_router.include_router(youtube_router, prefix="/youtube")
api_router.include_router(study_router, prefix="/study")
api_router.include_router(chat_router, prefix="/chat")
api_router.include_router(notes_router, prefix="/notes")
api_router.include_router(search_router, prefix="/search")
api_router.include_router(voice_router, prefix="/voice")
api_router.include_router(audio_router, prefix="/audio")
api_router.include_router(system_router, prefix="/system")
api_router.include_router(dictation_router, prefix="/dictation")
api_router.include_router(pr_review_router, prefix="/pr_review")
api_router.include_router(eval_router, prefix="/eval")
