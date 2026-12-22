#!/usr/bin/env python3
"""Bouwt de huishouden-templates (met en zonder Zaptec Go 2) in Saldox-huisstijl.

Alle getallen komen uit model_huis.py (simulatie per uur) en uit VARIANTEN/PRIJZEN
hieronder. Pas voor een klant alleen KLANT, PRIJZEN of de AANNAMES in model_huis.py aan
en draai:   python3 build_huis.py && python3 check_huis.py
"""
import json
import subprocess
from pathlib import Path

import charts
import model_huis as m
from opmaak import bouw

HERE = Path(__file__).parent

# Inkoopprijzen uit de centrale prijslijst (rapporten/prijzen/inkoopprijzen.json)
_PRIJSLIJST = json.loads((HERE.parent / "prijzen/inkoopprijzen.json").read_text(encoding="utf-8"))


def inkoop(zoek):
    """Netto prijs per stuk (excl. btw) van het artikel waarvan ref of omschrijving `zoek` bevat."""
    hits = [r for o in _PRIJSLIJST["offertes"] for r in o["regels"] if zoek in r["ref"] or zoek in r["artikel"]]
    assert len(hits) == 1, f"prijslijst: {len(hits)} treffers voor {zoek!r}"
    return hits[0]["netto_per_stuk"]


def bedrag(aantal, zoek):
    from decimal import Decimal, ROUND_HALF_UP
    return float((Decimal(str(inkoop(zoek))) * aantal).quantize(Decimal("0.01"), ROUND_HALF_UP))


KLANT = dict(naam="Standaard huishouden", datum="7 oktober 2026", adviseur="Saldox")

PLATDAK_MONTAGE = next(t["prijs"] for t in _PRIJSLIJST["tarieven"] if "plat dak" in t["artikel"])
UURTARIEF_BEDRADING = next(t["prijs"] for t in _PRIJSLIJST["tarieven"] if t["artikel"].startswith("Uurtarief bedrading"))
TRANSPORT = next(t["prijs"] for t in _PRIJSLIJST["tarieven"] if t["artikel"].startswith("Transport"))
PANEEL_450 = next(t["prijs"] for t in _PRIJSLIJST["losse_prijzen"] if t["artikel"].startswith("Zonnepaneel 450 Wp (huishouden"))

# Pakketten: per pakket de posten (post, excl. btw, btw-tarief, status, groep), de
# modelwaarden (overschrijven AANNAMES in model_huis.py) en de productteksten.
PAKKETTEN = {
    "sofar": dict(
        model=dict(panelen=10, batt_kwh=10.24, batt_bruikbaar=0.90, batt_kw=5.0, rendement=0.90),
        modules=2,  # BTS 5K-modules; bepaalt de tabel "Batterijgrootte en verwarming"
        prijzen=[
            (f"10 zonnepanelen à 450 Wp (10 × €{f'{PANEEL_450:.2f}'.replace('.', ',').removesuffix(',00')})", round(10 * PANEEL_450, 2), 0.00, "Inkoopprijs", "zon"),
            ("Montage zonnepanelen", 800.00, 0.00, "Stelpost", "zon"),
            ("Dakbevestiging en bekabeling", 450.00, 0.00, "Stelpost", "zon"),
            ("Batterijset Sofar BTS 10 kWh (2× BTS 5K) met 3-fase ESI 10 kW hybride omvormer", bedrag(1, "MFQ-023-0106934"), 0.21, "Offerte", "batt"),
            ("Installatie batterij en omvormer", 450.00, 0.21, "Stelpost", "batt"),
            ("Groepenkast: groepen voor zonnepanelen en batterij, aardlek", 300.00, 0.21, "Stelpost", "batt"),
            ("EMS-koppeling Saldox (P1-meter en gateway)", 150.00, 0.21, "Stelpost", "batt"),
        ],
        batterij_kort="Sofar BTS 10 kWh ({bruikbaar} kWh bruikbaar) met een 3-fase ESI 10 kW hybride omvormer",
        btw_bullet="- **Batterij 21%:** levering en installatie van een thuisbatterij vallen expliciet onder 21%. De batterijset wordt als één prijs geleverd en staat daarom volledig op 21%. Vraag de leverancier het omvormerdeel apart te factureren: dat deel kan onder het nultarief vallen.",
        aansluiting="- **Aanname:** de woning heeft een 3-fase aansluiting (3x25 A). Is die 1-fase, dan is een verzwaring nodig of een 1-fase omvormer.",
        uitbreiding="- **Een tweede batterijmodule** levert bij dit verbruik weinig extra op. Een warmtepomp{ev} verandert dat.",
        installatie=[
            "- **Sofar ESI 10K-T1:** 3-fase hybride omvormer, 10 kW, tot 20 kWp zonnepanelen op 3 MPPT's, noodstroom (EPS) op alle drie de fasen, rendement tot 98,2%. Communicatie via RS485, CAN en wifi; het EMS van Saldox leest en stuurt hem uit.",
            "- **Sofar BTS 5K (2×):** LFP-batterij, 5,12 kWh per module, samen 10,24 kWh, bruikbaar ca. 9,2 kWh (90%). Laden en ontladen tot 5 kW. Garantie 10 jaar: 70% capaciteit na 10 jaar of 11,3 MWh doorvoer per module.",
            "- **Uitbreidbaar:** de omvormer kan tot 20 kWp panelen aan; er kunnen later panelen{laad} bij.",
        ],
        schouw_extra=", 3-fase aansluiting",
        checklist_aansluiting="- [ ] 3-fase aansluiting (3x25 A) en ruimte in de meterkast",
        begrip_omvormer="| Hybride omvormer | Omvormer die zonnepanelen én batterij aansluit en bij stroomuitval noodstroom kan leveren. |",
        installatie_omvormer="omvormer en batterij",
        batt_aanname="Batterij {bruikbaar} kWh bruikbaar, 5 kW, rendement 90% heen en terug",
        jaarkosten=("Reservering vervanging omvormer", 75, "na de reservering voor vervanging van de omvormer"),
        batt_oordeel="bij een verbruik van {verbruik} kWh is 10 kWh ruim bemeten",
        label_zon="Zonnepanelen (panelen, montage, bevestiging)",
        label_batt="Batterij (set met omvormer, installatie, groepenkast, EMS)",
        batt_kosten_zin=" De reservering voor de omvormer staat bij de batterij.",
    ),
    "marstek": dict(
        model=dict(panelen=8, wp=460, batt_kwh=5.12, batt_bruikbaar=0.90, batt_kw=2.5, rendement=0.85),
        prijzen=[
            ("8 zonnepanelen A Solar 460 Wp, glas-glas (8 × €69,46)", bedrag(8, "A Solar zonnepaneel 460 Wp"), 0.00, "Inkoopprijs", "zon"),
            ("4 micro-omvormers APsystems DS3, 880 VA (4 × €110,74)", bedrag(4, "MFQ-023-0106911"), 0.00, "Inkoopprijs", "zon"),
            ("8 Y3 AC-buskabels en 8 eindkappen (APsystems)", round(bedrag(8, "MFQ-023-0106912") + bedrag(8, "MFQ-023-0106913"), 2), 0.00, "Inkoopprijs", "zon"),
            ("Monitoring APsystems ECU-B", 67.00, 0.00, "Stelpost", "zon"),
            ("Transport", TRANSPORT, 0.00, "Tarief", "zon"),
            ("Montage zonnepanelen en micro-omvormers", 700.00, 0.00, "Stelpost", "zon"),
            ("Dakbevestiging en bekabeling", 400.00, 0.00, "Stelpost", "zon"),
            ("Thuisbatterij Marstek Venus E 3.0, 5,12 kWh, incl. P1-meter", 990.91, 0.21, "Marktprijs", "batt"),
            ("Eigen groep voor de batterij (2.500 W) en aansluiten", 250.00, 0.21, "Stelpost", "batt"),
            ("EMS-koppeling Saldox (Modbus TCP)", 100.00, 0.21, "Stelpost", "batt"),
        ],
        batterij_kort="Marstek Venus E 3.0 ({bruikbaar} kWh bruikbaar, 2,5 kW); de panelen hebben APsystems-micro-omvormers",
        btw_bullet="- **Batterij 21%:** levering en installatie van een thuisbatterij vallen onder 21%. Panelen, micro-omvormers, bekabeling en montage vallen onder het nultarief.",
        aansluiting="- **Aansluiting:** de micro-omvormers en de Venus E zijn 1-fase; een gewone aansluiting volstaat. De Venus E krijgt een eigen groep, zodat hij met 2.500 W kan laden en ontladen. Op een gewoon stopcontact is het maximaal 800 W.",
        uitbreiding="- **Een tweede Venus E** (tot 3 op één fase) levert bij dit verbruik weinig extra op. Een warmtepomp{ev} verandert dat.",
        installatie=[
            "- **A Solar 460 Wp (8×):** N-type, glas-glas, zwart; 1.762 × 1.134 mm per paneel, samen ca. 16 m² dak.",
            "- **APsystems DS3 (4×):** micro-omvormer voor twee panelen, 880 VA, 2 MPPT's, rendement ca. 97%. Elk paneelpaar werkt apart, dus schaduw op één paneel kost weinig. Monitoring via de APsystems ECU-B.",
            "- **Marstek Venus E 3.0:** LFP-batterij, 5,12 kWh, bruikbaar ca. 4,6 kWh, 2.500 W laden en ontladen op een eigen groep, rendement ca. 85% heen en terug, stand-by ca. 5 W. Meer dan 6.000 cycli, garantie 10 jaar. Het EMS van Saldox stuurt hem via Modbus TCP op de uurprijs.",
            "- **Plaatsing:** op een eigen groep, nooit via een verlengsnoer of stekkerdoos; op een droge, geventileerde plek buiten de vluchtroute. De batterij schakelt zichzelf uit bij stroomuitval van het net.",
            "- **Uitbreidbaar:** later kunnen er panelen met extra micro-omvormers{laad} bij, en tot 3 Venus E's op één fase.",
        ],
        schouw_extra=", ruimte in de groepenkast",
        checklist_aansluiting="- [ ] Ruimte in de groepenkast voor een eigen groep voor de batterij",
        begrip_omvormer="| Micro-omvormer | Kleine omvormer onder de panelen; de APsystems DS3 bedient twee panelen. |\n| AC-gekoppelde batterij | Batterij met een eigen omvormer die op het huisnet wordt aangesloten, los van de zonnepanelen. |",
        installatie_omvormer="micro-omvormers en batterij",
        batt_aanname="Batterij {bruikbaar} kWh bruikbaar, 2,5 kW, rendement 85% heen en terug, stand-by ca. 50 kWh per jaar",
        jaarkosten=("Stand-by batterij en reservering", 40, "na het stand-byverbruik van de batterij en een kleine reservering"),
        batt_oordeel="een batterij van 5 kWh past bij een verbruik van {verbruik} kWh, maar het rendement van 85% en het stand-byverbruik drukken de winst",
        label_zon="Zonnepanelen (panelen, micro-omvormers, montage)",
        label_batt="Batterij (Venus E, eigen groep, EMS)",
        batt_kosten_zin=" Het stand-byverbruik en de reservering staan bij de batterij.",
    ),
}

