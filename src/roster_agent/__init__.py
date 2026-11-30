"""Roster requirement collection agent (modular monolith).

Layering (constitution VII):
    domain        -> stdlib + domain interfaces only
    application   -> ports + domain
    infrastructure-> implements ports (db, llm, queue, auth, privacy, audit)
    interface     -> apps/api, apps/worker
"""

__version__ = "0.1.0"
