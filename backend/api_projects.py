import os

from fastapi import APIRouter
from pydantic import BaseModel

from core import projects

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectReq(BaseModel):
    name: str
    path: str


@router.get("")
async def list_all():
    return projects.list_projects()


@router.post("")
async def create(req: ProjectReq):
    if not req.path.strip():
        return {"success": False, "error": "Folder does not exist."}
    path = os.path.realpath(req.path)
    if not os.path.isdir(path):
        return {"success": False, "error": "Folder does not exist."}
    return {"success": True, "project": projects.add_project(req.name, path)}


@router.delete("/{pid}")
async def remove(pid: str):
    projects.delete_project(pid)
    return {"success": True}