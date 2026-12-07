#!/usr/bin/env bash
# Conecta via ADB ao Fire TV Stick na rede local. Saída final: linha JSON.
# Uso: connect.sh [IP]   (sem IP: usa o último salvo, senão varre a sub-rede na porta 5555)
set -u
PORT=5555
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/firestick-adb/last_ip"
command -v adb >/dev/null || { echo '{"status":"error","reason":"adb não instalado (instale android-tools / platform-tools)"}'; exit 2; }

is_fire_tv() { # confirma que o IP é um Fire TV (modelo AFT*)
  local model; model=$(adb -s "$1:$PORT" shell getprop ro.product.model 2>/dev/null | tr -d '\r')
  [[ "$model" == AFT* ]] && echo "$model"
}

try_ip() {
  adb connect "$1:$PORT" >/dev/null 2>&1
  sleep 1.5
  local state; state=$(adb devices | awk -v d="$1:$PORT" '$1==d{print $2}')
  echo "$state"
}

scan() {
  local subnet; subnet=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){split($(i+1),a,".");print a[1]"."a[2]"."a[3]}}')
  if [ -z "$subnet" ] && command -v powershell.exe >/dev/null; then  # Windows (Git Bash): sem `ip`
    subnet=$(powershell.exe -NoProfile -Command "(Get-NetIPConfiguration | Where-Object { \$_.IPv4DefaultGateway } | Select-Object -First 1).IPv4Address.IPAddress" 2>/dev/null | tr -d '\r' | awk -F. 'NF==4{print $1"."$2"."$3}')
  fi
  [ -z "$subnet" ] && return
  for i in $(seq 1 254); do
    (timeout 0.5 bash -c "</dev/tcp/$subnet.$i/$PORT" 2>/dev/null && echo "$subnet.$i") &
  done; wait
}

candidates=()
[ -n "${1:-}" ] && candidates+=("$1")
[ -z "${1:-}" ] && [ -f "$CACHE" ] && candidates+=("$(cat "$CACHE")")
[ ${#candidates[@]} -eq 0 ] && mapfile -t candidates < <(scan)
# cache falhou? varre também
if [ -z "${1:-}" ] && [ -f "$CACHE" ]; then mapfile -t -O 1 candidates < <(scan); fi

for ip in "${candidates[@]}"; do
  [ -z "$ip" ] && continue
  state=$(try_ip "$ip")
  case "$state" in
    device)
      model=$(is_fire_tv "$ip") || { adb disconnect "$ip:$PORT" >/dev/null 2>&1; continue; }
      os=$(adb -s "$ip:$PORT" shell getprop ro.build.version.name | tr -d '\r')
      mkdir -p "$(dirname "$CACHE")"; echo "$ip" > "$CACHE"
      echo "{\"status\":\"connected\",\"serial\":\"$ip:$PORT\",\"model\":\"$model\",\"os\":\"$os\"}"; exit 0;;
    unauthorized)
      echo "{\"status\":\"unauthorized\",\"serial\":\"$ip:$PORT\",\"action\":\"Na TV aceite 'Permitir depuração USB?' marcando 'Sempre permitir' e rode de novo\"}"; exit 3;;
  esac
done
echo '{"status":"not_found","action":"Ative no Fire Stick: Configurações > Minha Fire TV > Opções do desenvolvedor > Depuração ADB (mesma rede Wi-Fi). Se não houver Opções do desenvolvedor: Minha Fire TV > Sobre > clicar 7x no nome do dispositivo."}'
exit 4
