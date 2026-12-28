from fastapi import FastAPI
from contextlib import asynccontextmanager
import logging

from app.core.config import settings
from app.core.database import init_db, close_db
from app.core.security import setup_cors
from app.routers import health, cv, chat
from app.routers.company import router as company_router
from app.routers.jobs import router as jobs_router
from app.routers import feedback
from app.routers import session
from app.routers import access

from app.routers.explore import router as explore_router
from app.routers.market import router as market_router

from routers.sanofi.router import router as sanofi_router
from routers.savencia.router import router as savencia_router
from routers.sg.sg_assurances.router import router as sg_router
from routers.banque_de_france.router import router as bf_router
from routers.gestion_patrimoine.router import router as gp_router
from routers.top_offres.router import router as top_offres_router
from routers.immobilier.router import router as immobilier_router
from routers.immobilier.bdnb_router import router as immobilier_bdnb_router
from routers.immobilier.assistant_router import router as immobilier_assistant_router
from routers.immobilier.georisques_router import router as immobilier_georisques_router
from routers.immobilier.bati_router import router as immobilier_bati_router
from routers.immobilier.point_router import router as immobilier_point_router
from routers.immobilier.org_router import router as immobilier_org_router
from routers.sqli.router import router as sqli_router
from routers.beelix.router import router as beelix_router
from routers.wavestone.router import router as wavestone_router
from routers.kyc_pseudonymisation.router import router as kyc_router
from routers.agence402.router import router as agence402_router

# from apscheduler.schedulers.asyncio import AsyncIOScheduler
# from apscheduler.triggers.cron import CronTrigger
# from scheduler.job_pipeline import schedule_pipeline

from app.core.logging_config import setup_logging
setup_logging()

# Configure logging
# logging.basicConfig(
#     level=getattr(logging, settings.LOG_LEVEL),
#     format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
# )
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info(f"🚀 Starting AI Portfolio - Environment: {settings.ENVIRONMENT}")
    db_connected = await init_db()
    if not db_connected:
        logger.error("Failed to connect to database. Exiting...")
        raise Exception("Database connection failed")

    # Scheduler pipeline jobs (prod uniquement)
    # scheduler = AsyncIOScheduler()
    # if settings.ENVIRONMENT == "production":
    #     scheduler.add_job(schedule_pipeline, CronTrigger(hour="8,13,18"))
    #     scheduler.start()
    #     logger.info("✅ Scheduler démarré : pipeline jobs 3x/jour (8h, 13h, 18h)")

    yield

    # Shutdown
    # if settings.ENVIRONMENT == "production":
    #     scheduler.shutdown()
    # Shutdown
    logger.info("Shutting down Portfolio RAG API...")
    await close_db()


# Create FastAPI application
app = FastAPI(
    title="Portfolio CV",
    description="AI-powered portfolio cv with RAG capabilities",
    version="0.1.0",
    lifespan=lifespan,
    debug=True,
)

# Setup CORS
setup_cors(app)

# Include routers
app.include_router(health.router)
app.include_router(cv.router)
app.include_router(chat.router)
app.include_router(jobs_router)
app.include_router(company_router)
app.include_router(feedback.router)
app.include_router(session.router)
app.include_router(access.router)
app.include_router(explore_router)
app.include_router(market_router)

app.include_router(sanofi_router)
app.include_router(savencia_router)
app.include_router(sg_router)
app.include_router(bf_router)
app.include_router(gp_router)
app.include_router(top_offres_router)
app.include_router(immobilier_router)
app.include_router(immobilier_bdnb_router)
app.include_router(immobilier_assistant_router)
app.include_router(immobilier_georisques_router)
app.include_router(immobilier_bati_router)
app.include_router(immobilier_point_router)
app.include_router(immobilier_org_router)
app.include_router(sqli_router)
app.include_router(beelix_router)
app.include_router(wavestone_router)
app.include_router(kyc_router)
app.include_router(agence402_router)

@app.get("/")
async def root():
    return {
        "message": "Portfolio RAG API",
        "version": "0.1.0",
        "environment": settings.ENVIRONMENT,
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.ENVIRONMENT == "development"
    )