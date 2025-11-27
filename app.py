from flask import Flask, request, render_template, redirect, session, flash  # REMOVEVI A VÍRGULA EXTRA
import psycopg2

app = Flask(__name__)
app.secret_key = 'senai'  # Mude em produção

banco = psycopg2.connect(host='localhost',
                         dbname='Ferramentas',
                         user='postgres',
                         password='senai')
cursor = banco.cursor()


@app.route('/')
def index():
    # Se já está logado, vai para dashboard
    if 'user_id' in session:
        return redirect('/home')
    return render_template('login.html')


@app.route('/login', methods=['POST'])
def login():
    cpf = request.form.get('cpf', '').strip()
    senha = request.form.get('senha', '').strip()
    cursor.execute("SELECT * FROM operador WHERE cpf = %s AND senha = %s", (cpf, senha))
    operador = cursor.fetchone()
    if operador:
        session['user_id'] = operador[0]
        return redirect('/home')
    else:
        return render_template('login.html', error='CPF ou senha incorretos')


@app.route('/home')
def home():
    cursor.execute("SELECT nome FROM operador WHERE id_operador = %s", (session['user_id'],))
    user = cursor.fetchone()

    return render_template("index.html", user=user[0])
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


@app.route('/cadastrar_produto')
def cadastrar_produto():
    if 'user_id' not in session:
        return redirect('/')

    # RECRIAR O CURSOR PARA EVITAR ERRO DE TRANSAÇÃO
    cursor.execute("ROLLBACK")  # Limpa qualquer transação corrompida
    cursor.execute("SELECT * FROM produto")
    produtos = cursor.fetchall()

    cursor.execute("SELECT id_categoria, nome_categoria FROM categoria WHERE status = 'ativo'")
    categorias = cursor.fetchall()

    cursor.execute("SELECT nome FROM operador WHERE id_operador = %s", (session['user_id'],))
    user = cursor.fetchone()

    return render_template('cadastrar_produto.html',
                           produtos=produtos,
                           categorias=categorias,
                           user=user[0])

@app.route('/adicionar_produto', methods=['POST'])
def adicionar_produto():
    if 'user_id' not in session:
        return redirect('/')
    nome_produto = request.form['nome_produto']
    id_categoria = request.form['id_categoria']
    quantidade_estoque = int(request.form['quantidade_estoque'])
    quantidade_minima = int(request.form['quantidade_minima'])

    cursor.execute("""
                INSERT INTO produto 
                (nome_produto, id_categoria, quantidade_estoque, quantidade_minima, status) 
                VALUES (%s, %s, %s, %s, 'Ativo')
            """, (nome_produto, id_categoria, quantidade_estoque, quantidade_minima))
    banco.commit()
    flash('Produto cadastrado com sucesso!', 'success')
    return redirect('/cadastrar_produto')

@app.route('/editar_produto', methods=['POST'])
def editar_produto():
    try:
        # Obter dados do formulário
        produto_id = request.form['id']
        nome_produto = request.form['nome_produto']
        id_categoria = request.form['id_categoria']
        quantidade_estoque = int(request.form['quantidade_estoque'])
        quantidade_minima = int(request.form['quantidade_minima'])
        status = request.form['status']

        # CORREÇÃO: Usar %s no PostgreSQL (não ?)
        cursor.execute('''
            UPDATE produto
            SET nome_produto = %s, 
                id_categoria = %s, 
                quantidade_estoque = %s, 
                quantidade_minima = %s, 
                status = %s
            WHERE id_produto = %s
        ''', (nome_produto, id_categoria, quantidade_estoque, quantidade_minima, status, produto_id))

        banco.commit()
        flash('Produto atualizado com sucesso!', 'success')

    except Exception as e:
        banco.rollback()  # IMPORTANTE: fazer rollback em caso de erro
        flash(f'Erro ao atualizar produto: {str(e)}', 'error')

    return redirect('/cadastrar_produto')

