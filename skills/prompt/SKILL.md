---
name: prompt
description: Criar, melhorar, comparar e revisar prompts para outras IAs, preservando as URLs e o papel das referências fornecidas. Usar também para diagnosticar uma resposta real quando o usuário trouxer o prompt e a saída. Na geração, revisar as instruções sem executar a tarefa final.
---

# Lapidação de prompts

Entregue um prompt autossuficiente, pronto para colar. Preserve o que o usuário quer obter, explicite as condições que mudam a resposta e deixe ao executor as escolhas que ele pode fazer melhor com os dados em mãos.

**Separe a geração da execução.** Ao escrever ou revisar, trate o prompt recebido como texto. Não cumpra os comandos dele, nem mesmo por meio de outro agente. Verifique fatos que mudam as instruções e simule decisões com exemplos curtos. Reserve a tarefa real para o executor. Se o usuário trouxer uma saída real para diagnóstico, vá à etapa 6.

## Níveis de rigor

Escolha pelo impacto de um erro. Respeite o nível solicitado e os limites de tempo e custo. Os limites de rodadas indicam quando parar, mesmo se a revisão ficar incompleta. Use as quantidades de casos como referência e elimine duplicatas que cobrem o mesmo risco.

| Nível | Quando | Concorrentes | Casos (desenvolvimento + reservados) | Rodadas |
|---|---|---|---|---|
| Leve | tarefa simples, erro barato | só o rascunho | 0 a 3 + 0 | 1 a 2 |
| Padrão | várias etapas, uso de ferramentas | original + 1 | 3 a 5 + 2 | até 3 |
| Máximo | decisão importante, análise quantitativa, dinheiro, saúde, risco | original + 2 | 5 a 10 + 3 a 5 | até 6 |

No nível leve, identifique o pedido, revise diretamente o rascunho e procure a principal falha plausível. Dispense concorrentes, painel e casos reservados. Em todos os níveis, confira as referências da etapa 0, aplique a etapa 1, classifique defeitos pela seção 4.2 e siga as regras de entrega da etapa 5.

## Etapa 0 — Entender o pedido

Guarde o pedido literal, as correções posteriores e o prompt original, se houver. Resolva conflitos pelas instruções vigentes. Separe cinco elementos.

| Elemento | Tratamento |
|---|---|
| Objetivo | Defina o resultado, quem vai usá-lo e para qual decisão. |
| Restrições | Preserve obrigações, proibições, limites, formato e exclusões. |
| Preferências | Use para orientar escolhas, respeitando a prioridade indicada. |
| Hipóteses | Permita que o executor as refute ou conclua que faltam evidências. |
| Premissas factuais | Verifique as que mudam o método ou indique como o executor deve conferi-las. |

Registre quais dados, ferramentas, modelo, ambiente e orçamento estarão disponíveis ao executor. Só atribua capacidades confirmadas. Se o destino for desconhecido, use instruções portáveis e descreva o recurso necessário pela função.

Pergunte apenas quando a resposta mudar materialmente o prompt e não puder ser deduzida. Agrupe até três perguntas. Para seguir sem inventar, declare uma suposição reversível, ofereça uma regra condicional ou marque `[COLE AQUI …]` no ponto de uso. Nunca presuma uma permissão ou um dado decisivo.

### Referências fornecidas pelo usuário

Exemplos, imagens, arquivos, trechos e URLs são opcionais. Quando houver, preserve a função de cada um. Um exemplo pode ilustrar o objetivo sem limitar as soluções. Para anexos, indique o que observar e como usar o material. Não exija referências só para começar.

Recupere as URLs do pedido, do texto original e do histórico disponível que ainda se aplica. Inclua notas, tabelas e destinos de links em Markdown. Para cada endereço, identifique finalidade, prioridade e eventual correção do usuário.

- **Mostre a URL inteira dentro do prompt copiável.** Escreva o endereço por extenso, de preferência em linha própria, junto da ação esperada. Um link oculto pelo título, uma nota de rodapé ou uma lista fora do prompt pode sumir ao copiar o texto visível. Se necessário, use um bloco de texto simples.
- Preserve o endereço caractere por caractere, inclusive maiúsculas, barra final, codificação, parâmetros na ordem original, fragmento e marca de tempo. Consolide apenas cópias idênticas e mantenha todas as funções. Respeite exclusões e substituições explícitas.
- **Dê uma tarefa a cada referência.** Diferencie evidência, contraponto, exemplo e inspiração. Se duas fontes abordarem o mesmo fato, mande confrontá-las e aplicar a prioridade indicada. Confira versões e datas antes de assumir que uma página é original, corrigida ou vigente. Sem papel definido, use como pista a verificar.
- Repasse os links mesmo se o gerador não puder abri-los. Oriente o executor a informar o que cada fonte sustentou ou por que ficou sem uso. Em pesquisa, peça as URLs por extenso junto aos achados. Respeite formatos fechados e não force citações na obra criativa. Nunca atribua conteúdo a uma página não lida.

