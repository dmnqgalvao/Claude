# Recursos de edição: comandos e detalhes

Lido sob demanda pelo SKILL.md. O estilo (o que usar e quando) está em `estilo-domi.md`.

## Camadas, efeitos, cor e insertos

**Camadas.** Monte as camadas com `ed camada "$PRJ" '<json>'` (devolve o id). Toda camada que
acompanha a fala usa `"palavra": <índice>` e fica presa a essa palavra mesmo depois de novos
cortes. Use com critério: um vídeo de 30 segundos fica bom com 2 a 4 palavras de impacto,
fotos quando a pessoa cita algo que dá pra mostrar e um desenho pra apontar o que importa.

Antes de usar fotos e vídeos, rode `ed insertos "$PRJ"` e **olhe cada imagem** (leia o
arquivo) pra entender o que ela mostra. Encaixe a foto no momento em que a pessoa fala daquilo.

Campos comuns: `palavra` (ou `ini` em segundos do vídeo editado), `duracao`, `x` e `y`
(centro, de 0 a 1), `tamanho`, `rot` (graus), `entrada` (`pop`, `desliza`, `fade`,
`escreve`, `nenhuma`), `ate_o_fim: true` pra ficar até o fim.

```bash
# palavra de impacto: jeitos pincel, condensado, estilo (fonte de destaque) ou etiqueta
ed camada "$PRJ" '{"tipo":"impacto","estilo":"pincel","texto":"estratégia","palavra":42,"duracao":1.8,"y":0.42,"ligar":true}'
# foto em cartão (ou "modo":"tela" pra tela inteira com zoom lento)
# moldura: polaroid, fita, arredondada, celular, sem (png recortado)
# movimento: flutua, aproxima, gira | entrada: pop, desliza, cai, esquerda, direita, fade
ed camada "$PRJ" '{"tipo":"imagem","arquivo":"print.jpg","modo":"cartao","moldura":"celular","movimento":"flutua","entrada":"direita","palavra":42,"duracao":2.5,"x":0.72,"y":0.28,"tamanho":0.34,"rot":6}'
# vídeo inserido (b-roll), sem som; "inicio_clip" escolhe o trecho
ed camada "$PRJ" '{"tipo":"video","arquivo":"broll.mp4","modo":"tela","palavra":60,"duracao":3,"inicio_clip":2}'
# desenho que se desenha sozinho: circulo, seta, sublinhado, x, brilho
ed camada "$PRJ" '{"tipo":"desenho","forma":"circulo","cor":"#E8352E","palavra":42,"duracao":2,"x":0.5,"y":0.45,"tamanho":0.7}'
# texto fixo: titulo, frase, apoio, cta (botão), etiqueta, anotacao
ed camada "$PRJ" '{"tipo":"texto","estilo":"cta","texto":"comenta EU QUERO","ini":0,"ate_o_fim":true,"y":0.82}'
```

**Ganchos visuais e sonoros.** Use poucos e nos pontos certos: um zoom na frase mais forte,
uma tremida ou flash numa virada, e som junto com as entradas importantes.
```bash
# zoom rápido (estilo "suave" ou "seco"), tremida ou flash
ed camada "$PRJ" '{"tipo":"efeito","efeito":"zoom","palavra":42,"duracao":1.2,"intensidade":1.2,"x":0.5,"y":0.4}'
ed camada "$PRJ" '{"tipo":"efeito","efeito":"flash","palavra":60,"duracao":0.35}'
# efeito sonoro sozinho: pop, clique, camera, whoosh, ding, impacto, subida
# (e os sons que a pessoa enviou; `ed sons --listar` mostra todos)
ed camada "$PRJ" '{"tipo":"som","som":"camera","palavra":60,"volume":0.5}'
# ou som na entrada de qualquer camada
ed camada "$PRJ" '{"id":"imp4k2xz","som":"pop"}'
```
Sons automáticos: cada momento tem o seu som e dá pra trocar qualquer um.
```bash
# padrão: destaque alterna pop e clique, palavra-chave e cascata = pop,
# texto na tela = clique, foto ou vídeo que entra = camera, CTA = pop
ed sons "$PRJ" --foto camera --destaque pop,clique --palavra clique --volume 0.8
ed sons "$PRJ" --texto nenhum      # tira o som de um momento
ed sons "$PRJ" --desligar          # desliga os sons automáticos
```
A pessoa também envia os próprios sons pela interface (aba estilo, card da trilha,
"+ enviar meu som"). Eles ficam em `~/.seu-editor/sons/` e valem pra todos os vídeos.
Trilha de fundo: a música fica em `insertos/` e abaixa sozinha quando a pessoa fala.
`ed trilha "$PRJ" musica.mp3 --volume 0.14` (`--sem-abaixar` desliga o abaixamento).

