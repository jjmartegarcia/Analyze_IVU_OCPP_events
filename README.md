# OCPP 1.6 Charging Profile Analyzer

Analyseert IVU OCPP 1.6 logfiles om laadprofielen per laadsessie te identificeren en te rapporteren.

## Probleemstelling

Bij het analyseren van laadsessies bij laadpalen is het essentieel om te begrijpen:
- **Welke laadprofielen** zijn geactiveerd tijdens een laadsessie
- **Welk voertuig** (idTag) een profiel heeft gebruikt
- Bij **welke laadpaal en connector** de sessie plaatsvond
- Of het een **door CMS opgelegde** laadprofiel is, of dat het voertuig een **default profiel** gebruikt

Deze tool analyseert OCPP 1.6 logs (in IVU/Filebeat formaat) en genereert overzichtelijke rapporten.

## Belangrijkste Features

✅ **Automatische extractie van laadsessies** met volledige metadata
✅ **Identificatie van laadprofielen** - CMS-gestuurd vs. default
✅ **Tracking van profiel updates** - hoeveel keer en wanneer profielen gewijzigd zijn
✅ **Voertuig koppeling** - welk voertuig welk profiel gebruikt
✅ **Energie consumptie** - kWh per sessie berekening
✅ **Meerdere output formaten** - console tabellen en JSON export
✅ **Flexibele filtering** - per voertuig, laadpaal, of profiel type

## OCPP Berichtenpatroon voor Laadprofielen

### CMS-gestuurd Laadprofiel (TxProfile)

Wanneer het Central Management System (CMS) een specifiek laadprofiel wil opleggen:

```
1. ChargePoint → StartTransaction (CALL)
   - idTag: VID:001681052EDA
   - connectorId: 2
   - meterStart: 0

2. CentralSystem → StartTransaction (CALLRESULT)
   - transactionId: 63
   - status: Accepted

3. CentralSystem → SetChargingProfile (CALL)  ← CMS stuurt profiel
   - transactionId: 63
   - chargingProfilePurpose: "TxProfile"
   - chargingSchedulePeriod: [
       {startPeriod: 0, limit: 5000},     # Start met 5kW
       {startPeriod: 2069, limit: 67500}, # Na 34min omhoog
       {startPeriod: 2227, limit: 90000}  # Na 37min max 90kW
     ]

4. CentralSystem → SetChargingProfile (updates...)  ← Dynamische updates
   - Verdere updates tijdens de sessie voor smart charging
```

**Herkenning:** `SetChargingProfile` met `chargingProfilePurpose: "TxProfile"` en een `transactionId`.

### Default Voertuig Profiel

Wanneer het CMS **geen** profiel stuurt:

```
1. ChargePoint → StartTransaction (CALL)
   - idTag: VID:001681052F46
   - connectorId: 1

2. CentralSystem → StartTransaction (CALLRESULT)
   - transactionId: 173
   - status: Accepted

3. (GEEN SetChargingProfile berichten)  ← Voertuig gebruikt default

4. ChargePoint laadt met eigen profiel
   - Bepaald door voertuig configuratie
   - Of TxDefaultProfile op de laadpaal
```

**Herkenning:** Geen `SetChargingProfile` met `TxProfile` voor deze `transactionId`.

## Installatie

```bash
# Clone de repository
git clone <repository-url>
cd Analyze_IVU_OCPP_events

# Vereisten (Python 3.8+)
# Geen externe dependencies - alleen Python standard library
python3 --version  # Controleer Python versie

# Optioneel: maak een virtual environment
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# of
venv\Scripts\activate  # Windows
```

## Gebruik

### 1. Snelle Overzichtstabel

Toon een compacte tabel met alle laadsessies:

```bash
python3 ./src/quick_session_overview.py ./data/*.json
```

Output:
```
TxID   Laadpaal   Con  Voertuig             Start tijd           Duur    kWh     CMS?  Profielen    Details
========================================================================================================
32     HVC14      1    VID:001681052F2C     2025-12-30T23:13:16  ACTIEF  N/A     JA    12 upd       5000W → 90000W
63     HVC18      2    VID:001681052EDA     2025-12-30T23:00:40  ACTIEF  N/A     JA    29 upd       5000W → 5000W
64     HVC18      1    VID:001681052E9C     2025-12-30T23:10:38  ACTIEF  N/A     JA    9 upd        5000W → 90000W
```

### 2. Gedetailleerde Analyse

Volledige analyse met profiel details:

