Com base nas fontes e no nosso histórico, elaborei um Documento de Requisitos do Produto (PRD) consolidando as informações para a iniciativa do **Assistente de IA para Desenvolvedores**, com foco especial no épico das **Skills de Engenharia BV**.

---

# 📄 Product Requirements Document (PRD)

## 1. Visão Geral do Produto
O produto consiste na criação de um **Assistente de IA voltado a desenvolvedores**, projetado para apoiar em atividades técnicas recorrentes e complexas do dia a dia. O objetivo é aumentar a produtividade, a qualidade e a velocidade nas entregas de software. 

A solução será baseada em *skills* especializadas, com foco inicial na **Skill de Engenharia BV**, que visa dar ao agente a capacidade de produzir refinamentos técnicos estritamente aderentes às particularidades de engenharia e arquitetura do BV.

## 2. Objetivo Prioritário
Acelerar e padronizar o refinamento técnico de histórias. Isso diminuirá os gargalos de análise e garantirá a criação de subtarefas consistentes e executáveis, que são pré-requisitos para habilitar a construção da skill de "Pré-Desenvolvimento" (onde uma versão inicial da solução é implementada automaticamente).

## 3. Valor para o Negócio (Classificação: Alto)
A implementação tem valor de negócio **Alto** e tamanho estimado como **Médio** (escopo de MVP). Os principais retornos esperados são:
*   Aceleração do planejamento e redução de retrabalho durante a *sprint*.
*   Melhoria na previsibilidade e na qualidade técnica da equipe de desenvolvimento.
*   Ganhos diretos de produtividade, auxiliando o time a manter o *time-to-market* dentro da meta média do banco (entregas ponta a ponta em até 40 dias).

## 4. Expectativas e Resultados Esperados
*   **Reduzir o tempo** de refinamento técnico (fluxo: coleta → análise → proposta) através da orquestração do agente.
*   **Padronizar** as subtarefas seguindo estritamente as diretrizes do BV.
*   **Mitigar ambiguidades** e inconsistências, elevando a previsibilidade da execução.
*   **Garantir o *grounding***, assegurando que as respostas sejam embasadas em dados reais das fontes corporativas (Jira, Confluence e GitHub).

## 5. Requisitos Funcionais
Para a execução correta da "Skill de Engenharia BV", o sistema deve possuir as seguintes capacidades:
1.  **Integração com o Jira (Leitura/Escrita):** O agente deve conseguir ler a história-alvo e exemplos de referência. Após aprovação humana, deve criar as subtarefas no Jira padronizadas no formato SDD (*Solution Design Document*).
2.  **Integração com o Confluence (*Grounding*):** O agente fará buscas em páginas de arquitetura (arquiteturas de referência do banco) e regras de negócio para dar o contexto correto da solução.
3.  **Integração com o GitHub:** O sistema deverá ler o repositório específico de *skills* de engenharia (focado em um catálogo YAML) na *branch* indicada pelo usuário ou na *branch* principal, utilizando isso como base na construção das *subtasks*.
4.  **Validação Humana Obrigatória (Human-in-the-loop):** Parada obrigatória no fluxo exigindo a aprovação explícita do desenvolvedor antes que o assistente realize qualquer ação de escrita (criação de *subtasks*) no Jira.

## 6. Requisitos Não Funcionais
*   **Grounding / Confiabilidade:** As respostas geradas pela IA devem ser baseadas primariamente no padrão BV de arquitetura e engenharia. Caso a informação não exista internamente, deverá recorrer apenas a fontes oficiais de mercado.

## 7. Integração com a Esteira do Assistente
O fluxo de funcionamento do assistente deve estar conectado com o restante da esteira de automação:
1.  O **Assistente PM** gera o épico/história base.
2.  O **Refinador Técnico** (escopo principal deste documento) lê a história, busca os padrões no Confluence e GitHub, e quebra o trabalho em subtarefas detalhadas no Jira.
3.  As subtarefas geradas com alta qualidade e padrão alimentam a **Skill Pré-Desenvolvimento**, que criará o ambiente inicial já com parte do código implementado com base nestas especificações, evitando que os devs comecem do zero.

## 8. Impacto de Atraso ou Não Entrega
A não entrega destas ferramentas acarreta:
*   Tempo maior gasto pelos Tech Leads (retrabalho) ajustando refinamentos técnicos que chegam fora do padrão BV.
*   Inconsistência na qualidade das subtarefas, o que dificulta severamente a estimativa e a execução pelos desenvolvedores.
*   Gargalos de planejamento e menor previsibilidade de entregas na *sprint*.
*   Risco elevado de débito técnico causado por requisitos mal refinados, acarretando perda dos ganhos de produtividade esperados pela IA.

## 9. Pontos de Apoio (Stakeholders)
*   **Product Owner / Tech Leads:** Geovanni Cassemiro e Henrique Moreira Amorim.
*   **Arquitetura:** Diego Silva e Retamiro (especialistas responsáveis por garantir o alinhamento de componentes como nuvem, armazenamento, etc).