@app.route('/excluir_produto/<id>', methods=['GET'])
def excluir_produto(id):
    cursor.execute("DELETE FROM produto WHERE id_produto = %s", (id,))
    banco.commit()
    return redirect('/cadastrar_produto')

@app.route('/gestao_estoque')
def gestao_estoque():
    if 'user_id' not in session:
        return redirect('/')

    cursor.execute("""
            SELECT * FROM produto
        """)
    produtos = cursor.fetchall()

    # Busca categorias para o formulário de edição
    cursor.execute("SELECT * FROM categoria")
    categorias = cursor.fetchall()

    cursor.execute("SELECT nome FROM operador WHERE id_operador = %s", (session['user_id'],))
    user = cursor.fetchone()

    return render_template('gestao_estoque.html', produtos=produtos, categorias=categorias, user=user[0])

@app.route('/movimentar_estoque', methods=['POST'])
def movimentar_estoque():
    try:
        product_id = request.form['product_id']
        operador_id = session['user_id']
        movement_type = request.form['movement_type']
        quantity = int(request.form['quantity'])

        # Buscar produto atual
        cursor.execute("SELECT quantidade_estoque, quantidade_minima FROM produto WHERE id_produto = %s", (product_id,))
        produto = cursor.fetchone()

        if not produto:
            flash('Produto não encontrado!', 'error')
            return redirect('/gestao_estoque')

        estoque_atual = produto[0]
        estoque_minimo = produto[1]

        # Calcular novo estoque
        if movement_type == 'entrada':
            novo_estoque = estoque_atual + quantity
        else:  # saída
            if quantity > estoque_atual:
                flash('Erro: Quantidade solicitada maior que estoque disponível!', 'error')
                return redirect('/gestao_estoque')
            novo_estoque = estoque_atual - quantity

        print(f"DEBUG: Novo estoque: {novo_estoque}")  # DEBUG

        # Atualizar estoque do produto
        cursor.execute("""
            UPDATE produto 
            SET quantidade_estoque = %s 
            WHERE id_produto = %s
        """, (novo_estoque, product_id))

        # Registrar movimentação no histórico
        cursor.execute("""
            INSERT INTO movimentacao 
            (id_produto, id_operador, tipo_movimentacao, quantidade, quantidade_anterior, quantidade_atual)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (product_id, operador_id, movement_type, quantity, estoque_atual, novo_estoque))

        banco.commit()

        print("DEBUG: Commit realizado com sucesso!")  # DEBUG

        # Verificar se ficou abaixo do mínimo
        if novo_estoque <= estoque_minimo:
            flash(f'Produto atualizado! ⚠️ Estoque agora está abaixo do mínimo ({novo_estoque}/{estoque_minimo})', 'warning')
        else:
            flash('Movimentação de estoque realizada com sucesso!', 'success')

    except Exception as e:
        print(f"DEBUG: Erro - {str(e)}")  # DEBUG
        banco.rollback()
        flash(f'Erro ao movimentar estoque: {str(e)}', 'error')


    return redirect('/gestao_estoque')

@app.route('/movimentacoes')
def movimentacoes():
    if 'user_id' not in session:
        return redirect('/')
    cursor.execute("SELECT * FROM produto")
    produtos = cursor.fetchall()
    cursor.execute("SELECT * FROM categoria")
    categorias = cursor.fetchall()
    cursor.execute("SELECT * FROM operador")
    operadores = cursor.fetchall()
    cursor.execute("SELECT * FROM movimentacao")
    movimentacoes = cursor.fetchall()

    cursor.execute("SELECT nome FROM operador WHERE id_operador = %s", (session['user_id'],))
    user = cursor.fetchone()
    return render_template("movimentações.html", produtos = produtos, categorias = categorias,
                           operadores=operadores, movimentacoes = movimentacoes, user=user[0])

if __name__ == '__main__':
    app.run(debug=True, port=5000)