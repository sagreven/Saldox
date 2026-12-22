#!/usr/bin/env python3
"""Offerte voor één compleet pakket: nieuwe zonnepanelen op één of meer dakvlakken, Sofar HYD-3PH,
Sofar BTS 5K-batterij en Zaptec Go 2. De invoer staat in een JSON-bestand (klant, dakvlakken, verbruik,
eigen secties en figuren); zie VOORBEELD. Daarnaast rekent het script door wat elk onderdeel bijdraagt.

    python3 offerte_compleet.py klant.json --uit <map>
"""
import argparse
import datetime as dt
import json
import re
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import build_huis as B
import model_huis as m
import offerte as O
from opmaak import bouw

HERE = Path(__file__).parent
KEURING = next(t["prijs"] for t in B._PRIJSLIJST["tarieven"] if t["artikel"].startswith("Installatiekeuring"))
WP = 460
LAADPAAL_BASIS = list(B.PRIJZEN_LAADPAAL)


def met_opslag(posten, opslag):
    """Verkoopprijzen: elke post maal (1 + opslag). Stuksprijzen in de omschrijving vervallen dan,
    want dat zijn inkoopprijzen."""
    if not opslag:
        return list(posten)
    return [(re.sub(r" \(\d+ × €[\d.,]+\)", "", p[0]), round(p[1] * (1 + opslag), 2)) + tuple(p[2:]) for p in posten]

VOORBEELD = dict(
    klant="Voorbeeld", plaats="Nuenen", datum="2026-12-22", verbruik=3600, verbruik_bron="aanname",
    auto_kwh=3000, ere=[0.10, 0.13, 0.15], omvormer="hyd15", modules=6,
    vlakken=[dict(naam="Zuiddak", kort="zuid", panelen=10, soort="schuin", opbrengst=1022, tekst="37°, zuid")],
    secties=[dict(na="Samenvatting", bestand="dak.md")], figuren=[], koppen={})


def zon_posten(vlakken, H):
    n = sum(d["panelen"] for d in vlakken)
    schuin = sum(d["panelen"] for d in vlakken if d["soort"] == "schuin")
    plat = n - schuin
    p = [(f"{n} zonnepanelen A Solar {WP} Wp, glas-glas ({n} × €69,46)", B.bedrag(n, "A Solar zonnepaneel 460 Wp"), 0.0, "Inkoopprijs", "zon"),
         ("Transport", B.TRANSPORT, 0.0, "Tarief", "zon")]
    if schuin:
        p += [(f"Montage {schuin} panelen op het schuine dak", 80.0 * schuin, 0.0, "Stelpost", "zon"),
              (f"Dakhaken, rails en bekabeling schuin dak ({schuin} panelen)", 45.0 * schuin, 0.0, "Stelpost", "zon")]
    if plat:
        p += [(f"Montage {plat} panelen op het platte dak (vast)", B.PLATDAK_MONTAGE, 0.0, "Tarief", "zon"),
              (f"Oost-westopstelling met ballast en bekabeling, plat dak ({plat} panelen)", 55.0 * plat, 0.0, "Stelpost", "zon")]
    return p + [
        (f"Hybride omvormer {H['naam']}, 3-fase, {H['kw']} kW", H["prijs"], 0.0, H["status"], "zon"),
        ("Omvormer plaatsen en aansluiten (werk)", 200.00, 0.0, "Stelpost", "zon"),
        ("Groep in de meterkast aanleggen en aansluiten (werk)", 150.00, 0.0, "Stelpost", "zon"),
        ("Installatieautomaat 3-fase met aardlek, groep omvormer (materiaal)", O.AUTOMAAT, 0.0, "Opgegeven", "zon"),
        ("Overspanningsbeveiliging AC en DC (materiaal)", 150.00, 0.0, "Stelpost", "zon")]