**Cor.** Os estilos de cor da pessoa foram medidos nas edições dela no CapCut e viraram
filtros `.cube` (LUT 3D), aplicados igual na prévia e no vídeo final:
- `quente-suave` (o padrão): quase natural, esquenta a pele sem amarelar a imagem. Pra
  especialista falando, vídeo de autoridade e publi em que a cor do produto precisa ser fiel.
- `dourado-quente` (se estiver instalado): o mais quente, luz amarela e pele bronzeada,
  "fim de tarde". Pra fala sentada em casa ou escritório, depoimento, conteúdo pessoal.
- `pessego-vibrante`: o mais colorido, pele rosada, escurece e assenta o preto. Pra dica
  e nicho com cenário claro e lavado. Com roupas ou objetos muito vermelhos, use
  intensidade 0.6 a 0.8, senão o vermelho puxa pro laranja.
- `doc-contraste` (documentário): preto bem fundo e luz amarelada. Pra muito b-roll,
  fotos de arquivo e prova esportiva.
- `frio` (frio limpo) e `cinema`: os dois que não esquentam a luz. Frio pra praia, água,
  tecnologia e saúde; cinema (sombra azul-esverdeada, pele quente) pra história e atleta.
`ed cor "$PRJ" --filtro pessego-vibrante --intensidade 0.8`. A pessoa sempre puxa a pele
pro pêssego, escurece a imagem sem estourar o branco e nunca deixa a pele amarela ou
pálida: se for ajustar à mão, vá nessa direção. Nitidez leve (0.3 a 0.5) faz o papel do
"4K" do CapCut. `--auto` acerta luz e branco antes do filtro, pra vídeo com luz de casa.
Vídeo de iPhone em HDR é convertido sozinho pra cor normal antes do filtro.
Filtros novos em `.cube` entram pelo botão "enviar filtro" na aba estilo.

**Corte por tempo.** Pra tirar um trecho que não tem fala (barulho, cena parada),
`ed cortar-tempo "$PRJ" 12.5 14.2` (segundos do vídeo original). A pessoa também corta
arrastando na onda do áudio, na aba cortes, e tem botão de desfazer.

**Atrás da pessoa.** Qualquer palavra de impacto, texto, foto, vídeo ou desenho pode ficar
atrás de quem fala com `"atras": true`. O plugin recorta a pessoa do vídeo sozinho (na
primeira vez baixa um modelo de 25 MB). Funciona melhor em plano médio ou aberto, com
espaço acima da cabeça ou dos lados. Cada trecho atrás leva alguns segundos a mais pra
exportar, então use nos momentos que valem.
```bash
ed camada "$PRJ" '{"tipo":"impacto","estilo":"condensado","texto":"42 KM","palavra":12,"duracao":2.5,"y":0.28,"tamanho":1.6,"atras":true}'
```

**Foto esmaecendo.** `"opacidade": 0.6` deixa a foto transparente, `"esfumar": 0.6` some
com as bordas, `"entrada": "fadelento"` aparece e some devagar. Combinados, a foto parece
uma lembrança se misturando com o vídeo. Molduras sem borda: `"moldura": "nenhuma"` (só a
foto) ou `"sombra"` (só a foto com sombra).

`"ligar": true` na palavra de impacto desenha linhas dela até as fotos em cartão que estão na
tela ao mesmo tempo (o efeito de mapa mental). Pra mudar uma camada, mande o `id` com os
campos novos: `ed camada "$PRJ" '{"id":"imp4k2xz","y":0.3}'`. Pra listar: `ed camadas "$PRJ"`.
Pra apagar: `ed remover "$PRJ" <id>`.

Evite a área que o Instagram cobre: nada importante acima de `y` 0.11, abaixo de 0.79 ou
encostado na direita (`x` acima de 0.87) entre 0.47 e 0.79.

No fim: `ed status "$PRJ" "primeira edição pronta" --livre` e `ed resumo "$PRJ"`. Conte em
poucas linhas o que fez (quanto tempo saiu, regravações, gancho escolhido, camadas criadas)
e diga que ela ajusta tudo na interface: clicar nas palavras, arrastar camadas na prévia e
na linha do tempo, trocar fontes, cores e contorno.

## Recursos

Quando a pessoa pede algo específico na mensagem, ou cita um estilo de cliente, faça
isso. Quando não pede, este é o padrão. Projeto novo já nasce com corte seco, zoom nos
cortes, legenda no formato abaixo, destaque que substitui a legenda, sons automáticos e
cor quente e nítida. **Velocidade fica normal**: só acelere (1,1× a 1,3×) se a pessoa pedir.

**Corte.** Ritmo `seco` (tira toda pausa a partir de ~0,14 s, sem sobrar ar entre as
frases). Toda frase refeita sai, fica a última versão. Nenhuma transição. Se o vídeo
começa com "oi", apresentação ou "deixa eu ver", corte: o vídeo abre direto no gancho.

