from fastapi import APIRouter

from app.api.v1 import (
    accounts,
    admin,
    advisor,
    analytics,
    assets,
    auth,
    goals,
    gold,
    health,
    holdings,
    imports,
    ppf,
    tax,
    transactions,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(assets.router)
api_router.include_router(transactions.router)
api_router.include_router(holdings.router)
api_router.include_router(ppf.router)
api_router.include_router(gold.router)
api_router.include_router(imports.router)
api_router.include_router(analytics.router)
api_router.include_router(tax.router)
api_router.include_router(goals.router)
api_router.include_router(admin.router)
api_router.include_router(advisor.router)
