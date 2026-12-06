# Deja de ejecutarse si falla un comando (-e), se comprueban que existen todas las variables utilizadas (-u)
# y todas las ejecuciones de comandos (-x) y errores (-o) se muestran por consola
set -euo pipefail

# Del primer argumento, se elimina la última barra "/", si existe
API_URL="${1%/}"
if [[ -z "$API_URL" ]]; then
    echo "Es necesaria la declaración de una URL hacia la API del Node Executor"
    exit 1
fi

# Creamos logs
LOG_DIR="/var/log/installBasick8sNode"
mkdir -p $LOG_DIR

TIMESTAMP=$(date +"%Y-%m-%d_%H-%M-%S.%s")
LOG_FILE="basick8sNode_$TIMESTAMP.log"
LOG_FILE_FULL=${LOG_DIR}/${LOG_FILE}

packages_debian() {
    echo "================================================"
    echo "ACTUALIZAMOS INDICES Y DESCARGAMOS SSH Y PYTHON3"
    echo "================================================"
    apt-get update && apt-get -y install ssh python3 python3-debian
}

register_worker() {
    local HOSTNAME=$(hostname -s)
    # Recuperamos la primera columna ya que el resto son vacías
    local IP_ADDRESS=$(hostname -I | awk '{print $1}')
    local SSH_USER=$(whoami)
    local SSH_PORT=22

    echo "================================================="
    echo "REGISTRAMOS EL NODO: ${HOSTNAME}"
    echo "================================================="

    # Regristro del nodo
    RESPONSE=$(curl --silent --show-error --fail-with-body \
        --request POST "${API_URL}/nodes" \
        --header "Content-Type: application/json" \
        --data "{
            \"name\": \"${HOSTNAME}\",
            \"role\": \"worker\",
            \"ip_address\": \"${IP_ADDRESS}\",
            \"ssh_user\": \"${SSH_USER}\",
            \"ssh_port\": \"${SSH_PORT}\"
        }")

    echo "[OK] Se ha registrado el nodo correctamente:"
    # Formateamos la respuesta con python aprovechando que lo necesitamos
    echo "$RESPONSE" | python3 -m json.tool


    echo "=========================="
    echo "APROVISIONAMIENTO DEL NODO"
    echo "=========================="

    # Aprovisionamiento del nodo
    RESPONSE=$(curl --silent --show-error --fail-with-body \
        --request POST "${API_URL}/operations/configure_worker" \
        --header "Content-Type: application/json" \
        --data "{
            \"node_name\": \"${HOSTNAME}\"
        }")

    echo "[OK] Se ha aprovisionado correctamente el nodo:"
    echo "$RESPONSE" | python3 -m json.tool


    echo "=========================="
    echo "INCORPORACIÓN AL CLUSTER"
    echo "=========================="

    # Aprovisionamiento del nodo
    RESPONSE=$(curl --silent --show-error --fail-with-body \
        --request POST "${API_URL}/nodes/${HOSTNAME}/joincluster")

    echo "[OK] Se ha unido correctamente el nodo al cluster:"
    echo "$RESPONSE" | python3 -m json.tool
}

func_install() {

    packages_debian
    echo "================================================="
    echo "SE HA COMPLETADO LA INSTALACIÓN CORRECTAMENTE"
    echo "Este nodo está listo para ser aprovisionado en el cluster"
    echo "================================================="
}

func_install > >(tee -a $LOG_FILE_FULL) 2>&1

echo "=============================================================================="
echo "SE HA CREADO UN REGISTRO DE LOGS EN: $LOG_FILE_FULL"
echo "=============================================================================="