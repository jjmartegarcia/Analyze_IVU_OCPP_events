"""
Charging Profile Analyzer voor OCPP 1.6 Laadsessies

Analyseert laadsessies en extraheert informatie over:
- Welke laadprofielen zijn gebruikt
- Of het een CMS-gestuurd profiel is of een default profiel
- Voertuig ID, laadpaal, connector
- Laadprofiel updates tijdens de sessie
"""

import json
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime
from collections import defaultdict

from ocpp_log_parser import OCPPMessage, parse_log_file


@dataclass
class ChargingProfile:
    """Represents a charging profile sent to a charge point."""
    profile_id: int
    purpose: str  # "TxProfile", "TxDefaultProfile", "ChargePointMaxProfile"
    kind: str  # "Absolute", "Recurring", "Relative"
    stack_level: int
    rate_unit: str  # "W" or "A"
    start_schedule: Optional[str]
    periods: List[Dict[str, Any]]  # List of {startPeriod, limit, numberPhases}
    timestamp: str  # When this profile was sent
    source: str  # "CentralSystem" or "ChargePoint"

    def get_initial_limit(self) -> Optional[float]:
        """Get the initial power/current limit."""
        if self.periods and len(self.periods) > 0:
            return self.periods[0].get('limit')
        return None

    def get_max_limit(self) -> Optional[float]:
        """Get the maximum power/current limit from all periods."""
        if not self.periods:
            return None
        return max(p.get('limit', 0) for p in self.periods)


