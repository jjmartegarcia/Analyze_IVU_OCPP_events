# Laadprofiel Analyse Handleiding

## Inleiding

Deze handleiding legt uit hoe je de OCPP Charging Profile Analyzer gebruikt om inzicht te krijgen in het laadgedrag van elektrische voertuigen bij laadpalen.

## Kern Vraagstuk: CMS-gestuurd vs. Default Laden

### Wat is het verschil?

Bij elke laadsessie zijn er twee scenario's:

#### Scenario 1: CMS-gestuurd Laden (Smart Charging)

Het Central Management System (CMS) stuurt actief een laadprofiel naar de laadpaal:

```
Voertuig aangesloten
    ↓
CMS analyseert situatie:
  - Beschikbare netcapaciteit
  - Andere actieve laadsessies
  - Tijd van de dag
  - Energie tarieven
    ↓
CMS stuurt SetChargingProfile:
  "Start met 5kW, na 30min mag je 90kW"
    ↓
Laadpaal volgt dit profiel
```

**Voordelen**:
- Optimaal gebruik van netcapaciteit
- Load balancing over meerdere laadpalen
- Kostenbesparing (laden tijdens goedkope uren)
- Voorkomt overbelasting

#### Scenario 2: Default Laden (Ongestuurd)

Het CMS stuurt **geen** specifiek profiel, voertuig laadt volgens eigen logica:

```
Voertuig aangesloten
    ↓
CMS accepteert sessie maar stuurt geen profiel
    ↓
Voertuig gebruikt:
  - Eigen interne laadcurve
  - Of: TxDefaultProfile op de laadpaal
  - Vaak: maximaal mogelijk vermogen
    ↓
Geen dynamische aansturing
```

**Nadelen**:
- Geen centrale aansturing
- Mogelijk netoverbelasting
- Geen optimalisatie

## OCPP Berichtenflow Analyse

### CMS-gestuurd Profiel - Stap voor Stap

#### Stap 1: Voertuig start sessie

```json
ChargePoint → CentralSystem
[2, "121:58985", "StartTransaction", {
  "connectorId": 2,
  "idTag": "VID:001681052EDA",
  "meterStart": 0,
  "timestamp": "2025-12-30T23:00:40.029Z"
}]
```

**Wat gebeurt er?**
- Voertuig VID:001681052EDA is aangesloten op connector 2
- Laadpaal vraagt toestemming om te starten
- Meterstand bij start: 0 Wh

#### Stap 2: CMS accepteert en geeft TransactionID

```json
CentralSystem → ChargePoint
[3, "121:58985", {
  "transactionId": 63,
  "idTagInfo": {"status": "Accepted"}
}]
```

**Wat gebeurt er?**
- CMS accepteert de sessie
- Krijgt uniek ID: 63
- Dit ID wordt gebruikt voor alle verdere communicatie over deze sessie

#### Stap 3: CMS stuurt initieel laadprofiel

```json
CentralSystem → ChargePoint
[2, "uuid-1", "SetChargingProfile", {
  "connectorId": 2,
  "csChargingProfiles": {
    "chargingProfileId": 2,
    "chargingProfilePurpose": "TxProfile",  ← DIT IS DE KEY!
    "chargingProfileKind": "Absolute",
    "transactionId": 63,  ← Gekoppeld aan onze sessie
    "chargingSchedule": {
      "startSchedule": "2025-12-30T23:00:00.000Z",
      "chargingRateUnit": "W",
      "chargingSchedulePeriod": [
        {"startPeriod": 0, "limit": 5000}     # Start: 5kW
      ]
    }
  }
}]
```

**Wat gebeurt er?**
- CMS zegt: "Begin met maximaal 5000W (5kW)"
- `chargingProfilePurpose: "TxProfile"` = transactie-specifiek profiel
- `transactionId: 63` = gekoppeld aan deze specifieke laadsessie

**→ Dit detecteert onze tool als CMS-gestuurd laden!**

