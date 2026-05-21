import os 
import json
import unicodedata
import uuid
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# SDKs do Azure
from azure.cosmos import CosmosClient
from azure.storage.blob import BlobServiceClient, ContentSettings

#Correção para o Docker no Azure: força o reconhecimento dos ficheiros estáticos
import mimetypes
mimetypes.add_type('text/css', '.css')
mimetypes.add_type('application/javascript', '.js')


 

# Carrega as variáveis de ambiente a partir do ficheiro .env (para não expor chaves no código)
load_dotenv()

# Configurações de conexão com Cosmos DB
conexao_cosmos = os.getenv("COSMOS_DB_CONNECTION_STRING")
cliente_cosmos = CosmosClient.from_connection_string(conexao_cosmos)
base_dados = cliente_cosmos.get_database_client("NoteifyDB")

# Clientes para as tabelas específicas
tabela_apontamentos = base_dados.get_container_client("apontamentos")
tabela_utilizadores = base_dados.get_container_client("utilizadores")



# Configurações de conexão com Azure Blob Storage
conexao_blob = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
blob_servive_client = BlobServiceClient.from_connection_string(conexao_blob)

# Cliente para o contentor onde os PDFs e outros ficheiros são guardados
contentor_ficheiros = blob_servive_client.get_container_client("ficheiros-originais")




# Configuração do Flask
app = Flask(__name__)
app.secret_key = "super_chave_segura" #necessario para sessões e flash messages

@app.context_processor
def inject_cloud_config():
    #Injeta variáveis globais em todos os templates Jinja (HTML).
    return dict(
        azure_function_url=os.getenv("AZURE_FUNCTION_URL", "https://ntworker-3f5d627f.azurewebsites.net")
    )




ALLOWED_EXTENSIONS = {'pdf', 'png','jpg','docx', 'txt','xlsx'}

def ficheiros_permitidos(filename):
    # Verifica se o ficheiro tem uma extensão permitida
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def carregar_estrutura_escola():
    #le o json com a estrutura de escolas, cursos, anos e disciplinas para popular os dropdowns do upload e filtros das disciplinas
    ficheiro_path = os.path.join(os.path.dirname(__file__), 'dados_ipcb.json')
    try:
        with open(ficheiro_path, 'r', encoding='utf-8') as f:
           return json.load(f)
    except Exception as e:
        print(f"Erro ao carregar dados da escola: {str(e)}")
        return {}

def limpar_metadados(texto):
    #Remove caracteres acentuados e especiais dos metadados para evitar que os metadados sejam inválidos.
    if not texto:
        return "Sem Informação"
    texto = unicodedata.normalize('NFKD', str(texto))
    return texto.encode('ascii', 'ignore').decode('ascii')


# Endpoints do Flask para as diferentes páginas e funcionalidades da aplicação

@app.route('/')
def pagina_inicial():
    #Carrega todos os apontamentos da base de dados para mostrar na página inicial.
    lista_apontamentos = list(tabela_apontamentos.query_items(
        query="SELECT * FROM c", enable_cross_partition_query=True))
    return render_template('index.html', apontamentos=lista_apontamentos)

@app.route("/login", methods=['GET', 'POST'])
def login():
    #Gere p login dos utilizadores. Na submissão do formulário, verifica as credenciais e inicia a sessão se forem válidas.
    if request.method == 'GET':
        return render_template('login.html')
    elif request.method == 'POST':
        email = request.form ['email']
        password = request.form['password']
        try:
            #pesquisa o utilizador na base de dados usando o email no Cosmos DB
            utilizador_encontrado = tabela_utilizadores.read_item(item=email, partition_key=email)
       
            #Compara a password com a hash guardada na base de dados 
            if check_password_hash(utilizador_encontrado['password'], password):
                session['utilizador_nome'] = utilizador_encontrado['nome']
                session['email'] = utilizador_encontrado['email']
                flash(f"Olá, {utilizador_encontrado['nome']}!", "saudacao_popup")
                return redirect(url_for('pagina_inicial'))
            else:
                #se a password estiver errada, mostra uma mensagem de erro 
                flash("Email ou palavra-passe incorretos.", "erro_login")
                return redirect(url_for('login'))
        except Exception as e:
            #se o utilizador não for encontrado ou ocorrer outro erro, mostra a mesma mensagem de erro
            flash("Email ou palavra-passe incorretos.", "erro")
            return redirect(url_for('login'))

@app.route('/registo', methods=['GET', 'POST'])
def registo():
    #Rota para registo de novos utilizadores. Na submissão do formulário, valida os dados,
    # cria uma hash da password e guarda o novo utilizador no Cosmos DB. Se o email já existir, mostra uma mensagem de erro específica.
    if request.method == 'GET':
        return render_template('registo.html')
    elif request.method == 'POST':
        nome = request.form['nome']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        if password != confirm_password:
            flash("As palavras-passe não coincidem.", "erro")
            return redirect(url_for('registo'))

        #password e encriptada usando uma hash para segurança
        password_hash = generate_password_hash(password)

        novo_utilizador = {
            "id": email,
            "nome": nome,
            "email": email,
            "password": password_hash
        }

        try:
            tabela_utilizadores.create_item(novo_utilizador)
            return redirect(url_for('login'))
          
        except Exception as e:
            #trata erros ao criar o utilizador, como email já existente (conflito) ou outros erros inesperados.
            erro_str = str(e).lower()
            if "conflict" in erro_str or "409" in erro_str:
                return "Já existe um utilizador com este email."  
            return f"Erro ao criar conta: {str(e)}"