# opgegeven als bruto prijs incl. btw; de begroting rekent excl. btw
ZAPTEC = next(t["prijs"] for t in _PRIJSLIJST["losse_prijzen"] if t["artikel"].startswith("Zaptec Go 2"))
PRIJZEN_LAADPAAL = [
    ("Zaptec Go 2 laadpaal (22 kW, MID-meter)", ZAPTEC, 0.21, "Opgegeven"),
    ("Installatie laadpaal incl. groep en bekabeling", 580.00, 0.21, "Stelpost"),
]
BATT_FACTOR = (0.7, 1.0, 1.3)  # spreiding batterijopbrengst: prijsverschillen 2025 (×1) tot 2026 (+33%)
OPBRENGST = (861, 917, 1032)   # kWh/kWp: PVGIS oost-west, gemiddeld, zuid
PUBLIEK = (0.45, 0.50, 0.55)   # prijs publiek laden incl. btw
ERE = (0.10, 0.115, 0.13)      # ERE netto per geladen kWh
EV_KWH = 3000                  # thuis geladen per jaar (18.131 km × 20,4 kWh/100 km × 81% thuis)

# Autoprofielen: hoeveel er thuis geladen wordt en waarmee thuisladen wordt vergeleken.
AUTO = {
    "ev": dict(naam="elektrische auto", kwh=EV_KWH, kw=11.0, basis=PUBLIEK, ere=ERE,
               bron="CBS: 18.131 km per jaar, TNO: 20,4 kWh per 100 km, 81% thuis",
               basis_kort="publiek", basis_reeks="publiek laden", basis_label="Publiek laden (gemiddeld)", basis_zin="bij een publieke laadpaal",
               basis_lang="dan publiek laden",
               basis_toelichting="- **Gemiddelde prijzen:** publiek laden verschilt sterk per aanbieder en locatie; reken met de tarieven die de bestuurder nu betaalt."),
    "phev": dict(naam="plug-in hybride", kwh=2000, kw=3.7, basis=(0.50, 0.60, 0.66), ere=ERE,
                 bron="dagelijks geladen: ca. 40 km per werkdag elektrisch, 20 kWh per 100 km",
                 basis_kort="op benzine", basis_reeks="benzine omgerekend", basis_label="Dezelfde kilometers op benzine", basis_zin="als u dezelfde kilometers op benzine rijdt",
                 basis_lang="dan dezelfde kilometers op benzine rijden",
                 basis_toelichting="- **Vergelijking met benzine:** 6 liter per 100 km à €2,00 tegenover 20 kWh per 100 km elektrisch; dat is ca. €0,60 per kWh. Laadt u nu al thuis aan het stopcontact, dan is de winst kleiner."),
}

# Sofar met 4× BTS 5K (20,48 kWh): de set plus 2 extra modules op dezelfde BDU (max. 4 per BDU)
BTS5K = next(t["prijs"] for t in _PRIJSLIJST["losse_prijzen"] if t["artikel"].startswith("Sofar BTS 5K"))
_s = PAKKETTEN["sofar"]
PAKKETTEN["sofar20"] = dict(
    _s,
    model=dict(_s["model"], batt_kwh=20.48, batt_kw=10.0),
    modules=4,
    prijzen=_s["prijzen"][:4] + [
        (f"2 extra batterijmodules Sofar BTS 5K (2 × €{BTS5K:.0f}), samen 20,48 kWh", round(2 * BTS5K, 2), 0.21, "Inkoopprijs", "batt"),
    ] + _s["prijzen"][4:],
    batterij_kort="Sofar BTS 20 kWh (4× BTS 5K, {bruikbaar} kWh bruikbaar) met een 3-fase ESI 10 kW hybride omvormer",
    uitbreiding="- **Batterij op maximum:** met 4 modules is één BDU vol. Meer opslag vraagt een tweede batterijtoren.",
    installatie=[
        _s["installatie"][0],
        "- **Sofar BTS 5K (4×):** LFP-batterij, 5,12 kWh per module, samen 20,48 kWh, bruikbaar ca. 18,4 kWh (90%). Laden en ontladen tot 10 kW, het maximum van de omvormer. Garantie 10 jaar: 70% capaciteit na 10 jaar of 11,3 MWh doorvoer per module.",
        _s["installatie"][2],
    ],
    batt_aanname="Batterij {bruikbaar} kWh bruikbaar, 10 kW, rendement 90% heen en terug",
    batt_oordeel="20 kWh is ruim voor een verbruik van {verbruik} kWh; de twee extra modules leveren vooral extra op bij het laden van de auto",
)

# Batterijgrootte: een Sofar ESI 10K kan 1 tot 6 BTS 5K-modules aan (max. 4 per toren; 5 of 6 met een
# uitbreidingskit). Laadstroom max. 25 A: 2 modules ca. 5 kW, vanaf 4 modules het maximum van 10 kW.
# 40 en 50 kWh: een tweede ESI-set; samen begrensd op ca. 17 kW door een 3x25 A-aansluiting.
BATT_GROOTTES = [  # (label, modules, ESI-sets, uitbreidingskits, kW)
    ("10 kWh", 2, 1, 0, 5.0), ("20 kWh", 4, 1, 0, 10.0), ("30 kWh", 6, 1, 1, 10.0),
    ("40 kWh", 8, 2, 0, 17.0), ("50 kWh", 10, 2, 2, 17.0)]