#### Stap 4: CMS past profiel aan (Smart Charging)

Na 5 minuten, als er meer capaciteit beschikbaar komt:

```json
CentralSystem → ChargePoint
[2, "uuid-2", "SetChargingProfile", {
  "connectorId": 2,
  "csChargingProfiles": {
    "chargingProfileId": 2,
    "chargingProfilePurpose": "TxProfile",
    "transactionId": 63,
    "chargingSchedule": {
      "startSchedule": "2025-12-30T23:00:00.000Z",
      "chargingRateUnit": "W",
      "chargingSchedulePeriod": [
        {"startPeriod": 0, "limit": 5000},      # Nu: nog steeds 5kW
        {"startPeriod": 2069, "limit": 67500},  # Over 34min: 67.5kW
        {"startPeriod": 2227, "limit": 90000}   # Over 37min: 90kW max
      ]
    }
  }
}]
```

**Wat gebeurt er?**
- CMS update het profiel dynamisch
- Planning voor de komende tijd:
  - Nu → +34min: maximaal 5kW
  - +34min → +37min: opschalen naar 67.5kW
  - +37min → einde: maximaal 90kW

**→ De tool registreert dit als profiel update #2**

### Default Profiel - Wat gebeurt er NIET?

Bij een sessie zonder CMS profiel:

```
1. StartTransaction ✓
2. StartTransaction CALLRESULT ✓
3. SetChargingProfile met TxProfile... ✗ KOMT NIET!
4. Alleen MeterValues berichten
5. StopTransaction ✓
```

**Herkenning door de tool**:
```python
if session.has_cms_profile:
    print("CMS PROFIEL ACTIEF")
else:
    print("GEEN CMS PROFIEL - Voertuig gebruikt default profiel")
```

## Praktische Analyse Voorbeelden

### Voorbeeld 1: Vind sessies zonder CMS profiel

**Vraag**: "Welke voertuigen laden zonder smart charging?"

```bash
python3 ./src/analyze_charging_profiles.py ./data/*.json \
  --no-cms-profile \
  --output ./output/default_sessions.json
```

**Output**:
```
SAMENVATTING ANALYSE
================================================================================
Totaal sessies:               42
  - Met CMS profiel:          38
  - Zonder CMS profiel:       4     ← Deze zijn interessant!

Gefilterde sessies:           4
```

**Analyse**:
- 90.5% van sessies wordt actief gestuurd
- 4 sessies gebruiken default profiel
- Mogelijk: oudere voertuigen of configuratie probleem

### Voorbeeld 2: Analyseer één specifiek voertuig

**Vraag**: "Hoe laadt voertuig VID:001681052EDA?"

```bash
python3 ./src/quick_session_overview.py ./data/*.json \
  --vehicle VID:001681052EDA
```

**Output**:
```
TxID   Laadpaal   Con  Voertuig             Duur    kWh     CMS?  Profielen    Details
========================================================================================
63     HVC18      2    VID:001681052EDA     2.5h    45.2    JA    29 upd       5000W → 90000W
98     HVC18      2    VID:001681052EDA     1.8h    32.1    JA    15 upd       5000W → 90000W
```

**Analyse**:
- Dit voertuig gebruikt altijd CMS profiel
- Veel profiel updates (smart charging zeer actief)
- Start altijd laag (5kW), schaalt op naar 90kW

### Voorbeeld 3: Vergelijk laadpalen

**Vraag**: "Wat is het verschil tussen HVC15 en HVC18?"

```bash
# HVC15
python3 ./src/analyze_charging_profiles.py ./data/*.json \
  --filter-chargepoint HVC15 --summary-only

# HVC18
python3 ./src/analyze_charging_profiles.py ./data/*.json \
  --filter-chargepoint HVC18 --summary-only
```

**Mogelijke bevindingen**:
- HVC15: 95% CMS profiel → goed geconfigureerd
- HVC18: 60% CMS profiel → mogelijk configuratie probleem

