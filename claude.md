# Claude Code Project Context: OCPP Charging Profile Analyzer

## Project Overzicht

Dit project analyseert OCPP 1.6 logfiles (in IVU/Filebeat formaat) om laadprofielen per laadsessie te identificeren. De kernvraag is: **wordt een voertuig geladen met een door het CMS opgelegde laadprofiel, of gebruikt het voertuig zijn eigen default profiel?**

## Doel & Use Case

### Primaire Doelstellingen

1. **Identificeer laadprofielen per sessie**: Bepaal voor elke laadsessie welke charging profiles zijn gebruikt
2. **CMS vs. Default onderscheid**: Herken of het CMS een profiel heeft opgelegd (TxProfile) of dat het voertuig zelf laadt (default)
3. **Voertuig tracking**: Koppel laadprofielen aan specifieke voertuigen (idTag)
4. **Laadpaal/connector mapping**: Identificeer waar elke sessie plaatsvond
5. **Profiel update tracking**: Volg dynamische wijzigingen in laadprofielen tijdens sessies

### Business Context

Bij smart charging is het essentieel om te begrijpen:
- Hoeveel sessies worden actief gestuurd door het CMS vs. ongestuurd laden
- Welke voertuigen niet reageren op CMS profielen
- Hoe vaak en wanneer profielen worden aangepast tijdens een sessie
- Performance van load balancing en dynamisch laadprofiel beheer

## Technische Architectuur

### Input: IVU/Filebeat OCPP Logs

Logfiles zijn newline-delimited JSON (NDJSON):
- Elk record = één Filebeat event met OCPP bericht in `data.messageString`
- ChargePoint ID wordt geëxtraheerd uit `log.file.path` (bijv. "HVC15.json" → "HVC15")
- OCPP berichten zitten in `wsText` format met escaped JSON

Voorbeeld record:
```json
{
  "@timestamp": "2025-12-30T23:00:03.259Z",
  "data": {
    "source": "ChargePoint",
    "timestamp": "2025-12-31T00:00:01.832+01:00",
    "messageString": "wsText: \"[2,\\\"93:50276\\\",\\\"SetChargingProfile\\\",{...}]\""
  },
  "log": {
    "file": {
      "path": "D:\\IVU\\OCPP_Logs\\HVC15.json"
    }
  }
}
```

### OCPP Message Format

OCPP berichten zijn arrays: `[messageType, uniqueId, action, payload]`

- **MessageType**:
  - `2` = CALL (request)
  - `3` = CALLRESULT (response)
  - `4` = CALLERROR (error)
- **UniqueId**: Correlatie tussen CALL en CALLRESULT
- **Action**: Bijvoorbeeld "StartTransaction", "SetChargingProfile", "MeterValues"
- **Payload**: Bericht-specifieke data

### Relevante OCPP Berichten

#### StartTransaction
```
CALL:   [2, "121:58985", "StartTransaction", {
          "connectorId": 2,
          "idTag": "VID:001681052EDA",
          "meterStart": 881584,
          "timestamp": "2025-12-30T23:00:40.029Z"
        }]

CALLRESULT: [3, "121:58985", {
              "transactionId": 63,
              "idTagInfo": {"status": "Accepted"}
            }]
```
**Belangrijk**: `transactionId` komt ALLEEN in CALLRESULT, niet in CALL!

#### SetChargingProfile
```
[2, "uuid", "SetChargingProfile", {
  "connectorId": 4,
  "csChargingProfiles": {
    "chargingProfileId": 4,
    "stackLevel": 4,
    "chargingProfilePurpose": "TxProfile",  ← CMS-gestuurd
    "chargingProfileKind": "Absolute",
    "chargingSchedule": {
      "startSchedule": "2025-12-30T23:00:00.000Z",
      "chargingRateUnit": "W",
      "chargingSchedulePeriod": [
        {"startPeriod": 0, "limit": 5000},     # Start 5kW
        {"startPeriod": 2069, "limit": 90000}  # Na 34min → 90kW
      ]
    },
    "transactionId": 63  ← Koppeling naar sessie
  }
}]
```

