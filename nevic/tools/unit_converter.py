"""Custom tool: convert between common units."""
from .registry import ToolError, registry

# Each value is how many base units one unit is worth.
GROUPS = {
    "length": {"mm": 0.001, "cm": 0.01, "m": 1, "km": 1000, "in": 0.0254,
               "ft": 0.3048, "yd": 0.9144, "mi": 1609.344},
    "mass": {"mg": 1e-6, "g": 0.001, "kg": 1, "t": 1000, "oz": 0.028349523125, "lb": 0.45359237},
    "volume": {"ml": 0.001, "l": 1, "cup_us": 0.2365882365, "gal_us": 3.785411784},
    "speed": {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704, "knot": 1852 / 3600},
    "data": {"B": 1, "KB": 1000, "MB": 1000**2, "GB": 1000**3, "TB": 1000**4,
             "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3},
    "time": {"s": 1, "min": 60, "h": 3600, "day": 86400, "week": 604800},
}
TEMPERATURE = ("C", "F", "K")
UNITS = [u for group in GROUPS.values() for u in group] + list(TEMPERATURE)


def convert(value: float, from_unit: str, to_unit: str) -> float:
    if from_unit in TEMPERATURE and to_unit in TEMPERATURE:
        kelvin = {"C": value + 273.15, "F": (value - 32) * 5 / 9 + 273.15, "K": value}[from_unit]
        if kelvin < -1e-9:
            raise ToolError("That temperature is below absolute zero.")
        return {"C": kelvin - 273.15, "F": (kelvin - 273.15) * 9 / 5 + 32, "K": kelvin}[to_unit]
    for group in GROUPS.values():
        if from_unit in group and to_unit in group:
            return value * group[from_unit] / group[to_unit]
    raise ToolError(f"Cannot convert {from_unit} to {to_unit}.")


@registry.tool(
    "Convert a value between units of length, mass, volume, speed, data, time or temperature.",
    {"value": {"type": "number"},
     "from_unit": {"type": "string", "enum": UNITS},
     "to_unit": {"type": "string", "enum": UNITS}},
    ["value", "from_unit", "to_unit"],
)
def unit_converter(value: float, from_unit: str, to_unit: str):
    result = float(f"{convert(value, from_unit, to_unit):.10g}")
    return {"value": value, "from": from_unit, "result": result, "to": to_unit}