def bouw_pakket(c, vlakken, modules, laadpaal=True, omvormer=None):
    """Pakket (P), rekenvariant (v) en opbrengst per kWp voor deze dakvlakken en batterij."""
    H = O.HYD[omvormer or c["omvormer"]]
    n = sum(d["panelen"] for d in vlakken)
    opbr = sum(d["panelen"] * d["opbrengst"] for d in vlakken) / n
    batt, torens, kw = O.hyd_batterij(modules, H["kw"]) if modules else ([], 0, 0)
    P = {k: w for k, w in B.PAKKETTEN["sofar"].items() if k != "modules"}
    P["prijzen"] = zon_posten(vlakken, H) + batt + [("Installatiekeuring en certificering", KEURING, 0.21, "Tarief", "batt" if modules else "zon")]
    if laadpaal:
        P["prijzen"].append(("Installatieautomaat met aardlek, groep laadpaal (materiaal)", O.AUTOMAAT, 0.21, "Opgegeven", "laad"))
    opslag = c.get("opslag", 0)  # bijvoorbeeld 0.25: alle prijzen van deze offerte 25% hoger
    P["prijzen"] = met_opslag(P["prijzen"], opslag)
    B.PRIJZEN_LAADPAAL = met_opslag(LAADPAAL_BASIS, opslag)
    kwh = modules * 5.12
    P["model"] = dict(panelen=n, wp=WP, batt_kwh=kwh, batt_bruikbaar=0.90, batt_kw=kw, rendement=0.90)
    P.update(
        hyd=H, omvormer_woord="omvormer",
        batterij_kort=f"Sofar BTS {round(kwh / 10) * 10} kWh ({modules}× BTS 5K, {{bruikbaar}} kWh bruikbaar) met de hybride omvormer {H['naam']} ({H['kw']} kW)",
        btw_bullet="- **Btw:** panelen, omvormer en montage 0%; batterij, laadpaal en keuring 21%.",
        aansluiting=(f"- **Aansluiting:** de {H['naam']} en de laadpaal zijn 3-fase; de woning heeft een aansluiting van 3x25 A nodig. De load balancing van de "
                     "Zaptec voorkomt dat laden en batterij samen de hoofdzekering overbelasten. Is de meterkast vol, dan is een uitbreiding van de groepenkast "
                     "nodig (niet in de prijs, bij de schouw te beoordelen).\n"
                     f"- **Bedrading op uurbasis:** het trekken van de AC- en DC-kabels zit niet in de prijs; Saldox rekent dit werk af op uurbasis, à "
                     f"{B.eur2(B.UURTARIEF_BEDRADING * (1 + opslag))} per uur excl. btw. Het materiaal staat wel in de begroting."),
        uitbreiding=f"- **Uitbreiden:** de {H['naam']} heeft twee batterij-ingangen; tot 4 modules per toren, samen maximaal 40 kWh.",
        installatie=[
            f"- **A Solar {WP} Wp ({n}×):** N-type, glas-glas, zwart; 1.762 × 1.134 mm per paneel, samen ca. {B.nl(n * 1.762 * 1.134)} m².",
            f"- **{H['naam']}:** 3-fase hybride omvormer, {H['kw']} kW, tot {B.nl(H['kw'] * 1.5, 1)} kWp panelen, 2 MPPT's en 2 batterij-ingangen, noodstroomuitgang (EPS). Het EMS van Saldox stuurt hem op de uurprijs.",
            f"- **Sofar BTS 5K ({modules}×):** LFP-batterij, samen {B.nl(kwh, 2)} kWh, bruikbaar ca. {B.nl(kwh * 0.9, 1)} kWh, laden en ontladen tot {B.nl(kw)} kW. Garantie 10 jaar: 70% capaciteit na 10 jaar.",
            "- **Noodstroom:** valt het net uit, dan zet u de handmatige omschakelaar in de meterkast om. De groepen die op de noodstroom zijn aangesloten, draaien dan op batterij en panelen.",
            "- **Keuring:** na oplevering wordt de installatie gekeurd en gecertificeerd."],
        checklist_aansluiting="- [ ] 3-fase aansluiting (3x25 A) en ruimte in de meterkast\n- [ ] Kabelroute dak–omvormer–meterkast en meterkast–laadpaal (bedrading op uurbasis)",
        batt_aanname=f"Batterij {{bruikbaar}} kWh bruikbaar, {B.nl(kw)} kW, rendement 90% heen en terug",
        batt_oordeel=f"{round(kwh / 10) * 10} kWh is ruim voor een verbruik van {{verbruik}} kWh",
        label_zon="Zonnepanelen en omvormer (materiaal en montage)", label_batt="Batterij (modules, installatie, EMS, noodstroom, keuring)")
    v = dict(P=P, laadpaal=laadpaal, zonder_phev=True, model=dict(verbruik_kwh=c["verbruik"]), auto=c["auto"],
             verbruik_bron=c.get("verbruik_bron", ""), opbrengst_bron=c.get("opbrengst_bron", ""), opstelling=c.get("opstelling", ""),
             prijs_noot=", exclusief het trekken van de bedrading (op uurbasis)")
    return v, opbr