UITBREIDINGSKIT = 300.00          # stelpost: tweede toren (BDU-sokkel en kabels)
TWEEDE_SET_EXTRA = 450.00 + 300.00  # stelposten: installatie en groep voor de tweede omvormer
VERWARMING = [  # (kolom, toelichting, warmtepomp kWh per jaar, aandeel tapwater)
    ("Gewoon gas", "cv-ketel", 0, 0.0),
    ("Minimaal op gas", "hybride warmtepomp, ca. 1.500 kWh per jaar", 1500, 0.0),
    ("Van het gas af", "volledige warmtepomp met tapwater, ca. 3.500 kWh per jaar", 3500, 0.25)]


def batt_meerkost(modules, sets, kits):
    """Meerkosten excl. btw ten opzichte van één Sofar-set met 2 modules."""
    return (modules - 2 * sets) * BTS5K + kits * UITBREIDINGSKIT + (sets - 1) * (bedrag(1, "MFQ-023-0106934") + TWEEDE_SET_EXTRA)


# Plug-in hybride met 60 km elektrisch bereik: besparing per jaar t.o.v. alles op benzine
PHEV_KM = (15000, 20000, 25000)
PHEV_AANDEEL = (0.2, 0.4, 0.6, 0.8, 1.0)
PHEV = dict(bereik=60, kwh_per_km=0.20, liter_per_km=0.06, benzine=2.00, kw=7.4, ritdagen=300)


VARIANTEN = {
    "met-zaptec-go2": dict(titel="Energieplan huishouden: met laadpaal", laadpaal=True, pakket="sofar20",
                           chip="Energieplan · huishouden · zon, batterij en laadpaal",
                           # opgegeven: huis 5.000 kWh per jaar, plus ca. 1.100 kWh voor de plug-in hybride
                           model=dict(verbruik_kwh=5000),
                           auto=dict(AUTO["phev"], kwh=1100, kw=7.4,
                                     bron="ca. 5.500 km per jaar elektrisch à 20 kWh per 100 km"),
                           meta="huishouden met 5.000 kWh per jaar, plus een plug-in hybride",
                           verbruik_bron="opgegeven; daarbij komt ca. 1.100 kWh voor de plug-in hybride, samen ca. 6.100 kWh"),
    "zonder-laadpaal": dict(titel="Energieplan huishouden: zon en batterij", laadpaal=False, pakket="sofar",
                            chip="Energieplan · huishouden · zon en batterij"),
    "marstek-8-panelen": dict(titel="Energieplan huishouden: 8 panelen en Marstek", laadpaal=False, pakket="marstek",
                              chip="Energieplan · huishouden · 8 panelen en stekkerbatterij"),
}


# ───────────────────────────────────────────── opmaak getallen
def nl(v, dec=0):
    return f"{abs(v):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def eur(v, dec=0):
    return ("−€" if v < 0 else "€") + nl(v, dec)


def eur2(v):
    return eur(v, 2)


def jr(inv, netto):
    return "niet" if netto <= 0 else nl(inv / netto, 1)


def pct(v):
    return f"{v * 100:.0f}%"


# ───────────────────────────────────────────── rekenen
def reken(v):
    laadpaal = v["laadpaal"]
    P = v.get("P") or PAKKETTEN[v["pakket"]]
    A = dict(m.AANNAMES, **P["model"], **v.get("model", {}))
    EVd = v.get("auto") or AUTO["ev"]
    EV_KWH, PUBLIEK, ERE = EVd["kwh"], EVd["basis"], EVd["ere"]
    A["ev_kw"] = EVd["kw"]
    posten = P["prijzen"] + ([p + ("laad",) for p in PRIJZEN_LAADPAAL] if laadpaal else [])
    regels = [(p, ex, b, st, round(ex * (1 + b), 2), g) for p, ex, b, st, g in posten]
    inv_ex = round(sum(r[1] for r in regels), 2)
    inv = round(sum(r[4] for r in regels), 2)
    inv_zon = round(sum(r[4] for r in regels if r[5] == "zon"), 2)
    inv_batt = round(sum(r[4] for r in regels if r[5] == "batt"), 2)
    inv_laad = round(sum(r[4] for r in regels if r[5] == "laad"), 2)

    sc = []
    for k in range(3):
        a = dict(A, opbrengst_kwh_per_kwp=OPBRENGST[k], ev_kwh=EV_KWH if laadpaal else 0,
                 publiek_laden=PUBLIEK[k])
        r = m.besparingen(a)
        zon = round(r["zon"], -1)
        batt = round(r["batterij"] * BATT_FACTOR[k], -1)
        laden = round(r["laden"], -1) if laadpaal else 0
        ere = round(EV_KWH * ERE[k], -1) if laadpaal else 0
        bruto = zon + batt + laden + ere
        sc.append(dict(r=r, zon=zon, batt=batt, laden=laden, ere=ere, bruto=bruto,
                       netto=bruto - P["jaarkosten"][1], jaren=jr(inv, bruto - P["jaarkosten"][1])))
    n = sc[1]["r"]
    a = dict(A, opbrengst_kwh_per_kwp=OPBRENGST[1], ev_kwh=EV_KWH if laadpaal else 0, publiek_laden=PUBLIEK[1])
    vast = m.besparingen(a, "vast")
    p27 = m.besparingen(dict(a, spot_factor=1.15))
    sal = m.besparingen(dict(a, saldering=True))
    sal_vast = m.besparingen(dict(a, saldering=True), "vast")
    extra = {}
    if laadpaal:
        dom = m.simuleer(a, ev_slim=False)
        extra["ev_prijs_dom"] = (dom["netto"] - n["met_beide"]["netto"]) / EV_KWH
    if P.get("modules"):
        huidig = next(g for g in BATT_GROOTTES if g[1] == P["modules"])
        inv_set = inv - batt_meerkost(*huidig[1:4]) * 1.21
        schaal = []
        for g in BATT_GROOTTES:
            inv_g = round(inv_set + batt_meerkost(*g[1:4]) * 1.21, 2)
            cellen = []
            for _, _, wp_kwh, tap in VERWARMING:
                r = m.besparingen(dict(A, opbrengst_kwh_per_kwp=OPBRENGST[1], ev_kwh=EV_KWH if laadpaal else 0,
                                       publiek_laden=PUBLIEK[1], batt_kwh=g[1] * 5.12, batt_kw=g[4],
                                       wp_kwh=wp_kwh, wp_tapwater=tap))
                netto = round(r["zon"], -1) + round(r["batterij"], -1) - P["jaarkosten"][1] * g[2] + (
                    round(r["laden"], -1) + round(EV_KWH * ERE[1], -1) if laadpaal else 0)
                cellen.append(dict(netto=netto, jaren=jr(inv_g, netto), batt=round(r["batterij"], -1)))
            schaal.append(dict(label=g[0], modules=g[1], sets=g[2], kw=g[4], inv=inv_g, cellen=cellen, huidig=g is huidig))
        h = next(x for x in schaal if x["huidig"])
        assert h["cellen"][0]["netto"] == sc[1]["netto"], (h["cellen"][0]["netto"], sc[1]["netto"])
        extra["schaal"] = schaal
    if laadpaal and not v.get("zonder_phev"):
        matrix = []
        for km in PHEV_KM:
            rij = []
            for f in PHEV_AANDEEL:
                e_km = km * f
                kwh = e_km * PHEV["kwh_per_km"]
                r = m.besparingen(dict(A, opbrengst_kwh_per_kwp=OPBRENGST[1], ev_kwh=kwh, ev_kw=PHEV["kw"]))
                benzine = e_km * PHEV["liter_per_km"] * PHEV["benzine"]
                ere = kwh * ERE[1]
                rij.append(dict(km=e_km, kwh=kwh, benzine=benzine, thuis=r["ev_thuis_kosten"], ere=ere,
                                besparing=round(benzine - r["ev_thuis_kosten"] + ere, -1),
                                haalbaar=e_km <= PHEV["bereik"] * PHEV["ritdagen"]))
            matrix.append(rij)
        extra["phev"] = matrix
    montage = next((r for r in regels if r[0].startswith("Montage zonnepanelen")), None)
    # optie plat dak alleen bij gewone montage (niet bij indak)
    extra["inv_plat"] = round(inv - montage[4] + PLATDAK_MONTAGE, 2) if montage else None
    extra["montage_basis"] = montage[1] if montage else PLATDAK_MONTAGE
    return dict(EV=EVd, A=A, P=P, regels=regels, inv_ex=inv_ex, inv=inv, inv_zon=inv_zon, inv_batt=inv_batt, inv_laad=inv_laad,
                sc=sc, n=n, vast=vast, p27=p27, sal=sal, sal_vast=sal_vast, **extra)


