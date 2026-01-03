# OCPP 1.6 Veldspecificatie voor DataLab Techniek

**Datum:** 2025-11-06
**Bron:** IVU OCPP 1.6 JSON export logs (`sample_ivu_log.json`)
**Doelgroep:** Data Ingestion team (Filebeat/Logstash)

---

## 1. BERICHT FLOW - LAADSESSIE LEVENSCYCLUS

**Chronologische volgorde berichten zoals geobserveerd in sample_ivu_log.json:**

```
┌─────────────────────────────────────────────────────────────────┐
│ 1. StatusNotification → status: "Available"                     │
│    ChargePoint meldt: laadpunt vrij                             │
├─────────────────────────────────────────────────────────────────┤
│ 2. StatusNotification → status: "Preparing"                     │
│    ChargePoint meldt: voertuig aangesloten, sessie voorbereiden │
├─────────────────────────────────────────────────────────────────┤
│ 3. StatusNotification → status: "Charging"                      │
│    ChargePoint meldt: laden gestart                             │
├─────────────────────────────────────────────────────────────────┤
│ 4. StartTransaction (CALL, type 2)                              │
│    ChargePoint → CentralSystem                                  │
│    UniqueId: "124:19290"                                        │
│    Bevat: connectorId, idTag, meterStart, timestamp             │
├─────────────────────────────────────────────────────────────────┤
│ 5. StartTransaction (CALLRESULT, type 3)                        │
│    CentralSystem → ChargePoint                                  │
│    UniqueId: "124:19290" (zelfde als CALL)                      │
│    Bevat: transactionId (20) ← KRITISCH VOOR KOPPELING          │
├─────────────────────────────────────────────────────────────────┤
│ 6. MeterValues (CALL, type 2) - eerste meting                   │
│    Context: "Transaction.Begin"                                 │
│    Bevat: transactionId, SoC=82%, Power=0W (nog niet gestart)  │
├─────────────────────────────────────────────────────────────────┤
│ 7. SetChargingProfile (CALL, type 2)                            │
│    CentralSystem → ChargePoint                                  │
│    Bevat: transactionId, chargingSchedulePeriod (target limits) │
├─────────────────────────────────────────────────────────────────┤
│ 8. MeterValues (CALL, type 2) - periodieke metingen             │
│    Context: "Sample.Periodic"                                   │
│    Interval: ~30 seconden                                       │
│    Bevat: Power=4224W, SoC=81%, Voltage=716V, Current=5A        │
├─────────────────────────────────────────────────────────────────┤
│ 9. SetChargingProfile updates (sporadisch)                      │
│    Bij wijziging laadprofiel                                    │
├─────────────────────────────────────────────────────────────────┤
│ 10. MeterValues blijft periodiek komen...                       │
│     SoC stijgt: 81% → 82%                                       │
│     Power blijft ~4224W                                         │
├─────────────────────────────────────────────────────────────────┤
│ 11. StopTransaction (CALL, type 2)                              │
│     ChargePoint → CentralSystem                                 │
│     Bevat: transactionId, reason, meterStop, timestamp          │
│     + transactionData[] met volledige sessie history            │
├─────────────────────────────────────────────────────────────────┤
│ 12. StatusNotification → status: "Finishing"                    │
│     ChargePoint meldt: sessie afronden                          │
├─────────────────────────────────────────────────────────────────┤
│ 13. StatusNotification → status: "Available"                    │
│     ChargePoint meldt: terug naar beschikbaar                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. IVU LOG STRUCTUUR

### Toplevel JSON structuur

```json
{
  "config": {
    "beginOfRecording": "2025-10-15T07:00:27.681+02:00",
    "chargePointId": "HVC01",
    "protocolName": "ocpp.1_6.default"
  },
  "messages": [
    {
      "source": "ChargePoint",  // of "CentralSystem"
      "timestamp": "2025-10-15T22:41:21.777+02:00",
      "messageString": "wsText: \"[2,\\\"124:19290\\\",\\\"StartTransaction\\\",{...}]\""
    }
  ]
}
```

### OCPP message array in wsText

Formaat: `[messageType, uniqueId, action, payload]`

**messageType:**
- `2` = CALL (request van ChargePoint naar CentralSystem, of vice versa)
- `3` = CALLRESULT (response)
- `4` = CALLERROR (error response, niet in sample)

**Voorbeeld:**
```json
[2, "124:19290", "StartTransaction", {"connectorId": 4, "idTag": "VID:001681052EB6", ...}]
[3, "124:19290", {"transactionId": 20}]
```

---

## 3. REALTIME DASHBOARD - BENODIGDE VELDEN

**Use case:** Continu tonen welk voertuig onder welke laadkap welke SoC heeft en met welk vermogen (actual/target) wordt opgeladen.

### 3.1 Laadkap + Voertuig identificatie

**Bron:** `config` + `StartTransaction` CALL + CALLRESULT

```json
// Top-level config
config.chargePointId                    → "HVC01"

