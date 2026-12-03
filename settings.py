"""Shared ranking policy. Existing score weights and calendar-day semantics retained."""
import os
RANKING_DAYS = int(os.environ.get("NTU_RANKING_DAYS", "7"))
FAVORITE_WEIGHT = int(os.environ.get("NTU_FAVORITE_WEIGHT", "1"))
if not 1 <= RANKING_DAYS <= 365 or not 0 <= FAVORITE_WEIGHT <= 100:
    raise ValueError("排行榜天數須為 1–365，收藏權重須為 0–100")
