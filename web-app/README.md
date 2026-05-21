# Noteify

O Noteify é uma plataforma académica cloud-native desenvolvida para facilitar a partilha, organização e pesquisa de apontamentos e materiais de estudo. O projeto foca-se na escalabilidade e na automação de infraestrutura na nuvem (Azure).

**Data de Início do Projeto:** 24/04/2026
**Instituição:** Instituto Politécnico de Castelo Branco (IPCB)
**Autores:** Beatriz Mestre, Emanuel Antunes, Maria Godinho

---

## 🏗️ Arquitetura e Tecnologias

A infraestrutura foi desenhada com uma abordagem de microserviços e *Infrastructure as Code* (IaC), garantindo ambientes reprodutíveis e resilientes.

* **Frontend & Backend:** Python / Flask (Empacotado em contentor Docker).
* **Base de Dados:** Azure Cosmos DB (NoSQL) para armazenamento rápido e escalável de utilizadores e metadados dos apontamentos.
* **Armazenamento de Ficheiros:** Azure Blob Storage
* **Processamento Assíncrono:** Azure Functions (acionado via *Blob Trigger*) para processamento de ficheiros em background e geração de miniaturas com a biblioteca `pypdfium2`
* **Infraestrutura:** Terraform (IaC) para aprovisionamento e gestão de todo o Resource Group, App Services, Storage Accounts e Cosmos DB.

---

## Como a Plataforma Funciona

1. **Autenticação:** Sistema de registo e login seguro com hash de passwords.
2. **Upload de Apontamentos:** Os alunos enviam ficheiros (PDF, imagens, etc.) associando-os a uma hierarquia dinâmica de Escola > Curso > Ano > Disciplina.
3. **Background Worker:** Assim que o ficheiro chega ao Blob Storage, a Azure Function entra em ação de forma transparente para extrair as capas dos PDFs.
4. **Filtros e Pesquisa:** Pesquisa em cascata para encontrar rapidamente os apontamentos relevantes através do Cosmos DB.

---

## 🚀 Deploy / Como Executar

A infraestrutura é gerida integralmente via Terraform. Para fazer o deploy num ambiente Azure novo:

1. Autenticar no Azure CLI:
    ```bash
    az login
    terraform init
    terraform plan
    terraform apply