**Kritieke velden**:
- `chargingProfilePurpose`:
  - `"TxProfile"` = CMS-gestuurd, transactie-specifiek → **DIT DETECTEREN WE**
  - `"TxDefaultProfile"` = Default profiel op laadpaal
  - `"ChargePointMaxProfile"` = Hardware maximum
- `transactionId`: Koppelt profiel aan sessie
- `chargingSchedulePeriod`: Array met power/current limits per tijdsperiode

#### StopTransaction
```
[2, "124:20410", "StopTransaction", {
  "transactionId": 20,
  "reason": "Local",
  "timestamp": "2025-10-16T05:58:58.017Z",
  "meterStop": 440,
  "transactionData": [...]  # Volledige meter history
}]
```

## Code Structuur

### Modules

1. **ocpp_log_parser.py**
   - `OCPPMessage` class: Parseert individuele OCPP berichten uit Filebeat records
   - `parse_log_file()`: Leest een NDJSON logfile en retourneert lijst van OCPPMessage objecten
   - Handelt wsText parsing en escape sequences

2. **charging_profile_analyzer.py**
   - `ChargingProfile` dataclass: Representeert een charging profile
   - `ChargingSession` dataclass: Volledige laadsessie met alle metadata
   - `ChargingSessionAnalyzer`: Hoofdanalyse logica
     - Matcht StartTransaction CALL met CALLRESULT via `uniqueId`
     - Koppelt SetChargingProfile aan sessies via `transactionId`
     - Detecteert CMS-gestuurd vs. default profielen

3. **analyze_charging_profiles.py**
   - CLI tool voor volledige analyse
   - Console output + JSON export
   - Filtering opties (vehicle, chargepoint, profile type)

4. **quick_session_overview.py**
   - Compacte tabel view
   - Snelle sessie overzichten

### Dataflow

```
NDJSON Logfile
    ↓
OCPPMessage objects (parsing)
    ↓
ChargingSessionAnalyzer (analyse)
    ↓
ChargingSession objects
    ↓
Output (console / JSON)
```

### Belangrijke Logica

#### CMS Profiel Detectie
```python
# Een sessie heeft CMS profiel als:
if profile.purpose == "TxProfile" and msg.source == "CentralSystem":
    session.has_cms_profile = True
```

#### StartTransaction Matching
```python
# CALL opslaan
pending_start_transactions[unique_id] = msg

# CALLRESULT matchen
if unique_id in pending_start_transactions:
    call_msg = pending_start_transactions.pop(unique_id)
    tx_id = callresult_msg.payload['transactionId']
    session = ChargingSession(...)
    sessions[tx_id] = session
```

## Veelvoorkomende Taken

### Nieuwe feature toevoegen

Als je een nieuwe analyse feature wilt toevoegen:

1. **Nieuwe OCPP bericht type**:
   - Check in `ocpp_log_parser.py` of parsing al werkt
   - Voeg handler toe in `ChargingSessionAnalyzer._process_message()`
   - Update `ChargingSession` dataclass met nieuwe velden

2. **Nieuwe output format**:
   - Voeg formatter toe (bijv. CSV, Excel)
   - Gebruik `ChargingSession.to_dict()` als basis

3. **Nieuwe filter**:
   - Voeg argparse argument toe in `analyze_charging_profiles.py`
   - Pas filter logica aan in main()

### Debugging

**Probleem**: Sessie wordt niet gedetecteerd
- Check of StartTransaction CALL en CALLRESULT worden gematcht (uniqueId)
- Verify dat transactionId correct wordt geëxtraheerd

**Probleem**: Profiel wordt niet gekoppeld aan sessie
- Verify dat SetChargingProfile een `transactionId` heeft
- Check timing: profiel kan voor of na StartTransaction komen

**Probleem**: Parsing errors
- Check wsText escape handling in `_parse_ws_text()`
- Sommige berichten (wsPingMessage) hebben geen JSON

### Testing

```bash
# Quick test met gelimiteerde regels
python3 ./src/analyze_charging_profiles.py ./data/*.json --max-lines 10000

# Test met output
python3 ./src/analyze_charging_profiles.py ./data/*.json --output ./output/test.json

# Valideer JSON output
python3 -m json.tool ./output/test.json > /dev/null && echo "Valid JSON"
```

## OCPP 1.6 Smart Charging Concepten

