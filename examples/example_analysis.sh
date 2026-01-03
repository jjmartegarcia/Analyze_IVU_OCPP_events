#!/bin/bash
#
# Voorbeeld Script: OCPP Charging Profile Analyse
#
# Dit script laat zien hoe je verschillende analyses kunt uitvoeren
# op OCPP logfiles.

set -e  # Stop bij errors

echo "=================================================="
echo "OCPP Charging Profile Analysis - Examples"
echo "=================================================="
echo ""

# Configuratie
DATA_DIR="./data"
OUTPUT_DIR="./output"
SRC_DIR="./src"

# Maak output directory
mkdir -p "$OUTPUT_DIR"

# 1. Quick Overview
echo "1. QUICK OVERVIEW - Compacte tabel van alle sessies"
echo "---------------------------------------------------"
python3 "$SRC_DIR/quick_session_overview.py" "$DATA_DIR"/*.json --max-lines 10000
echo ""
read -p "Druk op Enter voor volgende voorbeeld..."
echo ""

# 2. Gedetailleerde Analyse
echo "2. GEDETAILLEERDE ANALYSE - Eerste 3 sessies met profiel details"
echo "-----------------------------------------------------------------"
python3 "$SRC_DIR/analyze_charging_profiles.py" "$DATA_DIR"/events_202512310000.json \
  --max-lines 10000 \
  | head -80
echo ""
read -p "Druk op Enter voor volgende voorbeeld..."
echo ""

# 3. JSON Export
echo "3. JSON EXPORT - Volledige analyse naar bestand"
echo "------------------------------------------------"
python3 "$SRC_DIR/analyze_charging_profiles.py" "$DATA_DIR"/*.json \
  --max-lines 10000 \
  --output "$OUTPUT_DIR/full_analysis.json"
echo ""
echo "Output bestand: $OUTPUT_DIR/full_analysis.json"
echo "Top 5 regels:"
head -5 "$OUTPUT_DIR/full_analysis.json"
echo "..."
echo ""
read -p "Druk op Enter voor volgende voorbeeld..."
echo ""

# 4. Filter op CMS Profiel
echo "4. FILTER - Alleen sessies zonder CMS profiel (default laden)"
echo "--------------------------------------------------------------"
python3 "$SRC_DIR/analyze_charging_profiles.py" "$DATA_DIR"/*.json \
  --max-lines 10000 \
  --no-cms-profile \
  --summary-only
echo ""
read -p "Druk op Enter voor volgende voorbeeld..."
echo ""

# 5. Filter op CMS Profiel (alleen met)
echo "5. FILTER - Alleen sessies MET CMS profiel (smart charging)"
echo "------------------------------------------------------------"
python3 "$SRC_DIR/quick_session_overview.py" "$DATA_DIR"/*.json \
  --max-lines 10000 \
  --cms-only
echo ""
read -p "Druk op Enter voor volgende voorbeeld..."
echo ""

# 6. Statistieken Extractie
echo "6. STATISTIEKEN - Bereken gemiddelden uit JSON export"
echo "-------------------------------------------------------"
python3 << 'EOF'
import json

with open('./output/full_analysis.json') as f:
    data = json.load(f)

sessions = data['sessions']
total = len(sessions)

if total > 0:
    avg_updates = sum(s['profile_update_count'] for s in sessions) / total
    cms_sessions = [s for s in sessions if s['has_cms_profile']]

    print(f"Totaal sessies:              {total}")
    print(f"Gemiddeld profiel updates:   {avg_updates:.1f}")
    print(f"CMS profiel percentage:      {len(cms_sessions)/total*100:.1f}%")

    if cms_sessions:
        print(f"\nCMS sessies details:")
        initial_limits = []
        max_limits = []
        for s in cms_sessions:
            if s['charging_profiles']:
                p = s['charging_profiles'][0]
                if p['initial_limit']:
                    initial_limits.append(p['initial_limit'])
                if p['max_limit']:
                    max_limits.append(p['max_limit'])

        if initial_limits:
            print(f"  Gemiddeld initial limit:   {sum(initial_limits)/len(initial_limits):.0f}W")
        if max_limits:
            print(f"  Gemiddeld max limit:       {sum(max_limits)/len(max_limits):.0f}W")
else:
    print("Geen sessies gevonden in analyse")
EOF
echo ""

echo "=================================================="
echo "Alle voorbeelden compleet!"
echo "=================================================="
echo ""
echo "Tip: Gebruik --help voor alle opties:"
echo "  python3 $SRC_DIR/analyze_charging_profiles.py --help"
echo ""
