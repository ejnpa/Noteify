import os 
import fitz
import uuid
from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from azure.cosmos import CosmosClient

load_dotenv()
conexao_azure = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
conexao_cosmos = os.getenv("COSMOS_DB_CONNECTION_STRING")

if not conexao_azure or not conexao_cosmos:
    print("⚠️  A variável de ambiente 'AZURE_STORAGE_CONNECTION_STRING' ou 'COSMOS_DB_CONNECTION_STRING' não está definida. Verifique o arquivo .env.")
    exit()
else:
    print("✅ Conexão Azure Blob Storage e Cosmos DB configurada com sucesso.")

blob_service_client = BlobServiceClient.from_connection_string(conexao_azure)
container_pdfs = blob_service_client.get_container_client("pdfs-originais")
container_miniaturas = blob_service_client.get_container_client("miniaturas")

cliente_cosmos = CosmosClient.from_connection_string(conexao_cosmos)
base_dados = cliente_cosmos.get_database_client("NoteifyDB")    

tabela = base_dados.get_container_client("apontamentos")

def processar_apontamento(nome_ficheiro_pdf,titulo_apontamento, autor, disciplina):
    print(f"\nA processar o ficheiro: '{nome_ficheiro_pdf}'...")
    
    caminho_local_pdf = f"temp_{nome_ficheiro_pdf}"
    nome_imagem = nome_ficheiro_pdf.replace(".pdf", ".png")
    caminho_local_imagem = f"temp_{nome_imagem}"
    try:

        print(f" A transferir o ficheiro do Azure Blob Storage...")
        blob_client_pdf = container_pdfs.get_blob_client(nome_ficheiro_pdf)
        with open (caminho_local_pdf, "wb") as ficheiro_pdf:
            ficheiro_pdf.write(blob_client_pdf.download_blob().readall())
    
        print(f" A criar a miniatura...")
        documento = fitz.open(caminho_local_pdf)
        imagem = documento[0].get_pixmap(dpi=150)
        imagem.save(caminho_local_imagem)
        documento.close()

        print(" A transferir a miniatura para o Azure Blob Storage...")
        blob_client_image = container_miniaturas.get_blob_client(nome_imagem)
        with open(caminho_local_imagem, "rb") as ficheiro_imagem:
            blob_client_image.upload_blob(ficheiro_imagem, overwrite=True)


        url_pdf = f"https://{blob_service_client.account_name}.blob.core.windows.net/{container_pdfs}/{nome_ficheiro_pdf}"
        url_imagem = f"https://{blob_service_client.account_name}.blob.core.windows.net/{container_miniaturas}/{nome_imagem}"
        dados_apontamento = {
            "id": str(uuid.uuid4()),
            "nome_ficheiro": nome_ficheiro_pdf,
            "titulo": titulo_apontamento,
            "autor": autor,
            "disciplina": disciplina,
            "url_pdf": url_pdf,
            "url_imagem": url_imagem
        }

        tabela.create_item(body=dados_apontamento)
        print(f"✅ Processamento concluído para: '{nome_ficheiro_pdf}'")

    except Exception as erro:
        print(f" Erro na operação: {erro}")
    
    finally:
        if os.path.exists(caminho_local_pdf):
            os.remove(caminho_local_pdf)
        if os.path.exists(caminho_local_imagem):
            os.remove(caminho_local_imagem)


   