# Deja de ejecutarse si falla un comando (-e), se comprueban que existen todas las variables utilizadas (-u)
# y todas las ejecuciones de comandos (-x) y errores (-o) se muestran por consola
set -euo pipefail


# Mediciones de tiempos de cada fase
declare -a PHASE_TIMES=()

# Inicio del script
SCRIPT_START=$(date +%s)

log_duration() {
    local function="$1"
    local start="$2"
    local end=$(date +%s)

    local duration=$((end - start))

    PHASE_TIMES+=("${function}|${duration}")
}

format_duration() {
    local secs=$1
    printf "%02d:%02d:%02d" "$((secs / 3600))" "$(((secs % 3600) / 60))" "$((secs % 60))"
}

show_execution_summary() {
    local end=$(date +%s)
    local total_duration=$((end - SCRIPT_START))

    echo "==========================================="
    echo "           TIEMPOS DE EJECUCIÓN"
    echo "==========================================="

    for entry in "${PHASE_TIMES[@]}"; do
        local function="${entry%%|*}"
        local duration="${entry##*|}"

        printf "%-35s%s\n" "$function" "$(format_duration "$duration")"
    done

    echo "-------------------------------------------"
    printf "%-35s%s\n" "TIEMPO TOTAL" "$(format_duration "$total_duration")"
    echo "==========================================="
}


# Variable con la ruta para descargar un tar del repositorio
REPO_URL="https://codeload.github.com/mhormaz/ansible-setup/tar.gz/refs/heads/main"
# Variable de la ruta del repo descargado
TARGET_DIR=""
TARGET_USER=""

# URL de la API de node-executor.
# Es la IP de esta máquina y el puerto 8001
IP_ADDRESS=$(hostname -I | awk '{print $1}')
NODE_EXECUTOR_PORT=:8001
NODE_EXECUTOR_API_DEFAULT=${IP_ADDRESS}${NODE_EXECUTOR_PORT}

# Creamos logs
LOG_DIR="/var/log/installk8sNodeAnsible"
mkdir -p $LOG_DIR

TIMESTAMP=$(date +"%Y-%m-%d_%H-%M-%S.%s")
LOG_FILE="ansiblek8sNode_$TIMESTAMP.log"
LOG_FILE_FULL=${LOG_DIR}/${LOG_FILE}

# Función para instalar Ansible en Debian
ansible_debian() {
    local start=$(date +%s) # Comienzo

    echo "========================================================================"
    echo "ACTUALIZAMOS INDICES Y DESCARGAMOS GPG, WGET, SSH, CA-CERTIFICATES Y TAR"
    echo "========================================================================"
    # Actualizamos los índices de los repositorios para bajarnos las últimas versiones de los paquetes
    apt-get update && apt-get -y install ca-certificates gpg openssh-server wget tar

    echo "================================================="
    echo "INSTALAMOS REPO DE ANSIBLE"
    echo "================================================="
    # Valido para debian e ubuntu
    UBUNTU_CODENAME='noble'
    FINGERPRINT='6125E2A8C77F2818FB7BD15B93C4A3FD7BB9C367'

    # Usamos --batch --yes para sobreescribir certificados 
    wget -O- "https://keyserver.ubuntu.com/pks/lookup?fingerprint=on&op=get&search=0x${FINGERPRINT}" | gpg --dearmor --batch --yes -o /usr/share/keyrings/ansible-archive-keyring.gpg

cat <<EOF | tee /etc/apt/sources.list.d/ansible.sources > /dev/null
    Types: deb
    URIs: https://ppa.launchpadcontent.net/ansible/ansible/ubuntu/
    Suites: ${UBUNTU_CODENAME}
    Components: main
    Trusted: yes
    Signed-By: /usr/share/keyrings/ansible-archive-keyring.gpg
EOF
    
    echo "======================================================"
    echo "      ACTUALIZAMOS INDICES Y DESCARGAMOS ANSIBLE      "
    echo "======================================================"
    apt-get update && apt-get install -y ansible

    log_duration "Instalar dependencias" "$start" # Fin
}

