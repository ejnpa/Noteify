import fitz
import os
import uuid
from azure.storage.blob import BlobServiceClient
from azure.cosmos import CosmosClient

##testes
def tratar_ficheiro(nome_ficheiro,dados_ficheiro):
    
    #Ligaçao ao Blob Storage 
    blob_service_client = BlobServiceClient.from_connection_string(os.getenv("AZURE_STORAGE_CONNECTION_STRING"))
    contentor_miniaturas = blob_service_client.get_container_client("miniaturas")
    contentor_ficheiros = blob_service_client.get_container_client("pdfs-originais")
    
    #ligacao ao Cosmos DB
    cosmos_service_client = CosmosClient.from_connection_string(os.getenv("COSMOS_DB_CONNECTION_STRING"))
    tabela = cosmos_service_client.get_database_client("NoteifyDB").get_container_client("apontamentos")
    
    
    blob_client_orig = contentor_ficheiros.get_blob_client(nome_ficheiro)
    propriedades = blob_client_orig.get_blob_properties()
    sticker = propriedades.metadata
    
    titulo_real = sticker.get('titulo', 'Sem Título')
    disciplina_real = sticker.get('disciplina', 'Sem Disciplina')
    autor_real = sticker.get('autor', 'Desconhecido')

    extensao = nome_ficheiro.rsplit('.', 1) [1].lower() if '.' in nome_ficheiro else ''
    url_imagem = ""

    if extensao == 'pdf':
        documento = fitz.open(stream= dados_ficheiro, filetype="pdf")
        imagem = documento[0].get_pixmap(alpha=False)
        img_bytes = imagem.tobytes('png')
        documento.close()
        
        nome_imagem = nome_ficheiro.replace('.pdf', '.png') 
        contentor_miniaturas.get_blob_client(nome_imagem).upload_blob(img_bytes, overwrite=True)
        url_imagem = f"https://{blob_service_client.account_name}.blob.core.windows.net/miniaturas/{nome_imagem}"
    elif extensao in ['jpg', 'jpeg', 'png']:
        nome_imagem = nome_ficheiro
        contentor_miniaturas.upload_blob(nome_imagem, dados_ficheiro, overwrite=True)
        url_imagem = f"https://{blob_service_client.account_name}.blob.core.windows.net/miniaturas/{nome_imagem}"
    
    
    url_ficheiro = f"https://{blob_service_client.account_name}.blob.core.windows.net/pdfs-originais/{nome_ficheiro}"
    apontamento = {
        "id": str(uuid.uuid4()),
        "nome_ficheiro": nome_ficheiro,
        "titulo" : titulo_real,
        "disciplina": disciplina_real,
        "autor": autor_real,
        "url_ficheiro": url_ficheiro,
        "url_imagem": url_imagem
    }
    tabela.create_item(apontamento)
    return True   