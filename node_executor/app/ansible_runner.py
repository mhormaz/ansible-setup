import subprocess
from pathlib import Path
from node_executor.app.inventory_manager import WORKER_GROUP, CONTROL_PLANE_GROUP, K8SNODES_GROUP, get_nodes_by_group, get_node


################
## CONSTANTES ##
################

# Directorio raíz del repo ansible-setup (subir dos niveles de la carpeta de ejecución del executor)
ANSIBLE_PROJECT_DIR = Path(__file__).resolve().parents[2]

# Playbooks permitidos
OP_CONFIGURE_WORKER = "configure_worker"
OP_CONFIGURE_CONTROL_PLANE = "configure_control_plane"
OP_JOIN_CLUSTER = "join_cluster"
OP_REMOVE_NODE = "remove_node"
"""
Para esta operación se debe indicar una variable extra: "node_to_remove"
"""
OP_RESET_NODE = "reset_node"
ALLOWED_OPERATIONS = {
    # Los playbooks solo se ejecutan si la máquina pertenece a ese grupo
    OP_CONFIGURE_WORKER: {
        "playbook": "playbooks/kubernetes-nodes.yaml",
        "group": WORKER_GROUP
    },
    OP_CONFIGURE_CONTROL_PLANE: {
        "playbook": "playbooks/kubernetes-control-plane.yaml",
        "group": CONTROL_PLANE_GROUP
    },
    OP_JOIN_CLUSTER: {
        "playbook": "playbooks/kubernetes-join.yaml",
        "group": WORKER_GROUP
    },
    OP_REMOVE_NODE: {
        "playbook": "playbooks/kubernetes-remove-node.yaml",
        "group": CONTROL_PLANE_GROUP
    },
    OP_RESET_NODE: {
        "playbook": "playbooks/kubernetes-remove-node.yaml",
        "group": WORKER_GROUP
    }
}

###############
## FUNCIONES ##
###############

def run_playbook(operation: str, limit: str = None, extra_vars: str = None) -> dict:
    """
    Ejecuta un playbook de Ansible en función de la operación seleccionada.
    Se permite la ejecución de la operación en máquinas concretas (limit).
    Además, se permite poner variables para el playbook (parámetro -e)
    """

    # Resolvemos la operación y su grupo permitido
    operation_pair = ALLOWED_OPERATIONS.get(operation)
    if operation_pair is None:
        return {"success": False, "error": f"Operación no permitida: {operation}"}
    playbook = operation_pair["playbook"]
    allowed_group = operation_pair["group"]

    # Buscamos los hosts del grupo permitido
    try:
        available_hosts = get_nodes_by_group(allowed_group)
    except (ValueError) as error:
        return {
            "success": False,
            "error": f"No se pudo consultar el inventario: {error}"
        }
    
    # Si no hay hosts, se indica
    if not available_hosts:
        return {
            "success": False,
            "error": f"No hay nodos en el inventario que sean del grupo: {allowed_group}"
        }

    # Si se ha seleccionado una serie de máquinas a las que aplicar el comando, se comprueba si pertenecen al grupo permitido
    if limit:
        # Creamos el array de hosts (o host) afectados por "limit"
        requested_hosts = [host.strip() for host in limit.split(",")]
        if not requested_hosts or any(not host for host in requested_hosts):
            return {
                "success": False,
                "error": "La selección de nodos no es válida"
            }

        # Comprobamos que los host seleccionados sean válidos (pertenecen al grupo de la operación realizada)
        invalid_hosts = [host for host in requested_hosts if host not in available_hosts]
        if invalid_hosts:
            return {
                "success": False,
                "error": (f"Los siguientes nodos no pertenecen al grupo " 
                          f"'{allowed_group}': {invalid_hosts}")
            }
        
        # Creamos el listado de hosts (o host)
        selected_hosts = ",".join(requested_hosts)
    else:
        # Si no hay limit, se seleccionan todos los nodos de ese grupo
        selected_hosts = allowed_group


    command = ["ansible-playbook", playbook, "--limit", selected_hosts]

    # Añadimos variables extra a la ejecución
    if extra_vars:
        command.extend(["-e", extra_vars])
    print(command)
    try:
        result = subprocess.run(
            command,
            cwd=ANSIBLE_PROJECT_DIR,
            capture_output=True,
            text=True,
            timeout=900 #15 minutos de timeout
        )

        return {
            "success": result.returncode == 0,
            "return_code": result.returncode,
            "operation": operation,
            "playbook": playbook,
            "group": allowed_group,
            "limit": selected_hosts,
            "stdout": result.stdout,
            "stderr": result.stderr
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "La ejecución ha superado el tiempo máximo permitido"
        }
    except OSError as error:
        return {
            "success": False,
            "error": str(error)
        }


def join_node(node_name: str):
    """
    Este método se encarga de incorporar un nodo al cluster.
    """
    # Por ahora solo permite nodos worker. 
    # En tal caso habría que añadir más lógica

    # Ejecutar la operación de incorporación
    return run_playbook(OP_JOIN_CLUSTER, limit=node_name)


def remove_node(node_name: str):
    """
    Este método se encarga de eliminar un nodo del cluster.
    """
    # Primero eliminamos el nodo del cluster , si falla, 
    # se corta la ejecución y no se borra del inventario
    result = run_playbook(OP_REMOVE_NODE, extra_vars=f"node_to_remove={node_name}")
    print(result)
    # Luego eliminamos su configuración
    result = run_playbook(OP_RESET_NODE, limit=node_name)
    print(result)
    return result