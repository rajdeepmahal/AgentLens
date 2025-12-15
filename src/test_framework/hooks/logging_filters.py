"""
Logging filters for test framework
"""
import logging


class LangWatch401Filter(logging.Filter):
    """
    Filter to suppress 401 Unauthorized errors from LangWatch event reporter.
    
    These errors are non-fatal and expected when no LangWatch API key is configured.
    """
    
    def filter(self, record):
        """Suppress ERROR level messages from event_reporter about 401/Unauthorized"""
        if record.name == "scenario._events.event_reporter":
            if record.levelno == logging.ERROR:
                # Get the formatted message
                try:
                    msg_str = record.getMessage()
                except Exception:
                    msg_str = str(record.msg) + " " + " ".join(str(arg) for arg in record.args)
                
                # Check for 401/Unauthorized indicators in the message
                if any(keyword in msg_str for keyword in ["401", "Unauthorized", "Missing API key", "status=401"]):
                    return False
        return True

