---
name: firestick-adb
description: Conecta e controla o Fire TV Stick (Amazon Fire TV) da rede local via ADB — descobrir IP, autorizar, enviar teclas do controle, abrir/fechar apps, instalar APK, screenshot, logs. Use sempre que o usuário falar em Fire Stick, Fire TV, TV da Amazon, "conectar na TV" ou controlar a TV pelo computador.
---

# Fire TV Stick via ADB

## 1. Conectar (sempre o primeiro passo)
```bash
bash ~/.agents/skills/firestick-adb/scripts/connect.sh        # auto: último IP salvo, senão varre a sub-rede :5555
bash ~/.agents/skills/firestick-adb/scripts/connect.sh <IP_DA_TV>        # IP explícito
```
Última linha é JSON. Trate pelo `status`:
- `connected` → guarde `serial` e use `adb -s <serial>` em todos os comandos.
- `unauthorized` → peça ao usuário para aceitar na TV ("Permitir depuração USB?" + "Sempre permitir"), espere ele confirmar e rode o script de novo. A chave fica salva; isso só acontece na primeira vez por computador.
- `not_found` → repasse o `action` (ativar Depuração ADB) ao usuário.
- `error` → adb ausente; instale `android-tools` (Arch) / `adb` (Debian/Ubuntu).

O IP vem de DHCP e pode mudar — o script resolve e guarda o último que funcionou.

## 2. Comandos úteis (`S=<serial>`)
| Ação | Comando |
|---|---|
| Tecla do controle | `adb -s $S shell input keyevent <KEY>` — HOME, BACK, DPAD_UP/DOWN/LEFT/RIGHT, DPAD_CENTER (OK), MENU, MEDIA_PLAY_PAUSE, MEDIA_FAST_FORWARD, MEDIA_REWIND, VOLUME_UP/DOWN, MUTE, SLEEP, WAKEUP |
| Digitar texto | `adb -s $S shell input text 'ola%smundo'` (`%s` = espaço) |
| Print da tela | `adb -s $S exec-out screencap -p > tela.png` (depois leia a imagem para ver a TV) |
| Listar apps | `adb -s $S shell pm list packages -3` |
| Abrir app | `adb -s $S shell monkey -p <pacote> -c android.intent.category.LEANBACK_LAUNCHER 1` |
| Fechar app | `adb -s $S shell am force-stop <pacote>` |
| App em primeiro plano | `adb -s $S shell dumpsys window \| grep -E 'mCurrentFocus'` |
| Instalar APK | `adb -s $S install -r app.apk` |
| Abrir URL/deep link | `adb -s $S shell am start -a android.intent.action.VIEW -d '<url>'` |
| Logs | `adb -s $S logcat -d -t 500` |
| Desligar/ligar tela | `keyevent SLEEP` / `keyevent WAKEUP` |

Pacotes comuns: Netflix `com.netflix.ninja`, YouTube `com.amazon.firetv.youtube`, Prime Video `com.amazon.avod`, Disney+ `com.disney.disneyplus`. Confirme com `pm list packages` antes de usar.

## 3. Regras
- Navegar por UI: tire screenshot, olhe, mande a tecla, tire outro screenshot para confirmar. Não encadeie teclas às cegas.
- Não desinstale apps, não faça factory reset e não mude configurações de rede sem ordem explícita.
- Se cair a conexão (`offline`/`no devices`), rode o `connect.sh` de novo antes de qualquer outra coisa.