# ───────────────────────────────────────────── tekst
def phev_tekst(R):
    M = R["phev"]
    kop = " | ".join(f"{pct(f)} elektrisch" for f in PHEV_AANDEEL)
    rijen = []
    for km, rij in zip(PHEV_KM, M):
        cel = " | ".join(eur(c["besparing"]) + ("" if c["haalbaar"] else "*") for c in rij)
        rijen.append(f"| {nl(km)} km | {cel} |")
    grens = PHEV["bereik"] * PHEV["ritdagen"]
    c = M[0][2]  # voorbeeld: 15.000 km, 60% elektrisch
    per_km = (c["benzine"] - c["thuis"] + c["ere"]) / c["km"]
    return f"""## Elektrisch rijden met een plug-in hybride

Hoe meer kilometers u elektrisch rijdt, hoe meer u bespaart. Voor een plug-in hybride met {PHEV['bereik']} km elektrisch bereik: de besparing per jaar ten opzichte van dezelfde kilometers op benzine, na de kosten van thuis laden en inclusief de ERE-vergoeding.

| Kilometers per jaar | {kop} |
| --- | --- | --- | --- | --- | --- |
""" + "\n".join(rijen) + f"""

- **Per elektrische kilometer** bespaart u ca. {eur(per_km, 2)}: benzine kost ca. {eur(PHEV['liter_per_km'] * PHEV['benzine'], 2)} per km, thuis laden met zon en batterij ca. {eur(c['thuis'] / c['km'], 2)}, en de ERE-vergoeding levert ca. {eur(c['ere'] / c['km'], 2)} op.
- **Voorbeeld:** bij {nl(PHEV_KM[0])} km per jaar en {pct(PHEV_AANDEEL[2])} elektrisch laadt u ca. {nl(round(c['kwh'], -1))} kWh per jaar thuis en bespaart u {eur(c['besparing'])}.
- **\\* Alleen met extra laden:** met {PHEV['bereik']} km bereik en één keer per dag thuis laden rijdt u op {PHEV['ritdagen']} ritdagen hooguit ca. {nl(grens)} km per jaar elektrisch. Meer kan alleen als u ook op het werk of onderweg laadt.
- **Aannames:** {nl(PHEV['kwh_per_km'] * 100)} kWh per 100 km elektrisch (incl. laadverlies), {nl(PHEV['liter_per_km'] * 100)} liter per 100 km op benzine à {eur(PHEV['benzine'], 2)}, laden met {nl(PHEV['kw'], 1)} kW op de goedkoopste uren. De ERE-vergoeding is {eur(ERE[1], 3)} per kWh (normaal).
"""


def schaal_tekst(R, lp):
    schaal = R["schaal"]
    kop = " | ".join(k for k, _, _, _ in VERWARMING)
    rijen = []
    for x in schaal:
        naam = f"**{x['label']} (dit pakket)**" if x["huidig"] else x["label"]
        cel = " | ".join(f"{eur(c['netto'])} · {c['jaren']} jaar" for c in x["cellen"])
        rijen.append(f"| {naam} | {eur2(x['inv'])} | {cel} |")
    def jaren(c):
        return float(c["jaren"].replace(",", "."))
    snel = {min(schaal, key=lambda x: jaren(x["cellen"][k]))["label"] for k in range(len(VERWARMING))}
    meest = {max(schaal, key=lambda x: x["cellen"][k]["netto"])["label"] for k in range(len(VERWARMING))}
    klein, groot = schaal[0], schaal[-1]
    winst = [groot["cellen"][k]["netto"] - klein["cellen"][k]["netto"] for k in range(len(VERWARMING))]
    if len(snel) == 1 and len(meest) == 1:
        advies = (f"in alle drie de situaties is {snel.pop()} het snelst terugverdiend. {meest.pop()} spaart het meest, "
                  f"maar {eur(min(winst))} tot {eur(max(winst))} per jaar meer dan {klein['label']} weegt niet op tegen "
                  f"{eur2(groot['inv'] - klein['inv'])} extra investering")
    else:
        advies = "; ".join(
            f"{kol.lower()}: {min(schaal, key=lambda x: jaren(x['cellen'][k]))['label']} het snelst terugverdiend"
            for k, (kol, _, _, _) in enumerate(VERWARMING))
    h = next(x for x in schaal if x["huidig"])
    van = h["cellen"][0]["batt"]
    tot = h["cellen"][2]["batt"]
    return f"""## Batterijgrootte en verwarming

Een grotere batterij spaart meer, maar elke extra kWh levert minder op dan de vorige. Met een warmtepomp verbruikt u meer stroom, vooral in de winter; dan verdient een grotere batterij meer. Per batterijgrootte: de netto besparing van het hele pakket per jaar (normaal scenario) en de terugverdientijd.

| Batterij | Pakket incl. btw | {kop} |
| --- | --- | --- | --- | --- |
""" + "\n".join(rijen) + f"""

- **Advies:** {advies}.
- **Warmtepomp:** bij dit pakket levert de batterij met gewoon gas {eur(van)} per jaar op, en zonder gas {eur(tot)}. De warmtepomp zelf zit niet in de investering, en de besparing op gas telt hier niet mee.
- **Verwarming, aannames:** {'; '.join(f'{k.lower()}: {t}' for k, t, _, _ in VERWARMING)}. Het warmtepompverbruik volgt de buitentemperatuur per uur (KNMI Eindhoven 2025).
- **Techniek:** 10 kWh is 2 BTS 5K-modules (laden tot 5 kW), 20 kWh 4, 30 kWh 6 (tot 10 kW). Tot 30 kWh volstaat één Sofar ESI 10K (maximaal 6 modules; vanaf 5 modules een tweede toren met uitbreidingskit, stelpost {eur2(UITBREIDINGSKIT)}). Voor 40 en 50 kWh (8 en 10 modules) is een tweede omvormerset nodig; samen laden en ontladen ze met ca. 17 kW, de grens van een 3x25 A-aansluiting.
- **Prijzen:** extra modules à {eur2(BTS5K)} excl. btw; een tweede set kost {eur2(bedrag(1, 'MFQ-023-0106934'))} plus {eur2(TWEEDE_SET_EXTRA)} installatie en groep (stelpost), en {eur(R['P']['jaarkosten'][1])} per jaar extra reservering voor de omvormer.
"""


