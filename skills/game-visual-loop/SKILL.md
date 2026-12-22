---
name: game-visual-loop
description: Melhora o visual de qualquer jogo (céu, nuvens, iluminação, água, terreno, partículas, fundos, sprites, modo "enhanced"/remaster) perseguindo uma imagem-alvo gerada da própria captura do jogo, com propostas independentes, revisão por lacuna, guarda de regressão e decisão do dono. Use quando pedirem para melhorar, embelezar, modernizar ou igualar uma referência visual de um jogo, "loop de melhoria com juiz", "rodadas até ficar bom". Não use para FPS/frametime (game-bench, deep-code-opt) nem para gerar imagens avulsas.
---
# Loop visual de jogos

Você lidera e codifica. O **alvo** diz aonde ir, os juízes apontam o que falta, o dono do jogo decide. Nota de modelo é orientação, nunca aceite.

Pedido sobre a skill ou só para ver alvos não autoriza mexer no jogo. O loop começa quando o dono pedir a melhoria.

Pasta de trabalho, fora de /tmp: `<pasta>/visual/<campanha>/` com `contrato.md`, `lacunas.md`, `tecnicas.md`, `placar.md`, `orig/`, `alvo/`, `r0/`, `r1/`…
Scripts em `~/.agents/skills/game-visual-loop/scripts/`. Prompts prontos em [prompts](references/prompts.md): leia antes de gerar alvo ou chamar juiz.

## 1. Contrato e captura
`contrato.md`, curto:
- **Foco:** a cena ou o elemento pedido. Cada lote mexe em um elemento; os outros são guarda.
- **Identidade intocável:** o que define o jogo. Vai em todo prompt.
- **Fidelidade e beleza são réguas separadas.** Fidelidade = mesmo elemento, família de cor e lugar. Consertá-la nunca pode apagar embelezamento.
- **Limites do dono:** lista viva. O que ele rejeitou não volta.
- **Guardas:** custo por quadro, resolução de render, cenas não afetadas, recurso desligado idêntico ao original.

Captura determinística: mesma câmera, instante, semente, clima e resolução. Web e nativo: gancho de debug. Emulador: save state. Use câmeras **que o jogador vê**, fixas na campanha, sem HUD se der, e confira na tela real do dono (ex.: celular). `orig/` = jogo sem a melhoria; `r0/` = versão de hoje; mesmos nomes de arquivo em todas as pastas. Capture `r0` duas vezes e rode `folha.py diff`: o esperado é 0%. Cena que muda sozinha não serve de guarda; se todas mudam, anote o ruído medido no contrato e use-o como limite.

## 2. Alvo
Sem alvo visível, proposta e revisão viram opinião.
1. Captura **atual** da melhor versão, sem HUD, nas 2 câmeras principais ou mais.
2. Escreva `base.txt` pelo modelo e um extra por cena. Se existir um jogo de qualidade-teto, passe em `--style`.
3. Gere 2 ou 3 direções em paralelo (cerca de 1 minuto):
   `python3 …/alvo.py --out-dir alvo/d1 --base base.txt [--style teto.png] largada=r0/largada.png curva=r0/curva.png:extra.txt`
   Cota curta: gere primeiro **uma cena por direção**; as outras cenas só depois da direção aprovada. Uma subpasta por direção ou tentativa (`alvo/d1`, `alvo/d2`…), com os mesmos nomes de cena. O script não sobrescreve. A escolhida vai para `alvo/final/`.
   Imagem só pelo agy ou pelo Codex (`--image`, geração nativa, ainda não testada aqui); nunca abra site de IA no navegador do dono sem ele pedir. Os dois sem cota: diga a hora local em que volta, prepare prompts e capturas e espere, ou use referência real se o dono aceitar.
4. **Audite** antes de mostrar: compare o **conceito gráfico** elemento por elemento (faceta de cor chapada continua chapada, pixel continua pixel). Textura fotográfica num jogo de cor chapada é violação, não melhoria. Olhe também se algum elemento ficou sem capricho. Anote no contrato o que VALE e o que IGNORAR (o gerador troca detalhes). Violou a identidade: corrija o prompt e gere de novo.
5. **TRAVA: o dono valida a referência antes de qualquer outra etapa.** Abra a galeria com captura e alvo lado a lado, pergunte o que ele aprova e o que recusa por elemento (relevo, água, céu, chão, luz) e **encerre o turno**. Até ele dizer sim: nada de elementos, pesquisa, POC ou código, nem "adiantado em segundo plano". Silêncio, pergunta ou autorização para rodar a skill não são aprovação.
   Recusou um elemento: a frase dele vira limite no contrato e regra no prompt; mova o alvo para `alvo/recusados/`, gere outro e volte à trava. Aprovou: copie para `alvo/final/`, guarde o prompt junto e anote no contrato a frase da aprovação.
