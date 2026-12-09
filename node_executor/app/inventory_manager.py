"""Temporary files.

Este módulo sirve para manipular el inventario de Ansible de este repositorio.
Se utilizan los archivos físicos para determinar el inventario, tanto para
lectura como para escritura. 

De forma simple, se permite leer el inventario, crear nuevos nodos y eliminar los existentes.
Un nodo necesita un nombre, la dirección ip del mismo y un usuario para operar.
"""

from pathlib import Path
import subprocess
import json
import re
import yaml
import ipaddress
import os
import tempfile

################
## CONSTANTES ##
################

# Directorio raíz del repo Ansible-setup (subir dos niveles de la carpeta de ejecución del executor)
ANSIBLE_PROJECT_DIR = Path(__file__).resolve().parents[2]

# Directorios del inventario
INVENTORY_DIR = ANSIBLE_PROJECT_DIR / "inventory"
INVENTORY_FILE = INVENTORY_DIR / "hosts.yaml"
HOST_VARS_DIR = INVENTORY_DIR / "host_vars"
GROUP_VARS_DIR = INVENTORY_DIR / "group_vars"
# Directorio de contraseñas cifradas
VAULT_PASSWORD_FILE = (Path.home() / ".config/ansible/vault-password")

# Groupos y roles
WORKER_GROUP = "workers"
CONTROL_PLANE_GROUP = "control_planes"
K8SNODES_GROUP = "k8sNodes"
# Grupos del inventario y su rol. El rol representa el nombre del tipo de nodo que es. Es el singular del nombre del grupo (plural).
NODE_GROUPS = {
    WORKER_GROUP: "worker",
    CONTROL_PLANE_GROUP: "control_plane"
}

# Variables del host
ANSIBLE_HOST = "ansible_host"
ANSIBLE_USER = "ansible_user"
ANSIBLE_PORT = "ansible_port" 
ANSIBLE_PASSWORD = "ansible_password"
ANSIBLE_BECOME_PASSWORD = "ansible_become_password"


# Clase para que el lector de yaml no intente resolver las variables encriptadas (por la palabra !vault)
class AnsibleVaultLoader(yaml.SafeLoader):
    pass

AnsibleVaultLoader.add_constructor("!vault", lambda loader, node: loader.construct_scalar(node))


###############
## FUNCIONES ##
###############

# Funciones usando los comandos de Ansible (se mantienen en el código por ahora, pero se borrarán)
@DeprecationWarning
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
@DeprecationWarning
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
@DeprecationWarning
def get_hosts_by_group(group_name: str) -> list[str]:
    """
     Se encarga de devolver un listado con todas las máquinas de un grupo seleccionado.
    """

    # Devolvemos los hots del grupo seleccionado
    inventory = _load_json_inventory()
    group = inventory.get(group_name, {})
    return group.get("hosts", [])


# Funciones de inventario usando los archivos físicos del inventario

### Funciones utilitarias ###

def __load_yaml(file_path: Path) -> dict:
    """
    Se encarga de leer un archivo YAML y devuelve su contenido, en forma de diccionario.
    """

    with file_path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file, Loader=AnsibleVaultLoader) or {}


def __write_yaml(file_path: Path, data: dict) -> None:
    """
    Este método se encarga de escribir un archivo YAML de forma segura.
    Transforma a texto de forma segura, escapando caracteres especiales.
    """

    file_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=file_path.parent, delete=False) as temp_file:
            yaml.safe_dump(data, temp_file, sort_keys=False, allow_unicode=True)
            temp_path = Path(temp_file.name)
        os.replace(temp_path, file_path)

    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()


def __write_text(file_path: Path, content: str) -> None:
    """
    Este método se encarga de escribir texto en un archivo, creando un archivo temporal.
    """

    file_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=file_path.parent, delete=False) as temp_file:
            temp_file.write(content)
            temp_path = Path(temp_file.name)
        os.replace(temp_path, file_path)

    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()


def __get_group_hosts(inventory: dict, group_name: str) -> list[str]:
    """
    Este método se encarga de obtener los hosts de un grupo del inventario especificados.
    """

    try:
        groups = inventory["all"]["children"]["k8sNodes"]["children"]
        # Si la lista de hosts esta vacía, devuelve un None. Así evitamos el error al ejecutar hosts.keys()
        hosts = groups[group_name]["hosts"] or {}
        return list(hosts.keys())

    except KeyError:
        raise ValueError(f"No se encuentra el grupo '{group_name}' en el inventario")


def __get_inventory_group(inventory: dict, group_name: str) -> dict:
    """
    Este método se encarga de devolver la estructura de un grupo del inventario.
    """

    try:
        return inventory["all"]["children"]["k8sNodes"]["children"][group_name]

    except KeyError:
        raise ValueError(f"No se encuentra el grupo '{group_name}' en el inventario")


