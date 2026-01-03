#!/usr/bin/env python3
"""
Quick Session Overview Tool

Geeft een snel overzicht van laadsessies met focus op laadprofielen.
Genereert een compacte tabel met de belangrijkste informatie.
"""

import argparse
import glob
import sys
from pathlib import Path
from typing import List
from datetime import datetime

from charging_profile_analyzer import analyze_log_file, ChargingSession


def format_duration(start: str, stop: str) -> str:
    """Calculate and format duration between start and stop times."""
    try:
        start_dt = datetime.fromisoformat(start.replace('Z', '+00:00'))
        stop_dt = datetime.fromisoformat(stop.replace('Z', '+00:00'))
        duration = stop_dt - start_dt
        hours = duration.total_seconds() / 3600
        return f"{hours:.1f}h"
    except:
        return "N/A"


def print_table(sessions: List[ChargingSession]):
    """Print sessions in a compact table format."""

    # Header
    print("\n" + "="*160)
    print(f"{'TxID':<6} {'Laadpaal':<10} {'Con':<4} {'Voertuig':<20} {'Start tijd':<20} "
          f"{'Duur':<7} {'kWh':<7} {'CMS?':<5} {'Profielen':<12} {'Details'}")
    print("="*160)

    # Rows
    for session in sessions:
        tx_id = session.transaction_id or 'N/A'
        cp = session.charge_point_id or 'N/A'
        con = session.connector_id or '?'
        vehicle = (session.vehicle_id or 'N/A')[:20]
        start = (session.start_time or 'N/A')[:19]

        # Duration
        if session.start_time and session.stop_time:
            duration = format_duration(session.start_time, session.stop_time)
        else:
            duration = "ACTIEF"

        # Energy
        energy = session.get_energy_consumed_kwh()
        energy_str = f"{energy:.1f}" if energy else "N/A"

        # CMS profile
        cms = "JA" if session.has_cms_profile else "NEE"

        # Profile count
        profile_count = f"{len(session.charging_profiles)} upd"

        # Details
        if session.has_cms_profile and session.charging_profiles:
            first_profile = session.charging_profiles[0]
            initial = first_profile.get_initial_limit()
            max_lim = first_profile.get_max_limit()
            details = f"{initial}{first_profile.rate_unit} → {max_lim}{first_profile.rate_unit}"
        else:
            details = "Default profiel"

        print(f"{tx_id:<6} {cp:<10} {con:<4} {vehicle:<20} {start:<20} "
              f"{duration:<7} {energy_str:<7} {cms:<5} {profile_count:<12} {details}")


def main():
    parser = argparse.ArgumentParser(
        description='Geef een snel overzicht van laadsessies met laadprofielen'
    )

    parser.add_argument('logfiles', nargs='+', help='OCPP log bestand(en)')
    parser.add_argument('--max-lines', '-n', type=int, help='Maximum regels per bestand')
    parser.add_argument('--vehicle', '-v', help='Filter op voertuig ID')
    parser.add_argument('--chargepoint', '-c', help='Filter op laadpaal ID')
    parser.add_argument('--no-cms', action='store_true', help='Alleen sessies zonder CMS profiel')
    parser.add_argument('--cms-only', action='store_true', help='Alleen sessies met CMS profiel')
    parser.add_argument('--limit', '-l', type=int, help='Beperk aantal getoonde sessies')

    args = parser.parse_args()

    # Expand wildcards
    logfiles = []
    for pattern in args.logfiles:
        matched = glob.glob(pattern)
        if matched:
            logfiles.extend(matched)
        else:
            logfiles.append(pattern)

    # Collect all sessions
    all_sessions = []
    for logfile in logfiles:
        if not Path(logfile).exists():
            print(f"Bestand niet gevonden: {logfile}", file=sys.stderr)
            continue

        try:
            analyzer = analyze_log_file(logfile, max_lines=args.max_lines)
            all_sessions.extend(analyzer.sessions.values())
        except Exception as e:
            print(f"Fout bij {logfile}: {e}", file=sys.stderr)

    # Apply filters
    filtered = all_sessions
    if args.vehicle:
        filtered = [s for s in filtered if s.vehicle_id == args.vehicle]
    if args.chargepoint:
        filtered = [s for s in filtered if s.charge_point_id == args.chargepoint]
    if args.no_cms:
        filtered = [s for s in filtered if not s.has_cms_profile]
    if args.cms_only:
        filtered = [s for s in filtered if s.has_cms_profile]

    # Sort and limit
    filtered.sort(key=lambda s: s.transaction_id or 0)
    if args.limit:
        filtered = filtered[:args.limit]

    # Print summary
    print(f"\nGevonden: {len(all_sessions)} sessies totaal")
    if args.vehicle or args.chargepoint or args.no_cms or args.cms_only:
        print(f"Gefilterd: {len(filtered)} sessies")

    # Print table
    if filtered:
        print_table(filtered)
    else:
        print("\nGeen sessies gevonden.")

    print()


if __name__ == '__main__':
    main()