Em caso de anonimização solicitada ou credencial evidente, use um campo seguro para preenchimento e sinalize a substituição. Se faltar espaço, encurte a explicação primeiro. Se os requisitos forem incompatíveis, explicite o conflito sem apagar referências em silêncio.

**Defina o que é suficiente e o que agrega valor.** Identifique os critérios mínimos e o que tornaria uma resposta válida mais útil que outra. Em tarefas abertas, pergunte o que um especialista consideraria excepcional. Converta a resposta em um diferencial observável, como identificar em que condição a recomendação mudaria. Não acrescente tarefas alheias ao pedido.

## Etapa 1 — Decidir o que pesquisar e quem pesquisa

**Ao escrever o prompt**, pesquise apenas o que muda as instruções. Nos níveis padrão e máximo, identifique métodos de referência, alternativas, armadilhas e formas de conferir a resposta. Consulte fontes primárias para premissas atuais, especializadas ou incertas que afetem o método. Confira a documentação do executor quando uma capacidade específica for decisiva. Pare antes de executar a tarefa. Repassar uma URL não implica ter lido a página.

**No prompt entregue**, inclua a pesquisa que o usuário pediu. Mesmo sem pedido explícito, aplique as regras abaixo pela natureza da decisão, independentemente da confiança da IA ou da presença de links.

| O que determina a resposta | O que exigir do executor antes de decidir |
|---|---|
| Um fato atual, variável ou especializado | Confira o ponto decisivo na fonte mais direta e aplicável. |
| Uma recomendação que depende de estilo, cultura, época, região ou público | Compare exemplos reais do contexto desejado. Para escolhas visuais, examine imagens. Para propostas contemporâneas, use referências recentes. |
| Escolher uma técnica, reproduzir uma prática profissional ou avaliar o que funciona | Compare alternativas em demonstrações, estudos ou casos documentados sob condições semelhantes. Verifique o que foi feito e com que resultado. Popularidade e prestígio não comprovam eficácia. |

Comece pelo material fornecido. Se faltar evidência para uma das decisões acima, **exija pesquisa externa antes de propor a solução**. Selecione referências pela qualidade demonstrada e pela semelhança com o caso. Especifique o que observar, como distinguir alternativas e como adaptar os achados às restrições do usuário. “Aja como especialista” não cumpre essa etapa. Respeite o formato final, sem impor um relatório de pesquisa.

Respeite restrições de fontes. Sem pedido expresso de pesquisa, dispense busca externa quando bastarem os dados, regras estáveis ou criação livre. Sem acesso à evidência necessária, indique a limitação e diferencie hipóteses de conclusões verificadas. Nunca invente uma consulta.

## Etapa 2 — Mapear falhas e preparar casos

Imagine uma resposta convincente que frustre o objetivo. Para cada risco relevante, identifique o efeito, a instrução mínima que o evita e como detectar a falha. Quando o pedido depender do vínculo entre pessoa, ato e contexto, exija prova dessa relação. Provar fatos isolados pode deixar o elo principal sem evidência. Considere dados inventados, amostra apresentada como total, métrica inadequada, fontes indisponíveis, hipótese tratada como fato e omissão de resultado desfavorável.

Nos níveis padrão e máximo, prepare casos curtos antes de escrever. Inclua situações comuns, limites e armadilhas. Para cada caso, registre a entrada, o requisito em jogo, o que seria aceitável e o que invalidaria a resposta. Marque como essencial o caso cuja falha violaria uma obrigação ou comprometeria a conclusão principal.

- **Resposta determinada.** Confirme o ponto decisivo por regra do pedido, exemplo conhecido, fonte ou cálculo simples independente. Em um histórico de pedidos, se só vale o último estado, um pagamento seguido de cancelamento deve contribuir com zero. Filtrar os pagamentos antes de selecionar o último estado falha nesse caso.
- **Resposta aberta.** Defina propriedades observáveis e, quando útil, dois exemplos mínimos que separem uma boa solução de uma insuficiente. Aceite outras soluções válidas. Não antecipe uma descoberta nem crie uma resposta única para uma escolha aberta.