def markdown_tekst(v, R):
    lp = v["laadpaal"]
    A, P, EVd = R["A"], R["P"], R["EV"]
    EV_KWH, PUBLIEK, ERE = EVd["kwh"], EVd["basis"], EVd["ere"]
    RESERVERING = P["jaarkosten"][1]
    sc, n = R["sc"], R["n"]
    N = sc[1]
    kwp = A["panelen"] * A["wp"] / 1000
    zv_pv, zv_b = n["met_pv"]["zelfverbruik"], n["met_beide"]["zelfverbruik"]
    batt_bruikbaar = A["batt_kwh"] * A["batt_bruikbaar"]
    gb = not A["batt_kwh"]  # pakket zonder batterij
    zon_n, batt_n = N["zon"], N["batt"]
    j_zon = jr(R["inv_zon"], zon_n - (RESERVERING if gb else 0))
    j_batt = None if gb else jr(R["inv_batt"], batt_n - RESERVERING)
    vast_netto = round(R["vast"]["zon"], -1) + round(R["vast"]["batterij"], -1) - RESERVERING + (
        round(R["vast"]["laden"], -1) + N["ere"] if lp else 0)
    p27_netto = round(R["p27"]["zon"], -1) + round(R["p27"]["batterij"], -1) - RESERVERING + (
        round(R["p27"]["laden"], -1) + N["ere"] if lp else 0)

    def netto_van(r, ere=N["ere"]):
        return round(r["zon"], -1) + round(r["batterij"], -1) - RESERVERING + (round(r["laden"], -1) + ere if lp else 0)
    sal, sal_vast = R["sal"], R["sal_vast"]
    sal_netto, sal_vast_netto = netto_van(sal), netto_van(sal_vast)
    zonder_netto = netto_van(n)
    assert zonder_netto == N["netto"], (zonder_netto, N["netto"])
    verlies_zon = round(sal["zon"], -1) - round(n["zon"], -1)
    gesaldeerd = min(sal["met_beide"]["export_kwh"], sal["met_beide"]["import_kwh"])
    batt_rel_met = 0 if gb else round(sal["batterij"], -1) / (round(sal["zon"], -1) + round(sal["batterij"], -1))
    batt_rel_zonder = 0 if gb else round(n["batterij"], -1) / (round(n["zon"], -1) + round(n["batterij"], -1))

    platdak_bullet = "" if R["montage_basis"] == PLATDAK_MONTAGE else (
        f"- **Optie plat dak:** de montage kost bij een plat dak vast {eur2(PLATDAK_MONTAGE)} (0% btw) in plaats van "
        f"{eur2(R['montage_basis'])}. Het pakket kost dan {eur2(R['inv_plat'])} incl. btw en is normaal in ca. "
        f"{jr(R['inv_plat'], N['netto'])} jaar terugverdiend.")
    t = []
    t.append(f"# {v['titel']}\n\n{KLANT['datum']} · {KLANT['adviseur']} · " + (v.get("meta") or f"template voor een {KLANT['naam'].lower()}") + "\n")

    # 1 Samenvatting
    t.append(f"""## Samenvatting

Het pakket kost {eur2(R['inv'])} incl. btw{v.get('prijs_noot', '') + (',' if v.get('prijs_noot') else '')} en levert na de jaarlijkse kosten netto {eur(sc[0]['netto'])} tot {eur(sc[2]['netto'])} per jaar op; normaal is het in ca. {N['jaren']} jaar terugverdiend ({sc[2]['jaren']} tot {sc[0]['jaren']} jaar).""" + (
        f" Dat is met een dynamisch contract; zonder batterij levert een vast contract meer op: ca. {eur(vast_netto)} per jaar, terugverdiend in ca. {jr(R['inv'], vast_netto)} jaar."
        if gb and vast_netto > N['netto'] else "") + f"""

- **Zonnestroom:** {A['panelen']} panelen van {A['wp']} Wp ({nl(kwp, 1)} kWp), ca. {nl(round(n['met_pv']['pv_kwh'], -1))} kWh per jaar. """ + (
        f"""U gebruikt daarvan ca. {pct(zv_pv)} direct zelf.
- **Omvormers:** {P['batterij_kort']}.
- **Stroomcontract:** dynamisch of vast; zie *Stroomcontract en prijzen*.
""" if gb else f"""Zonder batterij gebruikt u {pct(zv_pv)} zelf, met batterij {pct(zv_b)}.
- **Thuisbatterij:** {P['batterij_kort'].format(bruikbaar=nl(batt_bruikbaar, 1))}. Laadt goedkoop van het net en met zonnestroom, en levert op dure uren.
- **Stroomcontract:** dynamisch voor afname en teruglevering; het EMS van Saldox stuurt batterij{' en laadpaal' if lp else ''} op de uurprijs.
""") + (f"""- **Laadpaal:** Zaptec Go 2 voor eigen gebruik, slim laden op goedkope uren. Thuis laden kost ca. {eur(n['ev_prijs_thuis'], 2)} per kWh tegen ca. {eur(PUBLIEK[1], 2)} {EVd['basis_kort']}, plus ERE-vergoeding.
""" if lp else "") + (f"""- **Zonnepanelen** zijn normaal in ca. {j_zon} jaar terugverdiend. Een batterij kan later worden toegevoegd.
- **Btw:** 0% op zonnepanelen, {P.get('omvormer_woord', 'micro-omvormers')} en montage{'; 21% op de laadpaal' if lp else ''}.
""" if gb else f"""- **Zonnepanelen** verdienen zich het snelst terug (ca. {j_zon} jaar); de batterij vooral via de prijsverschillen op een dynamisch contract.
- **Btw:** 0% op zonnepanelen, omvormer en montage; 21% op de batterij{' en de laadpaal' if lp else ''}.
"""))

    # 2 Begroting
    rows = "\n".join(f"| {p} | {eur2(ex)} | {int(b * 100)}% | {eur2(inc)} | {st} |" for p, ex, b, st, inc, _ in R["regels"])
    t.append(f"""## Begroting

Het pakket kost {eur2(R['inv_ex'])} excl. btw en {eur2(R['inv'])} incl. btw{v.get('prijs_noot', '')}. Op zonnepanelen geldt het nultarief{'; de laadpaal valt onder 21%' if gb and lp else '' if gb else '; de batterijset valt onder 21%'}.

| Post | Excl. btw | Btw | Incl. btw | Status |
| --- | --- | --- | --- | --- |
{rows}
| **Totaal** | **{eur2(R['inv_ex'])}** | | **{eur2(R['inv'])}** | |

<!-- FIG:begroting -->

- **Nultarief:** de Belastingdienst rekent 0% btw op levering en installatie van zonnepanelen op of bij een woning, inclusief omvormer, bekabeling, montagemateriaal en aanpassingen in de meterkast voor de panelen.
{P['btw_bullet']}
{platdak_bullet}
- **Stelposten** zijn inschattingen voor een standaard woning. Vervang ze door de offerte van de installateur.
{P['aansluiting']}
""")

    # 3 Opbrengst per jaar
    wv = [("Zon", N["zon"]), ("Batterij", N["batt"])] + ([("Thuis laden", N["laden"]), ("ERE", N["ere"])] if lp else [])
    t.append(f"""## Wat het per jaar oplevert

Normaal levert het pakket {eur(N['bruto'])} per jaar op; {P['jaarkosten'][2]} blijft {eur(N['netto'])} over.

| Per jaar | Pessimistisch | Normaal | Optimistisch |
| --- | --- | --- | --- |
| Zon (minder stroom inkopen, teruglevering) | {eur(sc[0]['zon'])} | {eur(sc[1]['zon'])} | {eur(sc[2]['zon'])} |
""" + ("" if gb else f"""| Batterij (slim laden en ontladen) | {eur(sc[0]['batt'])} | {eur(sc[1]['batt'])} | {eur(sc[2]['batt'])} |
""") + (f"""| Thuis laden in plaats van {EVd['basis_kort']} | {eur(sc[0]['laden'])} | {eur(sc[1]['laden'])} | {eur(sc[2]['laden'])} |
| ERE-vergoeding laadpaal | {eur(sc[0]['ere'])} | {eur(sc[1]['ere'])} | {eur(sc[2]['ere'])} |
""" if lp else "") + f"""| **Bruto per jaar** | **{eur(sc[0]['bruto'])}** | **{eur(sc[1]['bruto'])}** | **{eur(sc[2]['bruto'])}** |
| {P['jaarkosten'][0]} | −{eur(RESERVERING)} | −{eur(RESERVERING)} | −{eur(RESERVERING)} |
| **Netto per jaar** | **{eur(sc[0]['netto'])}** | **{eur(sc[1]['netto'])}** | **{eur(sc[2]['netto'])}** |

<!-- FIG:waterval -->

**Hoe dit is berekend.** Saldox simuleert elk uur van een jaar met de echte uurprijzen van 2025 (EPEX day-ahead Nederland) en het echte zonneprofiel van Nederland.""" + ("" if gb else """ Het EMS zet de batterij in zoals in de praktijk: met de day-ahead prijzen, die een dag vooruit bekend zijn.""") + f"""

- **Pessimistisch / normaal / optimistisch:** opbrengst {OPBRENGST[0]} / {nl(OPBRENGST[1])} / {nl(OPBRENGST[2])} kWh per kWp ({v.get('opbrengst_bron') or 'PVGIS: oost-west, gemiddeld, zuid'})""" + ("" if gb else """; batterij ×0,7 / ×1 / ×1,3 (in 2026 waren de prijsverschillen binnen een dag ca. 33% groter dan in 2025)""") + (f"""; {EVd['basis_reeks']} {eur(PUBLIEK[0], 2)} / {eur(PUBLIEK[1], 2)} / {eur(PUBLIEK[2], 2)} per kWh; ERE {eur(ERE[0], 2)} / {eur(ERE[1], 3)} / {eur(ERE[2], 2)} per kWh.""" if lp else ".") + f"""
- **Stroomprijs:** uurprijs plus opslag van de leverancier (ca. €0,02 per kWh incl. btw), plus btw en energiebelasting ({eur(A['eb_incl'], 4)} per kWh incl. btw in 2026). Teruglevering tegen de uurprijs, zonder terugleverkosten; bij een negatieve prijs zet het EMS de teruglevering stop.
- **Verbruik:** {nl(A['verbruik_kwh'])} kWh per jaar ({v.get('verbruik_bron') or 'Milieu Centraal: gemiddeld 2.430 kWh, 2 personen ca. 2.550 kWh'}) met een standaard dagprofiel: ochtend- en avondpiek, in de winter hoger.""" + (f"""
- **{EVd['naam'][0].upper() + EVd['naam'][1:]}:** {nl(EV_KWH)} kWh per jaar thuis geladen ({EVd['bron']}).""" if lp else "") + "\n")

    # 4 Terugverdientijd
    laadpaal_zin = EVd.get("laadpaal_zin") or (
        f"verdient zich het snelst terug, omdat thuis laden veel goedkoper is {EVd['basis_lang']}. Laadt u nu al thuis aan een gewone "
        f"laadpaal, dan is de winst kleiner: dan bespaart slim laden ca. {eur((R['ev_prijs_dom'] - n['ev_prijs_thuis']) * EV_KWH)} per jaar, "
        "plus de ERE-vergoeding.") if lp else ""
    t.append(f"""## Terugverdientijd

Het pakket van {eur2(R['inv'])} is normaal in ca. {N['jaren']} jaar terugverdiend; pessimistisch in {sc[0]['jaren']} jaar en optimistisch in {sc[2]['jaren']} jaar.

<!-- FIG:kasstroom -->

| Onderdeel | Investering incl. btw | Netto per jaar (normaal) | Terugverdientijd (normaal) |
| --- | --- | --- | --- |
| {P['label_zon']} | {eur2(R['inv_zon'])} | {eur(zon_n - (RESERVERING if gb else 0))} | {j_zon} jaar |
""" + ("" if gb else f"""| {P['label_batt']} | {eur2(R['inv_batt'])} | {eur(batt_n - RESERVERING)} | {j_batt} jaar |
""") + (f"""| Laadpaal (Zaptec Go 2 en installatie) | {eur2(R['inv_laad'])} | {eur(N['laden'] + N['ere'])} | {jr(R['inv_laad'], N['laden'] + N['ere'])} jaar |
""" if lp else "") + f"""| **Totaal** | **{eur2(R['inv'])}** | **{eur(N['netto'])}** | **{N['jaren']} jaar** |

<!-- FIG:payback -->

- **Zonnepanelen** verdienen zich snel terug, ook zonder saldering: het grootste deel van de waarde zit in de stroom die u zelf gebruikt.
""" + (f"""- **{P['jaarkosten'][0]}:** {eur(RESERVERING)} per jaar, verrekend bij de zonnepanelen.
""" if gb else f"""- **De batterij** verdient minder dan de panelen: {P['batt_oordeel'].format(verbruik=nl(A['verbruik_kwh']))}. Hij verdient sneller bij een groter verbruik (warmtepomp{', elektrische auto' if not lp else ''}) en bij grotere prijsverschillen.{P['batt_kosten_zin']}
""") + (f"""- **De laadpaal** {laadpaal_zin}
""" if lp else ""))

    if R.get("schaal"):
        t.append(schaal_tekst(R, lp))
    if v.get("waarom"):
        t.append(v["waarom"])

    # 5 Zelfverbruik
    if gb:
        t.append(f"""## Zonnestroom zelf gebruiken

Overdag is er weinig verbruik in huis, dus een groot deel van de zonnestroom gaat terug het net op. U gebruikt ca. {pct(zv_pv)} van de zonnestroom direct zelf.

| | Per jaar |
| --- | --- |
| Opwek | {nl(round(n['met_pv']['pv_kwh'], -1))} kWh |
| Zelf gebruikt | {pct(zv_pv)} |
| Teruggeleverd | {nl(round(n['met_pv']['export_kwh'], -1))} kWh |
| Ingekocht van het net | {nl(round(n['met_pv']['import_kwh'], -1))} kWh |

- **Teruglevering is weinig waard:** zonder saldering krijgt u bij een dynamisch contract de uurprijs, en die is laag als de zon schijnt (in 2025 gemiddeld ca. €0,05 per kWh tijdens zonne-uren).
- **Meer zelf gebruiken:** zet de vaatwasser, wasmachine en droger aan als de zon schijnt.
{P['uitbreiding'].format(ev=' of elektrische auto' if not lp else '')}
""")
    else:
        t.append(f"""## Zonnestroom zelf gebruiken

Overdag is er weinig verbruik in huis, dus een groot deel van de zonnestroom gaat zonder batterij terug het net op. Met de batterij gebruikt u {pct(zv_b)} van de zonnestroom zelf in plaats van {pct(zv_pv)}.

| | Zonder batterij | Met batterij |
| --- | --- | --- |
| Opwek per jaar | {nl(round(n['met_pv']['pv_kwh'], -1))} kWh | {nl(round(n['met_beide']['pv_kwh'], -1))} kWh |
| Zelf gebruikt | {pct(zv_pv)} | {pct(zv_b)} |
| Teruggeleverd | {nl(round(n['met_pv']['export_kwh'], -1))} kWh | {nl(round(n['met_beide']['export_kwh'], -1))} kWh |
| Ingekocht van het net | {nl(round(n['met_pv']['import_kwh'], -1))} kWh | {nl(round(n['met_beide']['import_kwh'], -1))} kWh |

- **Teruglevering is weinig waard:** zonder saldering krijgt u bij een dynamisch contract de uurprijs, en die is laag als de zon schijnt (in 2025 gemiddeld ca. €0,05 per kWh tijdens zonne-uren).
- **De batterij laadt ook van het net:** op goedkope uren 's nachts of midden op de dag, en levert op dure uren in de ochtend en avond. Daardoor stijgt de inkoop van het net soms, terwijl de kosten dalen.
{P['uitbreiding'].format(ev=' of elektrische auto' if not lp else '')}
""")

    # 6 Laadpaal (alleen variant A)
    if lp:
        t.append(f"""## Laden met de Zaptec Go 2

Thuis slim laden kost ca. {eur(n['ev_prijs_thuis'], 2)} per kWh, tegen ca. {eur(PUBLIEK[1], 2)} {EVd['basis_zin']}. Bij {nl(EV_KWH)} kWh per jaar scheelt dat ca. {eur(N['laden'])}, plus ca. {eur(N['ere'])} ERE-vergoeding.

| | Per kWh | Per jaar ({nl(EV_KWH)} kWh) |
| --- | --- | --- |
| {EVd['basis_label']} | {eur(PUBLIEK[1], 2)} | {eur(PUBLIEK[1] * EV_KWH)} |
| Thuis laden, direct vanaf 18:00 | {eur(R['ev_prijs_dom'], 2)} | {eur(R['ev_prijs_dom'] * EV_KWH)} |
| Thuis laden, slim op goedkope uren | {eur(n['ev_prijs_thuis'], 2)} | {eur(n['ev_prijs_thuis'] * EV_KWH)} |
| ERE-vergoeding (netto) | −{eur(ERE[1], 3)} | −{eur(N['ere'])} |

- **Zaptec Go 2:** tot 22 kW (3-fase, 32 A) of 7,4 kW (1-fase), met ingebouwde MID-gecertificeerde meter, 4G, OCPP en dynamische load balancing via de P1-meter. Bidirectioneel voorbereid (V2G).
- **Slim laden:** het EMS van Saldox laadt de auto op de goedkoopste uren dat hij thuis is, en in het weekend zoveel mogelijk met zonnestroom.
- **ERE:** sinds 1 januari 2026 levert elke thuis geladen kWh ERE's op. Voorwaarden: MID-meter in de laadpaal, gekoppeld aan uw aansluiting, en een inboekdienstverlener (één per jaar). Netto ca. €0,07 tot 0,15 per kWh, gemiddeld rond €0,12. De opbrengst kan schommelen.
{EVd['basis_toelichting']}
""")

    if R.get("phev"):
        t.append(phev_tekst(R))

    # 7 Contract en prijzen
    t.append(f"""## Stroomcontract en prijzen

""" + (f"""Met een dynamisch contract levert het pakket normaal {eur(N['netto'])} per jaar op, met een vast contract {eur(vast_netto)} ({jr(R['inv'], vast_netto)} jaar).""" + (
        " Zonder batterij is een vast contract hier gunstiger: teruggeleverde stroom krijgt dan een vaste vergoeding in plaats van de lage uurprijs op zonnige uren." if vast_netto > N['netto'] else "") if gb else f"""Het pakket werkt het best met een dynamisch contract: alleen dan kan de batterij goedkoop laden en duur leveren. Met een vast contract wordt het normale netto {eur(vast_netto)} per jaar ({jr(R['inv'], vast_netto)} jaar).""") + f"""

| Contract | Afname | Teruglevering |
| --- | --- | --- |
| Dynamisch | Uurprijs plus opslag, btw en energiebelasting | Uurprijs, bij veel leveranciers zonder terugleverkosten |
| Vast | Vaste prijs, ca. €0,28 per kWh incl. btw | Vergoeding ca. €0,10 min terugleverkosten €0,045 tot 0,065 |

| Per jaar, normaal scenario | Dynamisch{' (advies)' if N['netto'] >= vast_netto else ''} | Vast{' (advies)' if vast_netto > N['netto'] else ''} |
| --- | --- | --- |
| Zon per jaar | {eur(round(n['zon'], -1))} | {eur(round(R['vast']['zon'], -1))} |
""" + ("" if gb else f"""| Batterij per jaar | {eur(round(n['batterij'], -1))} | {eur(round(R['vast']['batterij'], -1))} |
""") + f"""| Netto per jaar (normaal) | {eur(N['netto'])} | {eur(vast_netto)} |
| Terugverdientijd (normaal) | {N['jaren']} jaar | {jr(R['inv'], vast_netto)} jaar |

- **Einde saldering per 1 januari 2027:** al verwerkt; dit plan rekent zonder saldering (zie *Met en zonder saldering*). Bij een vast contract moet de leverancier tot 2030 ten minste 50% van de kale leveringsprijs vergoeden; terugleverkosten mogen alleen de werkelijke kosten dekken en staan vanaf 2027 per kWh op de factuur.
- **Prijzen 2027:** door de oorlog met Iran ligt de groothandelsprijs voor stroom in 2027 op de termijnmarkt ca. 15% hoger dan in 2026. Dan wordt het normale netto ca. {eur(p27_netto)} per jaar ({jr(R['inv'], p27_netto)} jaar).
- **Energiebelasting 2027:** stroom daalt naar €0,1065 per kWh incl. btw.
""")

    # 7b Saldering
    laad_rij = (f"| Thuis laden en ERE | {eur(round(sal['laden'], -1) + N['ere'])} | {eur(round(n['laden'], -1) + N['ere'])} |\n"
                if lp else "")
    laad_bullet = ("- **Thuis laden:** met saldering is zonnestroom die in de auto gaat al de volle kWh-prijs waard; "
                   "zonder saldering levert laden met eigen zonnestroom juist extra op.\n" if lp else "")
    t.append(f"""## Met en zonder saldering

Tot 1 januari 2027 mag u teruggeleverde stroom wegstrepen tegen stroom die u afneemt; daarna niet meer. Dit plan rekent met de situatie vanaf 2027. Met saldering zou het pakket normaal netto {eur(sal_netto)} per jaar opleveren, zonder {eur(zonder_netto)}.

| Dynamisch contract, normaal scenario | Met saldering (tot 2027) | Zonder saldering (vanaf 2027) |
| --- | --- | --- |
| Zon per jaar | {eur(round(sal['zon'], -1))} | {eur(round(n['zon'], -1))} |
""" + ("" if gb else f"""| Batterij per jaar | {eur(round(sal['batterij'], -1))} | {eur(round(n['batterij'], -1))} |
""") + f"""{laad_rij}| Jaarlijkse kosten | −{eur(RESERVERING)} | −{eur(RESERVERING)} |
| **Netto per jaar** | **{eur(sal_netto)}** | **{eur(zonder_netto)}** |
| Terugverdientijd | {jr(R['inv'], sal_netto)} jaar | {jr(R['inv'], zonder_netto)} jaar |
| Netto per jaar bij een vast contract | {eur(sal_vast_netto)} | {eur(vast_netto)} |

- **Wat saldering doet:** met saldering levert elke teruggeleverde kWh, tot uw jaarverbruik, ook de energiebelasting van {eur(A['eb_incl'], 4)} per kWh op (bij een vast contract de volle kWh-prijs). Hier gaat het om ca. {nl(round(gesaldeerd, -1))} kWh per jaar.
- **Zonnepanelen leveren minder op:** zonder saldering ca. {eur(verlies_zon)} per jaar minder. Daarom telt zelf gebruiken vanaf 2027 zwaarder.
""" + ("""- **Een batterij wordt interessanter:** zonder saldering levert teruggeleverde zonnestroom bijna niets op; een batterij vangt die op en kan later worden toegevoegd.""" if gb else f"""- **De batterij wordt belangrijker:** zonder saldering komt {pct(batt_rel_zonder)} van de opbrengst van zon en batterij uit de batterij, met saldering {pct(batt_rel_met)}. De batterij vangt de zonnestroom op die anders bijna niets oplevert.""") + f"""
{laad_bullet}- **Dit plan is niet afhankelijk van saldering:** de terugverdientijd van {jr(R['inv'], zonder_netto)} jaar geldt voor de regels vanaf 2027.
""")

    # 8 Installatie en veiligheid
    t.append(f"""## Installatie en veiligheid

{P.get("gb_install_lede", "De installatie is in één dag klaar; de micro-omvormers komen onder de panelen.") if gb else "De installatie is in één tot twee dagen klaar; de batterij hoort op een droge, vorstvrije plek met ruimte voor ventilatie."}

{chr(10).join(P['installatie']).format(laad=' of een laadpaal' if not lp else '')}
""" + (P.get("gb_veiligheid", """- **Veiligheid:** de installatie moet voldoen aan NEN 1010. Micro-omvormers zetten de stroom al onder de panelen om, dus er loopt geen hoge gelijkspanning door het huis. Meld de zonnepanelen bij de opstalverzekeraar.""") if gb else """- **Veiligheid:** PGS 37-1 geldt niet voor thuisbatterijen; ook de nieuwe batterijregels van 2028 zonderen thuisbatterijen uit. De installatie moet voldoen aan NEN 1010. Laat een erkende installateur installeren en meld de batterij bij de opstalverzekeraar.""") + f"""
- **Aanmelden:** meld de zonnepanelen{'' if gb else ' en de batterij'} bij de netbeheerder via energieleveren.nl.
""")

    # 9 Planning
    t.append(f"""## Planning

Van akkoord tot werkend systeem duurt het ca. 4 tot 6 weken.

| Week | Wat |
| --- | --- |
| 1 | Schouw: dak, meterkast{'' if gb else ', plek batterij'}{' en laadpaal' if lp else ''}{P['schouw_extra']} |
| 2 tot 3 | Bestellen en leveren; dynamisch contract regelen |
| 4 | Installatie panelen, {P['installatie_omvormer']}{', laadpaal' if lp else ''} ({'1 dag' if gb and not lp else '1 tot 2 dagen'}) |
| 4 tot 5 | Aanmelden energieleveren.nl, {'monitoring instellen' if gb else 'EMS koppelen'}{', ERE-inboekdienst kiezen' if lp else ''}, oplevering en uitleg |
""")

    # 10 Aannames
    t.append(f"""## Aannames en te bevestigen

De cijfers gelden voor een standaard huishouden; vervang de aannames door de gegevens van de klant voordat het advies definitief is.

**Te bevestigen bij de klant**

- [ ] Jaarverbruik en verbruiksprofiel (slimme meter){'; aantal kilometers en huidige laadkosten van de auto' if lp else ''}
- [ ] Dak: plat of schuin (plat dak: montage vast {eur(PLATDAK_MONTAGE)}), oriëntatie, hellingshoek, schaduw en ruimte voor {A['panelen']} panelen ({v.get('opstelling') or f"ca. {A['panelen'] * 2} m²"})
{P['checklist_aansluiting']}
""" + ("" if gb else """- [ ] Plek voor de batterij: droog, vorstvrij, bereikbaar
""") + f"""- [ ] Stroomcontract: {'dynamisch of vast' if gb else 'dynamisch voor afname en teruglevering'}
- [ ] Offerte installateur voor de stelposten

**Aannames**

- Verbruik {nl(A['verbruik_kwh'])} kWh per jaar; opbrengst {nl(OPBRENGST[1])} kWh per kWp
- Uurprijzen en zonneprofiel van 2025; opslag dynamisch contract ca. €0,02 per kWh incl. btw; energiebelasting 2026
""" + ("" if gb else f"""- {P['batt_aanname'].format(bruikbaar=nl(batt_bruikbaar, 1))}
""") + f"""- {P['jaarkosten'][0]} €{RESERVERING} per jaar""" + (f"""
- {EVd['naam'][0].upper() + EVd['naam'][1:]} {nl(EV_KWH)} kWh per jaar thuis; {EVd['basis_reeks']} {eur(PUBLIEK[1], 2)} per kWh; ERE {eur(ERE[1], 3)} per kWh netto""" if lp else "") + "\n")

    # 11 Begrippen
    t.append("""## Begrippen

De technische termen in dit advies, in gewone taal.

| Begrip | Uitleg |
| --- | --- |
| Dynamisch contract | Stroomcontract met een prijs die elk uur verandert, voor afname en teruglevering. |
| EMS | Energiemanagementsysteem: de software van Saldox die batterij""" + (", laadpaal" if lp else "") + """ en omvormer op de uurprijs stuurt. |
| ERE | Emissiereductie-eenheid: vergoeding voor stroom die in een elektrische auto wordt geladen, via een inboekdienstverlener. |
""" + P["begrip_omvormer"] + """
| kWh en kWp | kWh is een hoeveelheid energie; kWp is het piekvermogen van zonnepanelen. |
| LFP | Lithium-ijzerfosfaat: veilige, lang meegaande batterijchemie. |
| MID-meter | Geijkte kWh-meter; nodig voor de ERE-vergoeding. |
| Nultarief | 0% btw op zonnepanelen en hun installatie bij woningen. |
| Saldering | Wegstrepen van teruggeleverde tegen afgenomen stroom; stopt per 1 januari 2027. |
| Stelpost | Geschat bedrag voor een post waarvan de exacte prijs nog niet bekend is. |
| Zelfverbruik | Het deel van de zonnestroom dat u zelf gebruikt in plaats van terug te leveren. |
""")
    if gb:  # zonder batterij: geen EMS en geen batterijchemie
        t[-1] = "\n".join(r for r in t[-1].split("\n") if not r.startswith(("| EMS", "| LFP")))
    if gb and not lp:
        t[-1] = "\n".join(r for r in t[-1].split("\n") if not r.startswith(("| ERE", "| MID-meter")))
    return "\n".join(t)


