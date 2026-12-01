"""Bestätigung mit der Anmeldung des Rechners (Mac: Touch ID oder Mac-Passwort, Windows: Windows Hello / PIN).

Wird vor dem Anzeigen von Passwort und Wiederherstellungs-Code verlangt, damit nicht jede Person am
offenen Laptop sie sehen kann. Ist das nicht verfügbar (z. B. fehlende Bibliothek), gibt confirm() None
zurück – dann fragt die App stattdessen nach ihrem eigenen Passwort.
"""
import sys
import threading


def _mac(reason):
    try:
        from LocalAuthentication import LAContext   # pyobjc-framework-LocalAuthentication
    except ImportError:
        return None
    ctx = LAContext.new()
    policy = 2   # LAPolicyDeviceOwnerAuthentication: Touch ID, sonst Mac-Passwort
    ok, _ = ctx.canEvaluatePolicy_error_(policy, None)
    if not ok:
        return None
    done, result = threading.Event(), {"ok": False}

    def reply(success, error):
        result["ok"] = bool(success)
        done.set()

    ctx.evaluatePolicy_localizedReason_reply_(policy, reason, reply)
    done.wait(120)
    return result["ok"]


def _windows(reason):
    try:
        import asyncio
        from winrt.windows.security.credentials.ui import (UserConsentVerificationResult,
                                                           UserConsentVerifier, UserConsentVerifierAvailability)
    except ImportError:
        return None

    async def run():
        if await UserConsentVerifier.check_availability_async() != UserConsentVerifierAvailability.AVAILABLE:
            return None
        res = await UserConsentVerifier.request_verification_async(reason)
        return res == UserConsentVerificationResult.VERIFIED
    try:
        return asyncio.run(run())
    except Exception:
        return None


def confirm(reason="Passwort und Wiederherstellungs-Code anzeigen"):
    """True = bestätigt, False = abgelehnt/abgebrochen, None = auf diesem Rechner nicht verfügbar."""
    try:
        if sys.platform == "darwin":
            return _mac(reason)
        if sys.platform == "win32":
            return _windows(reason)
    except Exception:
        return None
    return None


def available():
    if sys.platform == "darwin":
        try:
            from LocalAuthentication import LAContext
            return bool(LAContext.new().canEvaluatePolicy_error_(2, None)[0])
        except Exception:
            return False
    if sys.platform == "win32":
        try:
            import winrt.windows.security.credentials.ui  # noqa: F401
            return True
        except ImportError:
            return False
    return False


def label():
    return {"darwin": "Touch ID oder Mac-Passwort", "win32": "Windows Hello oder PIN"}.get(sys.platform, "Anmeldung")
