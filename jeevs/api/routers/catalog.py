"""Catalog routes — the organization, the skill library, the plugin runtime.

Read-only inspection of what the platform *is*: which specialists exist and
where they sit, which skills are available at which versions, and which
capability plugins are hosted and healthy. All require ``read``; none
mutate anything — the catalog is fixed data (organization, skills) plus
live health (plugins).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from jeevs.api.security import get_platform, require
from jeevs.platform import Identity, JeevsPlatform

router = APIRouter(tags=["catalog"])


@router.get("/organization")
async def organization(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    specialists = []
    for spec in platform.org.specialists():
        placement = platform.org.placement(spec.specialist_id)
        specialists.append({
            "specialist_id": spec.specialist_id,
            "name": spec.name,
            "ownership": spec.ownership,
            "division": placement.division.division_id,
            "department": placement.department.department_id,
            "task_class": spec.task_class.value,
            "plugins": list(spec.plugins),
            "skills": list(spec.skills),
        })
    return {"count": len(specialists),
            "specialists": sorted(specialists, key=lambda s: s["specialist_id"])}


@router.get("/organization/{specialist_id}")
async def specialist(
    specialist_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        spec = platform.org.get(specialist_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    placement = platform.org.placement(specialist_id)
    return {
        "specialist_id": spec.specialist_id,
        "name": spec.name,
        "mission": spec.mission,
        "ownership": spec.ownership,
        "responsibilities": list(spec.responsibilities),
        "escalation_path": list(placement.escalation_path),
        "task_class": spec.task_class.value,
        "plugins": list(spec.plugins),
        "skills": list(spec.skills),
        "gates": list(spec.gates),
        "token_budget": spec.token_budget,
        "context_budget": spec.context_budget,
    }


@router.get("/skills")
async def skills(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    return {"skills": [
        {
            "skill_id": pkg.skill_id,
            "version": pkg.version,
            "status": pkg.meta.status.value,
            "name": pkg.manifest.name,
        }
        for pkg in sorted(platform.library.all(), key=lambda p: p.skill_id)
    ]}


@router.get("/skills/{skill_id}")
async def skill(
    skill_id: str,
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    try:
        pkg = platform.library.get(skill_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return {
        "skill_id": pkg.skill_id,
        "version": pkg.version,
        "status": pkg.meta.status.value,
        "name": pkg.manifest.name,
        "description": pkg.manifest.description,
        "technologies": list(pkg.meta.technologies),
        "requires": [{"skill": d.skill, "constraint": d.constraint}
                     for d in pkg.meta.requires],
        "sections": sorted(pkg.sections),
    }


@router.get("/plugins")
async def plugins(
    platform: JeevsPlatform = Depends(get_platform),
    _: Identity = Depends(require("read")),
) -> dict:
    health = platform.runtime.health.snapshot()
    return {"plugins": [
        {
            "plugin_id": reg.plugin_id,
            "version": reg.version,
            "available": reg.available,
            "provides": list(reg.provides),
            "health": health.get(reg.plugin_id, {}),
        }
        for reg in platform.runtime.plugins()
    ]}
