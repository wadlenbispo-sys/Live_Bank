
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Cliente:
    nome: str
    cpf: str
    telefone: str
    email: str

    def converter_para_dicionario(self) -> dict[str, str]:
        return {
            "nome": self.nome,
            "cpf": self.cpf,
            "telefone": self.telefone,
            "email": self.email,
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "Cliente":
        return cls(
            nome=dados["nome"],
            cpf=dados["cpf"],
            telefone=dados["telefone"],
            email=dados["email"],
        )


@dataclass(frozen=True)
class Agencia:
    codigo: str
    cidade: str
    estado: str

    def converter_para_dicionario(self) -> dict[str, str]:
        return {
            "codigo": self.codigo,
            "cidade": self.cidade,
            "estado": self.estado,
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "Agencia":
        return cls(
            codigo=dados["codigo"],
            cidade=dados["cidade"],
            estado=dados["estado"],
        )


class Conta(ABC):
    def __init__(
        self,
        numero: str,
        cliente: Cliente,
        saldo: float,
        agencia: Agencia,
        extrato: list[str] | None = None, 
    ):
        self.numero_da_conta = numero
        self.cliente = cliente
        self.agencia = agencia
        self._saldo = saldo
        self.extrato: list[str] = extrato if extrato is not None else []

    @property
    def saldo(self) -> float:
        return self._saldo

    @saldo.setter
    def saldo(self, valor: float):
        self._saldo = valor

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

    def depositar(self, valor: float, descricao: str = "Depósito") -> dict:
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
            "agencia": self.agencia.converter_para_dicionario(),
            "numero": self.numero_da_conta,
            "cliente": self.cliente.converter_para_dicionario(),
            "saldo": self.saldo,
            "saldo_formatado": self.saldo_formatado,
            "extrato": self.extrato,
        }

    @staticmethod
    def de_dicionario(dados: dict) -> "Conta":
        """Reconstrói ContaCorrente ou ContaPoupanca automaticamente a partir do JSON."""
        cliente = Cliente.de_dicionario(dados["cliente"])
        agencia = Agencia.de_dicionario(dados["agencia"])

        if dados["tipo"] == "Conta Corrente":
            return ContaCorrente(
                numero=dados["numero"],
                cliente=cliente,
                saldo=dados["saldo"],
                agencia=agencia,
                limite_cheque_especial=dados.get("limite_cheque_especial", 500.0),
                tarifa_mensal=dados.get("tarifa_mensal", 15.0),
                chaves_pix=dados.get("chaves_pix", []),
                extrato=dados.get("extrato", []),
            )
        elif dados["tipo"] == "Conta Poupança":
            return ContaPoupanca(
                numero=dados["numero"],
                cliente=cliente,
                saldo=dados["saldo"],
                agencia=agencia,
                taxa_rendimento=dados.get("taxa_rendimento", 0.005),
                extrato=dados.get("extrato", []),
            )
        raise ValueError(f"Tipo de conta desconhecido: {dados['tipo']}")


class ContaCorrente(Conta):
    def __init__(
        self,
        numero: str,
        cliente: Cliente,
        saldo: float,
        agencia: Agencia,
        limite_cheque_especial: float = 500.0,
        tarifa_mensal: float = 15.0,
        chaves_pix: list[str] | None = None,
        extrato: list[str] | None = None,
    ):
        super().__init__(numero, cliente, saldo, agencia, extrato)
        self.limite_cheque_especial = limite_cheque_especial
        self.tarifa_mensal = tarifa_mensal
        self.chaves_pix: list[str] = chaves_pix if chaves_pix is not None else []

    @property
    def tipo(self) -> str:
        return "Conta Corrente"

    def sacar(self, valor: float) -> dict:
        if valor <= 0:
            raise ValueError("O valor precisa ser positivo para sacar.")
        if valor > self.saldo + self.limite_cheque_especial:
            raise ValueError("Saldo e limite insuficientes para o saque.")

        self.saldo -= valor
        self.registrar_transacao("Saque", -valor)
        return {
            "sucesso": True,
            "mensagem": "Saque realizado com sucesso!",
            "novo_saldo": self.saldo_formatado,
        }

    def cobrar_tarifa_mensal(self) -> dict:
        self.saldo -= self.tarifa_mensal
        self.registrar_transacao("Tarifa Mensal", -self.tarifa_mensal)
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
            "chaves_pix": self.chaves_pix,
        }

    def converter_para_dicionario(self) -> dict:
        dados = super().converter_para_dicionario()
        dados.update({
            "limite_cheque_especial": self.limite_cheque_especial,
            "tarifa_mensal": self.tarifa_mensal,
            "chaves_pix": self.chaves_pix,
        })
        return dados


class ContaPoupanca(Conta):
    def __init__(
        self,
        numero: str,
        cliente: Cliente,
        saldo: float,
        agencia: Agencia,
        taxa_rendimento: float = 0.005,
        extrato: list[str] | None = None,
    ):
        super().__init__(numero, cliente, saldo, agencia, extrato)
        self.taxa_rendimento = taxa_rendimento

    @property
    def tipo(self) -> str:
        return "Conta Poupança"

    def sacar(self, valor: float) -> dict:
        if valor <= 0:
            raise ValueError("Informe um valor positivo para sacar.")
        if valor > self.saldo:
            raise ValueError("Saldo insuficiente para o saque.")

        self.saldo -= valor
        self.registrar_transacao("Saque", -valor)
        return {
            "sucesso": True,
            "mensagem": "Saque realizado com sucesso!",
            "novo_saldo": self.saldo_formatado,
        }

    def consultar_projecao_rendimento(self, meses: int) -> float:
        if meses <= 0:
            raise ValueError("A quantidade de meses deve ser maior que zero.")
        if self.saldo <= 0:
            return 0.0
        return round(self.saldo * ((1 + self.taxa_rendimento) ** meses), 2)

    def aplicar_rendimento(self, meses: int = 1) -> dict:
        if meses <= 0:
            raise ValueError("A quantidade de meses deve ser maior que zero.")

        if self.saldo <= 0:
            return {
                "sucesso": False,
                "mensagem": "Sem saldo para render juros.",
                "rendimento": 0.0,
            }

        novo_saldo = self.consultar_projecao_rendimento(meses)
        rendimento = round(novo_saldo - self.saldo, 2)

        if rendimento > 0:
            descricao = f"Rendimento ({meses} {'mês' if meses == 1 else 'meses'})"
            self.depositar(rendimento, descricao=descricao)

        return {
            "sucesso": True,
            "mensagem": f"Rendimento de R$ {rendimento:.2f} aplicado!",
            "rendimento": rendimento,
            "novo_saldo": self.saldo_formatado,
        }

    def resgate_total(self) -> dict:
        if self.saldo <= 0:
            raise ValueError("Não há saldo disponível para resgate total.")

        valor_resgatado = self.saldo
        self.saldo = 0.0
        self.registrar_transacao("Resgate Total", -valor_resgatado)
        return {
            "sucesso": True,
            "mensagem": f"Resgate total de R$ {valor_resgatado:.2f} realizado!",
            "valor_resgatado": valor_resgatado,
            "novo_saldo": self.saldo_formatado,
        }

    def converter_para_dicionario(self) -> dict:
        dados = super().converter_para_dicionario()
        dados.update({
            "taxa_rendimento": self.taxa_rendimento,
        })
        return dados