HEADLINES = {
    "Samenvatting": "Wat het kost, en wat het u oplevert.",
    "Begroting": "Elke post op een rij.",
    "Wat het per jaar oplevert": "Uur voor uur doorgerekend.",
    "Terugverdientijd": "Zonnepanelen eerst, de batterij doet het rustiger aan.",
    "Batterijgrootte en verwarming": "Groter is niet altijd beter.",
    "Waarom dit pakket": "Het pakket dat over 15 jaar het meeste oplevert.",
    "Zonnestroom zelf gebruiken": "Uw eigen stroom is meer waard dan teruglevering.",
    "Laden met de Zaptec Go 2": "Thuis laden is de grootste winst.",
    "Elektrisch rijden met een plug-in hybride": "Elke elektrische kilometer telt.",
    "Stroomcontract en prijzen": "Dynamisch laat de batterij verdienen.",
    "Met en zonder saldering": "Vanaf 2027 telt elke eigen kWh zwaarder.",
    "Installatie en veiligheid": "Eén installatie, klaar voor later.",
    "Planning": "Binnen anderhalve maand werkend.",
    "Aannames en te bevestigen": "Wat we bij u thuis nog bevestigen.",
    "Begrippen": "Begrippen in gewone taal.",
}


HEADLINES_ZONDER_BATTERIJ = {
    "Terugverdientijd": "Zonnepanelen verdienen zich snel terug.",
    "Stroomcontract en prijzen": "Kies het contract dat bij uw verbruik past.",
    "Installatie en veiligheid": "Eén dag werk, klaar voor een batterij later.",
}


