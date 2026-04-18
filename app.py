import os 
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from docker.extractor import processar_apontamento, contentor_pdfs
from werkzeug.security import generate_password_hash, check_password_hash   
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session,flash
from azure.cosmos import CosmosClient



load_dotenv()
conexao_cosmos = os.getenv("COSMOS_DB_CONNECTION_STRING")

cliente_cosmos = CosmosClient.from_connection_string(conexao_cosmos)
base_dados = cliente_cosmos.get_database_client("NoteifyDB")
tabela_apontamentos = base_dados.get_container_client("apontamentos")
tabela_utilizadores = base_dados.get_container_client("utilizadores")

app = Flask(__name__)
app.secret_key = "super_chave_segura"
ALLOWED_EXTENSIONS = {'pdf', 'png','jpg','docx', 'txt','xlsx'}

def ficheiros_permitidos(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def pagina_inicial():
    print("A procurar apontamentos na base de dados...")
    lista_apontamentos = list(tabela_apontamentos.query_items(
        query="SELECT * FROM c", enable_cross_partition_query=True))
    return render_template('index.html', apontamentos=lista_apontamentos)

@app.route("/login", methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return render_template('login.html')
    elif request.method == 'POST':
        email = request.form ['email']
        password = request.form['password']
        try:
            utilizador_encontrado = tabela_utilizadores.read_item(item=email, partition_key=email)
       

            if check_password_hash(utilizador_encontrado['password'], password):
                session['utilizador_nome'] = utilizador_encontrado['nome']
                session['email'] = utilizador_encontrado['email']
                return redirect(url_for('pagina_inicial'))
            else:
                return "Email ou palavra-passe incorretos."
        except Exception as e:
            return "Ocorreu um erro durante o login: " + str(e)

@app.route('/registo', methods=['GET', 'POST'])
def registo():
    if request.method == 'GET':
        return render_template('registo.html')
    elif request.method == 'POST':
        nome = request.form['nome']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        if password != confirm_password:
            return "As palavras-passe não coincidem."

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
            erro_str = str(e).lower()
            if "conflict" in erro_str or "409" in erro_str:
                return "Já existe um utilizador com este email."  
            return f"Erro ao criar conta: {str(e)}"

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('pagina_inicial'))   

@app.route('/disciplinas')     
def disciplinas():
    try:
        todos_apontamentos = list(tabela_apontamentos.query_items(
            query="SELECT * FROM c", 
            enable_cross_partition_query=True)) 

        disciplinas_unicas = sorted(list(set(
            item.get('disciplina') for item in todos_apontamentos
            if item.get('disciplina') is not None and item.get('disciplina') != ""
        )))

        filtro = request.args.get('disciplina')
        if filtro == "Todas" or not filtro:
            apontamentos_filtrados = todos_apontamentos
        else:
            apontamentos_filtrados = [
                item for item in todos_apontamentos 
                if item.get('disciplina') == filtro
                ]
                
        return render_template('disciplinas.html', disciplinas_unicas=disciplinas_unicas,
                                 apontamentos=apontamentos_filtrados, disciplina_atual=filtro)
    except Exception as e:
        flash(f"Ocorreu um erro ao carregar as disciplinas: {str(e)}", "erro")
    return render_template('disciplinas.html', disciplinas_unicas=[], apontamentos=[], disciplina_atual=None)                        

@app.route('/apontamento/')
def apontamentos():
    lista = list(tabela_apontamentos.query_items(query="SELECT * FROM c"))
    return render_template('apontamento.html', apontamentos=lista)

@app.route('/upload',methods=['GET', 'POST'])
def upload():
    if "utilizador_nome" not in session:
         return redirect(url_for('login'))
    if request.method == 'POST':
        try:
        
            ficheiro = request.files.get('ficheiro_upload')
            titulo = request.form['titulo']
            disciplina = request.form['disciplina']
           
            if ficheiro and ficheiro.filename != '' and ficheiros_permitidos(ficheiro.filename):
                blob_client = contentor_pdfs.get_blob_client(ficheiro.filename)
                blob_client.upload_blob(ficheiro, overwrite=True)   

                processar_apontamento(
                    nome_ficheiro = ficheiro.filename,
                    titulo_apontamento = titulo,
                    autor = session['utilizador_nome'],
                     disciplina = disciplina
                )
                flash("Ficheiro processado e apontamento criado com sucesso!", "success")
                return redirect(url_for('meus_apontamentos'))
            else:
                flash("Ficheiro inválido ou formato não permitido.", "erro")
                return render_template('upload.html')
        except Exception as e:
            flash(f"Ocorreu um erro: {str(e)}", "erro")
            return render_template('upload.html')
    return render_template('upload.html')   

@app.route('/meusApontamentos')
def meus_apontamentos():
    if 'utilizador_nome' not in session: 
        return redirect(url_for('login'))
        
    nome_atual = session['utilizador_nome']
    query = f"SELECT * FROM c WHERE c.autor = '{nome_atual}'"
    
    items = list(tabela_apontamentos.query_items(query=query, enable_cross_partition_query=True))
    
    return render_template('meusApontamentos.html', apontamentos=items)
if __name__ == '__main__':
    app.run(debug=True)
