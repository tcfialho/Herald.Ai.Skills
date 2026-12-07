# Caso aprovado: chefe de Metropolis

O usuário aprovou em 18/10/2026: "ficou ótimo, você pegou a essência".
A primeira aproximação vetorial simples foi rejeitada. O resultado melhor veio
de comparar referências e gerar um conceito com acabamento compatível antes de
construir os componentes finais.

## Diagnóstico e referências

A versão rejeitada tinha cápsula larga e achatada, esferas parecidas com pratos,
metal simplificado e uma composição que escondia Robotnik.

Referências usadas:

- Desenho: sprites extraídos da ROM fornecida pelo usuário, com arte Nemesis,
  mapeamentos `obj54` e paleta correta. Os bytes compactados foram encontrados
  na ROM. O jogo compilado não depende dela.
- Estilo principal: Eggmobile HD de Chemical Plant, já desenhado no projeto.
- Apoio: máquina de Emerald Hill, para comparar metal, reflexos e recortes.
- Composição: capturas do executável oficial, com Sonic, Tails e Metropolis.
- O vídeo de desenho indicado pelo autor ficou bloqueado pelo YouTube; seu
  conteúdo não foi presumido. Imagens externas corroboraram o original.

## Construção que preservou a essência

Cápsula profunda e arredondada, fundo preto hemisférico, casco prateado, faixa
amarela/preta, canopy aberto atrás do personagem e canhão frontal de lente verde.
Gradientes e reflexos precisos, sem formas de ícone nem aparência fotográfica.

O primeiro ImageGen produziu um conceito completo. A segunda geração separou
máquina com cockpit vazio, esfera, decoy e laser. O código desenha sete esferas
a partir de uma peça e continua usando as animações autorais de Robotnik.
Máquina, personagem e recorte frontal do casco são desenhados separadamente para
preservar o rosto e a oclusão correta.

Os halos aparentes do visualizador eram RGB em pixels transparentes. Conferir o
alpha e compor sobre fundo sólido evitou estragar as bordas para corrigir um falso
defeito. O raster selecionado foi integrado por preservar o acabamento aprovado;
não foi apresentado como vetor.

## Fontes do caso

Checkout usado: a pasta `S2HD-source` do projeto. Confirme o checkout antes
de reutilizar caminhos ou números. Caminhos abaixo são relativos a esse projeto:

- `art\Metropolis\Objects\MTZEGGMAN-concept.png`: conceito selecionado.
- `art\Metropolis\Objects\MTZEGGMAN-parts.png`: componentes gerados.
- `assets\SONICORCA\OBJECTS\MTZEGGMAN\TEXTURE.png`: atlas integrado.
- `assets\SONICORCA\OBJECTS\MTZEGGMAN\ANIGROUP.anigroup.xml`: recortes e pivots.
- `assets\SONICORCA\OBJECTS\ROBOTNIK`: animações autorais preservadas.
- `assets\SONICORCA\OBJECTS\WATEREGGMAN`: referência HD da cápsula.
- `assets\SONICORCA\OBJECTS\DRILLEGGMAN`: referência de acabamento mecânico.
- `src\Game\S2HD\Objects\MTZEGGMAN`: comportamento e composição.

## Modelo adaptável de prompt

"A imagem A define o desenho original; B define o estilo autoral e os materiais;
C confirma escala e ambiente. Modernize [elemento], preservando [silhueta,
anatomia, cores, partes identificadoras]. Use [luz, contorno e gradientes
observados em B]. Orientação [direção/vista]. Produza [peças/poses] separadas,
coerentes e com margens. Fundo transparente quando aplicável. Evite [diferenças
concretas da versão anterior]. Sem cenário, HUD ou texto na folha de sprites."

Não imponha cromo, canopy ou lente verde a elementos de outra família. Gere o
prompt a partir das referências reais da nova fase.

## Evidência observada

Duas execuções do encontro no executável oficial usaram movimento e saltos por
teclado, começando nos últimos anéis antes do chefe. Foram observados oito
acertos, derrota, abertura da cápsula e passagem para Sky Chase. A segunda
execução também aguardou dois disparos de laser. Não houve saúde ou vitória
forçada. Isso valida o encontro, sem equivaler à travessia dos três atos.
Logs e capturas: `artifacts\validation\metropolis-objects` no checkout do caso.
