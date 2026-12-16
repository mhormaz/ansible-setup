# Deja de ejecutarse si falla un comando (-e), se comprueban que existen todas las variables utilizadas (-u)
# y todas las ejecuciones de comandos (-x) y errores (-o) se muestran por consola
set -euo pipefail

# Del primer argumento, se elimina la última barra "/", si existe
API_URL="${1%/}"
if [[ -z "$API_URL" ]]; then
    echo "Es necesaria la declaración de una URL hacia la API del Node Executor"
    exit 1
fi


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


# Creamos logs
LOG_DIR="/var/log/installBasick8sNode"
mkdir -p $LOG_DIR

TIMESTAMP=$(date +"%Y-%m-%d_%H-%M-%S.%s")
LOG_FILE="basick8sNode_$TIMESTAMP.log"
LOG_FILE_FULL=${LOG_DIR}/${LOG_FILE}

packages_debian() {
    local start=$(date +%s) # Comienzo

    echo "================================================"
    echo "ACTUALIZAMOS INDICES Y DESCARGAMOS SSH Y PYTHON3"
    echo "================================================"
    # jq es una librería utilitaria para crear el cuerpo de las peticiones
    apt-get update && apt-get -y install openssh-server python3 python3-debian jq

    log_duration "Instalar dependencias" "$start" # Fin
}

register_worker() {
    local start=$(date +%s) # Comienzo

    local HOSTNAME=$(hostname -s)
    # Recuperamos la primera columna ya que el resto son vacías
    local IP_ADDRESS=$(hostname -I | awk '{print $1}')
    local SSH_USER=$(logname)
    local SSH_PORT=22

    echo "================================================="
    echo "REGISTRAMOS EL NODO: ${HOSTNAME}"
    echo "================================================="

    # Leemos directamente del terminal, para que se frene la ejecución,
    # ya que el script vendrá de una pipeline
    read -r -s -p "Contraseña SSH para el nodo (usuario que se quiere utilizar): " SSH_PASSWORD </dev/tty
    echo

    read -r -s -p "Contraseña sudo del nodo (del mismo usuario anterior): " BECOME_PASSWORD </dev/tty
    echo

    # Creamos el cuerpo de la petición con json, para no tener que escapar
    # los caracteres especiales de las contraseñas
    PAYLOAD=$(jq -n \
    --arg name "$HOSTNAME" \
    --arg role "worker" \
    --arg ip_address "$IP_ADDRESS" \
    --arg ssh_user "$SSH_USER" \
    --argjson ssh_port "$SSH_PORT" \
    --arg ssh_password "$SSH_PASSWORD" \
    --arg become_password "$BECOME_PASSWORD" \
    '{
        name: $name,
        role: $role,
        ip_address: $ip_address,
        ssh_user: $ssh_user,
        ssh_port: $ssh_port,
        ssh_password: (if $ssh_password == "" then null else $ssh_password end),
        become_password: (if $become_password == "" then null else $become_password end)
    }')
    
    # Quitamos las constraseñas de las variables
    unset SSH_PASSWORD
    unset BECOME_PASSWORD

    # Regristro del nodo
    RESPONSE=$(curl --silent --show-error --fail-with-body \
        -X POST "${API_URL}/nodes" \
        -H "Content-Type: application/json" \
        -d "$PAYLOAD") || CURL_EXIT_CODE=$?

    CURL_EXIT_CODE=${CURL_EXIT_CODE:-0}
    if [[ $CURL_EXIT_CODE -ne 0 ]]; then
        echo "[ERROR] Hubo un error al registrar el nodo:"
        echo "$RESPONSE" | python3 -m json.tool
        exit 1
    fi

    echo "[OK] Se ha registrado el nodo correctamente:"
    # Formateamos la respuesta con python aprovechando que lo necesitamos
    echo "$RESPONSE" | python3 -m json.tool


    echo "=========================="
    echo "APROVISIONAMIENTO DEL NODO"
    echo "=========================="

    # Aprovisionamiento del nodo
    RESPONSE=$(curl --silent --show-error --fail-with-body \
        -X POST "${API_URL}/operations/configure_worker?limit=$HOSTNAME" \
        -H "Content-Type: application/json") || CURL_EXIT_CODE=$?

    CURL_EXIT_CODE=${CURL_EXIT_CODE:-0}
    if [[ $CURL_EXIT_CODE -ne 0 ]]; then
        echo "[ERROR] Hubo un error al aprovisionar el nodo:"
        echo "$RESPONSE" | python3 -m json.tool
        exit 1
    fi

    echo "[OK] Se ha aprovisionado correctamente el nodo:"
    echo "$RESPONSE" | python3 -m json.tool


    echo "========================"
    echo "INCORPORACIÓN AL CLUSTER"
    echo "========================"

    # Incorporación del nodo al cluster
    RESPONSE=$(curl --silent --show-error --fail-with-body \
        -X POST "${API_URL}/nodes/${HOSTNAME}/joincluster") || CURL_EXIT_CODE=$?

    CURL_EXIT_CODE=${CURL_EXIT_CODE:-0}
    if [[ $CURL_EXIT_CODE -ne 0 ]]; then
        echo "[ERROR] Hubo un error al incorporar el nodo al cluster:"
        echo "$RESPONSE" | python3 -m json.tool
        exit 1
    fi

    echo "[OK] Se ha unido correctamente el nodo al cluster:"
    echo "$RESPONSE" | python3 -m json.tool

    log_duration "Registro del nodo" "$start" # Fin
}

func_install() {

    packages_debian

    register_worker

    echo ==============================================================================
    echo "SE HA COMPLETADO LA INSTALACIÓN CORRECTAMENTE"
    echo "Este nodo ya está presente en el cluster"
    echo ==============================================================================
}

func_install > >(tee -a $LOG_FILE_FULL) 2>&1

show_execution_summary

echo "=============================================================================="
echo "SE HA CREADO UN REGISTRO DE LOGS EN:"
echo "$LOG_FILE_FULL"
echo "=============================================================================="