6. É direção, não gabarito de pixel: diga o que não cabe no custo e use a aproximação mais próxima.

**Elementos (obrigatório):** olhe o alvo com calma e separe **tudo** que o compõe: céu, cada tipo de nuvem, sol, relevo, vegetação, construções, chão, marcas, água, personagens, sombras, atmosfera. Use o prompt "Elementos", salve `elementos.json` e rode:
   `python3 …/elementos.py --json elementos.json --atual r0/x.png --alvo alvo/final/x.png --out elementos.png --crops recortes`
Olhe cada par de recortes, corrija nome, caixa e distância errados, e mostre a folha ao dono. O realismo se busca **elemento por elemento**, cada um com pesquisa, prova e julgamento próprios. A ordem é distância × peso. Todo elemento tem estado em `lacunas.md`: em trabalho, na fila, já bom (não mexer) ou fora, com motivo. Nenhum some da lista em silêncio.

**Lacunas:** dentro do elemento da vez, passe ATUAL × ALVO ao juiz "Lacunas" e confira cada item na imagem. `lacunas.md`: região, o que falta, impacto, mecanismo provável, estado (aberta, parcial, fechada, descartada com motivo). Prefira a lacuna que aparece em mais cenas.

**Pesquisa:** aprovado o alvo, dispare **um subagente com web** (Claude: `busca-rapida`; Codex e agy: o equivalente) com o prompt "Pesquisa de técnicas", os recortes do elemento, as duas imagens, o motor e o orçamento. Um subagente por elemento, no máximo 3 em paralelo, começando pelos de maior distância × peso. Ele roda enquanto você monta a bancada. Confira as fontes que mudam a decisão e, se a licença permitir, guarde o código de referência. Salve em `tecnicas.md`: é a base das propostas. Use modelo forte: o leve trouxe fonte sem abrir e nenhum custo. Repita só com lacuna nova ou técnica esgotada, contando o que já falhou.

**POC barata:** antes de encostar no jogo, um subagente com web e código (o da pesquisa, se ele puder editar; senão um novo, com `tecnicas.md`) testa as 2 ou 3 mais promissoras com o prompt "POC barata", em `poc/`, numa cena mínima isolada. O que não está em teste fica com a captura do jogo ou cinza liso, nunca uma imitação pior. Critério: quanto da lacuna fecha, custo em ms e esforço de portar. Confira você a folha e o custo antes de aceitar a escolha. Pule a POC quando a mudança for só ajuste de valor ou couber no jogo em poucas linhas. Motor fechado (emulador, nativo sem código): a POC é o próprio shader, textura ou hook na cena mais simples. A vencedora entra no jogo como *ajuste*; NENHUMA: volte à pesquisa com o que falhou.

**Perseguição:** cada lote ataca a lacuna de maior impacto viável. Fechadas as principais, gere alvo novo a partir da MELHOR, com `--identity orig` para não perder a identidade. Pare quando o dono aprovar ou quando um alvo novo não trouxer lacuna viável.

## 3. Loop rápido
Meta: melhorias aceitas pelo dono por minuto, não número de rodadas nem nota.

**Bancada, uma vez só.** Cópia de laboratório separada da versão que o dono está vendo, com o jogo já aberto. Um único script faz tudo: aplica variantes, captura (um arquivo por cena, em pasta por variante), mede e monta a folha. Se o jogo precisa avançar quadros para estabilizar (cache, nuvem, sombra), aqueça em resolução mínima só se a foto sair igual à do aquecimento normal. O que o alvo não suportar (recarga quente, várias instâncias), rode em sequência na resolução real.

**Você propõe e edita.** Sem subagente propositor ou codificador por rodada. Delegue só pesquisa ou porte grande, enquanto o loop segue.

**Propostas.** Cada uma nasce de uma lacuna e traz: região, mecanismo (não "melhorar a luz", e sim qual técnica, onde no código), implementação ou artigo que prove que funciona, custo, risco e o que na foto a reprova. Leia o código do efeito antes de propor. Parta de `tecnicas.md`. No início e a cada troca de técnica, peça propostas independentes a Codex e agy (os que tiverem cota) com o prompt "Propostas", sem mostrar as suas; junte, corte as genéricas e ranqueie por impacto na lacuna ÷ custo.

**Escolha a marcha:**

*Técnica nova* (a qualidade que falta não sai do que já existe): prove antes de refinar. Se a POC já elegeu uma, comece por ela. Tire de `tecnicas.md` 2 ou 3 mecanismos ranqueados, de preferência vendo cada um rodar na origem. Prototipe **um por vez**, com teto de tempo declarado, nas 2 câmeras mais difíceis, contra a MELHOR e a referência. Mostrou a qualidade que falta: passe ao ajuste. Falhou: próximo da lista, nunca mais parâmetro. Dois fracassos: mostre ao dono antes de gastar mais.