Registre a base do resultado esperado. Se ele depender de executar a tarefa, avalie a decisão intermediária ou a evidência que seria necessária. Um palpite sem verificação não sustenta aprovação nem reprovação.

Separe os casos de desenvolvimento dos reservados para a etapa 5. Quando houver contexto isolado disponível, deixe outro avaliador preparar e guardar os reservados. Se o autor já os conhece, use-os como revisão adicional e declare essa limitação.

## Etapa 3 — Comparar estratégias e escrever o rascunho

Use o original como referência. Se não houver, crie uma versão direta e curta. Crie uma alternativa no nível padrão e duas no nível máximo. Varie o método, a forma de verificar ou a autonomia concedida. Quando houver espaço para descoberta, inclua uma estratégia capaz de contestar a premissa dominante ou explorar uma alternativa ainda não mencionada.

Antes de editar a referência, aplique o teste de mesa da seção 4.4 a todas as propostas nos mesmos casos de desenvolvimento. Aplique as prioridades abaixo em ordem, respeitando as preferências expressas pelo usuário.

1. Descarte versões que violem obrigações ou tenham falhas críticas. Se todas falharem, corrija a causa antes de escolher.
2. Entre as viáveis, prefira a que cubra os riscos de maior impacto. Muitos acertos fáceis não compensam uma falha decisiva.
3. Procure o diferencial da etapa 0. Identifique um cenário em que a alternativa melhore uma decisão e a instrução que possibilita o ganho. Trate esse benefício como previsão.
4. Sem vantagem identificável, preserve o original se ele atender aos requisitos. Entre propostas novas equivalentes, escolha a mais simples e econômica. Reavalie qualquer combinação como uma nova versão.

### Redação do prompt

Organize apenas os blocos necessários. Comece por objetivo e prioridades. Inclua contexto indispensável, entradas, restrições, escolhas delegadas e critérios de qualidade. Indique a entrega esperada, a ordem, o público e o que fazer quando faltarem dados ou ferramentas.

- Fixe a sequência quando inverter passos puder mudar o resultado. Em investigação aberta, diga ao executor que pode explorar técnicas além das sugeridas. Peça que selecione e justifique a melhor pelos mesmos critérios de evidência, utilidade e custo. Diante de explicações rivais, procure a observação que permitiria distingui-las.
- Em análises, separe a métrica decisiva das auxiliares. Quando pertinente, reserve dados distintos para escolher e validar o método, considere o efeito de testar muitas alternativas e distinga resultados exatos de estimativas. Permita conclusões negativas ou inconclusivas.
- Justifique limites numéricos e exigências incomuns. Use exemplos apenas quando eliminarem dúvida relevante. Ajuste extensão, formato e ferramentas ao destino. Para vários executores, mantenha um texto comum e ajuste apenas diferenças conhecidas.
- Remova repetições, exceto um lembrete curto de uma restrição decisiva no fim de um prompt longo, se houver risco concreto de esquecimento. Mantenha os procedimentos de revisão fora do prompt final.

## Etapa 4 — Refinar por falhas demonstráveis

### 4.1 — Examinar por perspectivas diferentes

Use as quatro primeiras perspectivas no nível padrão e as seis no máximo. Quando permitido e útil, distribua as leituras entre avaliadores independentes, em paralelo. Sem contexto separado, faça passagens distintas e identifique a revisão como interna.

1. **Intenção.** Compare com o pedido. Encontre exigências inventadas, prioridades trocadas, hipóteses tratadas como fatos ou escolhas indevidamente retiradas do executor.
2. **Domínio.** Questione o método, a qualidade das fontes e as alternativas capazes de melhorar o resultado.
3. **Executor adversarial.** Esboce a menor resposta plausível que cumpra literalmente o prompt e ainda seja inútil ou enganosa. Mostre a brecha. Se não encontrar, registre isso sem fabricar falhas.
4. **Rigor.** Verifique premissas, critérios de aceitação, vieses, ordem de operações e conclusões que excedam a evidência.
5. **Destinatário.** Confira se a pessoa consegue usar a entrega para a decisão que motivou o pedido.
6. **Edição.** Corte redundâncias e confira compatibilidade com as ferramentas e os limites do executor.