// StartTransaction CALL [2, "124:19290", "StartTransaction", {...}]
[3].connectorId                         → 4
[3].idTag                               → "VID:001681052EB6"

// StartTransaction CALLRESULT [3, "124:19290", {...}]
[2].transactionId                       → 20
```

| Veld | JSON pad | Voorbeeld | Gebruik |
|------|----------|-----------|---------|
| `chargePointId` | `config.chargePointId` | `"HVC01"` | Laadkap ID |
| `connectorId` | `[3].connectorId` | `4` | Laadpunt nummer (1-4) |
| `idTag` | `[3].idTag` | `"VID:001681052EB6"` | Voertuig ID |
| `transactionId` | `[2].transactionId` | `20` | Sessie ID (uit CALLRESULT) |

### 3.2 Realtime metingen (MeterValues)

**Bron:** `MeterValues` CALL berichten, action = "MeterValues"

**Voorbeeld uit sample (regel 26478):**
```json
[2, "124:19292", "MeterValues", {
  "connectorId": 4,
  "transactionId": 20,
  "meterValue": [{
    "timestamp": "2025-10-15T20:41:52.068Z",
    "sampledValue": [
      {
        "unit": "W",
        "context": "Sample.Periodic",
        "measurand": "Power.Active.Import",
        "value": "4224"
      },
      {
        "unit": "Percent",
        "context": "Sample.Periodic",
        "measurand": "SoC",
        "location": "EV",
        "value": "81"
      },
      {
        "unit": "V",
        "context": "Sample.Periodic",
        "measurand": "Voltage",
        "value": "716"
      },
      {
        "unit": "A",
        "context": "Sample.Periodic",
        "measurand": "Current.Import",
        "value": "5"
      },
      {
        "unit": "Wh",
        "context": "Sample.Periodic",
        "format": "Raw",
        "measurand": "Energy.Active.Import.Register",
        "location": "Outlet",
        "value": "416.0"
      }
    ]
  }]
}]
```

**Extractie logica:**

| Veld | Filter | JSON pad | Type | Gebruik |
|------|--------|----------|------|---------|
| `transactionId` | - | `[3].transactionId` | int | Sessie koppeling |
| `timestamp` | - | `[3].meterValue[0].timestamp` | ISO8601 | Meettijdstip |
| `power_W` | `measurand == "Power.Active.Import"` | `sampledValue[*].value` | float | **Actueel vermogen** |
| `soc_pct` | `measurand == "SoC"` | `sampledValue[*].value` | float | **State of Charge** |
| `voltage_V` | `measurand == "Voltage"` | `sampledValue[*].value` | float | Spanning |
| `current_A` | `measurand == "Current.Import"` | `sampledValue[*].value` | float | Stroomsterkte |
| `energy_Wh` | `measurand == "Energy.Active.Import.Register"` | `sampledValue[*].value` | float | Cumulatief verbruik |

**Context waarden:**
- `"Transaction.Begin"` - Eerste meting bij sessiestart
- `"Sample.Periodic"` - Reguliere periodieke metingen (~30s interval)
- `"Sample.Clock"` - Klok-gestuurde samples (minder frequent)

### 3.3 Target laadvermogen (SetChargingProfile)

**Bron:** `SetChargingProfile` CALL berichten

**Voorbeeld uit sample (regel 26448):**
```json
[2, "5fc27eca-e623-40b4-9f18-f0d8072d8e56", "SetChargingProfile", {
  "connectorId": 4,
  "csChargingProfiles": {
    "chargingProfileId": 4,
    "stackLevel": 4,
    "chargingProfilePurpose": "TxProfile",
    "chargingProfileKind": "Absolute",
    "chargingSchedule": {
      "startSchedule": "2025-10-15T20:41:22.000Z",
      "chargingRateUnit": "W",
      "chargingSchedulePeriod": [
        {"startPeriod": 0, "limit": 5000},
        {"startPeriod": 1856, "limit": 90000},
        {"startPeriod": 3590, "limit": 0},
        {"startPeriod": 3600, "limit": 0}
      ]
    },
    "transactionId": 20
  }
}]
```

**Extractie logica:**

| Veld | JSON pad | Type | Gebruik |
|------|----------|------|---------|
| `transactionId` | `[3].csChargingProfiles.transactionId` | int | Sessie koppeling |
| `chargingProfileId` | `[3].csChargingProfiles.chargingProfileId` | int | Profiel ID |
| `startSchedule` | `[3].csChargingProfiles.chargingSchedule.startSchedule` | ISO8601 | Profiel starttijd |
| `chargingRateUnit` | `[3].csChargingProfiles.chargingSchedule.chargingRateUnit` | string | `"W"` of `"A"` |
| `target_power_W` | `[3].csChargingProfiles.chargingSchedule.chargingSchedulePeriod[0].limit` | float | **Huidige target limiet** |

**Interpretatie chargingSchedulePeriod:**
- Array van periodes met `startPeriod` (seconden vanaf `startSchedule`) en `limit` (max vermogen/stroom)
- Eerste element (`startPeriod: 0`) = huidige actieve limiet voor dashboard
- In sample: eerst 5000W (5kW), na 1856s omhoog naar 90000W (90kW), na 3590s naar 0W (stop)

### 3.4 Connector status (StatusNotification)

**Bron:** `StatusNotification` CALL berichten

**Voorbeeld uit sample:**
```json
[2, "124:19289", "StatusNotification", {
  "connectorId": 4,
  "errorCode": "NoError",
  "status": "Charging",
  "timestamp": "2025-10-15T20:41:21.548Z"
}]
```

**Status waarden:**
- `"Available"` - Beschikbaar voor nieuwe sessie
- `"Preparing"` - Voertuig aangesloten, autorisatie bezig
- `"Charging"` - Actief aan het laden
- `"Finishing"` - Sessie afronden
- `"Faulted"` - Fout opgetreden
- `"Unavailable"` - Buiten dienst

---

## 4. ANALYTICS - BENODIGDE VELDEN

**Use case:** Achteraf analyses van performance, laadsessies, laadprofielen, bezetting, statussen.

### 4.1 Sessie metadata

**Bron:** `StartTransaction` CALL + CALLRESULT + `StopTransaction` CALL

**StartTransaction CALL (regel 26428):**
```json
[2, "124:19290", "StartTransaction", {
  "connectorId": 4,
  "idTag": "VID:001681052EB6",
  "meterStart": 0,
  "timestamp": "2025-10-15T20:41:21.573Z"
}]
```

**StartTransaction CALLRESULT:**
```json
[3, "124:19290", {
  "idTagInfo": {
    "parentIdTag": "VID:001681052EB6",
    "status": "Accepted"
  },
  "transactionId": 20
}]
```

**Koppeling:** Via `uniqueId` ("124:19290") CALL koppelen aan CALLRESULT voor `transactionId`

| Veld | Bron | JSON pad | Type | Gebruik |
|------|------|----------|------|---------|
| `uniqueId` | StartTransaction CALL | `[1]` | string | Koppeling CALL→CALLRESULT |
| `transactionId` | StartTransaction CALLRESULT | `[2].transactionId` | int | **Sessie primaire sleutel** |
| `chargePointId` | config | `config.chargePointId` | string | Laadkap |
| `connectorId` | StartTransaction CALL | `[3].connectorId` | int | Laadpunt |
| `idTag` | StartTransaction CALL | `[3].idTag` | string | Voertuig ID |
| `meterStart` | StartTransaction CALL | `[3].meterStart` | int | Meterstand start (Wh) |
| `start_timestamp` | StartTransaction CALL | `[3].timestamp` | ISO8601 | Sessie starttijd |
| `authorization_status` | StartTransaction CALLRESULT | `[2].idTagInfo.status` | string | `"Accepted"` / `"Blocked"` |

### 4.2 Sessie afsluiting

**Bron:** `StopTransaction` CALL

**Voorbeeld (vereenvoudigd):**
```json
[2, "124:20410", "StopTransaction", {
  "transactionId": 20,
  "reason": "Local",
  "timestamp": "2025-10-16T05:58:58.017Z",
  "meterStop": 440,
  "transactionData": [
    {
      "timestamp": "2025-10-15T20:41:21.580Z",
      "sampledValue": [
        {"context": "Transaction.Begin", "measurand": "SoC", "value": "82"},
        {"context": "Transaction.Begin", "measurand": "Power.Active.Import", "value": "0"},
        {"context": "Transaction.Begin", "measurand": "Energy.Active.Import.Register", "value": "0.0"}
      ]
    },
    // ... alle periodieke samples ...
    {
      "timestamp": "2025-10-16T05:58:52.017Z",
      "sampledValue": [
        {"context": "Transaction.End", "measurand": "SoC", "value": "82"},
        {"context": "Transaction.End", "measurand": "Power.Active.Import", "value": "0"},
        {"context": "Transaction.End", "measurand": "Energy.Active.Import.Register", "value": "440.0"}
      ]
    }
  ]
}]
```

| Veld | JSON pad | Type | Gebruik |
|------|----------|------|---------|
| `transactionId` | `[3].transactionId` | int | Sessie koppeling |
| `stop_timestamp` | `[3].timestamp` | ISO8601 | Sessie eindtijd |
| `reason` | `[3].reason` | string | **Stop reden** |
| `meterStop` | `[3].meterStop` | int | Meterstand einde (Wh) |

**Stop reason waarden:**
- `"Local"` - Gebruiker gestopt via laadkabel/app
- `"Remote"` - Gestopt via CentralSystem
- `"PowerLoss"` - Stroomuitval
- `"EmergencyStop"` - Noodstop
- `"EVDisconnected"` - Voertuig losgekoppeld
- `"Other"` - Overig

### 4.3 SoC begin/einde uit transactionData

**Context filters:**
- `"Transaction.Begin"` + `measurand: "SoC"` → SoC bij start
- `"Transaction.End"` + `measurand: "SoC"` → SoC bij einde

**Extractie:**
```python
for data_block in stop_transaction['transactionData']:
    for sample in data_block['sampledValue']:
        if sample['measurand'] == 'SoC':
            if sample['context'] == 'Transaction.Begin':
                soc_begin = float(sample['value'])
            elif sample['context'] == 'Transaction.End':
                soc_end = float(sample['value'])
