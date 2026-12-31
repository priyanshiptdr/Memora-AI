"""FastAPI application entry point for Memora AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    analytics,
    auth,
    documents,
    evaluator,
    flashcards,
    health,
    knowledge_graph,
    learning_paths,
    ml,
    notifications,
    planner,
    questions,
    quizzes,
    rag,
    study_materials,
    subjects,
    syllabus,
)
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description="Memora AI — Learn Smarter. Remember Better. Achieve More.",
        docs_url="/docs" if settings.APP_ENV != "production" else None,
        redoc_url="/redoc" if settings.APP_ENV != "production" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(health.router, prefix=settings.API_V1_PREFIX)
    app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
    app.include_router(subjects.router, prefix=settings.API_V1_PREFIX)
    app.include_router(documents.router, prefix=settings.API_V1_PREFIX)
    app.include_router(rag.router, prefix=settings.API_V1_PREFIX)
    app.include_router(study_materials.router, prefix=settings.API_V1_PREFIX)
    app.include_router(questions.router, prefix=settings.API_V1_PREFIX)
    app.include_router(flashcards.router, prefix=settings.API_V1_PREFIX)
    app.include_router(quizzes.router, prefix=settings.API_V1_PREFIX)
    app.include_router(analytics.router, prefix=settings.API_V1_PREFIX)
    app.include_router(planner.router, prefix=settings.API_V1_PREFIX)
    app.include_router(notifications.router, prefix=settings.API_V1_PREFIX)
    app.include_router(knowledge_graph.router, prefix=settings.API_V1_PREFIX)
    app.include_router(learning_paths.router, prefix=settings.API_V1_PREFIX)
    app.include_router(evaluator.router, prefix=settings.API_V1_PREFIX)
    app.include_router(syllabus.router, prefix=settings.API_V1_PREFIX)
    app.include_router(ml.router, prefix=settings.API_V1_PREFIX)

    return app


app = create_app()
