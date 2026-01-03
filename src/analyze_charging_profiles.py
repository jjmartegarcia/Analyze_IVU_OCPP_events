#!/usr/bin/env python3
"""
OCPP Charging Profile Analyzer - Hoofdtool

Analyseert OCPP 1.6 logs om laadprofielen per laadsessie te identificeren.

Gebruik:
    python analyze_charging_profiles.py <logfile> [--output <output_file>] [--max-lines <N>]
    python analyze_charging_profiles.py ./data/*.json --output ./output/profile_analysis.json
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List
import glob

from charging_profile_analyzer import analyze_log_file, ChargingSession


def format_session_summary(session: ChargingSession) -> str:
    """Format a charging session for console output."""
    lines = []
    lines.append(f"\n{'='*80}")
    lines.append(f"TransactionID: {session.transaction_id}")
    lines.append(f"  Laadpaal:    {session.charge_point_id} - Connector {session.connector_id}")
    lines.append(f"  Voertuig:    {session.vehicle_id}")
    lines.append(f"  Start:       {session.start_time}")
    lines.append(f"  Stop:        {session.stop_time or 'ACTIEF'}")

    if session.stop_time:
        energy = session.get_energy_consumed_kwh()
        lines.append(f"  Energie:     {energy:.2f} kWh" if energy else "  Energie:     N/A")
        lines.append(f"  Stop reden:  {session.stop_reason}")

    lines.append(f"\n  LAADPROFIEL: {session.get_profile_summary()}")

    if session.charging_profiles:
        lines.append(f"\n  Profiel updates ({len(session.charging_profiles)}):")
        for i, profile in enumerate(session.charging_profiles, 1):
            initial = profile.get_initial_limit()
            max_lim = profile.get_max_limit()
            lines.append(f"    {i}. [{profile.timestamp}] "
                        f"{profile.purpose} - "
                        f"initial: {initial}{profile.rate_unit}, "
                        f"max: {max_lim}{profile.rate_unit}, "
                        f"{len(profile.periods)} periode(s)")

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(
        description='Analyseer OCPP logs voor laadprofiel informatie',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Voorbeelden:
  # Analyseer één logfile
  %(prog)s ./data/events_202512310000.json

  # Analyseer met output naar JSON
  %(prog)s ./data/events_202512310000.json --output ./output/analysis.json

  # Analyseer meerdere bestanden
  %(prog)s ./data/*.json --output ./output/combined_analysis.json

  # Analyseer alleen eerste 10000 regels (sneller voor grote bestanden)
  %(prog)s ./data/events_202512310000.json --max-lines 10000
        """
    )

    parser.add_argument('logfiles', nargs='+', help='OCPP log bestand(en) om te analyseren')
    parser.add_argument('--output', '-o', help='Output JSON bestand voor analyse resultaten')
    parser.add_argument('--max-lines', '-n', type=int, help='Maximum aantal regels per bestand om te analyseren')
    parser.add_argument('--summary-only', '-s', action='store_true', help='Toon alleen samenvatting, geen details')
    parser.add_argument('--filter-vehicle', '-v', help='Filter op voertuig ID (idTag)')
    parser.add_argument('--filter-chargepoint', '-c', help='Filter op laadpaal ID')
    parser.add_argument('--no-cms-profile', action='store_true', help='Toon alleen sessies ZONDER CMS profiel')
    parser.add_argument('--cms-profile-only', action='store_true', help='Toon alleen sessies MET CMS profiel')

    args = parser.parse_args()

    # Expand wildcards
    logfiles = []
    for pattern in args.logfiles:
        matched = glob.glob(pattern)
        if matched:
            logfiles.extend(matched)
        else:
            logfiles.append(pattern)

    if not logfiles:
        print("Geen logbestanden gevonden", file=sys.stderr)
        sys.exit(1)

    # Analyze all log files
    all_sessions = []
    all_stats = {
        'total_sessions': 0,
        'sessions_with_cms_profile': 0,
        'sessions_without_cms_profile': 0,
        'files_processed': 0,
        'unique_vehicles': set(),
        'unique_charge_points': set()
    }

    for logfile in logfiles:
        if not Path(logfile).exists():
            print(f"WAARSCHUWING: Bestand niet gevonden: {logfile}", file=sys.stderr)
            continue

        try:
            analyzer = analyze_log_file(logfile, max_lines=args.max_lines)
            stats = analyzer.get_summary_stats()

            all_stats['total_sessions'] += stats['total_sessions']
            all_stats['sessions_with_cms_profile'] += stats['sessions_with_cms_profile']
            all_stats['sessions_without_cms_profile'] += stats['sessions_without_cms_profile']
            all_stats['files_processed'] += 1

            for session in analyzer.sessions.values():
                all_sessions.append(session)
                if session.vehicle_id:
                    all_stats['unique_vehicles'].add(session.vehicle_id)
                if session.charge_point_id:
                    all_stats['unique_charge_points'].add(session.charge_point_id)

        except Exception as e:
            print(f"FOUT bij verwerken van {logfile}: {e}", file=sys.stderr)
            continue

    # Apply filters
    filtered_sessions = all_sessions
    if args.filter_vehicle:
        filtered_sessions = [s for s in filtered_sessions if s.vehicle_id == args.filter_vehicle]
    if args.filter_chargepoint:
        filtered_sessions = [s for s in filtered_sessions if s.charge_point_id == args.filter_chargepoint]
    if args.no_cms_profile:
        filtered_sessions = [s for s in filtered_sessions if not s.has_cms_profile]
    if args.cms_profile_only:
        filtered_sessions = [s for s in filtered_sessions if s.has_cms_profile]

    # Sort by transaction ID
    filtered_sessions.sort(key=lambda s: s.transaction_id or 0)

    # Print summary
    print("\n" + "="*80)
    print("SAMENVATTING ANALYSE")
    print("="*80)
    print(f"Bestanden verwerkt:           {all_stats['files_processed']}")
    print(f"Totaal sessies:               {all_stats['total_sessions']}")
    print(f"  - Met CMS profiel:          {all_stats['sessions_with_cms_profile']}")
    print(f"  - Zonder CMS profiel:       {all_stats['sessions_without_cms_profile']}")
    pct = (all_stats['sessions_with_cms_profile'] / all_stats['total_sessions'] * 100) if all_stats['total_sessions'] > 0 else 0
    print(f"  - % met CMS profiel:        {pct:.1f}%")
    print(f"Unieke voertuigen:            {len(all_stats['unique_vehicles'])}")
    print(f"Unieke laadpalen:             {len(all_stats['unique_charge_points'])}")

    if args.filter_vehicle or args.filter_chargepoint or args.no_cms_profile or args.cms_profile_only:
        print(f"\nGefilterde sessies:           {len(filtered_sessions)}")

    # Print detailed sessions
    if not args.summary_only:
        print("\n" + "="*80)
        print("SESSIE DETAILS")
        print("="*80)

        if not filtered_sessions:
            print("\nGeen sessies gevonden met de opgegeven filters.")
        else:
            for session in filtered_sessions[:50]:  # Limit to first 50 for console
                print(format_session_summary(session))

            if len(filtered_sessions) > 50:
                print(f"\n... en nog {len(filtered_sessions) - 50} sessies (gebruik --output voor volledige export)")

    # Write output file
    if args.output:
        output_data = {
            'summary': {
                'files_processed': all_stats['files_processed'],
                'total_sessions': all_stats['total_sessions'],
                'sessions_with_cms_profile': all_stats['sessions_with_cms_profile'],
                'sessions_without_cms_profile': all_stats['sessions_without_cms_profile'],
                'percentage_with_cms_profile': pct,
                'unique_vehicles': len(all_stats['unique_vehicles']),
                'unique_charge_points': len(all_stats['unique_charge_points'])
            },
            'sessions': [s.to_dict() for s in filtered_sessions]
        }

        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)

        print(f"\n✓ Analyse opgeslagen in: {output_path}")
        print(f"  {len(filtered_sessions)} sessies geëxporteerd")


if __name__ == '__main__':
    main()