```

| Veld | Filter | Type | Gebruik |
|------|--------|------|---------|
| `soc_begin_pct` | `context=="Transaction.Begin"` + `measurand=="SoC"` | float | SoC bij aanvang |
| `soc_end_pct` | `context=="Transaction.End"` + `measurand=="SoC"` | float | SoC bij afsluiting |

### 4.4 Energie en vermogen aggregaties

**Berekeningsvelden uit MeterValues timeseries:**

| Veld | Berekening | Type | Eenheid | Gebruik |
|------|------------|------|---------|---------|
| `energy_consumed_Wh` | `meterStop - meterStart` | float | Wh | Totaal verbruik |
| `energy_consumed_kWh` | `energy_consumed_Wh / 1000` | float | kWh | Totaal verbruik |
| `duration_sec` | `stop_timestamp - start_timestamp` | float | sec | Sessieduur |
| `duration_hours` | `duration_sec / 3600` | float | h | Sessieduur |
| `power_peak_W` | `MAX(Power.Active.Import)` | float | W | Piek vermogen |
| `power_avg_W` | `energy_consumed_Wh * 3600 / duration_sec` | float | W | Gemiddeld vermogen |
| `soc_delta_pct` | `soc_end - soc_begin` | float | % | SoC toename |

### 4.5 Laadprofiel tracking

**Bron:** Alle `SetChargingProfile` berichten met matching `transactionId`

| Veld | Bron | Type | Gebruik |
|------|------|------|---------|
| `has_tx_profile` | SetChargingProfile aanwezig voor `transactionId` | boolean | Indicator profiel actief |
| `profile_updates_count` | Aantal SetChargingProfile berichten | int | Aantal profielwijzigingen |
| `initial_limit_W` | Eerste `chargingSchedulePeriod[0].limit` | float | Initieel target vermogen |

### 4.6 Bezetting en status timeline

**Bron:** Alle `StatusNotification` berichten voor connector

**Analytics queries:**
- Tijdsduur per status (Available, Preparing, Charging, Finishing)
- Aantal transities tussen statussen
- Error frequentie (`errorCode != "NoError"`)

| Veld | JSON pad | Type | Gebruik |
|------|----------|------|---------|
| `status` | `[3].status` | string | Connector status |
| `errorCode` | `[3].errorCode` | string | Foutcode |
| `timestamp` | `[3].timestamp` | ISO8601 | Status wijzigingstijd |

---

## 5. VOORBEELDCODE - VELD EXTRACTIE

```python
import json
from typing import Dict, List, Optional

