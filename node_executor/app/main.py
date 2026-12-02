import subprocess
import json
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from node_executor.app.ansible_runner import run_playbook
from node_executor.app.inventory_manager import get_nodes, add_node, remove_node


class NodeCreate(BaseModel):
    name: str
    role: str
    ip_address: str
    ssh_user: str
    ssh_port: int = Field(default=22, ge=1, le=65535)

app = FastAPI(
    title="Node Executor",
    description="Servicio de ejecución de operaciones Ansible",
    version="1.0.0"
)


#################
## OPERACIONES ##
#################

@app.get("/")
async def root():
    return {"service": "Node Executor", "status": "running"}


@app.get("/health")
async def health():
    return {"status": "healthy"}

@app.get("/nodes")
async def list_nodes():
    try:
        return get_nodes()
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))

# Las operaciones son: configure_worker, configure_control_plane
@app.post("/operations/{operation}")
async def execute_operation(operation: str, limit: str | None = None):
    result = run_playbook(operation, limit)
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result)
    return result


@app.post("/nodes", status_code=201)
async def create_node(node: NodeCreate):
    try:
        return add_node(
            name=node.name,
            role=node.role,
            ip_address=node.ip_address,
            ssh_user=node.ssh_user,
            ssh_port=node.ssh_port
        )

    except Exception as error:
        raise HTTPException(status_code=400, detail=str(error))
    
@app.delete("/nodes/{name}")
async def delete_node(name: str):
    try:
        return remove_node(name)

    except Exception as error:
        raise HTTPException(status_code=404, detail=str(error))
    