@dataclass
class ChargingSession:
    """Represents a complete charging session with all relevant data."""
    transaction_id: Optional[int] = None
    charge_point_id: Optional[str] = None
    connector_id: Optional[int] = None
    vehicle_id: Optional[str] = None  # idTag

    # Timing
    start_time: Optional[str] = None
    stop_time: Optional[str] = None

    # Energy
    meter_start: Optional[int] = None  # Wh
    meter_stop: Optional[int] = None  # Wh
    stop_reason: Optional[str] = None

    # Authorization
    authorization_status: Optional[str] = None

    # Charging profiles
    charging_profiles: List[ChargingProfile] = field(default_factory=list)
    has_cms_profile: bool = False  # True if CMS sent TxProfile
    profile_update_count: int = 0

    # Raw messages for debugging
    start_transaction_msg: Optional[OCPPMessage] = field(default=None, repr=False)
    stop_transaction_msg: Optional[OCPPMessage] = field(default=None, repr=False)

    def get_energy_consumed_kwh(self) -> Optional[float]:
        """Calculate energy consumed in kWh."""
        if self.meter_start is not None and self.meter_stop is not None:
            return (self.meter_stop - self.meter_start) / 1000.0
        return None

    def get_profile_summary(self) -> str:
        """Get a human-readable summary of the charging profile usage."""
        if not self.charging_profiles:
            return "GEEN CMS PROFIEL - Voertuig gebruikt default profiel"

        cms_profiles = [p for p in self.charging_profiles if p.purpose == "TxProfile"]
        if not cms_profiles:
            return "GEEN CMS PROFIEL - Voertuig gebruikt default profiel"

        # Get unique profile IDs to count updates
        unique_profile_ids = set(p.profile_id for p in cms_profiles)

        initial = cms_profiles[0]
        initial_limit = initial.get_initial_limit()
        max_limit = max(p.get_max_limit() for p in cms_profiles)

        return (f"CMS PROFIEL ACTIEF - {len(cms_profiles)} update(s), "
                f"initial: {initial_limit}{initial.rate_unit}, max: {max_limit}{initial.rate_unit}")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization (excluding msg objects)."""
        data = {
            'transaction_id': self.transaction_id,
            'charge_point_id': self.charge_point_id,
            'connector_id': self.connector_id,
            'vehicle_id': self.vehicle_id,
            'start_time': self.start_time,
            'stop_time': self.stop_time,
            'meter_start': self.meter_start,
            'meter_stop': self.meter_stop,
            'energy_consumed_kwh': self.get_energy_consumed_kwh(),
            'stop_reason': self.stop_reason,
            'authorization_status': self.authorization_status,
            'has_cms_profile': self.has_cms_profile,
            'profile_update_count': self.profile_update_count,
            'profile_summary': self.get_profile_summary(),
            'charging_profiles': [
                {
                    'profile_id': p.profile_id,
                    'purpose': p.purpose,
                    'kind': p.kind,
                    'rate_unit': p.rate_unit,
                    'initial_limit': p.get_initial_limit(),
                    'max_limit': p.get_max_limit(),
                    'timestamp': p.timestamp,
                    'periods': p.periods
                }
                for p in self.charging_profiles
            ]
        }
        return data


class ChargingSessionAnalyzer:
    """Analyzes OCPP logs to extract charging sessions with profile information."""

    def __init__(self):
        self.sessions: Dict[int, ChargingSession] = {}
        self.pending_start_transactions: Dict[str, OCPPMessage] = {}

    def analyze_messages(self, messages: List[OCPPMessage]) -> Dict[int, ChargingSession]:
        """
        Analyze a list of OCPP messages and extract charging sessions.

        Args:
            messages: List of OCPPMessage objects

        Returns:
            Dictionary mapping transaction_id to ChargingSession
        """
        for msg in messages:
            self._process_message(msg)

        return self.sessions

    def _process_message(self, msg: OCPPMessage):
        """Process a single OCPP message."""

        # StartTransaction CALL
        if msg.is_call() and msg.action == "StartTransaction":
            self._handle_start_transaction_call(msg)

        # StartTransaction CALLRESULT
        elif msg.is_callresult() and msg.unique_id in self.pending_start_transactions:
            self._handle_start_transaction_result(msg)

        # SetChargingProfile
        elif msg.is_call() and msg.action == "SetChargingProfile":
            self._handle_set_charging_profile(msg)

        # StopTransaction
        elif msg.is_call() and msg.action == "StopTransaction":
            self._handle_stop_transaction(msg)

    def _handle_start_transaction_call(self, msg: OCPPMessage):
        """Handle StartTransaction CALL message."""
        # Store for matching with CALLRESULT
        self.pending_start_transactions[msg.unique_id] = msg

    def _handle_start_transaction_result(self, msg: OCPPMessage):
        """Handle StartTransaction CALLRESULT message."""
        if not isinstance(msg.payload, dict) or 'transactionId' not in msg.payload:
            return

        tx_id = msg.payload['transactionId']
        start_call = self.pending_start_transactions.pop(msg.unique_id, None)

        if not start_call:
            return

        # Create new session
        session = ChargingSession(
            transaction_id=tx_id,
            charge_point_id=start_call.charge_point_id,
            connector_id=start_call.payload.get('connectorId'),
            vehicle_id=start_call.payload.get('idTag'),
            start_time=start_call.payload.get('timestamp'),
            meter_start=start_call.payload.get('meterStart'),
            authorization_status=msg.payload.get('idTagInfo', {}).get('status'),
            start_transaction_msg=start_call
        )

        self.sessions[tx_id] = session

    def _handle_set_charging_profile(self, msg: OCPPMessage):
        """Handle SetChargingProfile message."""
        cs_profiles = msg.payload.get('csChargingProfiles', {})
        if not isinstance(cs_profiles, dict):
            return

        tx_id = cs_profiles.get('transactionId')
        if tx_id is None or tx_id not in self.sessions:
            return

        session = self.sessions[tx_id]

        # Parse charging profile
        schedule = cs_profiles.get('chargingSchedule', {})
        profile = ChargingProfile(
            profile_id=cs_profiles.get('chargingProfileId'),
            purpose=cs_profiles.get('chargingProfilePurpose'),
            kind=cs_profiles.get('chargingProfileKind'),
            stack_level=cs_profiles.get('stackLevel'),
            rate_unit=schedule.get('chargingRateUnit'),
            start_schedule=schedule.get('startSchedule'),
            periods=schedule.get('chargingSchedulePeriod', []),
            timestamp=msg.timestamp,
            source=msg.source
        )

        session.charging_profiles.append(profile)
        session.profile_update_count = len(session.charging_profiles)

        # Mark if this is a CMS-controlled TxProfile
        if profile.purpose == "TxProfile" and msg.source == "CentralSystem":
            session.has_cms_profile = True

    def _handle_stop_transaction(self, msg: OCPPMessage):
        """Handle StopTransaction message."""
        tx_id = msg.payload.get('transactionId')
        if tx_id is None or tx_id not in self.sessions:
            return

        session = self.sessions[tx_id]
        session.stop_time = msg.payload.get('timestamp')
        session.meter_stop = msg.payload.get('meterStop')
        session.stop_reason = msg.payload.get('reason')
        session.stop_transaction_msg = msg

    def get_sessions_without_cms_profile(self) -> List[ChargingSession]:
        """Get all sessions that don't have a CMS-controlled charging profile."""
        return [s for s in self.sessions.values() if not s.has_cms_profile]

    def get_sessions_with_cms_profile(self) -> List[ChargingSession]:
        """Get all sessions that have a CMS-controlled charging profile."""
        return [s for s in self.sessions.values() if s.has_cms_profile]

    def get_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics about charging profiles."""
        total = len(self.sessions)
        with_cms = len(self.get_sessions_with_cms_profile())
        without_cms = len(self.get_sessions_without_cms_profile())

        # Group by vehicle
        by_vehicle = defaultdict(list)
        for session in self.sessions.values():
            by_vehicle[session.vehicle_id].append(session)

        return {
            'total_sessions': total,
            'sessions_with_cms_profile': with_cms,
            'sessions_without_cms_profile': without_cms,
            'percentage_with_cms_profile': (with_cms / total * 100) if total > 0 else 0,
            'unique_vehicles': len(by_vehicle),
            'unique_charge_points': len(set(s.charge_point_id for s in self.sessions.values())),
        }


def analyze_log_file(file_path: str, max_lines: Optional[int] = None) -> ChargingSessionAnalyzer:
    """
    Analyze a log file and extract charging sessions with profile information.

    Args:
        file_path: Path to the log file
        max_lines: Optional limit on number of lines to parse

    Returns:
        ChargingSessionAnalyzer with extracted sessions
    """
    print(f"Parsing log file: {file_path}")
    messages = parse_log_file(file_path, max_lines=max_lines)
    print(f"  Parsed {len(messages)} valid OCPP messages")

    analyzer = ChargingSessionAnalyzer()
    sessions = analyzer.analyze_messages(messages)
    print(f"  Found {len(sessions)} charging sessions")

    return analyzer