### Voorbeeld 4: Profiel update patronen

**Vraag**: "Hoeveel profiel updates zijn normaal?"

```bash
python3 ./src/analyze_charging_profiles.py ./data/*.json \
  --output ./output/all_sessions.json
```

Dan in de JSON output kijken naar `profile_update_count`:

```json
{
  "sessions": [
    {"transaction_id": 63, "profile_update_count": 29},  ← Zeer dynamisch
    {"transaction_id": 64, "profile_update_count": 9},   ← Normaal
    {"transaction_id": 65, "profile_update_count": 1}    ← Statisch profiel
  ]
}
```

**Analyse**:
- 1-5 updates: statisch profiel (vaste planning)
- 5-15 updates: normale smart charging
- 15+: zeer dynamisch (load balancing, veel wijzigende condities)

## Interpretatie van Output

### Console Output Begrijpen

```
TransactionID: 63
  Laadpaal:    HVC18 - Connector 2          ← Waar
  Voertuig:    VID:001681052EDA             ← Welk voertuig
  Start:       2025-12-30T23:00:40.029Z     ← Wanneer begonnen
  Stop:        2025-12-31T01:30:15.123Z     ← Wanneer gestopt
  Energie:     45.2 kWh                      ← Hoeveel opgeladen
  Stop reden:  Local                         ← Hoe gestopt (user, remote, etc)

  LAADPROFIEL: CMS PROFIEL ACTIEF - 29 update(s), initial: 5000W, max: 90000W
               ^^^^^^^^^^^^^^^^^^     ^^^^^^^^^^  ^^^^^^^^^^^^^^^^^^^^^^^^
               CMS stuurt actief      Aantal      Start/max vermogen
                                      wijzigingen

  Profiel updates (29):
    1. [2025-12-31T00:00:54.337+01:00] TxProfile - initial: 5000W, max: 5000W, 3 periode(s)
       ^^^^^^^^^^^^^^^^^^^^^^^^^^^      ^^^^^^^^^   ^^^^^^^^^^^^^^  ^^^^^^^^^^
       Tijdstip van update              Type        Start vermogen  Max in profiel
```

### Stop Redenen

| Reden | Betekenis |
|-------|-----------|
| `Local` | Gebruiker heeft gestopt (kabel losgekoppeld of app) |
| `Remote` | CMS heeft sessie gestopt |
| `PowerLoss` | Stroomuitval |
| `EmergencyStop` | Noodstop geactiveerd |
| `EVDisconnected` | Voertuig communicatie verbroken |
| `Other` | Overige reden |

### Profiel Details

```json
"chargingSchedulePeriod": [
  {"startPeriod": 0, "limit": 5000},
  {"startPeriod": 1800, "limit": 90000}
]
```

**Interpretatie**:
- T+0 sec: maximaal 5000W (5kW)
- T+1800 sec (30 min): maximaal 90000W (90kW)

**Visualisatie**:
```
Vermogen
 90kW |              ┌─────────────────
      |              │
      |              │
  5kW |─────────────┘
      └──────────────┴────────────────> Tijd
      0min         30min
```

## Veelvoorkomende Patronen

### Patroon 1: Load Balancing

**Herkenning**: Frequente updates met wisselende limieten

```
Update 1: 5000W
Update 2: 20000W    ← Andere laadpaal gestopt
Update 3: 10000W    ← Nieuwe laadpaal gestart
Update 4: 30000W    ← Weer capaciteit vrij
```

**Betekenis**: CMS verdeelt beschikbare capaciteit dynamisch over actieve laadpalen.

### Patroon 2: Time-of-Use (Tijd-gebaseerd)

**Herkenning**: Profiel met toekomstige hogere limieten

```
chargingSchedulePeriod: [
  {startPeriod: 0, limit: 5000},      # Nu (duur)
  {startPeriod: 7200, limit: 90000}   # Over 2 uur (goedkoop)
]
```

