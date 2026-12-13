from fastapi import FastAPI, HTTPException
# Validador para clases
from pydantic import BaseModel, Field, SecretStr
from node_executor.app.ansible_runner import run_playbook, join_node, remove_node as remove_node_from_cluster
from node_executor.app.inventory_manager import get_nodes, add_node, update_node, remove_node


app = FastAPI(
    title="Node Executor",
    description="Servicio de ejecución de operaciones Ansible",
    version="1.0.0"
)


#######################
## CLASES VALIDADORAS##
#######################

# Clase para validar la creación de un nodo
class NodeCreate(BaseModel):
    name: str
    role: str
    ip_address: str
    ssh_user: str
    ssh_port: int = Field(default=22, ge=1, le=65535)
    # Las contraseñas no son obligatorias, esto es principalmente para el caso del control plane
    ssh_password: SecretStr | None = None
    become_password: SecretStr | None = None

# Clase para validar la actualización de un nodo
class NodeUpdate(BaseModel):
    ip_address: str
    ssh_user: str
    ssh_port: int = Field(default=22, ge=1, le=65535)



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



@app.post("/operations/{operation}")
async def execute_operation(operation: str, limit: str | None = None):
    """
    Las operaciones son: \n
    - configure_worker
    - configure_control_plane
    - join_cluster
    - remove_node
    - reset_node
    """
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
            ssh_port=node.ssh_port,
            ssh_password=(
                node.ssh_password.get_secret_value()
                if node.ssh_password is not None
                else None
            ),
            become_password=(
                node.become_password.get_secret_value()
                if node.become_password is not None
                else None
            )
        )

    except Exception as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.put("/nodes/{name}")
async def edit_node(name: str, node: NodeUpdate):
    try:
        return update_node(
            name=name,
            ip_address=node.ip_address,
            ssh_user=node.ssh_user,
            ssh_port=node.ssh_port
        )

    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete("/nodes/{name}")
async def delete_node(name: str):
    
    try:
        # Primero se intenta borrar del cluster
        result = remove_node_from_cluster(name)
        if not result["success"]:
            raise HTTPException(status_code=500, detail=str(result))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(result))

    try:
        # Después, del inventario. Mostramos la respuesta de la api
        return remove_node(name)
    except Exception as error:
        raise HTTPException(status_code=404, detail=str(error))
    

@app.post("/nodes/{node_name}/joincluster")
def join_cluster(node_name: str):
    result = join_node(node_name)
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result)
    return result