### Charging Profile Purpose Hierarchy

1. **ChargePointMaxProfile**: Hardware maximum (bijv. 150kW max)
2. **TxDefaultProfile**: Default voor nieuwe transacties
3. **TxProfile**: Transactie-specifiek, hoogste prioriteit

Onze tool focust op **TxProfile** omdat dit aangeeft dat CMS actief stuurt.

### Charging Schedule Periods

```json
"chargingSchedulePeriod": [
  {"startPeriod": 0, "limit": 5000},     # 0s: 5kW
  {"startPeriod": 1800, "limit": 90000}, # 30min: 90kW
  {"startPeriod": 3600, "limit": 0}      # 60min: stop
]
```

- `startPeriod`: seconden sinds `startSchedule`
- `limit`: max vermogen (W) of stroom (A), zie `chargingRateUnit`

### Smart Charging Patronen

1. **Load balancing**: Laag starten, opschalen als capaciteit beschikbaar
2. **Time-of-use**: Hogere limieten tijdens goedkope uren
3. **Solar charging**: Variabel profiel matching zonne-energie productie

In onze logs zien we vaak: 5kW start → 90kW max (load balancing).

## Belangrijke Bestanden

- `./data/*.json`: Voorbeeld logs (IVU/Filebeat format)
- `./docs/specifications/ocpp-1.6 edition 2.pdf`: Volledige OCPP spec
- `./docs/schemas/json/SetChargingProfile.json`: Schema voor charging profiles
- `./docs/DATALAB_VELDEN_SPECIFICATIE_ORIGINAL.md`: Eerdere veld analyse documentatie

## Conventies & Best Practices

### Code Style
- Python 3.8+ features (dataclasses, type hints)
- Alleen standard library (geen externe dependencies voor core functionaliteit)
- Type hints voor alle publieke functies
- Docstrings in Nederlands voor business logica, Engels voor technische details

### Naming
- `tx_id` = transaction ID
- `cp` of `charge_point_id` = ChargePoint ID (laadpaal)
- `vehicle_id` of `idTag` = Voertuig identificatie
- `cms` = Central Management System

### Error Handling
- Parsing errors: skip invalid berichten, continue processing
- Missing fields: gebruik Optional types en None defaults
- Incomplete sessies (geen StopTransaction): markeer als "ACTIEF"

## Toekomstige Uitbreidingen

Mogelijke features voor volgende versies:

1. **MeterValues analyse**: Track daadwerkelijk laadvermogen vs. profiel limits
2. **Compliance checking**: Verify of laadpaal zich aan profiel houdt
3. **Visualisaties**: Grafiek van profiel wijzigingen over tijd
4. **Real-time streaming**: Integratie met Kafka voor live monitoring
5. **Database export**: Direct naar ClickHouse/PostgreSQL
6. **Power quality analyse**: Voltage, current, frequency tracking

## Troubleshooting Guide

### Veel voorkomende errors

**`KeyError: 'transactionId'`**
- StartTransaction CALLRESULT mist transactionId
- Check OCPP compliance van ChargePoint

**`json.JSONDecodeError`**
- wsText bevat ongeldige JSON (bijv. wsPingMessage)
- Parser skipt deze automatisch

**Lege sessie lijst**
- Check of --max-lines voldoende hoog is
- Verify dat logfile StartTransaction berichten bevat

**Profiel niet gekoppeld**
- SetChargingProfile komt mogelijk voor StartTransaction
- Check uniqueId matching logica

## Claude Code Instructies

Bij het werken aan dit project:

1. **Gebruik bestaande patterns**: Volg de structuur van `ChargingSessionAnalyzer._process_message()`
2. **Test met echte data**: Gebruik `./data/*.json` voor validatie
3. **Preserveer backwards compatibility**: Oude JSON outputs moeten blijven werken
4. **Documenteer OCPP specifics**: Leg uit waarom bepaalde logica bestaat (bijv. uniqueId matching)
5. **Overweeg performance**: Logs kunnen groot zijn, gebruik generators waar mogelijk

Bij vragen over OCPP semantiek: raadpleeg `./docs/specifications/ocpp-1.6 edition 2.pdf` of de JSON schemas in `./docs/schemas/json/`.