```bash
python3 ./src/analyze_charging_profiles.py ./data/*.json
```

Output:
```
================================================================================
TransactionID: 63
  Laadpaal:    HVC18 - Connector 2
  Voertuig:    VID:001681052EDA
  Start:       2025-12-30T23:00:40.029Z
  Stop:        ACTIEF

  LAADPROFIEL: CMS PROFIEL ACTIEF - 29 update(s), initial: 5000W, max: 90000W

  Profiel updates (29):
    1. [2025-12-31T00:00:54.337+01:00] TxProfile - initial: 5000W, max: 5000W, 3 periode(s)
    2. [2025-12-31T00:00:59.322+01:00] TxProfile - initial: 5000W, max: 90000W, 5 periode(s)
    3. [2025-12-31T00:01:02.911+01:00] TxProfile - initial: 90000W, max: 90000W, 3 periode(s)
    ...
```

### 3. Export naar JSON

Voor verdere verwerking of analyse:

```bash
python3 ./src/analyze_charging_profiles.py ./data/*.json \
  --output ./output/profile_analysis.json
```

JSON structuur:
```json
{
  "summary": {
    "total_sessions": 42,
    "sessions_with_cms_profile": 38,
    "sessions_without_cms_profile": 4,
    "percentage_with_cms_profile": 90.5
  },
  "sessions": [
    {
      "transaction_id": 63,
      "charge_point_id": "HVC18",
      "connector_id": 2,
      "vehicle_id": "VID:001681052EDA",
      "has_cms_profile": true,
      "profile_update_count": 29,
      "charging_profiles": [...]
    }
  ]
}
```

### 4. Filtering Opties

Filter op specifieke criteria:

```bash
# Alleen sessies zonder CMS profiel (voertuig gebruikt default)
python3 ./src/analyze_charging_profiles.py ./data/*.json --no-cms-profile

# Alleen een specifiek voertuig
python3 ./src/analyze_charging_profiles.py ./data/*.json --filter-vehicle VID:001681052EDA

# Alleen een specifieke laadpaal
python3 ./src/analyze_charging_profiles.py ./data/*.json --filter-chargepoint HVC18

# Alleen samenvatting (geen details)
python3 ./src/analyze_charging_profiles.py ./data/*.json --summary-only

# Limiteer aantal regels voor snelle test
python3 ./src/analyze_charging_profiles.py ./data/*.json --max-lines 10000
```

### 5. Gebruik in Python Code

```python
from src.charging_profile_analyzer import analyze_log_file

# Analyseer een logfile
analyzer = analyze_log_file('./data/events_202512310000.json')

# Verkrijg statistieken
stats = analyzer.get_summary_stats()
print(f"Totaal sessies: {stats['total_sessions']}")
print(f"Met CMS profiel: {stats['sessions_with_cms_profile']}")

# Itereer over sessies
for tx_id, session in analyzer.sessions.items():
    print(f"{session.vehicle_id} @ {session.charge_point_id}")
    if session.has_cms_profile:
        print(f"  CMS profiel met {len(session.charging_profiles)} updates")
    else:
        print(f"  Default profiel")

# Sessies zonder CMS profiel
default_sessions = analyzer.get_sessions_without_cms_profile()
for session in default_sessions:
    print(f"Default profiel: {session.vehicle_id}")
```

## Project Structuur

```
Analyze_IVU_OCPP_events/
├── README.md                          # Deze file
├── claude.md                          # Claude Code configuratie
├── requirements.txt                   # Python dependencies (leeg - alleen stdlib)
│
├── src/                               # Broncode
│   ├── __init__.py
│   ├── ocpp_log_parser.py            # OCPP message parser
│   ├── charging_profile_analyzer.py   # Sessie & profiel analyzer
│   ├── analyze_charging_profiles.py   # Hoofdtool (CLI)
│   └── quick_session_overview.py      # Snelle overzichtstabel
│
├── data/                              # Voorbeeld logfiles (IVU/Filebeat format)
│   ├── events_202512310000.json
│   ├── events_202512312045.json
│   ├── events_202601010000.json
│   └── events_202601010100.json
│
├── output/                            # Analyse output (gegenereerd)
│   └── *.json
│
├── examples/                          # Voorbeeld scripts
│
└── docs/                              # Documentatie
    ├── README.md
    ├── DATALAB_VELDEN_SPECIFICATIE_ORIGINAL.md
    ├── errata/
    ├── schemas/
    │   ├── json/                      # OCPP JSON schemas
    │   └── soap/
    └── specifications/                # OCPP 1.6 specs (PDF)
        ├── ocpp-1.6 edition 2.pdf
        ├── ocpp-j-1.6-specification.pdf
        └── ocpp-s-1.6-specification.pdf
```

