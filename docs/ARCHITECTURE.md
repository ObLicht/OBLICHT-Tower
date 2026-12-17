# Arquitetura e evolução

## Fluxo de execução

Hadassa → política/missão → Atlas (orquestrador determinístico) → fila SQLite → Luna (agente de decisão Ollama ou demo) → ferramenta de leitura de catálogo → plano validado → Sentinel (auditoria) → Nexus (diagnóstico) → Atlas (relatório) → auditoria e memória SQLite → API local → futuro edifício 3D.

Atlas cria a tarefa diária idempotente e delega para Luna. O worker reivindica uma tarefa com lease única. Luna escolhe entre consultar os dados ou selecionar IDs. O limite é de quatro decisões por execução, duas tentativas de falha transitória e cinco produtos selecionáveis por lote. O modelo não recebe acesso ao shell, navegador, URLs arbitrárias ou escrita de arquivos. A seleção de IDs é validada pelo código, jamais pelo modelo sozinho. O planejador evita IDs já usados em planos concluídos no mesmo banco. Isso vale para uso sequencial com um worker. Um plano não equivale a publicação.

## Evolução v0.2.0

Atlas reconcilia etapas a cada ciclo com chaves de idempotência específicas por data: daily → plan → audit → diagnose → report. A próxima etapa é derivada do estado persistente, inclusive após reinício. Sentinel compara produtos selecionados com a evidência registrada durante a leitura do catálogo e rejeita contagem inconsistente, produtos sem evidência, duplicidade ou alegações de publicação. Catálogo insuficiente gera relatório parcial com lacuna explícita. Nexus verifica a integridade SQLite, classifica falhas e registra leases recuperados automaticamente pela fila. Atlas consolida apenas planos validados, sempre com zero vídeos produzidos e publicados.

Em bancos antigos, planos anteriores à v0.2.0 sem snapshot de catálogo são rejeitados pelo novo auditor, por falta de evidência. Não há migração destrutiva; faça backup com a operação parada e mantenha bases demo/real separadas.

## Contrato para expansão de agentes

Um departamento possui ID de agente, ID de andar, objetivos, conjunto fechado de ferramentas e escopo de memória. Cada tipo de tarefa tem responsável, payload controlado, idempotência, lifecycle e resultado estruturado. A adição de agentes exige autorização explícita no código; o modelo não pode inventar ferramentas nem mudar permissões.

Estados de tarefas: queued, running, done, failed. Uma tarefa done indica conclusão de **seu próprio escopo**, nunca de todo o lote nem de execução externa. A tarefa Atlas concluída evidencia a delegação; a tarefa Luna evidencia planejamento. O estado do andar é derivado da fila (working / idle); a interface futura mostrará também falhas e pendências separadamente.

## Próximos marcos (estimativas, sem promessa de data)

1. Validar Ollama local no desktop, medir RAM, tempo e correção da saída. Testar n8n com workflow importado isolado e dados genuínos conferidos. 1–2 sessões de 1–2h, dependendo de instalação/modelo.
2. Ampliar Luna com pesquisa de produtos por APIs autorizadas, validação de fonte e entrada de mídia, métricas e aprovação de cada conector. 3–7 dias úteis de desenvolvimento e testes, dependentes de acesso Shopee e ferramentas de vídeo.
3. Conectar publicação em sandbox/dry-run com comprovantes, deduplicação por plataforma, revisão e trilha de auditoria. 3–7 dias ou mais conforme aprovação/permissões das plataformas. Nenhum workflow existente deve ser modificado antes do aceite.
4. Criar interface original de prédio (React/Three.js ou alternativa leve), inicialmente visualização da fila e das evidências, com autenticação e backend. 1–2 semanas.
5. Expandir tecnologia, estudos, financeiro, agenda e demais departamentos, incrementalmente. 3–6 semanas ou mais conforme escopo, acessos e estabilidade. Não delegar operações financeiras sensíveis nem decisões irreversíveis sem aprovação.

## Dados e segurança

SQLite foi escolhido em vez de PostgreSQL/Qdrant para minimizar instalação e consumo de recursos no PC. Memória persistente guarda os últimos resultados por tarefa e histórico de planos, e a lista de IDs usados é lida a cada novo plano. Não é memória semântica. A interface não deve carregar segredos nem expor SQLite diretamente. Para celular, avaliar túnel autenticado/VPN e autenticação por usuário em fase posterior, não abrir uma porta pública. O servidor é local e apenas o dono deve ter acesso ao token e arquivos. O modelo não é confiável para aplicar políticas; a lógica de aplicação é determinística.

## Checklist de aceite do MVP

- [x] Fila persistente, delegação e registros.
- [x] Limites, bloqueio de ações inexistentes, IDs validados.
- [x] Demonstração com catálogo sintético, 15 planos, zero ações externas.
- [x] API HTTP loopback com token e testes de contrato.
- [x] Workflow n8n novo manual/inativo em JSON, sem credenciais.
- [x] Reconciliação das cinco tarefas e retomada após reinício.
- [x] Auditoria independente do planejamento e diagnóstico de falhas.
- [x] Scripts PowerShell e diagnóstico local (scripts preparados, Windows não testado).
- [ ] Inferência Ollama real no PC de Hadassa.
- [ ] Importar e executar o novo workflow no n8n existente, sem interferir nos demais.
- [ ] Cadastrar catálogo real autorizado e verificar cada link.
- [ ] Publicar código em repositório GitHub privado independente.