def reken(args):
    c, vlakken, modules, laadpaal, omvormer = args
    v, opbr = bouw_pakket(c, vlakken, modules, laadpaal, omvormer)
    B.OPBRENGST = tuple(round(opbr * f) for f in (0.95, 1, 1.05))
    return B.reken(v)


def direct_laden(c):
    """Prijs per kWh als de auto nu al thuis laadt: direct vanaf 18:00, van het net, zonder zon en batterij."""
    a = dict(m.AANNAMES, verbruik_kwh=c["verbruik"], ev_kwh=c["auto_kwh"], ev_kw=11.0)
    met = m.simuleer(a, pv=False, batterij=False, ev_slim=False)["netto"]
    zonder = m.simuleer(dict(a, ev_kwh=0), pv=False, batterij=False)["netto"]
    return (met - zonder) / c["auto_kwh"]


def bijdrage(c, R, var):
    """Sectie: wat elk onderdeel toevoegt, door het pakket met en zonder dat onderdeel door te rekenen."""
    N, rijen = R["sc"][1], []
    for naam, Rv in var:
        inv, net = round(R["inv"] - Rv["inv"], 2), N["netto"] - Rv["sc"][1]["netto"]
        rijen.append((naam, inv, net))
    tab = "\n".join(f"| {naam} | {B.eur2(inv)} | {B.eur(net)} | {B.jr(inv, net) + ' jaar' if net > 0 else 'niet'} |" for naam, inv, net in rijen)
    traag = [naam for naam, inv, net in rijen if net <= 0 or inv / net > 25]
    return f"""## Wat elk onderdeel bijdraagt

Het pakket is het maximum dat op uw dak past. Per onderdeel is hieronder berekend wat het kost en oplevert: het hele pakket min het pakket zonder dat onderdeel.

| Onderdeel | Meerprijs incl. btw | Extra per jaar (normaal) | Terugverdiend in |
| --- | --- | --- | --- |
{tab}

""" + (f"- **Kan ook later of niet:** {' en '.join(x[0].lower() + x[1:] for x in traag)} {'verdienen' if len(traag) > 1 else 'verdient'} zich binnen 25 jaar niet terug. "
       "Laat u dit weg, dan wordt het pakket goedkoper en sneller terugverdiend.\n" if traag else "") + """- **Samenhang:** de onderdelen versterken elkaar. Zonder panelen heeft de batterij minder te bewaren, en met een laadpaal gebruikt u meer eigen stroom. De bedragen tellen daarom niet op tot het totaal.
"""


def zin_vervangen(src, begin, nieuw):
    """Vervang de regel die met `begin` begint door `nieuw`."""
    regels = src.split("\n")
    hits = [i for i, r in enumerate(regels) if r.startswith(begin)]
    assert hits, begin
    regels[hits[0]] = nieuw
    return "\n".join(regels)


def teksten(src, R, c):
    """Standaardzinnen van de template die niet voor elk compleet pakket kloppen, uit de cijfers van dit pakket."""
    N, res = R["sc"][1], R["P"]["jaarkosten"][1]
    lp = N["laden"] + N["ere"]
    duur = sorted([(R["inv_zon"] / N["zon"], "de zonnepanelen met omvormer"), (R["inv_batt"] / (N["batt"] - res), "de batterij"), (R["inv_laad"] / lp, "de laadpaal")])
    volg = ", ".join(f"{naam} in ca. {B.nl(j, 1)} jaar" for j, naam in duur)
    src = zin_vervangen(src, "- **Zonnepanelen** verdienen zich het snelst", f"- **Terugverdientijd per onderdeel:** {volg}.")
    zelf = R["n"]["met_pv"]["zelfverbruik"]
    src = zin_vervangen(src, "- **Zonnepanelen** verdienen zich snel terug",
                        f"- **Zonnepanelen met omvormer:** zonder batterij gebruikt u {B.pct(zelf)} van de stroom direct zelf; de rest gaat voor de uurprijs het net op.")
    src = zin_vervangen(src, "- **De batterij** verdient minder", "- **De batterij** bewaart zonnestroom tot de avond en verkoopt wat u niet nodig hebt op de duurste uren. "
                        "Hij verdient meer bij grotere prijsverschillen en bij een groter verbruik, zoals een warmtepomp. De reservering voor de omvormer staat bij de batterij.")
    src = zin_vervangen(src, "- **Stelposten** zijn", "- **Stelposten** zijn inschattingen; bij de schouw worden ze definitief.")
    src = zin_vervangen(src, "De cijfers gelden voor een standaard huishouden", "De cijfers gaan uit van de aannames hieronder; na de schouw en met uw jaarafrekening maakt Saldox ze definitief.")
    src = zin_vervangen(src, "- [ ] Dak: plat of schuin", f"- [ ] Dak: maten, draagkracht en schaduw voor {R['A']['panelen']} panelen ({c.get('opstelling', '')})")
    src = zin_vervangen(src, "- [ ] Offerte installateur", "- [ ] Stelposten: definitieve prijzen na de schouw")
    if R["A"]["panelen"] > 16:
        src = src.replace("laadpaal (1 tot 2 dagen)", "laadpaal (2 tot 3 dagen)").replace("De installatie is in één tot twee dagen klaar", "De installatie is in twee tot drie dagen klaar")
    return src


