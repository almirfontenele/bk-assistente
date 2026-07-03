# Spec de implementação: pesquisa de conteúdo de arquivos enviados

## 1. Contexto

O sistema já permite o upload de arquivos para o Cloud Storage e a consulta via rotas REST e agente conversacional. No entanto, atualmente não existe uma forma de buscar informações dentro do conteúdo dos arquivos enviados, o que limita o uso do sistema como uma base de conhecimento sobre documentos, relatórios, contratos e outros materiais.

Esta spec define a implementação da pesquisa de conteúdo dos arquivos que foram feitos upload, permitindo localizar arquivos a partir de palavras, frases ou termos presentes em seu conteúdo.

## 2. Objetivo

Permitir que usuários e agentes encontrem arquivos armazenados com base no conteúdo textual deles, sem precisar conhecer previamente o nome do arquivo.

## 3. Escopo do MVP

O MVP deve suportar:

- Upload de arquivos para o storage atual.
- Extração de texto para tipos de arquivo suportados.
- Indexação do conteúdo para posterior busca.
- Busca por palavras-chave e frases simples.
- Retorno de resultados com nome do arquivo, caminho, trecho relevante e pontuação.
- Integração com o agente para consultas em linguagem natural.

## 4. Não escopo do MVP

- OCR para imagens ou PDFs escaneados.
- Busca semântica avançada.
- Embeddings ou vector search externo.
- Classificação automática de documentos.
- Busca em arquivos binários sem conteúdo textual legível.

## 5. Requisitos funcionais

### RF-01: Upload com indexação automática
Ao fazer upload de um arquivo suportado, o sistema deve:

1. Salvar o arquivo no Cloud Storage como já ocorre hoje.
2. Extrair o conteúdo textual do arquivo.
3. Criar ou atualizar um registro de índice para esse arquivo.
4. Marcar o arquivo como indexado ou com falha de indexação.

### RF-02: Busca por conteúdo
O sistema deve disponibilizar uma busca que receba uma consulta textual e retorne arquivos cujo conteúdo corresponda aos termos pesquisados.

### RF-03: Resultado da busca
Cada resultado deve incluir, no mínimo:

- nome do arquivo
- caminho/blob no storage
- tipo de conteúdo
- trecho relevante da correspondência
- data de indexação
- pontuação da correspondência

### RF-04: Busca por termos parciais e normalizados
A busca deve considerar:

- diferença entre maiúsculas/minúsculas
- acentos e caracteres especiais
- termos simples e frases curtas

### RF-05: Reindexação manual
Deve ser possível reindexar um arquivo já existente no storage, por exemplo quando o conteúdo for alterado ou quando a indexação anterior falhar.

### RF-06: Remoção do índice
Quando um arquivo for removido do storage, o índice correspondente deve ser removido para evitar resultados inconsistentes.

### RF-07: Integração com o agente
O agente deve conseguir executar a pesquisa de conteúdo como uma ação disponível, por exemplo a partir de uma pergunta como:

- "Encontre os arquivos que mencionam onboarding"
- "Procure documentos que falem sobre cobrança"

### RF-08: Compatibilidade com tipos de arquivo comuns
O MVP deve suportar, no mínimo:

- .txt
- .md
- .csv
- .pdf
- .docx

## 6. Requisitos não funcionais

### RNF-01: Segurança
A busca deve respeitar as mesmas regras de autenticação e autorização já aplicadas nas rotas de arquivos.

### RNF-02: Desempenho
Para volumes pequenos e médios, a busca deve responder em tempo aceitável, preferencialmente em poucos segundos.

### RNF-03: Resiliência
Falhas na extração de texto não devem impedir o upload do arquivo. O sistema deve registrar a falha e permitir reindexação futura.

### RNF-04: Observabilidade
O fluxo deve registrar logs de:

- upload com indexação
- falha na extração
- falha na busca
- reindexação

## 7. Arquitetura proposta