def __get_node_data(name: str, role: str) -> dict:
    """
    Este método se encarga de obtener los datos de un host concreto. 
    Se comprueba su archivo YAML en el directorio host_vars.
    """

    host_vars = {}
    # Archivo con las variables del nodo
    host_vars_file = HOST_VARS_DIR / f"{name}.yaml"
    if host_vars_file.exists():
        host_vars = __load_yaml(host_vars_file)

    return {
        "name": name,
        "role": role,
        "ip_address": host_vars.get(ANSIBLE_HOST),
        "ssh_user": host_vars.get(ANSIBLE_USER),
        "ssh_port": host_vars.get(ANSIBLE_PORT, 22) # Si no existe, por defecto el puerto shh es 22
    }


def __validate_node_name(name: str) -> None:
    """
    Este método se encarga de comprobar que el nombre del nodo sea válido.
    """

    # Expresión regular para el nombre del nodo, letras, números, con un carácter como mínimo, que no sea ni "-" ni "_".
    # Ejemplos: a, a_, 1, 1123, nodo1, worker1, control-plane1, control_plane
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        raise ValueError("El nombre del nodo no es válido")


def __validate_node_conn(ip_address: str, ssh_user: str, ssh_port: int) -> None:
    """
    Este método se encarga de validar los datos comunes de un nodo. Estos datos pertenecen
    a la parte de la comunicación del nodo.
    """
    # Validación de dirección IP
    try:
        ipaddress.ip_address(ip_address)
    except ValueError:
        raise ValueError("La dirección IP no es válida")

    # Validación de usuario SSH
    if not isinstance(ssh_user, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", ssh_user):
        raise ValueError("El usuario SSH no es válido")

    # Validación de puerto
    if not isinstance(ssh_port, int) or isinstance(ssh_port, bool):
        raise ValueError("El puerto SSH debe ser un número entero")
    if not 1 <= ssh_port <= 65535:
        raise ValueError("El puerto SSH debe estar entre 1 y 65535")


def __encrypt_variable(name: str, value: str) -> str:
    """
    Este método se encarga de encriptar valores usando la clave de Ansible Vault.
    Genera la clave valor que irá dentro del YAML correspondiente.
    La clave que se usa para cifrar se genera automáticamente al preparar el nodo Control Plane.
    """
    result = subprocess.run(
        [
            "ansible-vault",
            "encrypt_string",
            "--vault-password-file",
            str(VAULT_PASSWORD_FILE),
            "--encrypt-vault-id",
            "default"
        ],
        input=value,
        capture_output=True,
        text=True,
        check=True
    )

    return f"{name}: {result.stdout.strip()}"


### Funciones pensadas para ser expuestas ###

def get_nodes() -> dict[str,list]:
    """
    Se encarga de devolver un listado con todas las máquinas del inventario mostrando sus datos (nombre, rol, grupo...).
    """

    inventory = __load_yaml(INVENTORY_FILE)
    nodes = {WORKER_GROUP: [], CONTROL_PLANE_GROUP: []}

    # Itera el inventario por clave (grupo) valor (rol) de los datos del grupo y rol
    for group_name, role in NODE_GROUPS.items():
        # Nodos de un grupo concreto
        hosts = __get_group_hosts(inventory, group_name)
        nodes[group_name] = [ __get_node_data(name, role) for name in hosts]

    return nodes


def get_nodes_by_group(group_name: str) -> list[str]:
    """
    Devuelve un listado de los nodos del grupo solicitado
    """

    inventory = __load_yaml(INVENTORY_FILE)
    return __get_group_hosts(inventory, group_name)


def get_node(name: str) -> dict | None:
    """
    Devuelve los datos de un nodo existente. Si no, devuelve None.
    """

    __validate_node_name(name)

    inventory = __load_yaml(INVENTORY_FILE)  

    for group_name, role in NODE_GROUPS.items():
        hosts = __get_group_hosts(inventory, group_name)
        # Si existe el nombre del nodo especificado, se devuelven sus datos
        if name in hosts:
            return __get_node_data(name, role)

    return None


def add_node(name: str, role: str, ip_address: str, ssh_user: str, ssh_port: int = 22, ssh_password: str = None, become_password: str = None) -> dict:
    """
    Este método se encarga de registrar un nodo en el inventario de Ansible, validando los datos introducidos.
    """

    __validate_node_name(name)

    # Validación del rol
    group_name = None
    for allowed_group, allowed_role in NODE_GROUPS.items():
        if allowed_role == role:
            group_name = allowed_group
            break
    if group_name is None:
        raise ValueError(f"Rol no válido: {role}")

    # Validación de los campos relacionados con la conexión del nodo
    __validate_node_conn(ip_address, ssh_user, ssh_port)

    # Lectura de inventario
    inventory = __load_yaml(INVENTORY_FILE)

    # Comprobación de que no existe ya en los grupos gestionados
    for current_group in NODE_GROUPS:
        if name in __get_group_hosts(inventory, current_group):
            raise ValueError(f"El nodo '{name}' ya está registrado")

    # Comprobación de que no existe un host_vars con ese nombre
    host_vars_file = HOST_VARS_DIR / f"{name}.yaml"
    if host_vars_file.exists():
        raise ValueError(f"Ya existe un archivo de configuración para '{name}'")

    # Obtención del grupo de destino
    group = __get_inventory_group(inventory, group_name)
    hosts = group.setdefault("hosts", {})

    # Adición del nodo al inventario
    hosts[name] = None

    # Creación de variables específicas del nodo
    host_vars = {
        ANSIBLE_HOST: ip_address,
        ANSIBLE_USER: ssh_user,
        ANSIBLE_PORT: ssh_port,
    }

    # Generación del YAML de las variables normales
    yaml_content = yaml.safe_dump(
        host_vars,
        sort_keys=False,
        allow_unicode=True
    )

    # Añadimos al YAML creado de forma segura las variables cifradas
    if ssh_password:
            yaml_content += "\n" + __encrypt_variable(ANSIBLE_PASSWORD, ssh_password) + "\n"
    if become_password:
            yaml_content += "\n" + __encrypt_variable(ANSIBLE_BECOME_PASSWORD, become_password) + "\n"

    # Escritura host_vars encriptada
    __write_text(host_vars_file, yaml_content)

    try:
        # Actualización del inventario
        __write_yaml(INVENTORY_FILE, inventory)

    except Exception:
        # Si falla el inventario, eliminar el host_vars recién creado
        host_vars_file.unlink(missing_ok=True)
        raise

    return {
        "name": name,
        "role": role,
        "ip_address": ip_address,
        "ssh_user": ssh_user,
        "ssh_port": ssh_port
    }


def remove_node(name: str) -> dict:
    """
    Este método se encarga de eliminar un nodo por el nombre indicado. Esto borra su archivo en host_vars
    y se elimina del archivo hosts.yaml.
    """

    __validate_node_name(name)

    inventory = __load_yaml(INVENTORY_FILE)

    node_group = None
    node_role = None
    # Búsqueda del nodo y determinación de su grupo
    for group_name, role in NODE_GROUPS.items():
        # Hacemos el listado de cada grupo, para revisar si el nodo está presente
        if name in __get_group_hosts(inventory, group_name):
            node_group = group_name
            node_role = role
            break
    if node_group is None:
        raise ValueError(f"El nodo '{name}' no está registrado")

    # Evitar eliminación  del último control-plane
    if node_group == CONTROL_PLANE_GROUP:
        hosts = __get_group_hosts(inventory, node_group)
        if len(hosts) <= 1:
            raise ValueError("No se puede eliminar el último control-plane")

    # Eliminación del inventario
    group = __get_inventory_group(inventory, node_group)
    del group["hosts"][name]

    # Guardar el inventario
    __write_yaml(INVENTORY_FILE, inventory)

    # Eliminación del archivo host_vars, si existe
    host_vars_file = HOST_VARS_DIR / f"{name}.yaml"
    host_vars_file.unlink(missing_ok=True)

    return {
        "name": name,
        "role": node_role,
        "removed": True
    }


def update_node(name: str, ip_address: str, ssh_user: str, ssh_port: int = 22) -> dict:
    """
    Este método se encarga de modificar un nodo existente, modificando las propiedades,
    asociadas a los archivos de variables de Ansible.
    """

    # Validaciones
    __validate_node_name(name)
    __validate_node_conn(ip_address, ssh_user, ssh_port)

    # Comprobación de que el nodo existe en el inventario
    inventory = __load_yaml(INVENTORY_FILE)
    node_role = None
    for group_name, role in NODE_GROUPS.items():
        if name in __get_group_hosts(inventory, group_name):
            node_role = role
            break
    if node_role is None:
        raise LookupError(f"El nodo '{name}' no está registrado")

    # Configuración actual
    host_vars_file = HOST_VARS_DIR / f"{name}.yaml"

    if host_vars_file.exists():
        host_vars = __load_yaml(host_vars_file)
    else:
        host_vars = {}

    # Actualización de los campos editables
    host_vars[ANSIBLE_HOST] = ip_address
    host_vars[ANSIBLE_USER] = ssh_user
    host_vars[ANSIBLE_PORT] = ssh_port

    # Guardar cambios
    __write_yaml(host_vars_file, host_vars)

    return {
        "name": name,
        "role": node_role,
        "ip_address": ip_address,
        "ssh_user": ssh_user,
        "ssh_port": ssh_port
    }