def figuren(v, R):
    sc, N = R["sc"], R["sc"][1]
    lp = v["laadpaal"]
    RESERVERING = R["P"]["jaarkosten"][1]
    scen = [("Pessimistisch", sc[0]["netto"], sc[0]["jaren"], False), ("Normaal", N["netto"], N["jaren"], True),
            ("Optimistisch", sc[2]["netto"], sc[2]["jaren"], False)]
    f = {}
    f["kasstroom"] = charts.kasstroom(R["inv"], scen, horizon=15,
                                      titel=f"Normaal is het pakket na ca. {N['jaren']} jaar terugverdiend")
    gb = not R["A"]["batt_kwh"]
    items = [("Zonnepanelen", R["inv_zon"])] + ([] if gb else [("Batterij", R["inv_batt"])]) + ([("Laadpaal", R["inv_laad"])] if lp else [])
    f["begroting"] = charts.begroting(items, R["inv"], titel="Investering per onderdeel, incl. btw",
                                      sub=f"Totaal {eur2(R['inv'])} incl. btw")
    wf = [("Zon", N["zon"], "plus")] + ([] if gb else [("Batterij", N["batt"], "plus")])
    if lp:
        wf += [("Thuis laden", N["laden"], "plus"), ("ERE", N["ere"], "plus")]
    wf += [("Bruto", N["bruto"], "totaal"), (R["P"]["jaarkosten"][0], -RESERVERING, "min"), ("Netto per jaar", N["netto"], "totaal")]
    f["waterval"] = charts.waterval(wf, sub="Normaal scenario, uit de tabel hierboven")
    pb = []
    zon = [s["zon"] for s in sc]
    pb.append(("Zonnepanelen",) + tuple(R["inv_zon"] / z for z in zon))
    if gb:
        pb[0] = ("Zonnepanelen",) + tuple(R["inv_zon"] / (z - RESERVERING) for z in zon)
    else:
        bt = [s["batt"] - RESERVERING for s in sc]
        pb.append(("Batterij",) + tuple((R["inv_batt"] / b if b > 0 and R["inv_batt"] / b <= 25 else None) for b in bt))
    if lp:
        la = [s["laden"] + s["ere"] for s in sc]
        pb.append(("Laadpaal",) + tuple(R["inv_laad"] / x for x in la))
    pb = [(n_, p, nn, o) for n_, p, nn, o in pb]
    f["payback"] = charts.payback(pb, R["inv"] / N["netto"], refs=[(R["inv"] / N["netto"], f"totaal pakket {N['jaren']} jaar", "ref-sun", 20)],
                                  lw=160, cap=25, fid="payback-chart", eyebrow="Terugverdientijd per onderdeel",
                                  title="Per onderdeel: optimistisch tot pessimistisch",
                                  sub="Netto, na jaarlijkse kosten · incl. btw")
    return f