### 7.1 Componentes

- Rotas REST de arquivos: extensão para incluir busca e reindexação.
- Serviço de storage: responsável por persistir/consultar o arquivo e os metadados.
- Serviço de indexação de conteúdo: responsável por extrair texto e montar o índice.
- Armazenamento do índice: Firestore, em coleção dedicada, para evitar dependência imediata de um motor de busca externo.
- Ferramenta do agente: expondo a busca para o fluxo conversacional.

### 7.2 Estrutura sugerida

- Novo serviço: `src/services/content_search_service.py`
- Novo módulo de extração: `src/services/content_extractors.py`
- Nova rota: `src/routes/files.py` com endpoints de busca e reindexação
- Novo tool para o agente: `src/tools/storage_tools.py` ou um novo conjunto de tools dedicado
- Novo modelo/coleção no Firestore: `file_content_index`

## 8. Modelo de dados

A coleção `file_content_index` pode armazenar documentos com a seguinte estrutura:

```json
{
  "file_id": "uploads/relatorio.pdf",
  "filename": "relatorio.pdf",
  "content_type": "application/pdf",
  "indexed_at": "2026-07-03T00:00:00Z",
  "status": "indexed",
  "text_length": 12345,
  "language": "pt",
  "tokens": ["relatorio", "pagamento", "contrato"],
  "chunks": [
    {
      "text": "Resumo do contrato de pagamento",
      "start_char": 0,
      "end_char": 120
    }
  ]
}
```

## 9. Endpoints propostos

### POST /api/files/search
Busca conteúdo entre os arquivos indexados.

Request:

```json
{
  "query": "contrato de pagamento",
  "limit": 10
}
```

Resposta esperada:

```json
{
  "count": 1,
  "results": [
    {
      "filename": "contrato.pdf",
      "path": "uploads/contrato.pdf",
      "content_type": "application/pdf",
      "score": 0.92,
      "excerpt": "...contrato de pagamento..."
    }
  ]
}
```

### POST /api/files/{filename:path}/reindex
Reindexa um arquivo específico.

### DELETE /api/files/{filename:path}
Remove o arquivo do storage e também o índice associado.

## 10. Fluxo de execução

1. O arquivo é enviado pelo usuário.
2. O sistema salva o arquivo no storage.
3. O conteúdo é extraído conforme o tipo do arquivo.
4. O texto é tokenizado e armazenado no índice.
5. O usuário realiza uma busca textual.
6. O sistema retorna os arquivos mais relevantes.

## 11. Critérios de aceite

- Um arquivo `.txt` enviado corretamente pode ser encontrado por uma busca com uma palavra presente em seu conteúdo.
- Um arquivo `.pdf` com texto extraível pode ser indexado e encontrado pela busca.
- Uma busca sem resultados retorna uma resposta vazia de forma consistente.
- A remoção de um arquivo remove o índice correspondente.
- A reindexação manual atualiza o conteúdo indexado.
- O agente consegue responder a uma pergunta que dependa da busca em conteúdo de arquivos.

## 12. Plano de implementação sugerido

1. Criar o serviço de extração de texto para tipos básicos.
2. Adicionar a coleção de índice no Firestore.
3. Extender o fluxo de upload para disparar indexação.
4. Implementar a rota de busca.
5. Expor a busca ao agente por meio de tool.
6. Adicionar testes de unidade e integração.

## 13. Riscos e dependências

- Arquivos com conteúdo muito grande podem demandar chunking.
- Alguns PDFs podem não ter texto extraível diretamente.
- A solução inicial deve priorizar cobertura de tipos comuns antes de evoluir para OCR ou busca semântica.

## 14. Decisão de implementação inicial

Para o MVP, a abordagem recomendada é:

- manter a busca baseada em texto simples e tokenização básica;
- usar Firestore como armazenamento do índice;
- evitar dependência inicial de um motor externo de busca;
- permitir evolução futura para busca semântica e embeddings.
