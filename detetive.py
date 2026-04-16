import os
from dotenv import load_dotenv
from azure.cosmos import CosmosClient

# Ligar à nuvem
load_dotenv()
conexao_cosmos = os.getenv("COSMOS_DB_CONNECTION_STRING")
cliente_cosmos = CosmosClient.from_connection_string(conexao_cosmos)

print("\n🔍 A investigar o que existe realmente no teu Cosmos DB...\n")

try:
    bases_de_dados = list(cliente_cosmos.list_databases())
    
    if not bases_de_dados:
        print("🛑 RESULTADO: O teu Cosmos DB está 100% vazio! A base de dados não foi criada.")
    else:
        for db in bases_de_dados:
            nome_db = db['id']
            print(f"📦 Base de Dados encontrada: '{nome_db}'")
            
            # Procurar as tabelas lá dentro
            base_dados_cliente = cliente_cosmos.get_database_client(nome_db)
            tabelas = list(base_dados_cliente.list_containers())
            
            if not tabelas:
                print("   ⚠️ (Esta base de dados não tem nenhuma tabela lá dentro)")
            else:
                for tabela in tabelas:
                    print(f"   📂 Tabela encontrada: '{tabela['id']}'")
                    
except Exception as e:
    print(f"❌ Erro ao investigar: {e}")

print("\nFim da investigação.\n")