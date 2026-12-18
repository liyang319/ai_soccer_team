import re

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULT_RED = "#e53935"
DEFAULT_GREEN = "#2e7d32"

COLOR_PRESETS = [
    {"name": "红色", "hex": "#e53935"},
    {"name": "绿色", "hex": "#2e7d32"},
    {"name": "蓝色", "hex": "#1e88e5"},
    {"name": "黄色", "hex": "#fdd835"},
    {"name": "橙色", "hex": "#fb8c00"},
    {"name": "紫色", "hex": "#8e24aa"},
    {"name": "青色", "hex": "#00acc1"},
    {"name": "粉色", "hex": "#ec407a"},
    {"name": "白色", "hex": "#f5f5f5"},
    {"name": "黑色", "hex": "#212121"},
]


def normalize_hex(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value.lower() if HEX_COLOR_RE.match(value) else None


def contrast_text(hex_color):
    normalized = normalize_hex(hex_color) or "#ffffff"
    channels = []
    for start in (1, 3, 5):
        value = int(normalized[start:start + 2], 16) / 255
        channels.append(
            value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        )
    luminance = 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    return "#10231a" if luminance > 0.179 else "#ffffff"
