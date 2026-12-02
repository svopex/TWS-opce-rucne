"""
Testy služby TWS - ukazatel kvality spojení a hledání cizích příkazů.

Ticker i příkazy se plní ručně a spojení s TWS není potřeba; ověřuje se, že
aplikace používá pole a metody ib_async správně a že hlavička hodnoty
vypisuje tak, jak se od ní čekají.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ib_async import (
    CommissionReport,
    Contract,
    ContractDetails,
    Execution,
    Fill,
    LimitOrder,
    Order,
    OrderStatus,
    Position,
    Stock,
    Ticker,
    Trade,
)

from tests.fake_ib import FakeIBService
from tws_rucne.config import AppConfig
from tws_rucne.ib_service import (
    IBService,
    filled_quantity,
    order_has_terms,
    order_ref,
    set_order_terms,
    to_float,
    valid_price,
)
from tws_rucne.ui import linka_varuje, stari_text, stav_linky_text


class FalesneSpojeni:
    """
    Minimální náhrada ib_async.IB pro hledání cizích příkazů.

    Vrací předem připravené příkazy a počítá dotazy do TWS, aby šlo ověřit
    i krátkou paměť, kterou si služba drží mezi přípravami zadání. Selhani
    zapne výjimku při dotazu - tím se zkouší chování při mlčící TWS.
    """

    def __init__(self, obchody: list[Trade]) -> None:
        self._obchody = obchody
        self.dotazu = 0
        self.selhava = False

    async def reqAllOpenOrdersAsync(self):
        self.dotazu += 1
        if self.selhava:
            raise ConnectionError("TWS neodpovídá.")
        return []

    def trades(self) -> list[Trade]:
        return list(self._obchody)


def prikaz(
    conid: int,
    ref: str = "",
    status: str = "Submitted",
    sec_type: str = "OPT",
) -> Trade:
    """Sestaví záznam příkazu tak, jak jej vrací ib_async z TWS."""
    kontrakt = Contract(
        secType=sec_type,
        conId=conid,
        symbol="AAPL",
        localSymbol=f"AAPL-{conid}",
    )
    order = Order(orderId=conid, orderRef=ref)
    return Trade(
        contract=kontrakt,
        order=order,
        orderStatus=OrderStatus(orderId=conid, status=status),
        fills=[],
        log=[],
    )


class TestCiziPrikazy(unittest.IsolatedAsyncioTestCase):
    """Obsazené kontrakty se poznávají podle značky v orderRef a stavu příkazu."""

    def sluzba_s(self, obchody: list[Trade]) -> IBService:
        """Služba s podvrženým spojením místo skutečné TWS."""
        sluzba = IBService(AppConfig())
        sluzba.ib = FalesneSpojeni(obchody)
        return sluzba

    async def test_cizi_prikaz_obsazuje_kontrakt(self):
        sluzba = self.sluzba_s([prikaz(800001, "TWSOPCE:NVDA-3:entry")])
        self.assertEqual(await sluzba.foreign_order_conids(), {800001: "AAPL-800001"})

    async def test_prikaz_zadany_rucne_v_tws_je_taky_cizi(self):
        # Ruční příkaz z okna TWS nemá v orderRef nic, přesto kontrakt obsazuje
        sluzba = self.sluzba_s([prikaz(800001)])
        self.assertIn(800001, await sluzba.foreign_order_conids())

    async def test_vlastni_prikaz_se_preskoci(self):
        sluzba = self.sluzba_s([prikaz(800001, order_ref("AAPL-1", "buy"))])
        self.assertEqual(await sluzba.foreign_order_conids(), {})

    async def test_vyplneny_ani_zruseny_prikaz_kontrakt_neblokuje(self):
        sluzba = self.sluzba_s(
            [prikaz(800001, "cizi", status="Filled"), prikaz(800002, "cizi", status="Cancelled")]
        )
        self.assertEqual(await sluzba.foreign_order_conids(), {})

    async def test_neopcni_kontrakt_se_preskoci(self):
        sluzba = self.sluzba_s([prikaz(800001, "cizi", sec_type="STK")])
        self.assertEqual(await sluzba.foreign_order_conids(), {})

    async def test_opakovany_dotaz_bere_z_pameti(self):
        sluzba = self.sluzba_s([prikaz(800001, "cizi")])
        await sluzba.foreign_order_conids()
        await sluzba.foreign_order_conids()
        self.assertEqual(sluzba.ib.dotazu, 1)

    async def test_refresh_si_vynuti_novy_dotaz(self):
        sluzba = self.sluzba_s([prikaz(800001, "cizi")])
        await sluzba.foreign_order_conids()
        await sluzba.foreign_order_conids(refresh=True)
        self.assertEqual(sluzba.ib.dotazu, 2)

    async def test_mlcici_tws_nechava_posledni_znamy_stav(self):
        # Prázdný výsledek by vyhýbání tiše vypnul, proto platí to, co se ví
        sluzba = self.sluzba_s([prikaz(800001, "cizi")])
        await sluzba.foreign_order_conids()
        sluzba.ib.selhava = True
        self.assertEqual(await sluzba.foreign_order_conids(refresh=True), {800001: "AAPL-800001"})


def vloz_ticker(sluzba: IBService, conid: int = 265598, **hodnoty) -> Stock:
    """
    Vloží do služby kontrakt s předvyplněnými tržními daty.
    Nevyplněné hodnoty drží ib_async 3 jako None, stejně jako je nechá test.

    conid odlišuje kontrakty, když test potřebuje víc odběrů naráz.
    """
    kontrakt = Stock("AAPL", "SMART", "USD")
    kontrakt.conId = conid
    ticker = Ticker(contract=kontrakt, **hodnoty)
    sluzba._tickers[kontrakt.conId] = ticker
    return kontrakt


class TestStariKotaci(unittest.TestCase):
    """Stáří tržních dat pro ukazatel kvality spojení v hlavičce."""

    def setUp(self) -> None:
        self.sluzba = IBService(AppConfig())

    def test_bez_odberu_neni_co_merit(self):
        self.assertIsNone(self.sluzba.quotes_age())

    def test_ticker_bez_casu_se_preskoci(self):
        vloz_ticker(self.sluzba, bid=3.00)
        self.assertIsNone(self.sluzba.quotes_age())

    def test_rozhoduje_nejnovejsi_kotace(self):
        # Nelikvidní opce se aktualizuje zřídka i při zcela zdravém spojení,
        # proto rozhoduje nejčerstvější čas, ne nejstarší
        ted = datetime.now()
        vloz_ticker(self.sluzba, conid=1, time=ted - timedelta(seconds=90))
        vloz_ticker(self.sluzba, conid=2, time=ted - timedelta(seconds=2))
        self.assertLess(self.sluzba.quotes_age(), 10)

    def test_cas_s_casovou_zonou(self):
        # ib_async dodává časy kotací v UTC s časovou zónou
        vloz_ticker(self.sluzba, time=datetime.now(timezone.utc) - timedelta(seconds=3))
        stari = self.sluzba.quotes_age()
        self.assertGreaterEqual(stari, 2.0)
        self.assertLess(stari, 10)

    def test_hodiny_tws_napred_davaji_nulu(self):
        # Záporné stáří by v hlavičce mátlo víc než nula
        vloz_ticker(self.sluzba, time=datetime.now() + timedelta(seconds=30))
        self.assertEqual(self.sluzba.quotes_age(), 0.0)


class TestOdezvyTws(unittest.IsolatedAsyncioTestCase):
    """Měření odezvy TWS dotazem na aktuální čas."""

    def setUp(self) -> None:
        self.sluzba = IBService(AppConfig())

    def predstirej_spojeni(self, odpoved) -> None:
        """Podvrhne spojení i dotaz na čas, aby test nepotřeboval TWS."""
        self.sluzba.ib.isConnected = lambda: True
        self.sluzba.ib.reqCurrentTimeAsync = odpoved

    async def test_bez_spojeni_se_nemeri(self):
        # Stará hodnota se musí zahodit, ať v hlavičce nestraší
        self.sluzba.rtt_ms = 12.0
        self.assertIsNone(await self.sluzba.measure_rtt())
        self.assertIsNone(self.sluzba.rtt_ms)

    async def test_zmerena_odezva_se_zapamatuje(self):
        async def odpoved():
            await asyncio.sleep(0.05)
            return datetime.now()

        self.predstirej_spojeni(odpoved)
        rtt = await self.sluzba.measure_rtt()
        self.assertGreaterEqual(rtt, 40.0)
        self.assertEqual(self.sluzba.rtt_ms, rtt)

    async def test_chyba_dotazu_vraci_none(self):
        # Nedostupná odpověď je údaj o spojení, ne chyba k vyhození
        async def selze():
            raise ConnectionError("spojení spadlo")

        self.predstirej_spojeni(selze)
        self.sluzba.rtt_ms = 12.0
        self.assertIsNone(await self.sluzba.measure_rtt())
        self.assertIsNone(self.sluzba.rtt_ms)


class TestPopisuLinky(unittest.TestCase):
    """Text ukazatele kvality spojení v hlavičce."""

    def test_odezva_i_stari(self):
        self.assertEqual(stav_linky_text(0.84, 0.42), "TWS 0,8 ms · data 0,4 s")

    def test_nezmerena_odezva_je_pomlcka(self):
        self.assertEqual(stav_linky_text(None, 1.0), "TWS - · data 1,0 s")

    def test_bez_odberu_je_pomlcka_u_dat(self):
        self.assertEqual(stav_linky_text(3.0, None), "TWS 3,0 ms · data -")

    def test_stari_se_zaokrouhluje_podle_velikosti(self):
        # Do deseti sekund je vidět desetina, výš už jen celé sekundy
        self.assertEqual(stari_text(0.42), "0,4 s")
        self.assertEqual(stari_text(9.94), "9,9 s")
        self.assertEqual(stari_text(42.4), "42 s")
        self.assertEqual(stari_text(185.0), "3 min")
        self.assertEqual(stari_text(None), "-")


class TestVarovaniLinky(unittest.TestCase):
    """Kdy se ukazatel kvality spojení zvýrazní."""

    def test_zdrava_linka_nevaruje(self):
        self.assertFalse(linka_varuje(1.0, 0.5, trh_otevren=True))

    def test_pomala_odezva_varuje_i_po_zavreni_trhu(self):
        # Nestíhající TWS je problém bez ohledu na denní dobu
        self.assertTrue(linka_varuje(900.0, 0.5, trh_otevren=False))

    def test_stojici_kotace_varuji_jen_behem_seance(self):
        self.assertTrue(linka_varuje(1.0, 120.0, trh_otevren=True))
        # Mimo obchodní hodiny trh nic neposílá - varování by svítilo pořád
        self.assertFalse(linka_varuje(1.0, 120.0, trh_otevren=False))

    def test_chybejici_hodnoty_nevaruji(self):
        # Nezměřená odezva ani žádný odběr nejsou známkou potíží
        self.assertFalse(linka_varuje(None, None, trh_otevren=True))


if __name__ == "__main__":
    unittest.main()


class FalesneDetaily:
    """
    Náhrada ib_async.IB pro ověřování opčních kontraktů.

    Počítá dotazy na detaily kontraktu; strike z množství chybi vrací
    prázdný výsledek jako kontrakt, který pro expiraci v TWS neexistuje.
    """

    def __init__(self) -> None:
        self.dotazu = 0
        self.chybi: set[float] = set()

    async def reqContractDetailsAsync(self, opce):
        self.dotazu += 1
        if opce.strike in self.chybi:
            return []
        opce.conId = 700000 + int(opce.strike)
        opce.multiplier = "100"
        return [ContractDetails(contract=opce, minTick=0.05)]


class TestOvereniOpce(unittest.IsolatedAsyncioTestCase):
    """Ověřený opční kontrakt se kešuje, neexistující ne."""

    def setUp(self) -> None:
        self.sluzba = IBService(AppConfig())
        self.spojeni = FalesneDetaily()
        self.sluzba.ib = self.spojeni

    async def test_opakovane_overeni_se_nepta_tws(self):
        prvni, _ = await self.sluzba.qualify_option("AMD", "20261111", 520.0, "C")
        druhy, _ = await self.sluzba.qualify_option("AMD", "20261111", 520.0, "C")
        self.assertIs(prvni, druhy)
        self.assertEqual(self.spojeni.dotazu, 1)

    async def test_neexistujici_kontrakt_se_overuje_znovu(self):
        self.spojeni.chybi = {522.5}
        for _ in range(2):
            with self.assertRaises(ValueError):
                await self.sluzba.qualify_option("AMD", "20261111", 522.5, "C")
        self.assertEqual(self.spojeni.dotazu, 2)


class TestPrevoduHodnotIbAsync(unittest.TestCase):
    """
    ib_async 3 vrací ceny a množství jako Decimal a nevyplněnou hodnotu jako
    None. Aplikace počítá ve float, převod na hranici musí obojí zvládnout.
    """

    def test_decimal_se_prevede_na_float(self):
        self.assertEqual(to_float(Decimal("3.15")), 3.15)
        self.assertIsInstance(to_float(Decimal("3.15")), float)

    def test_nevyplnena_ani_nesmyslna_hodnota_neni_cislo(self):
        for hodnota in (None, Decimal("NaN"), float("nan"), True, "3.15"):
            self.assertIsNone(to_float(hodnota), hodnota)

    def test_cena_musi_byt_kladna(self):
        self.assertEqual(valid_price(Decimal("3.20")), 3.20)
        self.assertIsNone(valid_price(Decimal("-1")))
        self.assertIsNone(valid_price(None))

    def test_prikaz_bez_vyplneni_ma_nula_kusu(self):
        # Čerstvý stav příkazu má v ib_async 3 filled=None, ne nulu
        self.assertEqual(filled_quantity(OrderStatus()), 0)
        self.assertEqual(filled_quantity(OrderStatus(filled=Decimal("2"))), 2)

    def test_shoda_ceny_a_poctu_prikazu(self):
        # LimitOrder ukládá cenu jako Decimal, porovnává se ale s floatem
        order = LimitOrder("BUY", 3, 3.10)
        self.assertTrue(order_has_terms(order, 3.10, 3))
        self.assertFalse(order_has_terms(order, 3.15, 3))
        self.assertFalse(order_has_terms(order, 3.10, 4))

    def test_nove_podminky_prikazu_jsou_decimal(self):
        # Přiřazení atributu Order na Decimal nepřevádí - musí to udělat aplikace
        order = LimitOrder("BUY", 3, 3.10)
        set_order_terms(order, 3.15, 4)
        self.assertEqual(order.lmtPrice, Decimal("3.15"))
        self.assertEqual(order.totalQuantity, Decimal(4))
        self.assertTrue(order_has_terms(order, 3.15, 4))


class TestRuseniPrikazu(unittest.TestCase):
    """Zrušení odchází do TWS jen u příkazu, který ještě může něco udělat."""

    def setUp(self) -> None:
        # Náhrada TWS je připojená a odeslaná zrušení si zaznamenává
        self.sluzba = FakeIBService(AppConfig())

    def test_zivy_prikaz_se_zrusi(self):
        self.sluzba.cancel(prikaz(800001, status="Submitted"))
        self.assertEqual(len(self.sluzba.cancelled), 1)

    def test_ruseny_prikaz_se_znovu_nerusi(self):
        # ib_async 3 řadí PendingCancel mezi aktivní stavy; druhé zrušení by
        # ale TWS odmítla hlášením
        self.sluzba.cancel(prikaz(800001, status="PendingCancel"))
        self.assertEqual(self.sluzba.cancelled, [])

    def test_vyplneny_prikaz_se_nerusi(self):
        self.sluzba.cancel(prikaz(800001, status="Filled"))
        self.assertEqual(self.sluzba.cancelled, [])


def vyplneni(exec_id: str, ref: str, provize: Decimal | None) -> Fill:
    """Vyplnění příkazu se zprávou o provizi, jak je hlásí ib_async 3."""
    return Fill(
        contract=Contract(secType="OPT", conId=800001),
        execution=Execution(execId=exec_id, orderRef=ref),
        commissionReport=CommissionReport(execId=exec_id, commissionAndFees=provize),
        time=datetime.now(timezone.utc),
    )


class TestProvizi(unittest.TestCase):
    """Provize se čtou z pole commissionAndFees, které je Decimal nebo None."""

    def test_provize_aplikace_se_prevezmou(self):
        sluzba = IBService(AppConfig())
        sluzba._raw_fills = lambda: [
            vyplneni("E1", order_ref("AAPL-1", "buy"), Decimal("0.65")),
            # Zpráva o provizi zatím nedorazila
            vyplneni("E2", order_ref("AAPL-1", "sell1"), None),
            # Cizí příkaz se přeskakuje
            vyplneni("E3", "", Decimal("1.00")),
        ]
        self.assertEqual(sluzba.commissions(), {"AAPL-1": {"E1": ("buy", 0.65)}})


class FalesnePozice:
    """Náhrada ib_async.IB, která vrací předem připravené pozice účtu."""

    def __init__(self, pozice: list[Position]) -> None:
        self._pozice = pozice

    def positions(self) -> list[Position]:
        return list(self._pozice)


class TestDrzenychPozic(unittest.TestCase):
    """Množství pozice je v ib_async 3 Decimal, aplikace ho dostane jako float."""

    def test_opcni_pozice_se_prevede(self):
        opce = Contract(secType="OPT", conId=800001, symbol="AAPL", localSymbol="AAPL-800001")
        akcie = Contract(secType="STK", conId=265598, symbol="AAPL")
        prazdna = Contract(secType="OPT", conId=800002, symbol="AAPL")
        sluzba = IBService(AppConfig())
        sluzba.ib = FalesnePozice(
            [
                Position("DU000000", opce, position=Decimal("2")),
                Position("DU000000", akcie, position=Decimal("100")),
                Position("DU000000", prazdna, position=Decimal("0")),
            ]
        )
        drzene = sluzba.known_positions()
        self.assertEqual(list(drzene), [800001])
        self.assertEqual(drzene[800001].quantity, 2.0)
        self.assertIsInstance(drzene[800001].quantity, float)
