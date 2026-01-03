"""
OCPP 1.6 Log Parser voor IVU Filebeat Logs

Dit module parseert OCPP 1.6 berichten uit IVU/Filebeat formatted JSON logs.
"""

import json
import re
from typing import Optional, Dict, Any, List
from datetime import datetime


class OCPPMessage:
    """Represents a parsed OCPP message."""

    def __init__(self, record: Dict[str, Any]):
        self.record = record
        self.data = record.get('data', {})
        self.source = self.data.get('source')  # "ChargePoint" or "CentralSystem"
        self.timestamp = self.data.get('timestamp')
        self.message_string = self.data.get('messageString', '')

        # Extract chargepoint ID from log file path
        file_path = record.get('log', {}).get('file', {}).get('path', '')
        self.charge_point_id = self._extract_charge_point_id(file_path)

        # Parse OCPP message from wsText
        self.ocpp_msg = self._parse_ws_text()

        # Parse OCPP message components
        if self.ocpp_msg and isinstance(self.ocpp_msg, list) and len(self.ocpp_msg) >= 3:
            self.msg_type = self.ocpp_msg[0]  # 2=CALL, 3=CALLRESULT, 4=CALLERROR
            self.unique_id = self.ocpp_msg[1]
            self.action = self.ocpp_msg[2] if self.msg_type == 2 else None
            self.payload = self.ocpp_msg[3] if len(self.ocpp_msg) > 3 else (self.ocpp_msg[2] if len(self.ocpp_msg) > 2 else {})
        else:
            self.msg_type = None
            self.unique_id = None
            self.action = None
            self.payload = {}

    def _extract_charge_point_id(self, file_path: str) -> Optional[str]:
        """Extract charge point ID from file path like D:\\IVU\\OCPP_Logs\\HVC15.json"""
        match = re.search(r'[/\\]([A-Z0-9]+)\.json', file_path, re.IGNORECASE)
        return match.group(1) if match else None

    def _parse_ws_text(self) -> Optional[List]:
        """
        Extract OCPP array from wsText field.

        Input:  'wsText: "[2,\"124:19290\",\"StartTransaction\",{...}]"'
        Output: [2, "124:19290", "StartTransaction", {...}]
        """
        if "wsText:" not in self.message_string:
            return None

        try:
            # Extract quoted string after "wsText:"
            ws_text = self.message_string.split("wsText:", 1)[1].strip()

            # Remove surrounding quotes
            if ws_text.startswith(' "') and ws_text.endswith('"'):
                ws_text = ws_text[2:-1]
            elif ws_text.startswith('"') and ws_text.endswith('"'):
                ws_text = ws_text[1:-1]

            # Decode escaped characters
            ws_text = ws_text.encode('utf-8').decode('unicode_escape')

            # Parse JSON array
            ocpp_msg = json.loads(ws_text)
            return ocpp_msg if isinstance(ocpp_msg, list) else None
        except (json.JSONDecodeError, UnicodeDecodeError, IndexError):
            return None

    def is_valid(self) -> bool:
        """Check if this is a valid OCPP message."""
        return self.ocpp_msg is not None and self.msg_type is not None

    def is_call(self) -> bool:
        """Check if this is a CALL message (request)."""
        return self.msg_type == 2

    def is_callresult(self) -> bool:
        """Check if this is a CALLRESULT message (response)."""
        return self.msg_type == 3

    def get_transaction_id(self) -> Optional[int]:
        """Get transaction ID from payload if present."""
        if isinstance(self.payload, dict):
            # Direct transactionId in payload
            if 'transactionId' in self.payload:
                return self.payload['transactionId']
            # TransactionId in csChargingProfiles (for SetChargingProfile)
            cs_profiles = self.payload.get('csChargingProfiles', {})
            if isinstance(cs_profiles, dict) and 'transactionId' in cs_profiles:
                return cs_profiles['transactionId']
        return None

    def __repr__(self):
        return (f"OCPPMessage(cp={self.charge_point_id}, source={self.source}, "
                f"action={self.action}, tx_id={self.get_transaction_id()})")


def parse_log_file(file_path: str, max_lines: Optional[int] = None) -> List[OCPPMessage]:
    """
    Parse an IVU/Filebeat OCPP log file.

    Args:
        file_path: Path to the JSON log file
        max_lines: Optional limit on number of lines to parse

    Returns:
        List of OCPPMessage objects
    """
    messages = []

    with open(file_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            if max_lines and line_num > max_lines:
                break

            try:
                record = json.loads(line)
                msg = OCPPMessage(record)
                if msg.is_valid():
                    messages.append(msg)
            except json.JSONDecodeError:
                # Skip invalid JSON lines
                continue

    return messages