def plaatsing(H, modules):
    torens, per = (1, modules) if modules <= 4 else (2, modules // 2)
    kg = per * 50 + 7.5
    return f"""
**Plaatsing en afmetingen**

| Onderdeel | Afmetingen (b × h × d) | Gewicht | Plaatsing |
| --- | --- | --- | --- |
| Omvormer {H['naam']} | 587 × 515 × 261 mm | 37 kg | aan een stevige wand |
| Batterijtoren ({torens}×), {per} modules en BDU | 708 × ca. {B.nl(per * 420 + 200)} × 170 mm per toren | ca. {B.nl(kg, 1)} kg per toren | op een vlakke vloer, geborgd aan de wand |

- **Ruimte:** omvormer en batterijtorens samen vragen ca. {B.nl(0.6 + torens * 0.71 + 0.1, 1)} m wandbreedte, plus vrije ruimte rondom volgens de installatiehandleiding.
- **Vloer:** de torens wegen samen ca. {B.nl(torens * kg)} kg; plaats ze droog, vorstvrij en dicht bij de meterkast.
"""


def main():
    ap = argparse.ArgumentParser(description="Saldox-offerte voor een compleet pakket")
    ap.add_argument("invoer")
    ap.add_argument("--uit", required=True, help="map voor offerte.pdf, .html, .md en uitkomsten.json")
    a = ap.parse_args()
    basis = Path(a.invoer).parent
    c = json.loads(Path(a.invoer).read_text(encoding="utf-8"))
    d = dt.date.fromisoformat(c["datum"])
    B.KLANT["datum"] = f"{d.day} {O.MAANDEN[d.month - 1]} {d.year}"
    ref = direct_laden(c)
    c["auto"] = dict(
        B.AUTO["ev"], kwh=c["auto_kwh"], basis=(ref, ref, ref), ere=tuple(c["ere"]), bron=c.get("auto_bron", "aanname"),
        basis_kort="direct laden van het net", basis_reeks="direct laden van het net", basis_label="Nu: direct laden vanaf 18:00, alles van het net",
        basis_zin="als u nu direct bij thuiskomst laadt, zonder zon en batterij", basis_lang="dan direct laden van het net",
        basis_toelichting="- **Vergelijking:** de besparing geldt voor wie nu al thuis laadt. Laadt u nu bij een publieke laadpaal (ca. €0,50 per kWh), dan bespaart u meer.",
        laadpaal_zin="bespaart op twee manieren: slim laden met eigen stroom en op goedkope uren, en de ERE-vergoeding per geladen kWh.")
    vl, mod, H = c["vlakken"], c["modules"], O.HYD[c["omvormer"]]
    taken = [(c, vl, mod, True, None)]
    namen = []
    if len(vl) > 1:
        for x in vl:
            taken.append((c, [y for y in vl if y is not x], mod, True, None))
            namen.append(f"{x['naam']} ({x['panelen']} panelen)")
    taken += [(c, vl, 0, True, None), (c, vl, mod, False, None)]
    namen += [f"Batterij {round(mod * 5.12 / 10) * 10} kWh", "Zaptec Go 2 met ERE en slim laden"]
    n_vast = len(taken)
    taken += [(c, vl, k, True, None) for k in (2, 4)] + [(c, vl, mod, True, "hyd10")]  # alleen ter vergelijking in de uitvoer
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(reken, taken))
    R = res[0]
    # keuring blijft ook zonder batterij nodig; die staat daar bij de panelen
    v, opbr = bouw_pakket(c, vl, mod)
    B.OPBRENGST = tuple(round(opbr * f) for f in (0.95, 1, 1.05))
    n = sum(x["panelen"] for x in vl)
    v.update(titel=f"Energieplan {c['klant']}", chip=f"Energieplan · {n} zonnepanelen, {round(mod * 5.12 / 10) * 10} kWh batterij en laadpaal",
             meta=f"offerte voor {c['klant']}, {c['plaats']} · {n} zonnepanelen, {H['naam']}, batterij {round(mod * 5.12 / 10) * 10} kWh en Zaptec Go 2",
             waarom=bijdrage(c, R, list(zip(namen, res[1:n_vast]))))
    N = R["sc"][1]
    src = teksten(B.markdown_tekst(v, R), R, c)
    i = src.index("\n## Planning")
    src = src[:i].rstrip() + "\n" + plaatsing(H, mod) + src[i:]
    for sec in c.get("secties", []):
        t = (basis / sec["bestand"]).read_text(encoding="utf-8").strip()
        if sec.get("na"):
            i = src.find("\n## ", src.index("## " + sec["na"]) + 5)
            src = src[:i] + "\n" + t + "\n" + src[i:]
        else:
            src = src.rstrip() + "\n\n" + t + "\n"
    for oud, nieuw in c.get("vervang", {}).items():
        assert oud in src, oud
        src = src.replace(oud, nieuw)
    figs = B.figuren(v, R)
    for f in c.get("figuren", []):
        figs[f["naam"]] = O.eigen_figuur(basis / f["pad"], f["eyebrow"], f["titel"], f["sub"])
    koppen = dict(B.HEADLINES, **{"Wat elk onderdeel bijdraagt": "Waar de opbrengst vandaan komt.",
                                  "Terugverdientijd": "Wanneer het pakket zich heeft terugverdiend.",
                                  "Laden met de Zaptec Go 2": "Laden met eigen stroom, met vergoeding per kWh.",
                                  "Installatie en veiligheid": "Eén installatie, met noodstroom."}, **c.get("koppen", {}))
    kpis = [(B.eur2(R["inv"]), "compleet pakket incl. btw, excl. bedrading op uurbasis", False),
            (f"ca. {N['jaren']} jaar", "terugverdientijd, normaal scenario", True),
            (B.eur(N["netto"]), "netto per jaar (normaal)", False),
            (f"{B.nl(round(R['n']['met_pv']['pv_kwh'], -1))} kWh", "zonnestroom per jaar", False)]
    uit = Path(a.uit)
    uit.mkdir(parents=True, exist_ok=True)
    (uit / "energieplan-huishouden-offerte.md").write_text(src, encoding="utf-8")
    titel = bouw(src, koppen, figs, kpis, v["chip"], uit / "offerte.html")
    subprocess.run(["node", str(HERE / "render_pdf.js"), str(uit / "offerte.html"), str(uit / "offerte.pdf"), titel], check=True, stdout=subprocess.DEVNULL)
    (uit / "uitkomsten.json").write_text(json.dumps({"offerte": dict(
        inv=R["inv"], inv_ex=R["inv_ex"], netto=[s["netto"] for s in R["sc"]], jaren=[s["jaren"] for s in R["sc"]])}, indent=1), encoding="utf-8")
    print(f"{n} panelen, {opbr:.0f} kWh/kWp · {B.eur2(R['inv'])} · netto {B.eur(N['netto'])} · {N['jaren']} jaar · direct laden {ref:.2f}/kWh")
    print({k: N[k] for k in ("zon", "batt", "laden", "ere")}, "zelfverbruik", B.pct(R["n"]["met_pv"]["zelfverbruik"]), B.pct(R["n"]["met_beide"]["zelfverbruik"]))
    for naam, Rv in zip(namen + ["met 10 kWh", "met 20 kWh", "met HYD 10K"], res[1:]):
        print(f"  zonder/variant {naam:42} {B.eur2(Rv['inv']):>11} netto {B.eur(Rv['sc'][1]['netto']):>7} {Rv['sc'][1]['jaren']} jaar")


if __name__ == "__main__":
    main()
