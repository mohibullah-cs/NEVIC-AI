"""Tool package. Every module here is imported automatically, so to add a tool you
only need to create a file that uses the @registry.tool decorator."""
import importlib
import pkgutil

from .registry import ToolError, ToolRegistry, registry


def load_tools() -> ToolRegistry:
    for module in pkgutil.iter_modules(__path__):
        if module.name != "registry":
            importlib.import_module(f"{__name__}.{module.name}")
    return registry
