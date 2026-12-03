<div align="center">

<img src="frontend/assets/logo.svg?v=2" width="118" alt="JungleGG">

# JungleGG

### Dados claros para tomar decisões melhores na selva

Estatísticas de League of Legends organizadas para comparar campeões, rotas de clear,
builds, runas, confrontos e movimentação pelo mapa.

<a href="https://web-production-36833dbf.up.railway.app">
  <img src="https://img.shields.io/badge/Acessar%20o%20JungleGG-Entrar-3b82f6?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Acessar o JungleGG">
</a>

<br>
<br>

<img src="docs/screenshots/home.png" width="900" alt="Página inicial do JungleGG">

</div>

---

## Sobre o projeto

> [!NOTE]
> Esta é uma versão em evolução. Algumas telas e dados podem sofrer ajustes,
> novos bugs podem aparecer e novas partidas continuam ampliando as amostras.

O **JungleGG** transforma dados de partidas ranqueadas em uma experiência rápida e visual.
Em vez de dispersar informações em tabelas complexas, o projeto apresenta cada campeão
com os dados que mais ajudam na preparação da partida.

As estatísticas são observadas em partidas reais e podem mudar conforme o patch,
a amostra disponível e o comportamento atual dos jogadores.

## Dados persistentes no deploy (Railway)

O coletor grava tudo em `backend/data/` (`estatisticas.json` + listas de partidas
já vistas). No Railway, o disco do container é descartado a cada redeploy — sem
nada a mais, os dados coletados se perdem e o site volta aos dados do repositório.

Para persistir, no painel do Railway, no serviço do JungleGG:

1. **Settings → Volumes → Add Volume**, com **Mount Path** `/app/backend/data`.
2. **Variables → Add**: `DADOS_DIR` = `/app/backend/data` (mantenha `RIOT_API_KEY`).
3. Redeploy. Na primeira subida com o volume vazio, o servidor copia a semente
   do repositório (`backend/data_seed/estatisticas.json`, 1.392 partidas) para o
   volume e o coletor continua somando a partir dela — os dados passam a
   sobreviver aos deploys seguintes. A semente fica em `data_seed/` (e não em
   `data/`) porque o volume montado em `backend/data` esconde os arquivos da
   imagem naquele caminho.

Sem o volume, `DADOS_DIR` não deve ser configurado: o padrão continua sendo
`backend/data`, que funciona localmente e no repositório.

Se o volume já tiver dados novos e a semente do repositório tiver mais
partidas, o coletor soma os dois na próxima rodada (`_mesclar_semente()` em
`backend/coletor.py`): todas as contagens são somadas e as listas de partidas
já vistas são unidas, então nenhuma partida é contada duas vezes. Depois da
soma, os dados atuais passam a ter mais partidas que a semente e a mescla não
se repete.

## Principais recursos

### Campeões em destaque

Descubra os junglers mais escolhidos, mais banidos e com melhor taxa de vitória.
Filtre por nome ou classe e abra o guia completo de cada campeão.

<p align="center">
  <img src="docs/screenshots/campeao.png" width="900" alt="Página de detalhes do campeão">
</p>

### Rotas de clear

Compare a ordem dos acampamentos, o tempo estimado de cada etapa e a perspectiva
dos lados azul e vermelho.

<p align="center">
  <img src="docs/screenshots/rotas.png" width="900" alt="Página de rotas da selva">
</p>

<p align="center">
  <img src="docs/screenshots/routes_guide.png" width="900" alt="Guia de rotas da selva">
</p>

### Builds e runas observadas

Veja os itens finais, páginas de runas e escolhas mais frequentes registradas nas
partidas coletadas. Também é possível consultar os itens de patch usados nos
primeiros 10 minutos.

### Preparação por confronto

Analise confrontos favoráveis e desfavoráveis, o resultado por lado do mapa e
os contextos com amostra suficiente para uma leitura responsável.

### Mapa de presença

Visualize as posições de movimentação e abates participados pelo jungler ao longo
das partidas disponíveis.

---

## Como os dados são apresentados

- Taxas são exibidas somente com amostra mínima suficiente.
- Build significa inventário final observado, não uma ordem obrigatória de compra.
- Patch inicial representa itens comprados até os primeiros 10 minutos.
- Confrontos com poucos dados são marcados como amostras baixas.
- Informações antigas continuam disponíveis caso uma atualização esteja temporariamente indisponível.

---

## Tecnologias

<div align="center">

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=for-the-badge&logo=css&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=1a1a1a)

</div>

O projeto usa dados públicos da API da Riot Games e do Data Dragon.

---

## Contato

<div align="center">

[![GitHub](https://img.shields.io/badge/GitHub-Miguel--Wanzeler-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Miguel-Wanzeler)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Miguel%20Wanzeler-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/miguel-wanzeler/)
[![E-mail](https://img.shields.io/badge/E--mail-Contato-EA4335?style=for-the-badge&logo=gmail&logoColor=white)](mailto:contatomiguelwanzeler@gmail.com)

</div>

---

> [!IMPORTANT]
> JungleGG não é aprovado pela Riot Games e não reflete as opiniões da Riot Games
> ou de qualquer pessoa oficialmente envolvida com League of Legends.
>
> League of Legends e Riot Games são marcas ou marcas registradas da Riot Games, Inc.