**Zoom.** O zoom nos cortes já vem ligado e respeita a frase: o plano só muda quando
começa uma frase nova (dentro da mesma frase todos os cortes ficam no mesmo zoom), alterna
normal e fechado, nunca dois fechados seguidos. O recorte do plano fechado centraliza o
rosto (achado sozinho na transcrição; `ed rosto "$PRJ"` refaz) e o vídeo fica parado: nada
de zoom animado ou tremida sem a pessoa pedir, ela grava de tripé e movimento à toa
derruba a retenção. A pontuação da transcrição define as frases: se uma frase longa
precisar de troca de plano no meio, é sinal de que a pontuação veio errada. Na fala sentada ou de perto, use 1,3 a 1,5
(`ed ajustar "$PRJ" --zoom-cortes 1.4`). Em plano aberto, 1,08 a 1,12. Em selfie andando,
pessoa recortada ou vídeo só de narração com imagens, desligue (`--zoom-cortes 1`). Na
frase de maior ênfase, faça uma escada de zoom: `{"tipo":"efeito","efeito":"escada","palavra":N,"duracao":2.5}`.

**Legenda corrida.** 2 a 3 palavras, uma linha, minúsculas, sem pontuação, branca, com fade
em cada bloco (já é o padrão). Tamanho de leitura no celular (~80 a 90 px numa tela de 1080)
e um pouco acima do meio (y 0,64): mais embaixo a interface do Instagram cobre. Na meia tela
ela vai sozinha pra emenda das duas metades (y 0,49), nunca em cima do rosto; `legenda.posicao_metade`
muda essa altura (null desliga) e `legenda.posicoes` (`[[ini, fim, y], ...]`, em segundos do
vídeo final) fixa uma altura num trecho. A palavra destacada (1,45x) não pode quebrar em duas linhas. Nos
vídeos que não pedem legenda corrida (frase, documentário com narração, vídeos com texto
forte só nos momentos-chave), desligue com `--sem-legenda` e use cascata.

**Destaque.** A palavra destacada aparece sozinha, ~1,45× maior, na fonte de destaque, no
lugar da legenda. Marque com `ed destacar`:
- o conceito-chave (substantivo, nunca verbo de ligação nem artigo), 1 a 2 palavras
- itens de lista e ordinais ("primeiro", "segundo", "terceiro")
- nomes próprios e o nome do lugar ou do produto
- **sempre** a palavra do CTA ("plano", "link", a palavra-chave pra comentar)
- um destaque a cada 2 a 4 segundos (18% a 30% dos blocos)
Fonte e cor do destaque vêm do estilo (os 4 padrão ou o estilo de cliente que a pessoa
citou). Não escolha fonte por conta própria.

**Cascata (sem legenda corrida).** No gancho e em 4 a 7 momentos-chave, as palavras
entram uma a uma empilhadas e saem juntas, grandes, na fonte de destaque do estilo:
`{"tipo":"cascata","linhas":[{"texto":"orçamento","palavra":3},{"texto":"de fachada","palavra":5}],"y":0.3,"variar":true}`.
Cada linha ganha um pop baixinho logo antes, sozinho. As linhas ficam quase encostando;
`"espaco"` afasta ou aproxima (1 é o padrão, 0,7 bem junto, 1,5 solto).

**Gancho.** O título-gancho (caixa sólida no terço de cima, 5 a 6 s) repete a
primeira frase falada, que é o gancho. Existem modelos de abertura prontos (veja
"Modelos de abertura" abaixo); escolha o que combina com o vídeo. Ou reforce o gancho com um inserto de prova em meia
tela nos primeiros segundos. O gancho tem que aparecer na imagem nos primeiros 2 a 6 s.

