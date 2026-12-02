"""
Náhrada spojení s TWS pro testy.

Dědí z ostré služby, takže se testuje skutečné sestavování příkazů knihovny
ib_async; nahrazují se pouze metody, které komunikují se sítí.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from ib_async import (
    CommissionReport,
    Contract,
    ContractDetails,
    Execution,
    Fill,
    Option,
    OptionChain,
    OptionComputation,
    OrderStatus,
    Stock,
    Ticker,
    Trade,
)

from tws_rucne.config import AppConfig
from tws_rucne.ib_service import IBService, PositionInfo

# Identifikátory kontraktů používané v testech
UNDERLYING_CONID = 265598
OPTION_CONID = 700001


class FakeIBService(IBService):
    """Služba s předepsanými cenami a pamětí zadaných příkazů."""

    def __init__(self, cfg: AppConfig) -> None:
        super().__init__(cfg)
        self.account = "DU000000"
        # Ceny, které test nastavuje a mění mezi jednotlivými průchody smyčkou
        self.price_underlying: float | None = 230.0
        self.price_bid: float | None = 3.00
        self.price_ask: float | None = 3.20
        self.price_last: float | None = None
        self.price_close: float | None = None
        self.greek_delta: float | None = 0.35
        # Velikost účtu vracená místo dotazu do TWS
        self.net_liquidation_value: float | None = 12345.0
        # Test může spojení shodit a znovu navázat
        self.connected_flag: bool = True
        # Záznam odeslaných a zrušených příkazů
        self.placed: list[Trade] = []
        self.cancelled: list[Trade] = []
        # Vyplnění příkazů i s provizemi - test je plní přes fill()
        self.fills: list[Fill] = []
        # Opční pozice na účtu podle conId - pro scénáře obnovy po restartu
        self.held_positions: dict[int, float] = {}
        # Strike ceny, které řetězec nabízí, ale kontrakt pro ně v TWS neexistuje
        self.unavailable_strikes: set[float] = set()
        # Conid opčního kontraktu podle strike. Co v mapě není, dostane
        # OPTION_CONID - většina testů kontrakty rozlišovat nepotřebuje.
        self.option_conids: dict[float, int] = {}
        # Cizí příkazy v TWS podle conId kontraktu (conid -> popis) pro
        # scénáře, kdy na kontraktu visí příkaz jiné aplikace
        self.foreign_orders: dict[int, str] = {}
        # Počet odběratelů tržních dat podle conId - testy tak odhalí odběr,
        # který se po chybě nebo zrušení přípravy neuvolnil
        self.subscribed: dict[int, int] = {}
        # Kotace podle strike (strike -> (bid, ask, delta)) pro scénáře výběru
        # podle ceny opce; strike mimo mapu dostane společné ceny price_*
        self.strike_quotes: dict[float, tuple[float | None, float | None, float | None]] = {}
        self._next_order_id = 1

    # --- spojení ---

    @property
    def connected(self) -> bool:
        """Stav spojení, který test přepíná pro scénáře výpadku."""
        return self.connected_flag

    async def connect(self) -> None:
        """
        Připojení bez sítě.
        Zásadní pojistka: bez tohoto předefinování by testy volaly skutečné
        připojení k TWS a mohly by zasáhnout do běžící aplikace.
        """
        self.connected_flag = True

    async def disconnect(self) -> None:
        """Odpojení bez sítě."""
        self.connected_flag = False

    async def net_liquidation(self) -> float | None:
        """Velikost účtu nastavená testem, bez dotazu do TWS."""
        return self.net_liquidation_value

    # --- kontrakty ---

    async def qualify_stock(self, symbol: str) -> Contract:
        """Vrátí akciový kontrakt bez dotazu do TWS."""
        akcie = Stock(symbol.upper(), "SMART", "USD")
        akcie.conId = UNDERLYING_CONID
        return akcie

    async def option_chain(self, underlying: Contract):
        """Opční řetězec s pevnou nabídkou expirací a strike cen."""
        return OptionChain(
            exchange="SMART",
            underlyingConId=UNDERLYING_CONID,
            tradingClass=underlying.symbol,
            multiplier="100",
            # Expirace se odvozují od dnešního dne, aby testy nezastaraly
            expirations=[
                (date.today() + timedelta(days=dnu)).strftime("%Y%m%d") for dnu in (1, 7)
            ],
            strikes=self._strikes(),
        )

    def _strikes(self) -> list[float]:
        """Nabídka strike cen po 2,5 bodu kolem aktuální ceny podkladu."""
        stred = round((self.price_underlying or 230.0) / 2.5) * 2.5
        return [round(stred + krok * 2.5, 2) for krok in range(-8, 9)]

    async def qualify_option(
        self, symbol: str, expiration: str, strike: float, right: str, trading_class: str = ""
    ) -> tuple[Contract, ContractDetails]:
        """Vrátí opční kontrakt s minimálním tikem 0,05."""
        # Strike označený testem jako nedostupný se chová jako v ostré službě
        if strike in self.unavailable_strikes:
            raise ValueError(
                f"Opční kontrakt {symbol} {expiration} {right} {strike:g} není v TWS dostupný."
            )
        opce = Option(symbol, expiration, strike, right, "SMART", currency="USD")
        opce.conId = self.option_conids.get(strike, OPTION_CONID)
        opce.multiplier = "100"
        detaily = ContractDetails(contract=opce, minTick=0.05)
        return opce, detaily

    # --- tržní data ---

    def subscribe(self, contract: Contract):
        """Odběr se v testech jen počítá, žádná data se z TWS nežádají."""
        self.subscribed[contract.conId] = self.subscribed.get(contract.conId, 0) + 1
        return None

    def unsubscribe(self, contract: Contract | None) -> None:
        """Sníží počet odběratelů kontraktu; při nule záznam zmizí."""
        if contract is None:
            return
        conid = contract.conId
        if conid not in self.subscribed:
            return
        self.subscribed[conid] -= 1
        if self.subscribed[conid] <= 0:
            del self.subscribed[conid]

    async def wait_for_quotes(
        self, contract: Contract, timeout: float, quotes_grace: float = 0.0
    ) -> None:
        """Ceny jsou k dispozici okamžitě."""
        return None

    def is_subscribed(self, contract: Contract | None) -> bool:
        """Odběr se v testech eviduje ve vlastním počítadle."""
        return contract is not None and contract.conId in self.subscribed

    def ticker(self, contract: Contract | None) -> Ticker | None:
        """
        Sestaví tržní data kontraktu z hodnot nastavených testem.

        Překrývá se záměrně jen tato metoda: výběr ceny podkladu i kotací
        tak prochází ostrou implementací a testy odhalí, kdyby se změnilo
        pořadí zdrojů.
        """
        if contract is None:
            return None

        # Nevyplněnou cenu drží ib_async 3.0 jako None, stejně jako test
        if contract.conId == UNDERLYING_CONID:
            return Ticker(contract=contract, last=self.price_underlying)

        # Kotace konkrétního striku má přednost před společnými cenami
        bid, ask, delta = self.strike_quotes.get(
            contract.strike, (self.price_bid, self.price_ask, self.greek_delta)
        )
        return Ticker(
            contract=contract,
            bid=bid,
            ask=ask,
            last=self.price_last,
            close=self.price_close,
            modelGreeks=(
                OptionComputation(tickAttrib=0, delta=delta) if delta is not None else None
            ),
        )

    # --- příkazy ---

    def _submit(self, contract: Contract, order) -> Trade:
        """
        Zaznamená odeslaný příkaz. Opakované odeslání se stejným orderId
        znamená modifikaci, proto se vrací původní záznam s novým příkazem.
        """
        for trade in self.placed:
            if trade.order.orderId == order.orderId and order.orderId:
                trade.order = order
                return trade

        if not order.orderId:
            order.orderId = self._next_order_id
            self._next_order_id += 1

        trade = Trade(
            contract=contract,
            order=order,
            orderStatus=OrderStatus(orderId=order.orderId, status="PreSubmitted"),
            fills=[],
            log=[],
        )
        self.placed.append(trade)
        return trade

    def _submit_cancel(self, trade: Trade) -> None:
        """Zaznamená zrušení příkazu a nastaví odpovídající stav."""
        trade.orderStatus.status = "Cancelled"
        self.cancelled.append(trade)

    async def app_trades(self):
        """Příkazy označené značkou aplikace, klíčované podle orderRef."""
        return {t.order.orderRef: t for t in self.placed if t.order.orderRef}

    async def foreign_order_conids(self, refresh: bool = False) -> dict[int, str]:
        """Cizí příkazy nastavené testem - bez dotazu do TWS."""
        return dict(self.foreign_orders)

    def _raw_fills(self) -> list[Fill]:
        """Vyplnění zaznamenaná testem místo těch, která by přišla z TWS."""
        return list(self.fills)

    async def positions(self) -> dict[int, PositionInfo]:
        """Držené opční pozice nastavené testem - bez dotazu do TWS."""
        return self.known_positions()

    def known_positions(self) -> dict[int, PositionInfo]:
        """Tytéž pozice čtené z paměti; ostrá služba je bere z ib_async."""
        return {
            conid: PositionInfo(
                conid=conid,
                quantity=pocet,
                label=f"KONTRAKT-{conid}",
                symbol="AAPL" if conid == OPTION_CONID else "JINY",
            )
            for conid, pocet in self.held_positions.items()
        }

    # --- pomocné pro testy ---

    def fill(
        self,
        trade: Trade,
        quantity: int,
        price: float | None,
        status: str = "Filled",
        commission: float = 0.0,
    ) -> None:
        """
        Simuluje vyplnění příkazu v TWS. Nenulová provize navíc založí záznam
        exekuce, ze kterého ji engine přebírá stejně jako z ostré služby.

        Množství a ceny se ukládají jako Decimal, stejně jako je plní
        ib_async 3.0 - testy tak odhalí míchání Decimal s float v aplikaci.
        Cena None znamená, že průměrnou cenu TWS zatím neposlala.
        """
        trade.orderStatus.status = status
        trade.orderStatus.filled = Decimal(quantity)
        trade.orderStatus.remaining = max(Decimal(0), trade.order.totalQuantity - quantity)
        trade.orderStatus.avgFillPrice = None if price is None else Decimal(str(price))
        if commission:
            self.record_commission(trade, commission)

    def record_commission(self, trade: Trade, commission: float) -> None:
        """
        Přidá vyplnění se zprávou o provizi - jedno na každé volání, aby šlo
        vyzkoušet i účtování po částech.
        """
        exec_id = f"EXEC-{len(self.fills) + 1}"
        execution = Execution(
            execId=exec_id, orderId=trade.order.orderId, orderRef=trade.order.orderRef
        )
        self.fills.append(
            Fill(
                contract=trade.contract,
                execution=execution,
                commissionReport=CommissionReport(
                    execId=exec_id, commissionAndFees=Decimal(str(commission))
                ),
                time=datetime.now(),
            )
        )
