import os
import uuid
import io
import pypdfium2 as pdfium
from azure.storage.blob import BlobServiceClient
from azure.cosmos import CosmosClient

    #Função principal acionada em segundo plano.
    #Recebe o ficheiro que acabou de ser feito upload, extrai uma miniatura,
    #lê os metadados e regista o apontamento no Cosmos DB.
def tratar_ficheiro(nome_ficheiro,dados_ficheiro):
    
    #Ligaçao ao Blob Storage 
    blob_service_client = BlobServiceClient.from_connection_string(os.getenv("AZURE_STORAGE_CONNECTION_STRING"))
    contentor_miniaturas = blob_service_client.get_container_client("miniaturas")
    contentor_ficheiros = blob_service_client.get_container_client("ficheiros-originais")
    
    #ligacao ao Cosmos DB
    cosmos_service_client = CosmosClient.from_connection_string(os.getenv("COSMOS_DB_CONNECTION_STRING"))
    nome_bd = os.getenv("COSMOS_DB_DATABASE_NAME")
    nome_contentor = os.getenv("COSMOS_DB_CONTAINER_NAME")
    
    tabela = cosmos_service_client.get_database_client(nome_bd).get_container_client(nome_contentor)
    
    blob_client_orig = contentor_ficheiros.get_blob_client(nome_ficheiro)
    propriedades = blob_client_orig.get_blob_properties()
    sticker = propriedades.metadata
    
    titulo_real = sticker.get('titulo', 'Sem Título')
    disciplina_real = sticker.get('disciplina', 'Sem Disciplina')
    autor_real = sticker.get('autor', 'Desconhecido')
    escola_real = sticker.get('escola', 'Sem Escola')
    curso_real = sticker.get('curso', 'Sem Curso')
    ano_real = sticker.get('ano', 'Sem Ano')

    extensao = nome_ficheiro.rsplit('.', 1) [1].lower() if '.' in nome_ficheiro else ''
    url_imagem = ""
    
    dados_bytes = dados_ficheiro.read()

    if extensao == 'pdf':
        # Abre o PDF em memória com o pypdfium2
        pdf = pdfium.PdfDocument(dados_bytes)
        pagina = pdf[0] # Seleciona apenas a primeira página (capa)
        
        # Renderiza a página e converte para o formato de imagem
        imagem_pil = pagina.render(scale=2).to_pil()
        
        # Cria um  Buffer para gravar a imagem
        buffer= io.BytesIO()
        imagem_pil.save(buffer, format="PNG")
        img_bytes = buffer.getvalue()
        pdf.close()
        
        # Troca a extensão de .pdf para .png no nome e envia para a pasta de miniaturas
        nome_imagem = nome_ficheiro.replace('.pdf', '.png') 
        contentor_miniaturas.get_blob_client(nome_imagem).upload_blob(img_bytes, overwrite=True)
        
        # Constrói o link público da miniatura
        url_imagem = f"https://{blob_service_client.account_name}.blob.core.windows.net/miniaturas/{nome_imagem}"
    elif extensao in ['jpg', 'jpeg', 'png']:
        nome_imagem = nome_ficheiro
        contentor_miniaturas.get_blob_client(nome_imagem).upload_blob(dados_bytes, overwrite=True)
        url_imagem = f"https://{blob_service_client.account_name}.blob.core.windows.net/miniaturas/{nome_imagem}"
    
    
    # Nota: Se for um .docx ou .xlsx, o código ignora a extração 
    # e o url_imagem fica vazio
    
    
    # Prepara o documento (formato JSON) para ser guardado no Cosmos DB
    url_ficheiro = f"https://{blob_service_client.account_name}.blob.core.windows.net/ficheiros-originais/{nome_ficheiro}"
    apontamento = {
        "id": str(uuid.uuid4()),
        "nome_ficheiro": nome_ficheiro,
        "titulo" : titulo_real,
        "disciplina": disciplina_real,
        "autor": autor_real,
        "escola": escola_real,
        "curso": curso_real,
        "ano": ano_real,
        "url_ficheiro": url_ficheiro,
        "url_imagem": url_imagem
    }
    
    # Insere o registo na tabela
    tabela.create_item(apontamento)
    return True   