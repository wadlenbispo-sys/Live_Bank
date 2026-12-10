
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Transacao:
    tipo: str
    valor: float
    data: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))

    def converter_para_dicionario(self) -> dict:
        return {
            "tipo": self.tipo,
            "valor": round(self.valor, 2),
            "data": self.data,
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "Transacao":
        return cls(
            tipo=dados["tipo"],
            valor=float(dados["valor"]),
            data=dados["data"],
        )


@dataclass
class Cliente:
    nome: str
    cpf: str
    telefone: str
    email: str
    contas: list["Conta"] = field(default_factory=list)

    def converter_para_dicionario(self) -> dict:
        return {
            "nome": self.nome,
            "cpf": self.cpf,
            "telefone": self.telefone,
            "email": self.email,
            "contas": [conta.converter_para_dicionario() for conta in self.contas],
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "Cliente":
        cliente = cls(
            nome=dados["nome"],
            cpf=dados["cpf"],
            telefone=dados["telefone"],
            email=dados["email"],
        )
        cliente.contas = [Conta.de_dicionario(c, cliente=cliente) for c in dados.get("contas", [])]
        return cliente


@dataclass
class Agencia:
    def __init__(self, numero, nome, endereco, clientes):
        self._numero = numero
        self._nome = nome
        self._endereco = endereco
        self._clientes = clientes or []

    def adicionar_cliente(self, cliente: Cliente):
        self._clientes.append(cliente)
    
    def getClientes(self):
        return self._clientes

    def converter_para_dicionario(self) -> dict:
        dados = {
            "numero": self._numero,
            "nome": self._nome,
            "endereco": self._endereco,
            "clientes": [cli.converter_para_dicionario() for cli in self._clientes],
        }

        return dados

    @classmethod
    def de_dicionario(cls, dados: dict) -> "Agencia":
        clientes = [Cliente.de_dicionario(cli) for cli in dados.get("clientes", [])]
        return cls(
            numero=dados.get("numero", dados.get("codigo", "")),
            nome=dados.get("nome", ""),
            endereco=dados.get("endereco", ""),
            clientes=clientes,
        )


class Conta(ABC):
    def __init__(
        self,
        numero: str,
        cliente=None,
        saldo: float = 0.0,
        agencia: str="0001",
        transacoes: list[Transacao] | None = None,
    ):
        self.numero_da_conta = numero
        self.cliente = cliente
        self.agencia = agencia
        self._saldo = float(saldo)
        self.extrato: list[str] = []

        self.transacoes: list[Transacao] = transacoes if transacoes is not None else []
        for t in self.transacoes:
            self.extrato.append(f"[{t.data}] {t.tipo}: R$ {t.valor:.2f}")

    @property
    def numero(self) -> str:
        return self.numero_da_conta

    @property
    def saldo(self) -> float:
        return self._saldo

    @saldo.setter
    def saldo(self, valor: float):
        self._saldo = float(valor)

    def get_saldo(self) -> float:
        return self._saldo

    @property
    @abstractmethod
    def tipo(self) -> str:
        pass

    @property
    def saldo_formatado(self) -> str:
        valor = f"{self._saldo:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {valor}"

    def registrar_transacao(self, descricao: str, valor: float):
        data_hora = datetime.now().strftime("%d/%m/%Y %H:%M")
        self.extrato.append(f"[{data_hora}] {descricao}: R$ {valor:.2f}")

        tipo_json = descricao.upper().replace(" ", "_")
        self.transacoes.append(Transacao(tipo=tipo_json, valor=float(valor)))

    def depositar(self, valor: float, descricao: str = "DEPOSITO") -> dict:
        if valor <= 0:
            raise ValueError("Acrescente um valor positivo para depositar.")

        self.saldo += valor
        self.registrar_transacao(descricao, valor)
        return {
            "sucesso": True,
            "mensagem": f"{descricao} realizado com sucesso!",
            "novo_saldo": self.saldo_formatado,
        }

    @abstractmethod
    def sacar(self, valor: float) -> dict:
        pass

    def converter_para_dicionario(self) -> dict:
        return {
            "tipo": self.tipo,
            "numero": self.numero_da_conta,
            "saldo": round(self.saldo, 2),
            "agencia": self.agencia,
            "transacoes": [t.converter_para_dicionario() for t in self.transacoes],
        }

    @staticmethod
    def de_dicionario(dados: dict, cliente=None) -> "Conta":
        transacoes = [Transacao.de_dicionario(t) for t in dados.get("transacoes", [])]

        if dados["tipo"] in ("ContaCorrente", "Conta Corrente"):
            return contacorrente(
                numero=dados["numero"],
                titular=cliente,
                saldo=dados["saldo"],
                agencia=dados.get("agencia", "0001"),
                limite=dados.get("limiteChequeEspecial", 500.0),
                tarifa_mensal=dados.get("tarifaMensal", 29.90),
                chaves_pix=dados.get("chavesPix", []),
                transacoes=transacoes,
            )
        elif dados["tipo"] in ("ContaPoupanca", "Conta Poupança"):
            return contapoupanca(
                numero=dados["numero"],
                titular=cliente,
                saldo=dados["saldo"],
                agencia=dados.get("agencia", "0001"),
                taxa_rendimento=dados.get("taxaRendimento", 0.005),
                transacoes=transacoes,
            )
        raise ValueError(f"Tipo de conta desconhecido: {dados['tipo']}")
    
class contacorrente(Conta):
    def __init__(
        self,
        numero: str,
        titular=None,
        saldo: float = 0.0,
        limite: float = 500.0,
        agencia: str = None,
        tarifa_mensal: float = 29.90,
        chaves_pix: list[str] | None = None,
        transacoes: list[Transacao] | None = None,
    ):
        super().__init__(numero, titular, saldo, agencia, transacoes)
        self.limite = float(limite)
        self.tarifa_mensal = float(tarifa_mensal)
        self.chaves_pix: list[str] = chaves_pix if chaves_pix is not None else []

    @property
    def limite_cheque_especial(self) -> float:
        return self.limite

    @limite_cheque_especial.setter
    def limite_cheque_especial(self, valor: float):
        self.limite = float(valor)

    @property
    def tipo(self) -> str:
        return "ContaCorrente"

    def sacar(self, valor: float) -> dict:
        if valor <= 0:
            raise ValueError("O valor precisar se positivo para sacar")
        if valor > self.saldo + self.limite:
            raise ValueError("Saldo e limite insuficientes para o saque.")

        self.saldo -= valor
        self.registrar_transacao("SAQUE", -valor)
        return {
            "sucesso": True,
            "mensagem": "Saque realizado com sucesso!",
            "novo_saldo": self.saldo_formatado,
        }

    def cobrar_tarifa_mensal(self) -> dict:
        self.saldo -= self.tarifa_mensal
        self.registrar_transacao("TARIFA_MENSAL", -self.tarifa_mensal)
        return {
            "sucesso": True,
            "mensagem": f"Tarifa mensal de R$ {self.tarifa_mensal:.2f} cobrada.",
            "novo_saldo": self.saldo_formatado,
        }

    def emitir_extrato(self) -> list[str]:
        return self.extrato

    def cadastrar_chave_pix(self, chave: str) -> dict:
        chave_limpa = chave.strip()
        if not chave_limpa:
            raise ValueError("A chave PIX não pode estar vazia.")
        if chave_limpa in self.chaves_pix:
            raise ValueError("Esta chave PIX já está cadastrada nesta conta.")

        self.chaves_pix.append(chave_limpa)
        return {
            "sucesso": True,
            "mensagem": f"Chave PIX '{chave_limpa}' cadastrada com sucesso!",
            "chavesPix": self.chaves_pix,
        }

    def converter_para_dicionario(self) -> dict:
        dados = super().converter_para_dicionario()
        dados.update({
            "limiteChequeEspecial": self.limite,
            "tarifaMensal": self.tarifa_mensal,
            "chavesPix": self.chaves_pix,
        })
        return dados


class contapoupanca(Conta):
    def __init__(
        self,
        numero: str,
        titular=None,
        saldo: float = 0.0,
        taxa_rendimento: float = 0.005,
        agencia: str = None,
        transacoes: list[Transacao] | None = None,
    ):
        super().__init__(numero, titular, saldo, agencia, transacoes)
        self._rendimento = float(taxa_rendimento)

    @property
    def taxa_rendimento(self) -> float:
        return self._rendimento

    @taxa_rendimento.setter
    def taxa_rendimento(self, valor: float):
        self._rendimento = float(valor)

    def consulta_projecao_rendimento(self, meses: int) -> float:
        """Retorna o saldo projetado com juros compostos mensais."""
        if isinstance(meses, bool) or not isinstance(meses, int):
            raise TypeError("O número de meses deve ser um inteiro.")
        if meses < 0:
            raise ValueError("O número de meses não pode ser negativo.")

        return round(self.saldo * (1 + self.taxa_rendimento) ** meses, 2)

    @property
    def tipo(self) -> str:
        return "ContaPoupanca"

    def converter_para_dicionario(self) -> dict:
        dados = super().converter_para_dicionario()
        dados["taxaRendimento"] = self._rendimento
        return dados

    def sacar(self, valor: float) -> dict:
        if valor <= 0:
            raise ValueError("Informe um valor positivo para sacar.")
        if valor > self.saldo:
            raise ValueError("Saldo insuficiente para o saque.")

        self.saldo -= valor
        self.registrar_transacao("SAQUE", -valor)
        return {
            "sucesso": True,
            "mensagem": "Saque realizado com sucesso!",
            "novo_saldo": self.saldo_formatado,
        }