def parse_ws_text(message_string: str) -> Optional[List]:
    """
    Extract OCPP array from IVU wsText field.

    Input:  'wsText: "[2,\\"124:19290\\",\\"StartTransaction\\",{...}]"'
    Output: [2, "124:19290", "StartTransaction", {...}]
    """
    if "wsText:" not in message_string:
        return None

    # Extract quoted string after "wsText:"
    ws_text = message_string.split("wsText:", 1)[1].strip()

    # Remove surrounding quotes and leading space
    if ws_text.startswith(' "') and ws_text.endswith('"'):
        ws_text = ws_text[2:-1]

    # Decode escaped characters
    ws_text = ws_text.encode('utf-8').decode('unicode_escape')

    # Parse JSON array
    try:
        ocpp_msg = json.loads(ws_text)
        return ocpp_msg if isinstance(ocpp_msg, list) else None
    except:
        return None


def extract_realtime_fields(ocpp_msg: List, config: Dict) -> Optional[Dict]:
    """
    Extract realtime dashboard fields from OCPP message.

    Returns dict met fields voor realtime streaming naar dashboard.
    """
    if len(ocpp_msg) < 4:
        return None

    msg_type, unique_id, action = ocpp_msg[0], ocpp_msg[1], ocpp_msg[2]
    payload = ocpp_msg[3] if len(ocpp_msg) > 3 else {}

    # MeterValues - realtime metingen
    if msg_type == 2 and action == "MeterValues":
        result = {
            "message_type": "meter_values",
            "chargePointId": config.get("chargePointId"),
            "connectorId": payload.get("connectorId"),
            "transactionId": payload.get("transactionId"),
            "timestamp": None,
            "power_W": None,
            "soc_pct": None,
            "voltage_V": None,
            "current_A": None,
            "energy_Wh": None
        }

        # Parse meterValue array
        for meter_value in payload.get("meterValue", []):
            result["timestamp"] = meter_value.get("timestamp")

            for sampled_value in meter_value.get("sampledValue", []):
                measurand = sampled_value.get("measurand")
                value = sampled_value.get("value")

                if measurand == "Power.Active.Import":
                    result["power_W"] = float(value)
                elif measurand == "SoC":
                    result["soc_pct"] = float(value)
                elif measurand == "Voltage":
                    result["voltage_V"] = float(value)
                elif measurand == "Current.Import":
                    result["current_A"] = float(value)
                elif measurand == "Energy.Active.Import.Register":
                    result["energy_Wh"] = float(value)

        return result

    # SetChargingProfile - target power
    elif msg_type == 2 and action == "SetChargingProfile":
        cs_profiles = payload.get("csChargingProfiles", {})
        schedule = cs_profiles.get("chargingSchedule", {})
        periods = schedule.get("chargingSchedulePeriod", [])

        return {
            "message_type": "charging_profile",
            "transactionId": cs_profiles.get("transactionId"),
            "chargingProfileId": cs_profiles.get("chargingProfileId"),
            "chargingRateUnit": schedule.get("chargingRateUnit"),
            "startSchedule": schedule.get("startSchedule"),
            "target_limit": periods[0].get("limit") if periods else None,
            "schedule_periods": periods
        }

    # StartTransaction CALLRESULT - transactionId
    elif msg_type == 3 and "transactionId" in payload:
        return {
            "message_type": "transaction_started",
            "unique_id": unique_id,
            "transactionId": payload.get("transactionId"),
            "authorization_status": payload.get("idTagInfo", {}).get("status")
        }

    # StatusNotification
    elif msg_type == 2 and action == "StatusNotification":
        return {
            "message_type": "status_notification",
            "connectorId": payload.get("connectorId"),
            "status": payload.get("status"),
            "errorCode": payload.get("errorCode"),
            "timestamp": payload.get("timestamp")
        }

    return None


