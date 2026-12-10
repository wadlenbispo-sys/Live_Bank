import json
import re
import shutil
from pathlib import Path
from flask import Flask, flash, redirect, render_template, request, url_for
import pandas as pd
import plotly.express as px


from classes import (
    Agencia,
    Cliente,
    Conta,
    contacorrente,
    contapoupanca,
)

# Este app usa o classes.py sem alterações. Tudo o que as classes não
# oferecem (transferência, rendimento, resgate, vínculo conta→cliente e
# gravação do cliente) é feito aqui.

app = Flask(__name__, template_folder=str(Path(__file__).resolve().parent))
app.secret_key = "troque-por-uma-chave-secreta"
ARQUIVO = Path(__file__).with_name("dados_bancarios.json")

TIPOS_VALIDOS = {
    "corrente": "Conta Corrente",
    "poupanca": "Conta Poupança",
}

PERMISSOES = {
    "corrente": {"saque", "deposito", "transferencia", "pix", "tarifa"},
    "poupanca": {"saque", "deposito", "rendimento", "resgate"},
}

TEXTO_OPERACAO = {
    "saque": "Saque",
    "deposito": "Depósito",
    "rendimento": "Rendimento",
    "transferencia": "Transferência",
    "pix": "Cadastro de Chave PIX",
    "tarifa": "Cobrança de Tarifa",
    "resgate": "Resgate Total",
}

CODIGOS_AGENCIA = {"0001": {"nome":"Agência Centro", "endereco": "Avenida Brasil, 112"},
                   "0002": {"nome":"Agência Sul", "endereco": "Avenida Atlântica, 1013"},
                   "0003": {"nome":"Agência Norte", "endereco": "Avenida Paulista, 581"},
                   "0004": {"nome":"Agência Leste", "endereco": "Avenida Brasil, 2243"},
                   "0005": {"nome":"Agência Oeste", "endereco": "Avenida Brasil, 2428"},
                   "0006": {"nome":"Agência Jardins", "endereco": "Avenida Independência, 140"},
                   "0007": {"nome":"Agência Bela Vista", "endereco": "Rua Principal, 393"},
                   "0008": {"nome":"Agência Vila Mariana", "endereco": "Avenida Paulista, 962"},
                   "0009": {"nome":"Agência Pinheiros", "endereco": "Avenida Getúlio Vargas, 2475"},
                   "0010": {"nome":"Agência Moema", "endereco": "Rua Principal, 2308"},
                   "0011": {"nome":"Agência Barra", "endereco": "Avenida Paulista, 2242"},
                   "0012": {"nome":"Agência Copacabana", "endereco": "Avenida Independência, 912"},
                   "0013": {"nome":"Agência Savassi", "endereco": "Rua XV de Novembro, 2423"},
                   "0014": {"nome":"Agência Moinhos", "endereco": "Avenida Atlântica, 36"},
                   "0015": {"nome":"Agência Batel", "endereco": "Rua das Flores, 1741"}
                   }

CODIGO_AGENCIA_PADRAO = "0001"


# ---------------------------------------------------------------- utilidades

def somente_digitos(texto):
    return re.sub(r"\D", "", str(texto or ""))


def validacao_cpf(cpf: str) -> bool:
    digitos = somente_digitos(cpf)
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False

    for quantidade in (9, 10):
        soma = sum(
            int(digitos[indice]) * (quantidade + 1 - indice)
            for indice in range(quantidade)
        )
        digito = (soma * 10) % 11
        if digito == 10:
            digito = 0
        if digito != int(digitos[quantidade]):
            return False

    return True


def chave_tipo(conta: Conta) -> str:
    """Converte a classe da conta na chave usada pelo app."""
    return "corrente" if isinstance(conta, contacorrente) else "poupanca"

def cpf_da_conta(conta: Conta) -> str:
    return conta.cliente.cpf if conta.cliente else ""

def visao_conta(conta: Conta) -> dict:
    """Dados da conta no formato que os templates esperam."""
    return {
        "numero": conta.numero,
        "tipo": chave_tipo(conta),
        "cliente_cpf": cpf_da_conta(conta),
        "agencia_codigo": conta.agencia,
        "saldo": conta.saldo,
    }