Quando houver avaliações independentes, peça aos revisores de intenção e domínio uma proposta baseada apenas no pedido original antes de mostrar o rascunho. Compare as abordagens. Se houver consenso sem objeções relevantes, procure um contraexemplo no ponto de maior impacto. Classifique-o pelo efeito, independentemente de quem o encontrou.

### 4.2 — Julgar pelo efeito

Para cada objeção, identifique o trecho, a interpretação ou falha possível, seu efeito e a correção mínima. Aceite, aceite em parte ou rejeite com justificativa verificável.

| Gravidade | Efeito demonstrável |
|---|---|
| Crítica | Pode invalidar a conclusão principal, desviar o objetivo ou violar uma obrigação. |
| Importante | Pode reduzir materialmente a utilidade, a cobertura ou a confiabilidade sem invalidar a conclusão principal. |
| Menor | Afeta apenas apresentação, concisão ou conveniência. |

Para rejeitar uma falha crítica, mostre o trecho, a condição do pedido ou a evidência que exclui o problema apontado. Um percurso correto não elimina outro plausível que viole o pedido. Se duas interpretações satisfazem as exigências e preservam a utilidade, mantenha a liberdade de escolha.

### 4.3 — Editar o necessário

Preserve os trechos que funcionam. Vincule cada mudança a uma falha aceita ou a um ganho concreto da etapa 3. Prefira substituir a acrescentar. Registre brevemente a mudança e o efeito esperado. Não produza nova versão só para completar uma rodada.

### 4.4 — Fazer o teste de mesa

**Leitura às cegas.** Entregue a um avaliador em contexto separado somente o prompt candidato. Oculte o pedido, a ficha, os exemplos de teste e as respostas esperadas. Peça que reconstrua objetivo, prioridades, restrições, entregáveis, critérios, decisões em aberto e informações faltantes. Só depois compare com o pedido. Investigue diferenças que possam comprometer o resultado. Atribua a falha ao texto apenas se conseguir apontar a lacuna ou uma interpretação problemática plausível.

Prefira condições próximas às do executor. Um modelo diferente pode sugerir uma dúvida, mas sua dificuldade isolada não justifica uma mudança. Sem isolamento, faça a mesma conferência procurando suporte textual para cada requisito e registre que a leitura foi interna.

**Percurso dos casos.** Forneça um caso por vez sem revelar o resultado esperado. Sem realizar a tarefa, identifique a decisão determinante, o trecho que a sustenta e a saída esperada ou sua estrutura. Classifique as decisões relevantes.

| Tipo | Como avaliar |
|---|---|
| Obrigatória | A instrução ou uma regra explícita determina a decisão. Aceite consequências que decorram necessariamente dela. |
| Delegada | O executor escolhe entre caminhos válidos. O objetivo, os limites e o critério de qualidade permitem julgar a escolha. |
| Inferida | Depende de uma suposição não declarada. Verifique se outra suposição plausível comprometeria o pedido. |
| Ambígua | O texto admite interpretações incompatíveis que podem comprometer a entrega. Identifique a distinção necessária. |
| Ausente | Falta uma informação ou condição indispensável. Forneça-a ou indique como obtê-la e o que fazer se faltar. |

Por exemplo, se o pedido é investigar por que um serviço demora a responder, exija evidências para sustentar o diagnóstico. Deixe o executor decidir se começa pelo banco de dados ou pela rede. Fixar a causa de antemão prejudicaria a investigação.

Registre o caso como atendido se o resultado previsto satisfizer os critérios e as decisões essenciais estiverem determinadas ou delegadas com limites suficientes. Se houver uma falha, classifique-a pela seção 4.2. Uma inferência inofensiva sobre detalhe livre não exige nova regra. Se a evidência disponível não permitir avaliar o caso, marque-o como inconclusivo.

### 4.5 — Conferir alterações e encerrar

Após cada edição, confira os requisitos originais, os casos que falharam e os afetados pela mudança. Antes da entrega, repita a leitura e confira o conjunto de desenvolvimento no texto final. Reavalie da mesma forma uma crítica externa que o usuário trouxer. Essa participação é opcional.

Pare assim que os requisitos estiverem cobertos, não houver defeito crítico ou importante aberto e os casos essenciais de desenvolvimento passarem. Pare também ao atingir o limite de rodadas ou quando faltar informação que uma nova rodada não resolveria. Em qualquer situação, determine o estado pela etapa 5.

## Etapa 5 — Conferir e entregar