def extract_analytics_fields(ocpp_msg: List, config: Dict) -> Optional[Dict]:
    """
    Extract analytics fields from OCPP message.

    Returns dict voor batch analytics warehouse.
    """
    if len(ocpp_msg) < 4:
        return None

    msg_type, unique_id, action = ocpp_msg[0], ocpp_msg[1], ocpp_msg[2]
    payload = ocpp_msg[3] if len(ocpp_msg) > 3 else {}

    # StartTransaction CALL
    if msg_type == 2 and action == "StartTransaction":
        return {
            "event_type": "session_start_call",
            "unique_id": unique_id,
            "chargePointId": config.get("chargePointId"),
            "connectorId": payload.get("connectorId"),
            "idTag": payload.get("idTag"),
            "meterStart": payload.get("meterStart"),
            "start_timestamp": payload.get("timestamp")
        }

    # StartTransaction CALLRESULT
    elif msg_type == 3 and "transactionId" in payload:
        return {
            "event_type": "session_start_result",
            "unique_id": unique_id,  # Koppel aan CALL
            "transactionId": payload.get("transactionId"),
            "authorization_status": payload.get("idTagInfo", {}).get("status")
        }

    # StopTransaction CALL
    elif msg_type == 2 and action == "StopTransaction":
        result = {
            "event_type": "session_stop",
            "transactionId": payload.get("transactionId"),
            "reason": payload.get("reason"),
            "stop_timestamp": payload.get("timestamp"),
            "meterStop": payload.get("meterStop"),
            "soc_begin_pct": None,
            "soc_end_pct": None,
            "transaction_data_samples": []
        }

        # Extract SoC begin/end uit transactionData
        for tx_data in payload.get("transactionData", []):
            sample_dict = {"timestamp": tx_data.get("timestamp")}

            for sv in tx_data.get("sampledValue", []):
                measurand = sv.get("measurand")
                context = sv.get("context")
                value = sv.get("value")

                if measurand == "SoC":
                    if context == "Transaction.Begin":
                        result["soc_begin_pct"] = float(value)
                    elif context == "Transaction.End":
                        result["soc_end_pct"] = float(value)

                sample_dict[measurand] = value

            result["transaction_data_samples"].append(sample_dict)

        return result

    # MeterValues - timeseries voor analytics
    elif msg_type == 2 and action == "MeterValues":
        samples = []
        for meter_value in payload.get("meterValue", []):
            sample = {
                "timestamp": meter_value.get("timestamp"),
                "context": None
            }

            for sv in meter_value.get("sampledValue", []):
                measurand = sv.get("measurand")
                value = sv.get("value")
                context = sv.get("context")

                sample["context"] = context
                sample[measurand] = float(value) if value else None

            samples.append(sample)

        return {
            "event_type": "meter_values",
            "transactionId": payload.get("transactionId"),
            "connectorId": payload.get("connectorId"),
            "samples": samples
        }

    return None


