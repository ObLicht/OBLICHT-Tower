# OBLICHT Tower | MVP 0.2.0

Central local de agentes. Primeiro departamento: Luna Garimpa; Atlas, Luna, Sentinel e Nexus integram a operação. Projeto independente do site Luna-Garimpa e dos workflows de publicação.

**Estado:** protótipo funcional local em modo demonstrativo; integração Ollama preparada, mas não validada com inferência real; integração n8n preparada, não importada nem executada no n8n existente. Não há publicaçāo, compra, geração de vídeo ou pesquisa online nesta versão.

## Requisitos

- Python 3.11+ (biblioteca padrão, sem pip), Git opcional.
- Windows PowerShell; também funciona em Linux com `python3`.
- Para IA real: Ollama instalado, modelo local pequeno e recursos de RAM/CPU disponíveis.
- n8n opcional, instalado no mesmo PC diretamente (não dentro de Docker, que exigiria adaptar a rede com segurança).
- O desktop i7 com aproximadamente 16 GB é o candidato inicial; começar com um modelo leve e um único worker. Não há benchmark no PC da usuária.

## Teste seguro sem modelo, sem internet e sem n8n

Abra PowerShell na pasta do projeto:

```powershell
python -m unittest discover -s tests -v
python -m tower --db data/demo.sqlite3 --brain demo import-catalog examples/catalog.demo.json
python -m tower --db data/demo.sqlite3 --brain demo daily --date 2026-12-17
python -m tower --db data/demo.sqlite3 --brain demo drain
```

O resultado esperado é Atlas delegar uma tarefa, Luna selecionar 5 amostras fictícias e elaborar 15 **itens de planejamento**, Sentinel conferir as evidências, Nexus diagnosticar a saúde local e Atlas consolidar o relatório. Cinco tarefas, quatro agentes, zero ações externas. Isso não significa vídeos produzidos ou publicados. A mesma data não duplica o lote, mesmo após reiniciar. A demonstração não usa IA; use outra base para produtos reais.

Teste rápido opcional no Windows:
```powershell
.\scripts\Test-Tower.ps1
.\scripts\Start-Tower.ps1 -Role doctor
```
O script de teste cria um SQLite demo novo por execução. O diagnóstico apenas consulta endpoints locais e verifica SQLite. Se a política do PowerShell impedir a execução dos scripts, use os comandos Python descritos acima; não altere a política global.

## Ativar inteligência local (sem créditos de API)

Baixe Ollama em https://ollama.com/download e siga as instruções de instalação.
Desabilite recursos Cloud nas configurações do Ollama antes de iniciar; o agente usa exclusivamente 127.0.0.1:11434 e rejeita nomes com cloud. Não use modelos remotos.
Se iniciar o servidor manualmente no PowerShell, encerre primeiro a instância já aberta:

```powershell
$env:OLLAMA_NO_CLOUD = "1"
ollama serve
```

Em outro terminal, baixe um modelo local leve uma vez (requer internet e espaço em disco):

```powershell
ollama pull qwen2.5:1.5b
ollama list
```

Antes de ativar, execute `python -m tower --db data/real.sqlite3 --brain ollama doctor`. O resultado deve indicar a API local e o modelo acessíveis. Isso não prova inferência, nem substitui a verificação do modo sem cloud.

Crie uma cópia de `examples/catalog.demo.json` como `data/catalog.real.json`. Substitua cada item por um produto realmente conferido, ID estável, nome, URL Shopee, fonte de verificação e `sample:false`. Nunca misture amostras e dados reais na mesma base. Não inclua credenciais. IDs devem ser consistentes entre dias. O sistema **não verifica por si só** preço, popularidade, estoque, ou se o link é afiliado válido.

```powershell
python -m tower --db data/real.sqlite3 --brain ollama import-catalog data/catalog.real.json
python -m tower --db data/real.sqlite3 --brain ollama daily
python -m tower --db data/real.sqlite3 --brain ollama drain
```

Se Ollama não responder, a tarefa pode ser reenfileirada por 10 segundos, com no máximo 2 tentativas. `drain` encerra quando não houver tarefas imediatamente disponíveis; execute novamente depois de 10 segundos ou utilize o worker. Não há fallback pago.

## Autonomia diária

```powershell
python -m tower --db data/real.sqlite3 --brain ollama worker --daily
```