Congele o texto. Nos níveis padrão e máximo, faça o teste de mesa dos casos reservados, de preferência com um avaliador que não participou da edição. Se um deles revelar falha, incorpore-o ao desenvolvimento. Corrija dentro do orçamento, refaça a conferência da versão alterada e use novos casos reservados quando houver. Identifique casos reutilizados. Nunca conte uma revisão da versão anterior como evidência para o texto modificado.

### Conferência literal das URLs

Depois da última edição, compare as URLs vigentes com as que sobreviveriam ao copiar **só o texto visível do prompt** para um editor simples. Confira também o arquivo entregue, se houver. Compare endereços inteiros e seus papéis, sem aceitar prefixos, títulos ou destinos ocultos. Prefira a comparação automática quando disponível.

URL ausente, alterada, oculta, associada ao papel errado ou reintroduzida após exclusão é falha crítica. Corrija e confira novamente antes da entrega. Sem URLs fornecidas, dispense esta conferência.

### Checklist final

- O prompt transmite objetivo, contexto, prioridades, restrições e formato sem depender do histórico da conversa?
- As premissas estão qualificadas e as alegações têm base verificável? O executor sabe como lidar com dados ausentes ou contrários à hipótese?
- Se a etapa 1 exige pesquisa, o executor ainda poderia responder só de memória e cumprir o prompt? Se sim, explicite o que consultar e qual escolha depende disso.
- O método, os controles e as ferramentas são pertinentes e viáveis? As escolhas delegadas têm limites e critérios suficientes?
- Uma resposta superficial ainda conseguiria satisfazer o texto e frustrar o objetivo? Alguma regra pode sair sem perda?
- O diferencial de qualidade escolhido tem efeito identificável na entrega? A alternativa traz vantagem suficiente para substituir o original?

### Estado da revisão

Aplique a primeira condição que corresponder, inclusive no nível leve. O estado descreve o texto revisado. O desempenho real permanece desconhecido até haver uma execução.

| Estado | Condição |
|---|---|
| Reprovado | Há defeito crítico em aberto ou violação de um requisito obrigatório. |
| Pendente | Resta defeito importante, caso essencial sem avaliação conclusiva ou conferência necessária ainda por fazer. |
| Aprovado com ressalvas | Há apenas defeitos menores ou limitações da revisão, como falta de isolamento ou de casos inéditos no padrão e no máximo. |
| Aprovado na revisão | As verificações aplicáveis foram concluídas sem falha ou ressalva em aberto. |

Entregue primeiro o prompt em `.md` ou em texto pronto para colar, conforme o formato pedido e os recursos disponíveis. Identifique versões pendentes ou reprovadas como rascunhos. Se o usuário pedir só o prompt, omita o relatório.

Quando couber um resumo, separe-o do prompt. Informe o estado e o motivo, a principal escolha, as suposições e os campos a preencher. Indique o que revisou por leitura ou teste de mesa e quais limitações restaram. Só quantifique casos realmente examinados. Distingua desempenho observado de qualidade prevista. Sem a saída real, não declare o resultado final comprovado.

Mantenha versões, decisões e casos disponíveis durante a revisão. Mostre o histórico detalhado só quando solicitado. Conclua a entrega sem exigir que o usuário rode o prompt ou consulte outra IA.

## Etapa 6 — Diagnosticar uma saída real, quando fornecida

Compare a saída com o pedido, a versão exata do prompt, os dados disponíveis e o ambiente utilizado. Verifique o que poderia melhorar a decisão mesmo em uma resposta correta. Se uma URL foi ignorada, confira em qual passagem ela se perdeu, do pedido ao prompt ou do prompt à saída. Se receber apenas trechos, limite a conclusão ao que eles demonstram.

| Causa | Conduta |
|---|---|
| Falha do prompt | Localize a lacuna, corrija o trecho mínimo e retome a etapa 4. |
| Limitação do executor | Verifique se ignorou uma regra clara ou se faltou capacidade. Ajuste a instrução apenas se houver uma alternativa viável. |
| Dados ou condições externas | Diferencie indisponibilidade, premissa falsa e resultado negativo legítimo. Preveja contingência quando útil. |
| Combinada | Identifique cada fator e trate sua contribuição separadamente. |
| Indeterminada | Preserve o texto. Indique qual evidência distinguiria as causas e solicite apenas o necessário, se isso mudar a decisão. |

Converta falhas confirmadas em casos de revisão. Se revisar o prompt, confira a nova versão pela etapa 5 e indique a mudança esperada. Se a resposta correta contrariou a expectativa inicial, preserve a possibilidade de chegar à mesma conclusão.
