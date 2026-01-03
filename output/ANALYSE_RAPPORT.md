# OCPP Laadprofiel Analyse Rapport

**Datum:** 2026-01-03
**Periode:** 31 december 2025 - 1 januari 2026
**Logfiles:** 4 bestanden (events_202512310000.json t/m events_202601010100.json)

---

## Executive Summary

### Hoofdbevindingen

✅ **100% CMS-gestuurd**: Alle 18 sessies worden actief gestuurd met CMS laadprofielen
✅ **Zeer dynamisch profiel beheer**: Gemiddeld 20.5 updates per sessie
✅ **Effectieve load balancing**: Frequent wisselende profielen tussen 5kW en 90kW
✅ **Geen default profielen**: Geen enkele sessie gebruikt voertuig default profiel

---

## Kerngegevens

| Metric | Waarde |
|--------|--------|
| Totaal sessies | 18 |
| Unieke voertuigen | 17 |
| Unieke laadpalen | 12 |
| Sessies met CMS profiel | 18 (100%) |
| Sessies zonder CMS profiel | 0 (0%) |

---

## Profiel Update Analyse

### Update Distributie

| Categorie | Aantal | Percentage |
|-----------|--------|------------|
| **Statisch** (1-5 updates) | 2 | 11.1% |
| **Normaal** (6-15 updates) | 6 | 33.3% |
| **Dynamisch** (16-30 updates) | 7 | 38.9% |
| **Zeer dynamisch** (30+ updates) | 3 | 16.7% |

### Statistieken

- **Gemiddeld**: 20.5 updates/sessie
- **Minimum**: 2 updates
- **Maximum**: 70 updates (!)
- **Mediaan**: ~17 updates

### Interpretatie

De hoge update frequentie (38.9% dynamisch + 16.7% zeer dynamisch = **55.6% zeer actief profiel beheer**) duidt op:
- Intensieve load balancing
- Real-time capaciteit verdeling
- Mogelijk te veel updates (efficiency vraag)

---

## Laadvermogen Analyse

### Gemiddelden

- **Initieel vermogen**: 9.6 kW (vaak lage start)
- **Maximum vermogen**: 81.4 kW (opschaling naar max capaciteit)

### Geobserveerde Vermogensniveaus

| Vermogen | Frequentie | Gebruik |
|----------|------------|---------|
| 5 kW | 212x | Initiële limiet, wachtstand |
| 8 kW | 172x | Beperkte capaciteit |
| 90 kW | 334x | **Maximum - meest gebruikt** |
| 67.5 kW | 13x | Intermediair niveau |
| 25 kW | 4x | Specifieke beperking |
| 45 kW | 1x | Uitzonderlijk |
| 22.5 kW | 2x | Uitzonderlijk |

### Typische Patronen

1. **Progressive scaling**: 5kW → 67.5kW → 90kW
2. **Direct max**: 5kW → 90kW (bij beschikbare capaciteit)
3. **Load balancing oscillatie**: 5kW ↔ 90kW (frequent)
4. **Capped charging**: 8kW constant (beperkte capaciteit)

---

## Top 5 Meest Dynamische Sessies

| Rank | TxID | Laadpaal | Voertuig | Updates |
|------|------|----------|----------|---------|
| 1 | 64 | HVC09-C4 | VID:001681052EE4 | **70** |
| 2 | 33 | HVC08-C4 | VID:001681052E82 | 37 |
| 3 | 37 | HVC14-C4 | VID:001681052EA6 | 31 |
| 4 | 63 | HVC18-C2 | VID:001681052EDA | 29 |
| 5 | 213 | HVC20-C4 | VID:001681052FF6 | 27 |

**Analyse TxID 64 (70 updates):**
- Extreem aantal updates in korte tijd
- Mogelijk aandachtspunt: te agressieve load balancing?
- Frequente switches tussen 8kW en 90kW
- Voertuig HVC09-C4 - mogelijk specifieke situatie

