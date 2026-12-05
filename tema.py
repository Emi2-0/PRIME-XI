import customtkinter as ctk

BG = "#F4F9F5"
SIDEBAR = "#14532D"
CARD = "#FFFFFF"
CARD_ALT = "#ECFDF3"
BORDER = "#86EFAC"
TEXT = "#0F291A"
MUTED = "#3F624D"
ACCENT = "#16A34A"
ACCENT_HOVER = "#15803D"
ACCENT2 = "#065F46"
WARN = "#D97706"
DANGER = "#DC2626"

FAMILIE = "Segoe UI"
FAMILIE_MONO = "Consolas"

_fonturi = {}


def font(marime, bold=False, mono=False):
    cheie = (marime, bold, mono)
    if cheie not in _fonturi:
        _fonturi[cheie] = ctk.CTkFont(
            family=FAMILIE_MONO if mono else FAMILIE,
            size=marime,
            weight="bold" if bold else "normal",
        )
    return _fonturi[cheie]