# GEBRUIK
def process_ivu_log(log_path: str):
    """
    Verwerk IVU log en stream naar realtime + analytics outputs.
    """
    with open(log_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    config = data.get("config", {})
    messages = data.get("messages", [])

    # Output streams
    realtime_stream = []
    analytics_events = []

    for msg in messages:
        msg_string = msg.get("messageString", "")
        source = msg.get("source")
        timestamp = msg.get("timestamp")

        # Parse OCPP message
        ocpp_msg = parse_ws_text(msg_string)
        if not ocpp_msg:
            continue

        # Extract realtime fields
        rt_fields = extract_realtime_fields(ocpp_msg, config)
        if rt_fields:
            rt_fields["_source"] = source
            rt_fields["_ivu_timestamp"] = timestamp
            realtime_stream.append(rt_fields)

        # Extract analytics fields
        analytics_fields = extract_analytics_fields(ocpp_msg, config)
        if analytics_fields:
            analytics_fields["_source"] = source
            analytics_fields["_ivu_timestamp"] = timestamp
            analytics_events.append(analytics_fields)

    return realtime_stream, analytics_events


# OUTPUT VOORBEELD
if __name__ == "__main__":
    rt, analytics = process_ivu_log("tools/session_extractor/examples/sample_ivu_log.json")

    print("=== REALTIME STREAM (MeterValues samples) ===")
    for entry in [e for e in rt if e.get("message_type") == "meter_values"][-3:]:
        print(f"{entry['chargePointId']}-C{entry['connectorId']} TxId={entry['transactionId']}: "
              f"SoC={entry['soc_pct']}% Power={entry['power_W']}W @ {entry['timestamp']}")

    print("\n=== ANALYTICS (session events) ===")
    for event in [e for e in analytics if "session" in e.get("event_type", "")][:5]:
        print(f"{event['event_type']}: {event}")
```

---

## 6. LOGSTASH FILTER CONFIGURATIE

```ruby
filter {
  # Skip non-wsText messages
  if [messageString] !~ /wsText:/ {
    drop { }
  }

  # Extract wsText content
  grok {
    match => { "messageString" => 'wsText: "%{GREEDYDATA:ocpp_raw}"' }
  }

  # Unescape JSON string
  mutate {
    gsub => [
      "ocpp_raw", '\\"', '"',
      "ocpp_raw", '\\\\', '\\'
    ]
  }

  # Parse OCPP array
  json {
    source => "ocpp_raw"
    target => "ocpp"
  }

  # Extract message type, uniqueId, action
  ruby {
    code => '
      ocpp = event.get("ocpp")
      if ocpp && ocpp.is_a?(Array) && ocpp.length >= 3
        event.set("ocpp_msg_type", ocpp[0])
        event.set("ocpp_unique_id", ocpp[1])
        event.set("ocpp_action", ocpp[2]) if ocpp.length >= 3
        event.set("ocpp_payload", ocpp[3]) if ocpp.length >= 4
      end
    '
  }

  # Extract chargePointId from config (top-level)
  if [config][chargePointId] {
    mutate {
      add_field => { "chargePointId" => "%{[config][chargePointId]}" }
    }
  }

  # MeterValues extractie
  if [ocpp_action] == "MeterValues" and [ocpp_msg_type] == 2 {
    ruby {
      code => '
        payload = event.get("ocpp_payload")

        event.set("transactionId", payload["transactionId"])
        event.set("connectorId", payload["connectorId"])

        # Parse meterValue array
        meter_values = payload["meterValue"] || []
        meter_values.each do |mv|
          event.set("sample_timestamp", mv["timestamp"])

          (mv["sampledValue"] || []).each do |sv|
            case sv["measurand"]
            when "Power.Active.Import"
              event.set("power_W", sv["value"].to_f)
            when "SoC"
              event.set("soc_pct", sv["value"].to_f)
            when "Voltage"
              event.set("voltage_V", sv["value"].to_f)
            when "Current.Import"
              event.set("current_A", sv["value"].to_f)
            when "Energy.Active.Import.Register"
              event.set("energy_Wh", sv["value"].to_f)
            end

            # Capture context
            event.set("sample_context", sv["context"]) if sv["context"]
          end
        end
      '
    }

    mutate {
      add_tag => [ "realtime_dashboard", "analytics" ]
    }
  }

  # SetChargingProfile extractie
  if [ocpp_action] == "SetChargingProfile" and [ocpp_msg_type] == 2 {
    ruby {
      code => '
        payload = event.get("ocpp_payload")
        cs = payload["csChargingProfiles"] || {}
        schedule = cs["chargingSchedule"] || {}
        periods = schedule["chargingSchedulePeriod"] || []

        event.set("transactionId", cs["transactionId"])
        event.set("chargingProfileId", cs["chargingProfileId"])
        event.set("chargingRateUnit", schedule["chargingRateUnit"])
        event.set("startSchedule", schedule["startSchedule"])
        event.set("target_limit", periods[0]["limit"]) if periods.any?
      '
    }

    mutate {
      add_tag => [ "realtime_dashboard", "analytics" ]
    }
  }

  # StartTransaction CALL
  if [ocpp_action] == "StartTransaction" and [ocpp_msg_type] == 2 {
    ruby {
      code => '
        payload = event.get("ocpp_payload")
        event.set("connectorId", payload["connectorId"])
        event.set("idTag", payload["idTag"])
        event.set("meterStart", payload["meterStart"])
        event.set("start_timestamp", payload["timestamp"])
      '
    }

    mutate {
      add_tag => [ "analytics", "session_start_call" ]
    }
  }

  # StartTransaction CALLRESULT
  if [ocpp_msg_type] == 3 and [ocpp_payload][transactionId] {
    ruby {
      code => '
        payload = event.get("ocpp_payload")
        event.set("transactionId", payload["transactionId"])
        event.set("authorization_status", payload.dig("idTagInfo", "status"))
      '
    }

    mutate {
      add_tag => [ "analytics", "session_start_result" ]
    }
  }

  # StopTransaction CALL
  if [ocpp_action] == "StopTransaction" and [ocpp_msg_type] == 2 {
    ruby {
      code => '
        payload = event.get("ocpp_payload")
        event.set("transactionId", payload["transactionId"])
        event.set("stop_reason", payload["reason"])
        event.set("stop_timestamp", payload["timestamp"])
        event.set("meterStop", payload["meterStop"])

        # Extract SoC begin/end
        (payload["transactionData"] || []).each do |tx_data|
          (tx_data["sampledValue"] || []).each do |sv|
            if sv["measurand"] == "SoC"
              if sv["context"] == "Transaction.Begin"
                event.set("soc_begin_pct", sv["value"].to_f)
              elsif sv["context"] == "Transaction.End"
                event.set("soc_end_pct", sv["value"].to_f)
              end
            end
          end
        end
      '
    }

    mutate {
      add_tag => [ "analytics", "session_stop" ]
    }
  }

  # StatusNotification
  if [ocpp_action] == "StatusNotification" and [ocpp_msg_type] == 2 {
    ruby {
      code => '
        payload = event.get("ocpp_payload")
        event.set("connectorId", payload["connectorId"])
        event.set("connector_status", payload["status"])
        event.set("errorCode", payload["errorCode"])
        event.set("status_timestamp", payload["timestamp"])
      '
    }

    mutate {
      add_tag => [ "analytics", "status_notification" ]
    }
  }
}

output {
  # Realtime naar Kafka/Redis/WebSocket endpoint
  if "realtime_dashboard" in [tags] {
    kafka {
      topic_id => "ocpp_realtime"
      codec => json
      bootstrap_servers => "kafka:9092"
    }
  }

  # Analytics naar Elasticsearch/ClickHouse/DataWarehouse
  if "analytics" in [tags] {
    elasticsearch {
      hosts => ["elasticsearch:9200"]
      index => "ocpp_analytics_%{+YYYY.MM}"
    }
  }

  # Debug output (optioneel)
  # stdout { codec => rubydebug }
}
```

---

## 7. KRITISCHE OPMERKINGEN

### 7.1 TransactionId koppeling

**BELANGRIJK:** De `transactionId` staat NIET in de StartTransaction CALL!

**Flow:**
1. StartTransaction CALL (`msg_type=2`) bevat: `uniqueId`, `connectorId`, `idTag`, `meterStart`
2. StartTransaction CALLRESULT (`msg_type=3`) bevat: `transactionId`
3. Koppeling via `uniqueId` veld (`[1]`)

**Voorbeeld:**
```json
// CALL
[2, "124:19290", "StartTransaction", {...}]  // Geen transactionId hier!

// CALLRESULT
[3, "124:19290", {"transactionId": 20}]      // TransactionId komt uit response
```

**Logstash strategie:**
- Sla StartTransaction CALL tijdelijk op in cache (bijv. memcached) met `uniqueId` als key
- Bij CALLRESULT: lookup in cache, merge velden, publiceer compleet event
- Of: post-processing in analytics pipeline

### 7.2 MeterValues context

**Context filter cruciaal voor juiste interpretatie:**

| Context | Betekenis | Gebruik |
|---------|-----------|---------|
| `"Transaction.Begin"` | Eerste meting bij sessiestart | Baseline waarden (SoC start, Energy=0) |
| `"Sample.Periodic"` | Reguliere ~30s metingen | **Realtime dashboard streaming** |
| `"Sample.Clock"` | Klok-sync metingen | Lagere frequentie, minder belangrijk |
| `"Transaction.End"` | Laatste meting (in StopTransaction) | Finale waarden (SoC end) |

**Realtime dashboard:** Filter ALLEEN op `"Sample.Periodic"` voor live updates.

### 7.3 SetChargingProfile dynamiek

- **Frequent updates:** In sample komen SetChargingProfile berichten regelmatig (elke paar minuten)
- **Huidige limiet:** Altijd `chargingSchedulePeriod[0].limit` gebruiken (eerste element = actief)
- **Eenheid:** Check `chargingRateUnit`: `"W"` (Watt) of `"A"` (Ampère)

**Dashboard implementatie:**
- Houd laatste SetChargingProfile per `transactionId` bij
- Update target power bij elke nieuwe SetChargingProfile
- Toon delta tussen `power_W` (actual) en `target_limit` (target)

### 7.4 SoC betrouwbaarheid

**Beste bron voor SoC begin/einde:**
StopTransaction → `transactionData[]` met context filters

**Waarom niet MeterValues?**
- MeterValues kan incomplete zijn (niet elk voertuig stuurt altijd SoC)
- StopTransaction bevat gegarandeerde begin/eind waarden
- Eerste en laatste sample in `transactionData` zijn normatief

**Analytics berekening:**
```python
soc_delta = soc_end - soc_begin
charge_efficiency = (soc_delta / 100) * battery_capacity_kWh / energy_consumed_kWh
```

### 7.5 Timing en timezone

**Veldnamen:**
- `messages[*].timestamp` - IVU systeem tijd (lokale TZ, `+02:00`)
- `[3].timestamp` - OCPP bericht tijd (UTC, `Z` suffix)

**Conversie noodzakelijk:**
```python
from datetime import datetime

# IVU timestamp (lokaal)
ivu_ts = "2025-10-15T22:41:21.777+02:00"
dt_ivu = datetime.fromisoformat(ivu_ts)

# OCPP timestamp (UTC)
ocpp_ts = "2025-10-15T20:41:21.573Z"
dt_ocpp = datetime.fromisoformat(ocpp_ts.replace("Z", "+00:00"))
```

**Advies:** Converteer alles naar UTC voor opslag, toon lokale tijd in dashboard frontend.

### 7.6 Privacy en AVG

**Persoonsgegeven veld:**
- `idTag` (vehicleId) kan privacy-gevoelig zijn (kenteken, gebruikers-ID, RFID)

**Maatregelen:**
- **Realtime:** Pseudonimiseer voor dashboard (hash of mask laatste cijfers)
- **Analytics:** Sla volledig op met access control, log toegang
- **Retentie:** Bepaal bewaartermijn per use case
- **Rechten:** Implementeer inzage/verwijder requests (AVG Art. 15, 17)

**Voorbeeld pseudonimisatie:**
```python
import hashlib

def pseudonimize_idtag(idtag: str, salt: str) -> str:
    """Hash idTag voor realtime display."""
    return hashlib.sha256(f"{idtag}{salt}".encode()).hexdigest()[:12]

# VID:001681052EB6 → a4f3c8e9b2d1
```

### 7.7 Error handling

**Ontbrekende velden:**
- Niet elk voertuig stuurt SoC, Voltage, Current
- Check aanwezigheid met `get()` of `None` defaults

**Foute berichten:**
- Sommige `wsText` velden bevatten geen geldige JSON (bijv. `"wsPongMessage"`)
- Valideer `msg_type` en array lengte voor extractie

**Incomplete sessies:**
- StartTransaction zonder StopTransaction (nog actief of crash)
- Mark in database als `status="active"` vs `"completed"`

---

**Referentie:**
- Sample log: `tools/session_extractor/examples/sample_ivu_log.json`
- Parser referentie: `tools/session_extractor/parse_ivu_ocpp.py`
- OCPP 1.6 specificatie: `docs/specifications/ocpp-1.6 edition 2.pdf`