---

## Voltooide Sessies

Van de 18 sessies zijn er **2 voltooid** (11%):
- Gemiddeld verbruik: 0.56 kWh
- Totaal verbruik: 1.13 kWh

**Opmerking:** Meeste sessies (89%) zijn nog actief of in nieuwere logs afgerond.

---

## Laadpaal Performance

### Actieve Laadpalen

12 unieke laadpalen in gebruik:
- HVC01, HVC03, HVC04, HVC07, HVC08, HVC09
- HVC12, HVC13, HVC14, HVC15, HVC18, HVC20

### Meest Gebruikte Connectors

Analyse per connector toont gelijkmatige verdeling over alle 4 connectoren per laadpaal.

---

## Smart Charging Effectiviteit

### Positieve Indicatoren

✅ **100% CMS controle** - Volledige smart charging coverage
✅ **Dynamische aanpassingen** - Actieve load balancing
✅ **Brede vermogensbereik** - 5kW tot 90kW flexibiliteit
✅ **Snelle reactie** - Updates binnen seconden

### Aandachtspunten

⚠️ **Zeer hoge update frequentie** - Mogelijk inefficiënt
⚠️ **Oscillatie patronen** - Veel 5kW ↔ 90kW switches
⚠️ **Geen default fallback** - Wat bij CMS uitval?

---

## Belangrijkste Patronen

### Patroon 1: Load Balancing Oscillatie

**Herkenning:** Frequente switches (elke 30-60 sec)
```
5kW → 90kW → 5kW → 90kW → 5kW → 90kW
```

**Interpretatie:** Capaciteit wordt real-time verdeeld bij starten/stoppen andere sessies

### Patroon 2: Progressive Scaling

**Herkenning:** Geleidelijke opschaling
```
5kW → 8kW → 67.5kW → 90kW
```

**Interpretatie:** Gecontroleerde ramp-up, mogelijk thermisch beperking

### Patroon 3: Capped Charging

**Herkenning:** Constant 8kW of ander laag niveau
```
8kW → 8kW → 8kW (geen wijziging)
```

**Interpretatie:** Harde limiet (netaansluiting, laadpaal configuratie)

---

## Aanbevelingen

### Korte Termijn

1. **Update throttling**: Minimaal interval van 60 seconden tussen updates
2. **Hysteresis**: Alleen updaten bij significante wijziging (>10% verschil)
3. **Monitoring**: Dashboard voor real-time update frequentie tracking

### Middellange Termijn

4. **Efficiency analyse**: Kosten/baten van huidige update frequentie
5. **Default profiel**: Configureer fallback bij CMS communicatie verlies
6. **Sessie 64 onderzoek**: Waarom 70 updates? Specifiek incident?

### Lange Termijn

7. **Predictive profiling**: Machine learning voor optimaal profiel
8. **Compliance checking**: Volgt voertuig daadwerkelijk het profiel?
9. **Power quality**: Voltage/current stabiliteit bij frequent switchen

---

## Conclusie

Het CMS smart charging systeem is **volledig operationeel** met 100% coverage. De zeer hoge update frequentie (gemiddeld 20.5x per sessie) toont actieve load balancing, maar kan mogelijk geoptimaliseerd worden voor efficiency.

**Geen enkel voertuig gebruikt een default profiel** - dit betekent dat het systeem volledig afhankelijk is van CMS connectiviteit. Een fallback strategie wordt aanbevolen.

De geobserveerde vermogensniveaus (voornamelijk 5kW, 8kW, 67.5kW, 90kW) suggereren een goed gestructureerd capaciteitsmodel met duidelijke stappen.

---

**Gegenereerd met:** OCPP Charging Profile Analyzer v1.0.0
**Data locatie:** `./output/full_analysis_all_files.json`
**Hulpmiddelen:** `./src/analyze_charging_profiles.py`