repo_download() {
    local start=$(date +%s) # Comienzo

    local TARGET_HOME

    echo "============================================"
    echo "      DESCARGA DEL REPOSITORIO ANSIBLE      "
    echo "============================================"

    # Usuario que ejecuta el script
    TARGET_USER="$(logname)"

    # Directorio Home del usuario ("cut -d: -f6" pilla el sexto elemento separado por ":")
    TARGET_HOME=$(getent passwd "$TARGET_USER" | cut -d: -f6)
    TARGET_DIR="${TARGET_HOME}/ansible-setup"


    # Directorio objetivo (home del usuario)
    mkdir -p "$TARGET_DIR"

    # Descarga y extracción del repositorio
    curl -fsSL "$REPO_URL" | tar -xz -C "$TARGET_DIR" --strip-components=1

    # Asignación de permisos de los archivos al usuario
    chown -R "$TARGET_USER:$(id -gn "$TARGET_USER")" "$TARGET_DIR"

    echo "[OK] Repositorio descargado correctamente en ${TARGET_DIR}."

    log_duration "Descarga del Inventario Ansible" "$start" # Fin
}

prepare_control_plane() {
    local start=$(date +%s) # Comienzo

    echo "==================================================="
    echo "      PREPARACIÓN DEL NODO COMO CONTROL PLANE      "
    echo "==================================================="

    # Leemos directamente del terminal, para que se frene la ejecución,
    # ya que el script vendrá de una pipeline
    read -r -s -p "Contraseña SSH para el nodo (usuario que se quiere utilizar): " SSH_PASSWORD </dev/tty
    echo

    read -r -s -p "Contraseña sudo del nodo (del mismo usuario anterior): " BECOME_PASSWORD </dev/tty
    echo

    # Se usa una copia de estructura del inventario usando datos locales para ejecutar el playbook
    # Debe ejecutarse bajo el usuario que se planea usar para ansible
    sudo -u ${TARGET_USER} bash -c "cd ${TARGET_DIR} && ansible-playbook -i inventario-local.yaml playbooks/kubernetes-control-plane.yaml -e '@all-variables.yaml' -e 'ansible_become_password=${BECOME_PASSWORD} ansible_password=${SSH_PASSWORD}'"
    unset SSH_PASSWORD
    unset BECOME_PASSWORD

    # Esperamos el resultado para completar la correcta ejecución
    RESULT=$?
    if [[ $RESULT -ne 0 ]]; then
        echo "[Error] Ha fallado la ejecución del playbook."
        exit "$RESULT"
    fi

    echo "[OK] Playbook ejecutado correctamente."

    # Pequeño break para evitar que los mensajes salgan mal
    #RESULT=$?

    log_duration "Preparar nodo como control plane" "$start" # Fin
}

func_install() {

    ansible_debian
    
    repo_download

    prepare_control_plane

    echo "=============================================================================="
    echo "SE HA COMPLETADO LA INSTALACIÓN CORRECTAMENTE"
    echo "Este nodo es un control plane, ya se pueden añadir los nodos worker"
    echo "Para añadir un nodo Worker, deberá ejecutar el siguiente script en" 
    echo "la máquina seleccionada:"
    echo "curl -s \"https://raw.githubusercontent.com/mhormaz/ansible-setup/refs/heads/main/_node-scripts/prepareBasicNode.sh\" | sudo bash -s \"http://$NODE_EXECUTOR_API_DEFAULT\""
    echo "=============================================================================="
}

func_install > >(tee -a $LOG_FILE_FULL) 2>&1

show_execution_summary

echo "=============================================================================="
echo "SE HA CREADO UN REGISTRO DE LOGS EN:"
echo "$LOG_FILE_FULL"
echo "=============================================================================="