def visao_agencias(agencias: dict) -> dict:
    return {
        codigo: {
            "codigo": codigo,
            "nome": agencia._nome,
            "endereco": agencia._endereco,
        }
        for codigo, agencia in agencias.items()
    }


def cliente_para_dicionario(cliente: Cliente) -> dict:
    return {
        "nome": cliente.nome,
        "cpf": cliente.cpf,
        "telefone": cliente.telefone,
        "email": cliente.email,
    }


def conta_para_dicionario(conta: Conta) -> dict:
    dados = conta.converter_para_dicionario()
    dados["cliente_cpf"] = cpf_da_conta(conta)
    if isinstance(conta, contapoupanca):
        dados["taxaRendimento"] = conta.taxa_rendimento
    return dados
def transacoes_para_graficos(
    contas: dict, numero_conta: str | None = None
) -> list[dict]:
    """Lê as transações já armazenadas nas contas e determina entradas e saídas."""
    tipos_entrada = {
        "DEPOSITO",
        "DEPOSITO_INICIAL",
        "RENDIMENTO",
        "PIX_RECEBIDO",
        "TRANSFERENCIA_RECEBIDA",
    }
    transacoes = []

    for numero, conta in contas.items():
        if numero_conta is not None and str(numero) != str(numero_conta):
            continue

        for transacao in conta.transacoes:
            tipo = transacao.tipo.upper()
            valor = float(transacao.valor)
            valor_assinado = (
                valor if tipo in tipos_entrada else -abs(valor)
            )
            if valor < 0:
                valor_assinado = valor

            transacoes.append({
                "data": transacao.data,
                "tipo": tipo,
                "valor_assinado": valor_assinado,
            })

    return transacoes

# graficos que representam as movimentações do cliente/conta
def gerar_grafico_saldos_gerais(contas: dict) -> str:
    """Gráfico 1 (Pizza/Rosca): Distribuição de saldo por tipo de conta."""
    if not contas:
        return ""

    totais = {"Conta Corrente": 0.0, "Conta Poupança": 0.0}
    for conta in contas.values():
        totais[TIPOS_VALIDOS[chave_tipo(conta)]] += float(conta.saldo)

    if sum(totais.values()) <= 0 or any(saldo < 0 for saldo in totais.values()):
        return ""

    df = pd.DataFrame({
        "Tipo de Conta": list(totais.keys()),
        "Saldo": list(totais.values()),
    })

    fig = px.pie(
        df, values="Saldo", names="Tipo de Conta",
        title="Distribuição de Patrimônio no Banco",
        color_discrete_sequence=["#4CAF50", "#2196F3"],
        hole=0.3,
    )
    fig.update_layout(autosize=True)
    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def gerar_grafico_movimentacao_mensal(
    contas: dict, numero_conta: str | None = None
) -> str:
    """Gráfico 2 (Barras): Entradas x Saídas por mês."""
    transacoes = transacoes_para_graficos(contas, numero_conta)
    if not transacoes:
        return ""

    df = pd.DataFrame(transacoes)
    df["data"] = pd.to_datetime(df["data"])
    df["Mês"] = df["data"].dt.to_period("M")
    df["Categoria"] = df["valor_assinado"].apply(
        lambda valor: "Entradas (Depósitos/Rend.)" if valor >= 0
        else "Saídas (Saques/Tarifas)"
    )
    df["Valor"] = df["valor_assinado"].abs()

    df_agrupado = (
        df.groupby(["Mês", "Categoria"], as_index=False)["Valor"]
        .sum()
        .sort_values("Mês")
    )
    df_agrupado["Mês"] = df_agrupado["Mês"].dt.to_timestamp()

    fig = px.bar(
        df_agrupado, x="Mês", y="Valor", color="Categoria", barmode="group",
        title="Movimentação Financeira Mensal",
        labels={"Valor": "Valor (R$)", "Mês": "Período"},
        color_discrete_map={
            "Entradas (Depósitos/Rend.)": "green",
            "Saídas (Saques/Tarifas)": "red",
        },
    )
    fig.update_layout(autosize=True)
    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def gerar_grafico_evolucao_temporal(
    contas: dict, numero_conta: str | None = None
) -> str:
    """Gráfico 3 (Linhas): Evolução acumulada do saldo ao longo do tempo."""
    transacoes = transacoes_para_graficos(contas, numero_conta)
    if not transacoes:
        return ""

    df = pd.DataFrame(transacoes)
    df["data"] = pd.to_datetime(df["data"])
    df_diario = (
        df.groupby("data", as_index=False)["valor_assinado"]
        .sum()
        .sort_values("data")
    )
    contas_selecionadas = [
        conta for numero, conta in contas.items()
        if numero_conta is None or str(numero) == str(numero_conta)
    ]
    saldo_atual = sum(float(conta.saldo) for conta in contas_selecionadas)
    saldo_inicial = saldo_atual - df_diario["valor_assinado"].sum()
    df_diario["Saldo Acumulado"] = (
        saldo_inicial + df_diario["valor_assinado"].cumsum()
    )

    fig = px.line(
        df_diario, x="data", y="Saldo Acumulado", markers=True,
        title="Evolução do Saldo ao Longo do Tempo",
        color_discrete_sequence=["purple"],
    )
    fig.update_layout(xaxis_title="Período", yaxis_title="Saldo (R$)", autosize=True)
    return fig.to_html(full_html=False, include_plotlyjs="cdn")