## Input Formaat: IVU/Filebeat Logs

De tool verwacht OCPP logs in IVU/Filebeat JSON formaat, waarbij elke regel een JSON object is:

```json
{
  "@timestamp": "2025-12-30T23:00:03.259Z",
  "data": {
    "source": "ChargePoint",
    "timestamp": "2025-12-31T00:00:01.832+01:00",
    "messageString": "wsText: \"[2,\\\"93:50276\\\",\\\"MeterValues\\\",{...}]\""
  },
  "log": {
    "file": {
      "path": "D:\\IVU\\OCPP_Logs\\HVC15.json"
    }
  }
}
```

Het OCPP bericht zit in `data.messageString` als `wsText` met escaped JSON:
```
[messageType, uniqueId, action, payload]
```

- `messageType`: 2=CALL, 3=CALLRESULT, 4=CALLERROR
- `uniqueId`: correlatie tussen CALL en CALLRESULT
- `action`: OCPP actie (bijv. "StartTransaction", "SetChargingProfile")
- `payload`: bericht payload

## Technische Details

### OCPP 1.6 Charging Profile Types

| Purpose | Beschrijving | Gebruik in deze tool |
|---------|--------------|---------------------|
| `TxProfile` | Transactie-specifiek profiel | **CMS-gestuurd** - wordt gedetecteerd als actief profiel |
| `TxDefaultProfile` | Default profiel voor transacties | Default profiel op laadpaal niveau |
| `ChargePointMaxProfile` | Maximum capaciteit laadpaal | Hardware limiet |

### Profiel Identificatie Logica

De tool classificeert een sessie als "CMS-gestuurd" wanneer:

1. Er een `SetChargingProfile` bericht is met:
   - `source: "CentralSystem"`
   - `chargingProfilePurpose: "TxProfile"`
   - `transactionId` matching de sessie

2. Anders: "Default profiel" (voertuig bepaalt zelf)

### Profiel Update Tracking

Tijdens een laadsessie kunnen meerdere `SetChargingProfile` updates komen:
- **Smart charging**: dynamische aanpassing aan netcapaciteit
- **Load balancing**: verdeling over meerdere laadpalen
- **Tijdgebaseerd**: goedkopere energie op bepaalde tijden

De tool tracked:
- Aantal updates per sessie
- Initial limit (eerste profiel)
- Maximum limit (hoogste waarde in alle periodes)
- Tijdstippen van elke update

## Veelgestelde Vragen

### Wat als een sessie nog actief is (geen StopTransaction)?

De tool markeert deze sessies als "ACTIEF" en toont de beschikbare informatie. Energie consumptie kan pas berekend worden na StopTransaction.

### Hoe kan ik zien welke voertuigen GEEN CMS profiel gebruiken?

```bash
python3 ./src/analyze_charging_profiles.py ./data/*.json --no-cms-profile
```

### Wat betekent "5000W → 90000W" bij Details?

Dit toont het initiële laadvermogen (5000W = 5kW) en het maximale laadvermogen (90000W = 90kW) uit alle profielen tijdens de sessie.

### Kan ik de tool gebruiken voor realtime monitoring?

Deze tool is bedoeld voor **batch analyse** van logfiles. Voor realtime gebruik zou je:
1. Een Filebeat → Logstash → Kafka pipeline opzetten
2. De analyzer logica integreren in een streaming applicatie
3. Zie `docs/DATALAB_VELDEN_SPECIFICATIE_ORIGINAL.md` voor Logstash configuratie voorbeelden

### Werkt dit met OCPP 2.0 logs?

Nee, deze tool is specifiek voor **OCPP 1.6**. OCPP 2.0 heeft een andere message structuur en charging profile model.

## Licentie & Gebruik

Deze tool is ontwikkeld voor interne analyse van IVU OCPP logs. Gebruik en distributie conform bedrijfsbeleid.

## Contact & Ondersteuning

Voor vragen of problemen, zie de project wiki of neem contact op met het Data Engineering team.

## Changelog

### v1.0.0 (2026-01-03)
- Initiële release
- Parsing van IVU/Filebeat OCPP logs
- Charging profile detectie en analyse
- Console en JSON output formaten
- Filtering opties
