"""
sync_intervals_job.py — Script standalone para sincronizar métricas de Intervals.icu
a Neon PostgreSQL cada 3 horas desde cron local o GitHub Actions (opcional).

Uso:
  python3 sync_intervals_job.py          # Solo sincroniza si ya pasaron >= 3 horas
  python3 sync_intervals_job.py --force  # Fuerza la sincronización inmediata
"""

import sys

from database import init_db
from intervals_service import run_auto_sync_if_due


def main() -> int:
    init_db()
    force = "--force" in sys.argv
    res = run_auto_sync_if_due(force=force, days=30)
    print(f"[Intervals Sync Job] {res}")
    if res.get("ran") and not res.get("ok"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
