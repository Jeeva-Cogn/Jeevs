"""Intelligence routes — the dashboard and the analytics answers.

The Engineering Intelligence layer observes; these routes expose what it
sees. The dashboard is the rendered markdown; the analytics endpoint
returns the structured answers (token consumers, slowest workflows, gate
rejections, skill usage, plugin failures) for programmatic consumers. All
``read`` — intelligence never controls, and neither does its API.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from jeevs.api.security import get_platform, require
from jeevs.platform import Identity, JeevsPlatform

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


@router.get("/dashboard", response_class=Response)
async def dashboard(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> Response:
    return Response(content=platform.dashboard(), media_type="text/markdown")


@router.get("/analytics")
async def analytics(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    engine = platform.analytics()
    return {
        "token_consumers": engine.token_consumers(),
        "cost_by_directive": engine.cost_by_directive(),
        "model_usage": engine.model_usage(),
        "slowest_directives": engine.slowest_directives(),
        "budget_exceedances": engine.budget_exceedances(),
        "gate_rejections": engine.gate_rejections(),
        "standards_violations": engine.standards_violations(),
        "clarification_rate": engine.clarification_rate(),
        "collaboration_pairs": [
            {"pair": list(pair), "count": count}
            for pair, count in engine.collaboration_pairs()
        ],
        "skill_usage": engine.skill_usage(),
        "unused_skills": list(engine.unused_skills()),
        "plugin_failures": engine.plugin_failures(),
        "context_reuse": engine.context_reuse(),
    }
