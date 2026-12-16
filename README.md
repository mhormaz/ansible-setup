# ansible-setup
Todo lo necesario para montar Ansible en el nodo maestro y que pueda aprovisionar al resto de nodos worker que entren en el cluster.

Para preparar un nodo para el control plane ejecuta el script:

```sh
curl -s -H "Cache-Control: no-cache, no-store" -H "Pragma: no-cache" "https://raw.githubusercontent.com/mhormaz/ansible-setup/refs/heads/main/_node-scripts/prepareAnsibleNode.sh" | sudo bash
```

Una vez está listo el control plane, se ejecuta el script que se muestra por consola al resto de nodos que se quieren añadir al cluster. El comando tendrá un aspecto como el siguiente, donde cambiará la IP:

```sh
curl -s "https://raw.githubusercontent.com/mhormaz/ansible-setup/refs/heads/main/_node-scripts/prepareBasicNode.sh" | sudo bash -s "http://192.168.1.48:8001"
```