*Ajuste* (o mecanismo já serve): lote.
1. Exponha os valores como parâmetros trocáveis sem recompilar (uniform, cvar, config recarregável, memória do emulador). Sem isso, gere os builds do lote de uma vez.
2. Capture 3 a 6 variantes na mesma carga, na mesma folha, com hipóteses distintas e não só intensidades da mesma ideia. Em cada variante, nesta ordem: restaure estado, relógio e semente; aplique o parâmetro (save state carregado depois o apagaria); avance o mesmo número de quadros; fotografe. Repita a primeira variante no fim do lote: diferença acima do ruído invalida o lote.
3. Olhe a folha: descarte as ruins e corrija o óbvio (corte na borda, tamanho, repetição) antes do juiz.
4. Um juiz para o lote inteiro, em segundo plano. Enquanto ele responde, prepare a próxima variante a partir do defeito que você viu, no máximo um lote adiantado. Nada vira MELHOR antes do parecer.
5. Confira na imagem cada crítica do juiz que mude a decisão. Aceite só se fechar lacuna, superar a MELHOR no todo e nenhum elemento piorar. Ganhou num item e perdeu em outro: componha (geometria de uma, luz de outra) e julgue como variante nova.
6. A vencedora é PROVISÓRIA: fixe no código, recapture, confira que bate com a variante escolhida e passe as guardas completas. Só então vira MELHOR, com snapshot. Falhou: a MELHOR anterior fica. Registre em `placar.md`: variante, defeitos, custo, decisão.

**Guardas em dois níveis.** Todo lote: compila, sem erro no console, resolução de render conferida, folha olhada. Antes de promover a MELHOR (sobre o código final) e ao trocar de mecanismo: custo, `folha.py diff` nas cenas que não deviam mudar (`--skip cena` para as ruidosas) e recurso desligado idêntico ao original.

**Dono cedo.** Mostre a folha do primeiro lote promissor marcada PROVISÓRIA, com as guardas pendentes, e siga no laboratório por no máximo um lote. Se a dúvida for de gosto, espere. Chegou correção: pare, registre o limite no contrato, descarte o que o viola. Remover efeito aprovado ou publicar sempre espera o dono.

**Platô:** 2 lotes com o mesmo defeito ou quase sem ganho = o limite é a técnica. Volte à marcha *técnica nova*.

Um lote = **uma** rodada, tenha quantas variantes tiver, e a rodada seguinte parte da decisão anterior. N pedido pelo usuário = N rodadas assim, mesmo que uma pareça boa antes.

## 4. Juízes
- Independentes, só leitura, sem ver seu código nem sua justificativa. Ordem: Codex (`codex exec --sandbox read-only -o juiz.md --image=folha.png - < prompt.txt`) → agy (`~/.claude/skills/delegate-to-agy/scripts/delegate.sh --raw --dir <pasta das imagens> -- "<prompt com o caminho das imagens>"`) → subagente novo. Mais de uma imagem no Codex: repita `--image=`. Trocou de juiz: anote, as notas não se comparam.
- Um por lote. Segundo só em empate ou decisão cara.
- **Revisão da rodada** é o padrão: por lacuna, FECHOU, PARCIAL, ABERTA ou PIOROU, com a região que prova, e depois a tentativa de reprovar. NENHUMA é resposta válida.
- Junto da folha, mande recortes das regiões em disputa (`folha.py sheet --crop x,y,l,a`, frações de 0 a 1, já em tamanho real): folha reduzida esconde defeito.
- **Escolha cega** entre variantes: `--blind`, sem revelar a MELHOR, o `.key.json` nem notas. **Ajuste guiado:** rótulos abertos, sempre com a MELHOR na mesma folha.
- Diga o que NÃO é defeito. Crítica sem região ou que você não vê na imagem é descartada.

Folha: `python3 …/folha.py sheet --out r3.png ORIG=orig ALVO=alvo/final MELHOR=r2 CAND=r3` (linhas = versões, colunas = cenas).

## 5. Movimento e dono
- Foto parada não prova: emendas, deslizamento, cintilação, direção de partículas, efeito constante demais. Grave sequência ou deixe jogável.
- Julgamento final: galeria no navegador (mesmas fotos por rodada, arquivo com nome novo a cada atualização para não cair no cache) e versão jogável local. Nada de publicar ou criar preview na nuvem sem pedir.
- O olho do dono vence a nota. "Preferia a de hoje" = volte aquele elemento. Feedback dele vira limite no contrato.
- Elogiou, congele: snapshot antes de qualquer outra coisa. **Nunca remova nem substitua efeito aprovado** por FPS ou limpeza sem perguntar; proponha versão barata e mostre lado a lado.

## Fim
Entregue: tabela de rodadas, melhor versão, custo medido, o que ficou sem verificar (movimento, outras fases) e como voltar atrás.