# --------------------------------------------------------------- persistência

def converter_formato_antigo(lista_agencias: list) -> dict:
    """Converte o formato antigo (lista de agências com clientes e contas
    aninhados) para o formato atual (clientes, agencias e contas)."""
    clientes: dict = {}
    agencias: dict = {}
    contas: dict = {}
    for agencia in lista_agencias:
        codigo = str(agencia.get("numero", agencia.get("codigo", ""))).strip()
        if codigo:
            agencias[codigo] = {
                "numero": codigo,
                "nome": agencia.get("nome", ""),
                "endereco": agencia.get("endereco", ""),
                "clientes": [],
            }

        for cli in agencia.get("clientes", []):
            cpf = somente_digitos(cli.get("cpf"))
            if not cpf:
                continue
            clientes.setdefault(cpf, {
                "nome": cli.get("nome", ""),
                "cpf": cpf,
                "telefone": somente_digitos(cli.get("telefone")),
                "email": cli.get("email", ""),
            })
            for conta in cli.get("contas", []):
                numero = str(conta.get("numero"))
                if numero in contas:
                    continue
                contas[numero] = {**conta, "cliente_cpf": cpf}
    return {"clientes": clientes, "agencias": agencias, "contas": contas}


def carregar_dados() -> dict:
    try:
        bruto = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except FileNotFoundError:
        bruto = {}
    except json.JSONDecodeError as erro:
        raise ValueError(f"O arquivo {ARQUIVO.name} contém JSON inválido.") from erro

    dados_migrados = False
    if isinstance(bruto, list):
        bruto = converter_formato_antigo(bruto)

    if not isinstance(bruto, dict):
        raise ValueError(f"O arquivo {ARQUIVO.name} deve conter um objeto JSON.")

    for chave in ("clientes", "agencias", "contas"):
        if not isinstance(bruto.get(chave), dict):
            bruto[chave] = {}

    # Cliente.de_dicionario recria contas a partir de "contas"; as contas
    # ficam na seção própria, então esse campo é ignorado aqui.
    clientes_obj: dict[str, Cliente] = {
        cpf: Cliente.de_dicionario({**dados_cli, "contas": []})
        for cpf, dados_cli in bruto["clientes"].items()
    }

    agencias_salvas = bruto["agencias"] or {
        codigo: {
            "numero": codigo,
            "nome": info["nome"],
            "endereco": info["endereco"],
            "clientes": [],
        }
        for codigo, info in CODIGOS_AGENCIA.items()
    }
    agencias_obj: dict[str, Agencia] = {}
    for codigo, info in agencias_salvas.items():
        if not isinstance(info, dict):
            raise ValueError(f"Dados inválidos para a agência {codigo}.")
        codigo = str(info.get("numero", info.get("codigo", codigo))).strip()
        nome = str(info.get("nome", "")).strip()
        endereco = str(info.get("endereco", "")).strip()
        if not codigo or not nome or not endereco:
            raise ValueError(f"Dados incompletos para a agência {codigo or '(sem código)'}.")
        agencias_obj[codigo] = Agencia(codigo, nome, endereco, [])

    esperado = {
        codigo: {
            "numero": agencia._numero,
            "nome": agencia._nome,
            "endereco": agencia._endereco,
            "clientes": [],
        }
        for codigo, agencia in agencias_obj.items()
    }
    if bruto["agencias"] != esperado:
        dados_migrados = True

    contas_obj: dict[str, Conta] = {}
    for numero, dados_conta in bruto["contas"].items():
        for antiga in ("agencia_codigo", "agencia_cnpj"):
            if antiga in dados_conta:
                del dados_conta[antiga]
                dados_migrados = True

        if dados_conta.get("agencia") not in agencias_obj:
            dados_conta["agencia"] = CODIGO_AGENCIA_PADRAO
            dados_migrados = True

        titular = clientes_obj.get(dados_conta.get("cliente_cpf"))
        contas_obj[numero] = Conta.de_dicionario(dados_conta, cliente=titular)

    dados = {
        "clientes": clientes_obj,
        "agencias": agencias_obj,
        "contas": contas_obj,
    }

    if dados_migrados and ARQUIVO.exists():
        if len(contas_obj) != len(bruto["contas"]) or len(clientes_obj) != len(bruto["clientes"]):
            raise RuntimeError("Falha ao carregar: contas/clientes foram perdidos. Nada foi gravado.")
        salvar_dados(dados)

    return dados

