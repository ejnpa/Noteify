from docker.extractor import processar_apontamento
nome_do_ficheiro_pdf = "Gantt Noteify.pdf"

print(f" A processar o ficheiro: '{nome_do_ficheiro_pdf}'...")

sucesso = processar_apontamento(
    nome_do_ficheiro_pdf, titulo_apontamento = "Título do Apontamento", 
    autor = "Emanuel", disciplina = "Matemática")

if sucesso:
    print(f"✅ O ficheiro '{nome_do_ficheiro_pdf}' foi processado com sucesso!")
else:
    print(f"❌ Ocorreu um erro ao processar o ficheiro '{nome_do_ficheiro_pdf}'.")