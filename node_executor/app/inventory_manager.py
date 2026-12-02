
from pathlib import Path
import subprocess
import json
import re
import yaml

################
## CONSTANTES ##
################

# Directorio raíz del repo ansible-setup (subir dos niveles de la carpeta de ejecución del executor)
ANSIBLE_PROJECT_DIR = Path(__file__).resolve().parents[2]

# Directorios del inventario
INVENTORY_DIR = ANSIBLE_PROJECT_DIR / "inventory"
INVENTORY_FILE = INVENTORY_DIR / "hosts.yaml"
HOST_VARS_DIR = INVENTORY_DIR / "host_vars"
GROUP_VARS_DIR = INVENTORY_DIR / "group_vars"

# Groupos y roles
WORKER_GROUP = "workers"
CONTROL_PLANE_GROUP = "control_planes"
# Grupos del inventario y su rol. El rol representa el nombre del tipo de nodo que es. Es el singular del nombre del grupo (plural).
NODE_GROUPS = {
    WORKER_GROUP: "worker",
    CONTROL_PLANE_GROUP: "control_plane"
}

# Variables del host
ANSIBLE_HOST = "ansible_host"
ANSIBLE_USER = "ansible_user"
ANSIBLE_PORT = "ansible_port" 



###############
## FUNCIONES ##
###############

def _load_yaml(file_path: Path) -> dict:
    """
    Se encarga de leer un archivo YAML y devuelve su contenido, en forma de diccionario.
    """

    with file_path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}

   
def _load_json_inventory() -> any:
    """
    Se encarga leer la salida del comando ansible-inventory para generar un json del inventario
    """
    # Recuperamos el inventario actual
    result = subprocess.run(
        # No es necesario especificar el inventario
        ["ansible-inventory", "-i", str(INVENTORY_FILE), "--list"],
        cwd=ANSIBLE_PROJECT_DIR,
        capture_output=True,
        text=True,
        check=True
    )

    # Lo cargamos usando la biblioteca json (es el formato del inventario que devuelve el comando anterior)
    return json.loads(result.stdout)


def _get_node_data(name: str, role: str) -> dict:
    """
    Se encarga de obtener los datos de un host concreto. 
    Se comprueba su archivo YAML en el directorio host_vars.
    """

    host_vars = {}
    # Archivo con las variables del nodo
    host_vars_file = HOST_VARS_DIR / f"{name}.yaml"
    if host_vars_file.exists():
        host_vars = _load_yaml(host_vars_file)

    return {
        "name": name,
        "role": role,
        "ip_address": host_vars.get(ANSIBLE_HOST),
        "ssh_user": host_vars.get(ANSIBLE_USER),
        "ssh_port": host_vars.get(ANSIBLE_PORT, 22) # Si no existe, por defecto el puerto shh es 22
    }


def get_inventory_hosts_list() -> list[str]:
    """
    Se encarga de devolver un listado con todas las máquinas del inventario.
    """

    # Lo cargamos usando la biblioteca json (es el formato del inventario que devuelve el comando anterior)
    inventory = _load_json_inventory()

    # Guardamos dentro de un set los hosts
    hosts = set()
    for group in inventory.values():
        if isinstance(group, dict):
            hosts.update(group.get("hosts", []))

    return sorted(hosts)


def get_hosts_by_group(group_name: str) -> list[str]:
    """
     Se encarga de devolver un listado con todas las máquinas de un grupo seleccionado.
    """

    # Devolvemos los hots del grupo seleccionado
    inventory = _load_json_inventory()
    group = inventory.get(group_name, {})
    return group.get("hosts", [])


def get_nodes() -> dict[str,list]:
    """
    Se encarga de devolver un listado con todas las máquinas del inventario mostrando sus datos (nombre, rol, grupo...).
    """

    nodes = {WORKER_GROUP: [], CONTROL_PLANE_GROUP: []}
    # Itera el inventario por clave (grupo) valor (rol) de los datos del grupo y rol
    for group_name, role in NODE_GROUPS.items():
        # Nodos de un grupo concreto
        hosts = get_hosts_by_group(group_name)
        nodes[group_name] = [_get_node_data(name, role) for name in hosts]

    return nodes


def get_node(name: str) -> dict | None:
    """
    Devuelve los datos de un nodo existente. Si no, devuelve None.
    """

    # Expresión regular para el nombre del nodo, letras, números, con un carácter como mínimo, que no sea ni "-" ni "_".
    # Ejemplos: a, a_, 1, 1123, nodo1, worker1, control-plane1, control_plane
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        raise ValueError("El nombre del nodo no es válido")

    for group_name, hosts in get_nodes().items():
        # Si existe el nombre del nodo especificado, se devuelven sus datos
        if name in hosts:
            # NODE_GROUPS[group_name] resuelve el nombre del rol del grupo
            return _get_node_data(name, NODE_GROUPS[group_name])

    return None