def salvar_dados(dados: dict) -> None:
    agencias_json = {}
    for codigo, agencia in dados["agencias"].items():
        d = agencia.converter_para_dicionario()
        d["clientes"] = []
        agencias_json[codigo] = d

    # codigo da agência -> cpf -> cliente com suas contas
    agrupado = {codigo: {} for codigo in agencias_json}

    for conta in dados["contas"].values():
        cpf = cpf_da_conta(conta)
        cliente = dados["clientes"].get(cpf)
        if cliente is None:
            continue
        codigo = conta.agencia if conta.agencia in agrupado else CODIGO_AGENCIA_PADRAO
        entrada = agrupado[codigo].setdefault(
            cpf, {**cliente_para_dicionario(cliente), "contas": []}
        )
        conta_dict = conta_para_dicionario(conta)
        conta_dict.pop("cliente_cpf", None)   # no formato aninhado o vínculo é a posição
        entrada["contas"].append(conta_dict)

    # clientes sem conta ficam na agência padrão
    for cpf, cliente in dados["clientes"].items():
        if not any(cpf in clientes for clientes in agrupado.values()):
            agrupado[CODIGO_AGENCIA_PADRAO][cpf] = {
                **cliente_para_dicionario(cliente), "contas": []
            }

    for codigo, clientes in agrupado.items():
        agencias_json[codigo]["clientes"] = list(clientes.values())

    ARQUIVO.write_text(
        json.dumps(list(agencias_json.values()), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

# ------------------------------------------------------------------- helpers

def ler_valor():
    try:
        valor = float(request.form.get("valor", "").replace(",", "."))
    except ValueError:
        return None
    return valor if valor > 0 else None


def erro(mensagem):
    flash(mensagem, "erro")


def ok(mensagem):
    flash(mensagem, "ok")


@app.template_filter("moeda")
def moeda(valor):
    texto = f"{float(valor):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


@app.template_filter("cpf")
def formatar_cpf(valor):
    cpf = str(valor)
    if len(cpf) != 11:
        return cpf
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


@app.template_filter("telefone")
def formatar_telefone(valor):
    telefone = str(valor)
    if len(telefone) == 11:
        return f"({telefone[:2]}) {telefone[2:7]}-{telefone[7:]}"
    if len(telefone) == 10:
        return f"({telefone[:2]}) {telefone[2:6]}-{telefone[6:]}"
    return telefone


@app.template_filter("email")
def formatar_email(valor):
    return str(valor)


# ------------------------------------------------- operações para as classes contacorrente e contapoupança

def transferir(origem: contacorrente, valor: float, destino: Conta) -> dict:
    if valor > origem._saldo + origem.limite:
        raise ValueError("Saldo e limite insuficientes para a transferência.")

    origem._saldo = round(origem._saldo - valor, 2)
    origem.registrar_transacao("TRANSFERENCIA_ENVIADA", -valor)
    destino.depositar(valor, "TRANSFERENCIA_RECEBIDA")
    return {"mensagem": f"Transferência de R$ {valor:.2f} para a conta {destino.numero} realizada!"}


def cobrar_tarifa(conta: contacorrente) -> dict:
    if conta.saldo - conta.tarifa_mensal < -conta.limite:
        raise ValueError("Saldo e limite insuficientes para cobrar a tarifa.")
    conta.cobrar_tarifa_mensal()
    return {"mensagem": f"Tarifa mensal de R$ {conta.tarifa_mensal:.2f} cobrada."}


def aplicar_rendimento(conta: contapoupanca, taxa_percentual: float) -> dict:
    if conta.saldo <= 0:
        raise ValueError("A conta não tem saldo para render.")
    rendimento = round(conta.saldo * taxa_percentual / 100, 2)
    if rendimento <= 0:
        raise ValueError("O rendimento calculado é menor que R$ 0,01.")

    conta.saldo = round(conta.saldo + rendimento, 2)
    conta.registrar_transacao("RENDIMENTO", rendimento)
    return {"mensagem": f"Rendimento de R$ {rendimento:.2f} aplicado."}


def resgate_total(conta: contapoupanca) -> dict:
    if conta.saldo <= 0:
        raise ValueError("Não há saldo para resgatar.")
    valor = conta.saldo
    conta.saldo = 0.0
    conta.registrar_transacao("RESGATE_TOTAL", -valor)
    return {"mensagem": f"Resgate total de R$ {valor:.2f} realizado."}


# --------------------------------------------------------------------- rotas

@app.route("/")
@app.route("/inicio")
def inicio():
    return render_template("index.html", pagina_inicio=True)


@app.route("/dashboard")
@app.route("/Live-Bank")
def index():
    dados = carregar_dados()
    saldos = [float(conta.saldo) for conta in dados["contas"].values()]
    saldo_total = round(sum(saldos), 2)

    return render_template(
        "index.html",
        total_clientes=len(dados["clientes"]),
        total_contas=len(saldos),
        saldo_total=saldo_total,
        maior_saldo=max(saldos, default=0.0),
        saldo_medio=round(saldo_total / len(saldos), 2) if saldos else 0.0,
        pagina_inicio=False,
    )


@app.route("/clientes")
def clientes():
    dados = carregar_dados()
    grafico_clientes = gerar_grafico_saldos_gerais(dados["contas"])
    return render_template(
        "clientes.html",
        clientes=dados["clientes"],
        grafico_clientes=grafico_clientes,
    )


@app.route("/clientes/cadastrar", methods=["POST"])
def cadastrar_cliente():
    nome = request.form.get("nome", "").strip()
    cpf = somente_digitos(request.form.get("cpf"))
    telefone = somente_digitos(request.form.get("telefone"))
    email = request.form.get("email", "").strip()

    if not nome or not telefone or not email:
        erro("Preencha nome, telefone e e-mail.")
        return redirect(url_for("clientes"))

    if len(telefone) not in (8, 9):
        erro("O telefone deve ter 8 ou 9 dígitos.")
        return redirect(url_for("clientes"))

    dados = carregar_dados()
    if cpf in dados["clientes"]:
        erro("CPF já cadastrado.")
        return redirect(url_for("clientes"))

    dados["clientes"][cpf] = Cliente(nome, cpf, telefone, email)
    dados["clientes"] = dict(
        sorted(dados["clientes"].items(), key=lambda item: item[1].nome.casefold())
    )
    salvar_dados(dados)
    ok("Cliente cadastrado com sucesso!")
    return redirect(url_for("clientes"))


@app.route("/clientes/deletar/<cpf>", methods=["POST"])
def deletar_cliente(cpf):
    dados = carregar_dados()
    if any(cpf_da_conta(c) == cpf for c in dados["contas"].values()):
        erro("Cliente possui contas. Remova as contas antes.")
        return redirect(url_for("clientes"))

    del dados["clientes"][cpf]
    salvar_dados(dados)
    ok("Cliente removido.")
    return redirect(url_for("clientes"))


@app.route("/agencias")
def agencias():
    dados = carregar_dados()
    return render_template(
        "agencias.html",
        agencias=visao_agencias(dados["agencias"]),
    )


@app.route("/agencias/cadastrar", methods=["POST"])
def cadastrar_agencia():
    nome = request.form.get("nome", "").strip()
    endereco = request.form.get("endereco", "").strip()

    if not nome or not endereco:
        erro("Preencha o nome e o endereço da agência.")
        return redirect(url_for("agencias"))

    dados = carregar_dados()
    codigos_numericos = [
        int(codigo)
        for codigo in dados["agencias"]
        if codigo.isdigit()
    ]
    proximo_codigo = max(codigos_numericos, default=0) + 1
    codigo = f"{proximo_codigo:04d}"
    while codigo in dados["agencias"]:
        proximo_codigo += 1
        codigo = f"{proximo_codigo:04d}"

    dados["agencias"][codigo] = Agencia(codigo, nome, endereco, [])
    salvar_dados(dados)
    ok(f"Agência {codigo} cadastrada com sucesso!")
    return redirect(url_for("agencias"))

@app.route("/contas")
def contas():
    dados = carregar_dados()
    numero_filtro = request.args.get("numero_conta", "").strip().casefold()
    cpf_filtro = somente_digitos(request.args.get("cpf"))
    contas_visiveis = {}
    for numero, conta in dados["contas"].items():
        visao = visao_conta(conta)
        if numero_filtro and numero_filtro not in str(numero).casefold():
            continue
        if cpf_filtro and cpf_filtro not in somente_digitos(visao["cliente_cpf"]):
            continue
        contas_visiveis[numero] = visao

    return render_template(
        "contas.html",
        contas=contas_visiveis,
        clientes=dados["clientes"],
        agencias=visao_agencias(dados["agencias"]),
        nomes=TIPOS_VALIDOS,
        permissoes=PERMISSOES,
        numero_filtro=numero_filtro,
        cpf_filtro=cpf_filtro,
    )


@app.route("/contas/cadastrar", methods=["POST"])
def cadastrar_conta():
    tipo = request.form.get("tipo")
    cliente_cpf = request.form.get("cliente_cpf")
    agencia_codigo = request.form.get("agencia_codigo")
    numero_conta = request.form.get("numero_conta", "").strip()

    try:
        saldo = round(
            float((request.form.get("saldo_inicial") or "0").replace(",", ".")), 2
        )
    except ValueError:
        saldo = -1

    dados = carregar_dados()
    if tipo not in TIPOS_VALIDOS:
        erro("Selecione um tipo de conta válido.")
        return redirect(url_for("contas"))

    if cliente_cpf not in dados["clientes"]:
        erro("Selecione um cliente cadastrado.")
        return redirect(url_for("contas"))

    if agencia_codigo not in dados["agencias"]:
        erro("Selecione uma agência cadastrada.")
        return redirect(url_for("contas"))

    if not numero_conta or numero_conta in dados["contas"]:
        erro("Número da conta vazio ou já cadastrado.")
        return redirect(url_for("contas"))

    if saldo < 0:
        erro("Saldo inicial inválido.")
        return redirect(url_for("contas"))

    mapa_classes = {
        "corrente": contacorrente,
        "poupanca": contapoupanca,
    }
    nova_conta = mapa_classes[tipo](
        numero=numero_conta,
        titular=dados["clientes"][cliente_cpf],
        saldo=0.0,
        agencia=agencia_codigo,
    )

    if saldo > 0:
        nova_conta.depositar(saldo, "DEPOSITO_INICIAL")

    dados["contas"][numero_conta] = nova_conta
    salvar_dados(dados)
    ok("Conta cadastrada com sucesso!")
    return redirect(url_for("contas"))


@app.route("/contas/<numero_conta>/<operacao>", methods=["POST"])
def operar_conta(numero_conta, operacao):
    if operacao not in TEXTO_OPERACAO:
        erro("Operação inválida.")
        return redirect(url_for("contas"))

    dados = carregar_dados()
    conta = dados["contas"].get(numero_conta)

    if not conta:
        erro("Conta não encontrada.")
        return redirect(url_for("contas"))

    if operacao not in PERMISSOES[chave_tipo(conta)]:
        erro(f"Este tipo de conta não permite {TEXTO_OPERACAO[operacao].lower()}.")
        return redirect(url_for("contas"))

    try:
        if operacao == "tarifa":
            resultado = cobrar_tarifa(conta)

        elif operacao == "resgate":
            resultado = resgate_total(conta)

        elif operacao == "pix":
            resultado = conta.cadastrar_chave_pix(request.form.get("chave_pix", ""))

        else:
            valor = ler_valor()
            if valor is None:
                erro("O valor informado é inválido.")
                return redirect(url_for("contas"))

            if operacao == "saque":
                resultado = conta.sacar(valor)

            elif operacao == "deposito":
                conta.depositar(valor)
                resultado = {"mensagem": "Depósito realizado com sucesso!"}

            elif operacao == "rendimento":
                resultado = aplicar_rendimento(conta, valor)

            elif operacao == "transferencia":
                numero_destino = request.form.get("conta_destino", "").strip()
                conta_destino = dados["contas"].get(numero_destino)

                if not conta_destino:
                    erro("Conta de destino não encontrada.")
                    return redirect(url_for("contas"))

                if numero_destino == numero_conta:
                    erro("A conta de destino deve ser diferente da conta de origem.")
                    return redirect(url_for("contas"))

                if "deposito" not in PERMISSOES[chave_tipo(conta_destino)]:
                    erro("A conta de destino não aceita transferências.")
                    return redirect(url_for("contas"))

                resultado = transferir(conta, valor, conta_destino)

            else:
                erro("Operação não permitida.")
                return redirect(url_for("contas"))

        salvar_dados(dados)
        ok(resultado["mensagem"])

    except ValueError as e:
        erro(str(e))

    return redirect(url_for("contas"))


@app.route("/contas/deletar/<numero_conta>", methods=["POST"])
def deletar_conta(numero_conta):
    dados = carregar_dados()

    if numero_conta not in dados["contas"]:
        erro("Conta não encontrada.")
        return redirect(url_for("contas"))

    del dados["contas"][numero_conta]
    salvar_dados(dados)
    ok("Conta removida.")
    return redirect(url_for("contas"))


@app.route("/relatorio")
def relatorio():
    dados = carregar_dados()
    registros = {}

    for tipo, nome in TIPOS_VALIDOS.items():
        contas_tipo = {
            numero: visao_conta(conta)
            for numero, conta in dados["contas"].items()
            if chave_tipo(conta) == tipo
        }
        saldos = [c["saldo"] for c in contas_tipo.values()]
        saldo_total = round(sum(saldos), 2)

        registros[tipo] = {
            "nome": nome,
            "contas": contas_tipo,
            "saldo_geral": saldo_total,
            "maior_saldo": max(saldos, default=0),
            "menor_saldo": min(saldos, default=0),
            "media": round(saldo_total / len(saldos), 2) if saldos else 0,
        }

    total_geral = round(sum(r["saldo_geral"] for r in registros.values()), 2)
    todos_saldos = [
        c["saldo"] for r in registros.values() for c in r["contas"].values()
    ]

    return render_template(
        "relatorio.html",
        clientes=dados["clientes"],
        agencias=visao_agencias(dados["agencias"]),
        registros=registros,
        total_geral=total_geral,
        total_contas=len(todos_saldos),
        maior_geral=max(todos_saldos, default=0),
        menor_geral=min(todos_saldos, default=0),
        media_geral=round(total_geral / len(todos_saldos), 2) if todos_saldos else 0,
        grafico_movimentacao=gerar_grafico_movimentacao_mensal(dados["contas"]),
        grafico_evolucao=gerar_grafico_evolucao_temporal(dados["contas"]),
    )


if __name__ == "__main__":
    print("Servidor iniciado em http://127.0.0.1:5004")
    app.run(host="127.0.0.1", port=5004, debug=True)