**Betekenis**: Wachten tot goedkoper energie tarief.

### Patroon 3: Statisch Profiel

**Herkenning**: 1-2 updates, simpel profiel

```
chargingSchedulePeriod: [
  {startPeriod: 0, limit: 11000}  # 11kW constant
]
```

**Betekenis**: Geen smart charging, vaste limiet.

## Troubleshooting & FAQ

### Vraag: "Ik zie 0% CMS profielen, wat is er mis?"

**Mogelijk oorzaken**:
1. CMS smart charging is niet geactiveerd
2. Log bevat alleen MeterValues, geen SetChargingProfile berichten
3. Filter is te streng (--max-lines te laag)

**Oplossing**:
```bash
# Check of er SetChargingProfile berichten zijn
grep -i "SetChargingProfile" ./data/*.json | wc -l

# Analyseer zonder line limit
python3 ./src/analyze_charging_profiles.py ./data/*.json
```

### Vraag: "Waarom staat er 'ACTIEF' bij Stop tijd?"

**Antwoord**: De sessie is nog niet gestopt (geen StopTransaction bericht in het log). Dit kan betekenen:
- Log is gemaakt terwijl sessie nog bezig was
- Sessie loopt nog
- StopTransaction is in een nieuwer logfile

### Vraag: "Wat betekent '5000W → 5000W'?"

**Antwoord**: Initial EN maximum limit zijn beide 5000W. Dit betekent:
- Profiel heeft constant 5kW limiet
- Geen opschaling gepland
- Mogelijk wachtstand of zeer beperkte capaciteit

### Vraag: "Kan ik zien of de laadpaal zich aan het profiel houdt?"

**Antwoord**: Niet met deze tool (focus op profielen, niet op actual power). Voor compliance checking:
1. Exporteer naar JSON
2. Gebruik MeterValues analyse tool
3. Vergelijk actual power met profiel limits

Toekomstige feature: zie README → "Toekomstige Uitbreidingen".

## Best Practices

### 1. Start met Overzicht

Altijd eerst een totaal overzicht:
```bash
python3 ./src/quick_session_overview.py ./data/*.json
```

### 2. Identificeer Outliers

Zoek afwijkende sessies:
```bash
# Zonder CMS profiel
python3 ./src/analyze_charging_profiles.py ./data/*.json --no-cms-profile

# Veel updates (>20)
python3 ./src/analyze_charging_profiles.py ./data/*.json \
  --output ./output/all.json
# Dan filter in JSON op profile_update_count > 20
```

### 3. Exporteer voor Verder Analyse

JSON output is makkelijk te verwerken:
```bash
python3 ./src/analyze_charging_profiles.py ./data/*.json \
  --output ./output/analysis.json

# Gebruik in Python
python3 << EOF
import json
with open('./output/analysis.json') as f:
    data = json.load(f)
    avg_updates = sum(s['profile_update_count'] for s in data['sessions']) / len(data['sessions'])
    print(f"Gemiddeld {avg_updates:.1f} profiel updates per sessie")
EOF
```

### 4. Periodieke Monitoring

Voeg toe aan cron job voor dagelijkse analyse:
```bash
#!/bin/bash
# daily_charging_analysis.sh

DATE=$(date +%Y%m%d)
python3 /path/to/src/analyze_charging_profiles.py \
  /path/to/data/events_${DATE}*.json \
  --output /path/to/reports/analysis_${DATE}.json \
  --summary-only > /path/to/reports/summary_${DATE}.txt
```

## Conclusie

Met deze tool kun je:
- ✅ Identificeren welke sessies smart charging gebruiken
- ✅ Begrijpen hoe dynamisch profielen worden aangepast
- ✅ Voertuigen en laadpalen vergelijken
- ✅ Problemen met CMS configuratie detecteren

Voor vragen of problemen: zie README of neem contact op met het team.