Inicia o lote do dia no primeiro ciclo (horário local de Fortaleza UTC−3), continua consultando a fila e abre uma tarefa nova na troca de dia. Não recupera dias anteriores automaticamente. Para escolher horário fixo futuramente, use n8n ou Agendador do Windows. Deixe **apenas um worker por banco**. O computador deve ficar ligado e o terminal/processo ativo. Ctrl+C encerra o worker. Tarefas interrompidas podem ser recuperadas após 10 minutos. O banco preserva a fila, memória e auditoria.

## n8n (workflow novo, manual e inativo)

1. Gere um token aleatório no PowerShell: `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Não envie nem salve o token no Git.
2. No terminal do servidor, defina `$env:TOWER_TOKEN = "SEU_TOKEN_GERADO"`.
3. Execute `python -m tower --db data/demo.sqlite3 --brain demo serve`.
4. Em outro terminal, execute `python -m tower --db data/demo.sqlite3 --brain demo worker`.
5. Importe somente `integrations/n8n-tower-preview.json` como um **novo** workflow manual. Não abra nem altere fluxos existentes.
6. No nó HTTP Request, selecione uma nova credencial Header Auth: nome do header `Authorization`, valor `Bearer SEU_TOKEN_GERADO`.
7. Execute o workflow manualmente. Ele apenas solicita planejamento local e recebe 202, não executa publicação. Consulte o banco usando `status`. Caso o banco demo já tenha utilizado as amostras em dia anterior, a Luna informará falta de produtos novos; para teste independente use um novo arquivo SQLite e importe as amostras nele.

A importação real precisa ser confirmada na versão instalada do n8n. Não ative agendamentos antes de testar. Não exponha a API para a internet.

## API para futuro prédio 3D

Servidor HTTP local, autenticação Bearer, sem dependências externas. Não é servidor de produção.

- `GET /v1/state`: tarefas (últimas 100), eventos (últimos 100), memória (últimos 50), agentes e seus andares.
- `POST /v1/daily` (corpo JSON vazio): cria ou reutiliza lote diário. Não executa ferramentas por HTTP.
- Outros endpoints retornam 404. Não há endpoint de publicação nem execução de comandos.

Exemplo (PowerShell, token no ambiente):

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8765/v1/state -Headers @{Authorization="Bearer $env:TOWER_TOKEN"}
```

O relatório diário fica na tarefa `report:DATA`; em `status` procure `kind: report`. Estados `preview_complete` e `needs_review` não significam produção nem publicação. O front-end futuro pode usar uma camada de backend para a API (sem expor o token no browser), mostrar os estados reais e permitir navegação por departamentos. Veja `docs/ARCHITECTURE.md`.

## GitHub privado (acesso remoto ainda não confirmado)

Crie um repositório **novo e privado** chamado `OBLICHT-Tower` no perfil ObLicht (não altere Luna-Garimpa). Não marque criação de README, licença ou gitignore se usar o histórico fornecido. O pacote inclui um Git bundle local. Depois de autenticar o Git no seu PC:

```powershell
git clone -b main OBLICHT-Tower.bundle OBLICHT-Tower-repo
cd OBLICHT-Tower-repo
git remote set-url origin https://github.com/ObLicht/OBLICHT-Tower.git
git push -u origin main
```

Ou extraia o código e inicialize seu próprio Git. Dados SQLite, tokens, catálogos privados e configurações locais são excluídos pelo .gitignore. Não use `git add -f` para esses dados.

## Referências técnicas

- https://github.com/ollama/ollama/blob/main/docs/api.md
- https://docs.ollama.com/faq (modo local sem cloud)
- https://docs.n8n.io/ (importação de workflows e HTTP Request)
- https://docs.python.org/3/library/sqlite3.html

## Limitações

Esta versão não inclui interface 3D nem painel público, pesquisa de marketplace, vídeo, publicação, conexão a outras aplicações, monitoramento remoto, envio de alertas ou aprovações por interface. A única ferramenta da Luna é leitura do catálogo local. Sentinel valida evidências locais; Nexus executa diagnóstico SQLite e a fila recupera leases expiradas, mas não reconfigura n8n, Ollama, sistemas ou permissões. Atlas e os agentes de supervisão são módulos determinísticos, não quatro modelos de linguagem independentes. Auditoria local não é inviolável; a proprietária do banco pode alterá-la. Os resultados do LLM são validados, mas decisões de seleção não provam desempenho comercial. O código é um MVP para uso local, não uma plataforma multiusuário segura para produção. Nenhuma contratação efetuada.