def main():
    uit = {}
    for key, v in VARIANTEN.items():
        R = reken(v)
        src = markdown_tekst(v, R)
        (HERE / f"energieplan-huishouden-{key}.md").write_text(src, encoding="utf-8")
        N = R["sc"][1]
        kpis = [(eur2(R["inv"]), "investering incl. btw", False),
                (f"ca. {N['jaren']} jaar", "terugverdientijd, normaal scenario", True),
                (eur(N["netto"]), "netto per jaar (normaal)", False),
                (f"{nl(round(R['n']['met_pv']['pv_kwh'], -1))} kWh", "zonnestroom per jaar", False)]
        out = HERE / f"rapport-huishouden-{key}.html"
        titel = bouw(src, HEADLINES, figuren(v, R), kpis, v["chip"], out)
        subprocess.run(["node", str(HERE / "render_pdf.js"), str(out), str(out.with_suffix(".pdf")), titel], check=True)
        uit[key] = dict(inv=R["inv"], inv_ex=R["inv_ex"], netto=[s["netto"] for s in R["sc"]], jaren=[s["jaren"] for s in R["sc"]],
                        zon=[s["zon"] for s in R["sc"]], batt=[s["batt"] for s in R["sc"]],
                        laden=[s["laden"] for s in R["sc"]], ere=[s["ere"] for s in R["sc"]])
    (HERE / "uitkomsten.json").write_text(json.dumps(uit, indent=1), encoding="utf-8")
    print(json.dumps(uit, indent=1))


if __name__ == "__main__":
    main()