**Modelos de abertura.** A fonte do título é sempre a de destaque do estilo; a linha
pequena e a etiqueta usam a fonte de texto. `|` quebra a linha e `*palavra*` marca o
destaque. A pessoa troca o modelo e o texto na aba texto, card "gancho escrito".
| modelo | como fica | use quando |
|---|---|---|
| `caixa` | caixa colorida no terço de cima, 5,5 s | padrão, dica e serviço |
| `texto` | título grande no peito (y 0,64), etiqueta em pílula entra em 1,4 s, 5 s | lista, opinião ("trends que eu não compro") |
| `rosto` | frase curta no meio da tela, na frente do rosto, 2 s | frase de efeito, citação |
| `imagens` | linha inclinada + título em caixa alta, 2 a 6 fotos nas bordas entrando uma a uma, 4,2 s (com `--imagens-atras` elas ficam atrás da pessoa recortada, bom quando ela aparece de longe) | resultado, prova, "como transformar..." com prints |
| `icones` | linha pequena + palavra gigante com estrelas e brilhos em volta da cabeça, 4,5 s | tema de uma palavra ("fontes", "ferramentas") |
| `palavras` | a fala do começo aparece uma palavra por vez, destaques grandes, 3 s | gancho falado forte, sem título |
```bash
ed gancho "$PRJ" "trends que eu|*não* compro" --modelo texto --etiqueta "letras ilegíveis"
ed gancho "$PRJ" "deixa eles|*saberem*" --modelo rosto
ed gancho "$PRJ" "seus seguidores|viram uma *comunidade*" --modelo imagens --linha "como transformar" --imagens print1.png print2.png print3.png print4.png
ed gancho "$PRJ" "*fontes*" --modelo icones --linha "roube essas" --icones estrela brilho --cor-icones "#FB76B2"
ed gancho "$PRJ" "" --modelo palavras
```
Ícones: estrela, brilho, estrela-contorno, coracao, nuvem, raio, seta, circulo, ou o nome de
uma imagem dos insertos (png transparente). Nos modelos fora da `caixa` a legenda some
durante a abertura; `--legenda-junto` mantém. Sugira o texto, mas mostre na interface pra
pessoa trocar. Os 4 vídeos de referência das aberturas abrem com o título já inteiro na tela
e saem num corte seco junto com um corte do vídeo: combine a `--duracao` com um corte.

**Insertos.**
- *Prova ou contexto*: 1,7 a 4 s, trocando a cada ~2 s quando a pessoa cita algo.
- *Pano de fundo*: 10 a 15 s em meia tela enquanto ela fala.
- O jeito preferido é a **meia tela** (`"modo":"metade"`, `"lado":"cima"` ou `"baixo"`),
  com a pessoa falando na outra metade. Tela cheia só por 1 a 2 s.
- Fotos com movimento lento ("aproxima"). Sem animação de entrada nos insertos de tela
  cheia ou meia tela.
- Vídeos documentário (história, atleta, lugar) têm de 30 a 40 insertos por minuto. Fala
  com prova, de 12 a 15. Fala pura, de 0 a 5.

**Som.** Os sons automáticos acompanham o texto, nunca o corte, sempre macios e baixinhos
por baixo da voz: pop e clique alternando nos destaques, pop na palavra-chave e na
cascata, clique no texto na tela, câmera quando entra foto ou vídeo e pop no CTA. A
pessoa não gosta de som escrachado: não use whoosh, ding, impacto nem subida a não ser
que ela peça. Não coloque música no vídeo, a não ser que a pessoa
peça (ela entra depois, no Instagram).

**Cor.** Estilo `quente-suave` com nitidez leve (já é o padrão); troque pelo estilo que
combina com o vídeo, conforme a seção Cor acima. Rode `ed cor "$PRJ" --auto`
em vídeo gravado com luz de casa. Na confissão ou na virada da história, coloque preto e
branco por 1 a 7 s: `{"tipo":"efeito","efeito":"pb","palavra":N,"duracao":3}`.

**Roteiro.** Você não muda o que a pessoa falou, mas a edição segue a estrutura dela:
- gancho de 1 frase (até 5 s) que contradiz, pergunta, alerta, imagina uma cena ou traz
  um dado com contraste
- desenvolvimento em lista de 3 ("primeiro / segundo / terceiro", com os números em
  destaque) ou em ordem cronológica, com uma frase de virada antes do fim
- CTA nos últimos ~6 s, com a palavra-chave em destaque e um pop
Se o gancho não estiver no começo da gravação, mas existir mais pra frente, avise a pessoa
e sugira começar o vídeo nele.

**Por tipo de vídeo, quando a pessoa não diz nada:**
- *Especialista dando dica (sentada)*: legenda corrida, destaque branco, zoom 1,3 a 1,5,
  insertos de prova em meia tela, lista de 3 em destaque.
- *Lugar, evento ou desejo (narração com imagens)*: legenda corrida com destaques
  frequentes (1 a cada ~2 s, alternando as duas fontes de destaque se o estilo tiver),
  insertos a cada ~2 s, pessoa recortada com fotos em volta (`"atras": true`), sem zoom.
- *História, atleta ou documentário*: sem legenda corrida, insertos curtos em meia tela e
  tela cheia, preto e branco na virada, sem zoom quando a pessoa está recortada.
- *Opinião ou relato pessoal*: cascata no gancho e nas viradas, escada de zoom na frase
  mais forte, preto e branco na confissão.
- *Serviço ou empresa*: palavras-chave em pares (cascata curta), título-gancho em caixa,
  pop no CTA.

Depois de montar, gere a prévia (`ed exportar "$PRJ" --previa`), olhe 3 ou 4 quadros e
corrija o que ficou poluído, ilegível ou fora do lugar antes de mostrar pra pessoa.
