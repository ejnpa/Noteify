import azure.functions as func 
from processador import tratar_ficheiro
# Inicia a aplicação da Azure Function
app = func.FunctionApp()\

# (Trigger)
# Isto diz: "Fica à escuta na pasta 'ficheiros-originais'. Quando algo cair lá, corre esta função!"
@app.blob_trigger(arg_name="meublob", 
                  path="ficheiros-originais/{name}", 
                  connection="AZURE_STORAGE_CONNECTION_STRING")
def processar_ficheiro_background(meublob: func.InputStream):
    nome_ficheiro = meublob.name.split('/')[-1]  # Pega só o nome do ficheiro, sem a pasta
    dados_ficheiro = meublob.read()  # Lê o conteúdo do ficheiro
    
    tratar_ficheiro(nome_ficheiro, dados_ficheiro)  # Chama a função que processa o ficheiro
    
      
@app.route(route="saudacao", auth_level=func.AuthLevel.ANONYMOUS)
def saudacaoHttp(req: func.HttpRequest) -> func.HttpResponse:
    nome = req.params.get('nome')
    if not nome:
        return func.HttpResponse(
             "Olá! Adiciona '?nome=teu_nome' no final do link.",
             status_code=200
        )
    return func.HttpResponse(f"Olá, {nome}! Bem-vindo à Noteify!", status_code=200)