@app.route('/logout')
def logout():
    #termina a sessão do utilizador e redireciona para a página inicial. Limpa todas as variáveis de sessão para garantir que o utilizador é completamente desconectado.
    session.clear()
    return redirect(url_for('pagina_inicial'))   

@app.route('/disciplinas')     
def disciplinas():
    #mostra pagina de disciplinas 
    try:
        dados_escola = carregar_estrutura_escola()
        
        #Recebe os filtros via GET
        f_escola = request.args.get('escola')
        f_curso = request.args.get('curso')
        f_ano = request.args.get('ano')
        f_disciplina = request.args.get('disciplina')
        
        #Puxa os dados para filtrar
        todos_apontamentos = list(tabela_apontamentos.query_items(
            query="SELECT * FROM c", 
            enable_cross_partition_query=True)) 
        
        apontamentos_filtrados = todos_apontamentos
        
        #aplicacao dos filtros
        if f_escola and f_escola != "Todas":
            apontamentos_filtrados = [item for item in apontamentos_filtrados if item.get('escola') == f_escola]
        if f_curso and f_curso != "Todos":
            apontamentos_filtrados = [item for item in apontamentos_filtrados if item.get('curso') == f_curso]
        if f_ano and f_ano != "Todos":
            apontamentos_filtrados  = [item for item  in apontamentos_filtrados if item.get('ano')== f_ano]
        if f_disciplina and f_disciplina != "Todas":
            apontamentos_filtrados = [item for item in apontamentos_filtrados if item.get('disciplina')== f_disciplina] 
        
        return render_template('disciplinas.html',
                               dados_escola=dados_escola,
                               apontamentos=apontamentos_filtrados,
                               total_resultados=len(apontamentos_filtrados))
        
        
    except Exception as e:
        flash(f"Ocorreu um erro ao carregar as disciplinas: {str(e)}")
        return render_template('disciplinas.html', 
                               dados_escola={},
                               apontamentos=[],
                               total_resultados=0)   
                     

@app.route('/apontamento/')
def apontamentos():
    #lista todos os apontamentos 
    lista = list(tabela_apontamentos.query_items(query="SELECT * FROM c"))
    return render_template('apontamento.html', apontamentos=lista)


@app.route('/upload',methods=['GET','POST'])
def upload():
    #funcionalidade de upload dos ficheiros
    #guarda os ficheiros no blob storage e os metadados no cosmos db. Os metadados sao enviados para a Azzure Funtions poder gerar as miniaturas
    if 'utilizador_nome' not in session:
         return redirect(url_for('login'))
    if request.method == 'POST':
        try:
        
            ficheiro = request.files.get('ficheiro_upload')
            titulo = request.form.get('titulo') 
            
            escola = request.form.get('escola')
            curso = request.form.get('curso')
            ano = request.form.get('ano')
            disciplina = request.form.get('disciplina')        
           
            if ficheiro and ficheiro.filename != '' and ficheiros_permitidos(ficheiro.filename):
                nome_seguro = secure_filename(ficheiro.filename)
                id_unico = str(uuid.uuid4())
                
                # Etiqueta (Sticker) com metadados para colar no Blob
                # A Azure Function vai ler isto para processar a miniatura
                sticker = {
                    "id": id_unico,
                    "titulo": limpar_metadados(titulo),
                    "escola": limpar_metadados(escola),
                    "curso": limpar_metadados(curso),
                    "ano": limpar_metadados(ano),
                    "disciplina": limpar_metadados(disciplina),
                    "autor": limpar_metadados(session['utilizador_nome']),
                    "nome_ficheiro": nome_seguro
                }
                config_ficheiro = ContentSettings(content_type=ficheiro.content_type) 
                # Guarda ficheiro no Storage
                blob_client = contentor_ficheiros.get_blob_client(nome_seguro)
                blob_client.upload_blob(ficheiro, overwrite=True, content_settings=config_ficheiro, metadata=sticker)
               

                flash("Ficheiro enviado!", "success")
                return redirect(url_for('meus_apontamentos'))
            else:
                flash("Ficheiro inválido ou formato não permitido.", "erro")
                return redirect(url_for('upload'))
        except Exception as e:
            flash(f"Ocorreu um erro: {str(e)}", "erro")
    #Se for GET apenas mostra mostra o formulario        
    dados_escola = carregar_estrutura_escola()
    return render_template('upload.html', dados_escola=dados_escola)   

@app.route('/meusApontamentos')
def meus_apontamentos():
    #consulta o Cosmos DB para mostrar apenas os apontamentos do utilizador
    if 'utilizador_nome' not in session: 
        return redirect(url_for('login'))
        
    nome_atual = session['utilizador_nome']
    query = f"SELECT * FROM c WHERE c.autor = '{nome_atual}'"
    
    items = list(tabela_apontamentos.query_items(query=query, enable_cross_partition_query=True))
    
    return render_template('meusApontamentos.html', apontamentos=items)

@app.route('/contactos', methods=['GET', 'POST'])
def contactos():
    if request.method == 'POST':
        nome = request.form['nome']
        email = request.form['email']
        assunto = request.form['assunto']
        mensagem = request.form['mensagem']
        
        print(f"NOVA MENSAGEM RECEBIDA:")
        print(f"De: {nome} ({email})")
        print(f"Assunto: {assunto}")
        print(f"Mensagem: {mensagem}")
        print("-" * 30)
             
        flash("Mensagem enviada! Entraremos em contacto em breve.", "success")
        return redirect(url_for('contactos'))
    return render_template('contactos.html')


#Arranque da aplicacao
if __name__ == '__main__':
    app.run(debug=True)
